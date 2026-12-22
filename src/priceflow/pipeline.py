"""Orquestração: ingestão → extração → reconciliação → validação → conferência → arquivos.

Controle de custo: antes de cada chamada paga o pipeline conta os tokens de entrada (se o
provedor oferecer), calcula o pior caso e recusa a chamada se o gasto acumulado em
`outputs/custos.jsonl` mais esse pior caso passar de `PRICEFLOW_MAX_CUSTO_USD`. A resposta
bruta do modelo é guardada: reprocessar o mesmo arquivo com a mesma configuração não chama a
API de novo, a menos que se peça (`forcar`).

Uma falha na chamada interrompe tudo: nenhum arquivo é gerado como se o lote fosse completo.

Da resposta salva em diante tudo é local e gratuito (M4): conversão, regras comerciais,
verificação de evidências, validação e reaplicação das decisões humanas gravadas. Os arquivos
saem em `outputs/<sha12>/m4/`; a resposta bruta e os arquivos da M3 na pasta-mãe nunca são
reescritos.
"""

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from time import perf_counter

from priceflow.config import Configuracao
from priceflow.costs import RegistroCustos, calcular_usd
from priceflow.commercial import aplicar_regras_comerciais
from priceflow.evidence import verificar_evidencias
from priceflow.export import exportar_conferencia
from priceflow.extraction import INSTRUCOES, extrair_bloco, montar_solicitacao
from priceflow.ingestion import BlocoDocumento, DocumentoIngerido, dividir_em_blocos, ingerir_pdf
from priceflow.provider import ErroProvedor, ProvedorIA, UsoTokens
from priceflow.reconciliation import reconciliar
from priceflow.review import DecisaoPersistida, DiarioDeDecisoes
from priceflow.schemas import ExtracaoBloco, Lote, ResumoExecucao, Severidade, StatusValidacao
from priceflow.validation import RegrasValidacao, validar
from collections import Counter
from collections.abc import Callable

log = logging.getLogger("priceflow")


Progresso = Callable[[dict], None]
"""Recebe eventos reais do pipeline (`etapa`, `estado`, ...). Quem chama decide como mostrá-los."""


def _avisar(progresso: Progresso | None, **evento: object) -> None:
    if progresso is not None:
        progresso(evento)


class OrcamentoExcedido(Exception):
    """A chamada passaria do teto de gasto configurado e não foi feita."""


class ErroPipeline(Exception):
    """Falta algo para processar (ex.: não há resposta salva do modelo)."""


@dataclass(frozen=True)
class ResultadoPipeline:
    lote: Lote
    pasta: Path
    arquivos: dict[str, Path]
    reutilizou_resposta: bool
    metricas: dict
    decisoes_orfas: tuple[tuple[DecisaoPersistida, str], ...] = ()


def _chave_configuracao(provedor: ProvedorIA, config: Configuracao) -> str:
    """Muda quando muda qualquer coisa que altere a resposta do modelo."""
    base = json.dumps(
        [
            provedor.nome, provedor.modelo, config.ai_effort, config.estrategia_extracao,
            config.paginas_por_bloco, config.ai_max_tokens, INSTRUCOES,
            ExtracaoBloco.model_json_schema(),
        ],
        sort_keys=True,
    )  # fmt: skip
    return hashlib.sha256(base.encode()).hexdigest()[:12]


def _chamar_api(
    blocos: tuple[BlocoDocumento, ...],
    provedor: ProvedorIA,
    config: Configuracao,
    custos: RegistroCustos,
    progresso: Progresso | None = None,
) -> tuple[list[tuple[BlocoDocumento, ExtracaoBloco]], list[dict]]:
    resultados, chamadas, contexto = [], [], ""
    for indice, bloco in enumerate(blocos, start=1):
        solicitacao = montar_solicitacao(bloco, contexto, config.ai_max_tokens)
        entrada = provedor.estimar_tokens_entrada(solicitacao, ExtracaoBloco)
        tentativas = provedor.tentativas_validacao
        pior_caso = calcular_usd(
            provedor.modelo,
            UsoTokens(entrada=(entrada or 0) * tentativas, saida=config.ai_max_tokens * tentativas),
        )
        if entrada is None or pior_caso is None:
            raise OrcamentoExcedido("não foi possível estimar o custo antes da chamada")
        acumulado = custos.total_usd()
        if acumulado + pior_caso > Decimal(str(config.max_custo_usd)):
            raise OrcamentoExcedido(
                f"pior caso US$ {pior_caso} + acumulado US$ {acumulado} passa do teto "
                f"de US$ {config.max_custo_usd}"
            )
        log.info(
            "bloco %s-%s: %s tokens de entrada, pior caso US$ %s",
            bloco.pagina_inicial, bloco.pagina_final, entrada, pior_caso,
        )  # fmt: skip

        _avisar(
            progresso, etapa="chamada", estado="iniciada", indice=indice, total=len(blocos),
            paginas=[bloco.pagina_inicial, bloco.pagina_final],
            tokens_entrada_estimados=entrada, pior_caso_usd=str(pior_caso),
        )  # fmt: skip
        try:
            resposta = extrair_bloco(bloco, provedor, contexto, config.ai_max_tokens)
        except ErroProvedor as erro:
            custos.registrar(finalidade="extracao", modelo=provedor.modelo, uso=erro.uso, erro=str(erro))
            if erro.bruto:
                (config.outputs_dir / "ultima_resposta_com_erro.txt").write_text(
                    erro.bruto, encoding="utf-8"
                )
            raise
        custos.registrar(finalidade="extracao", modelo=resposta.modelo, uso=resposta.uso)
        custo = calcular_usd(resposta.modelo, resposta.uso)
        chamadas.append(
            {
                "paginas": [bloco.pagina_inicial, bloco.pagina_final],
                "modelo_que_respondeu": resposta.modelo,
                "id_requisicao": resposta.id_requisicao,
                "tokens_entrada_estimados": entrada,
                "tokens_entrada": resposta.uso.entrada,
                "tokens_saida": resposta.uso.saida,
                "tentativas_de_validacao": resposta.tentativas,
                "duracao_s": round(resposta.duracao_s, 2),
                "custo_usd": None if custo is None else str(custo),
            }
        )
        _avisar(
            progresso, etapa="chamada", estado="concluida", indice=indice, total=len(blocos),
            paginas=[bloco.pagina_inicial, bloco.pagina_final], duracao_s=chamadas[-1]["duracao_s"],
            tokens_entrada=resposta.uso.entrada, tokens_saida=resposta.uso.saida,
            custo_usd=chamadas[-1]["custo_usd"],
        )  # fmt: skip
        resultados.append((bloco, resposta.dados))
        contexto = resposta.dados.contexto_para_proximo_bloco
    return resultados, chamadas


@dataclass(frozen=True)
class EstimativaDeCusto:
    """Antes de qualquer chamada paga. Não chama a API de geração; só conta tokens de entrada."""

    arquivo_id: str
    paginas: int
    blocos: tuple[tuple[int, int, int], ...]  # (pagina_inicial, pagina_final, tokens de entrada)
    pior_caso_usd: Decimal
    acumulado_usd: Decimal
    teto_usd: Decimal
    resposta_salva: bool

    @property
    def cabe_no_teto(self) -> bool:
        return self.acumulado_usd + self.pior_caso_usd <= self.teto_usd


def estimar_custo(caminho: Path, provedor: ProvedorIA, config: Configuracao) -> EstimativaDeCusto:
    """Conta tokens e calcula o pior caso (saída no teto, todas as tentativas). Não gasta com geração."""
    documento = ingerir_pdf(caminho, config)
    pasta = config.outputs_dir / documento.arquivo_id[:12]
    bruta = pasta / f"extracao_bruta_{_chave_configuracao(provedor, config)}.json"
    blocos, pior_total = [], Decimal(0)
    for bloco in dividir_em_blocos(documento, config):
        solicitacao = montar_solicitacao(bloco, "", config.ai_max_tokens)
        entrada = provedor.estimar_tokens_entrada(solicitacao, ExtracaoBloco)
        tentativas = provedor.tentativas_validacao
        pior = None if entrada is None else calcular_usd(
            provedor.modelo,
            UsoTokens(entrada=entrada * tentativas, saida=config.ai_max_tokens * tentativas),
        )  # fmt: skip
        if entrada is None or pior is None:
            raise OrcamentoExcedido("não foi possível estimar o custo antes da chamada")
        blocos.append((bloco.pagina_inicial, bloco.pagina_final, entrada))
        pior_total += pior
    return EstimativaDeCusto(
        arquivo_id=documento.arquivo_id, paginas=len(documento.paginas), blocos=tuple(blocos),
        pior_caso_usd=pior_total,
        acumulado_usd=RegistroCustos(config.outputs_dir / "custos.jsonl").total_usd(),
        teto_usd=Decimal(str(config.max_custo_usd)), resposta_salva=bruta.is_file(),
    )  # fmt: skip


def _ler_resposta(bruta: Path) -> tuple[list[tuple[BlocoDocumento, ExtracaoBloco]], list[dict], dict]:
    salvo = json.loads(bruta.read_text(encoding="utf-8"))
    extracoes = [
        (BlocoDocumento(b["pagina_inicial"], b["pagina_final"], b""), ExtracaoBloco.model_validate(b["extracao"]))
        for b in salvo["blocos"]
    ]  # fmt: skip
    return extracoes, salvo["chamadas"], salvo


def _metricas_do_lote(lote: Lote) -> dict:
    alertas: dict[str, Counter] = {}
    for r in lote.registros:
        for a in r.motivo_alerta:
            alertas.setdefault(a.codigo, Counter())[a.severidade.value] += 1
    for a in lote.alertas_documento:
        alertas.setdefault(a.codigo, Counter())[a.severidade.value] += 1
    por_severidade = Counter(
        a.severidade.value for r in lote.registros for a in r.motivo_alerta
    ) + Counter(a.severidade.value for a in lote.alertas_documento)
    evidencias = Counter(e.verificacao.value for r in lote.registros for e in r.evidencias)
    return {
        "registros": len(lote.registros),
        "por_status": dict(Counter(r.status_validacao.value for r in lote.registros)),
        "por_tipo_preco": dict(Counter(r.tipo_preco.value for r in lote.registros)),
        "precos_corrigidos_documentalmente": sum(
            r.origem_preco is not None and r.origem_preco.value == "corrigido_documentalmente"
            for r in lote.registros
        ),
        "condicoes": {f"{t}:{s}": n for (t, s), n in sorted(Counter((c.tipo, c.situacao.value) for c in lote.condicoes).items())},
        "alertas_por_codigo": {k: dict(v) for k, v in sorted(alertas.items())},
        "alertas_por_severidade": {k.value: por_severidade.get(k.value, 0) for k in Severidade},
        "registros_pendentes": sum(r.status_validacao is StatusValidacao.PENDENTE for r in lote.registros),
        "registros_com_alerta_critico": sum(r.tem_alerta_critico for r in lote.registros),
        "evidencias_por_estado": dict(evidencias),
        "registros_com_evidencia_de_valor_verificada": sum(
            any(e.papel.value == "valor" and e.comprovada for e in r.evidencias) for r in lote.registros
        ),
        "registros_para_conferencia_visual": sum(
            any(a.codigo == "CONFERENCIA_VISUAL_NECESSARIA" for a in r.motivo_alerta) for r in lote.registros
        ),
        "eventos_de_auditoria_por_etapa": dict(Counter(e.etapa.value for e in lote.auditoria)),
        "lote_completo": lote.completo,
    }  # fmt: skip


def construir_lote(
    documento: DocumentoIngerido,
    extracoes: list[tuple[BlocoDocumento, ExtracaoBloco]],
    execucao: ResumoExecucao,
    data_referencia: date | None = None,
    regras: RegrasValidacao | None = None,
    diario: DiarioDeDecisoes | None = None,
) -> tuple[Lote, list[tuple[DecisaoPersistida, str]], dict[str, float]]:
    """Etapas locais, determinísticas e gratuitas. Devolve o lote, decisões órfãs e tempos."""
    tempos: dict[str, float] = {}

    def medir(nome: str, funcao, *args, **kwargs):
        inicio = perf_counter()
        resultado = funcao(*args, **kwargs)
        tempos[nome] = round(perf_counter() - inicio, 4)
        return resultado

    lote = medir("conversao_s", reconciliar, documento, extracoes, data_referencia)
    lote = lote.com_alteracoes(execucao=execucao)
    lote = medir("regras_comerciais_s", aplicar_regras_comerciais, lote)
    lote = medir("verificacao_de_evidencias_s", verificar_evidencias, lote, documento)
    lote = medir("validacao_s", validar, lote, regras)
    orfas: list[tuple[DecisaoPersistida, str]] = []
    if diario is not None:
        lote, orfas = medir("reaplicacao_de_decisoes_s", diario.reaplicar, lote)
    tempos["total_local_s"] = round(sum(tempos.values()), 4)
    return lote, orfas, tempos


def _resumo_execucao(chamadas: list[dict], salvo: dict, provedor_nome: str, modelo: str, estrategia: str) -> ResumoExecucao:
    custos_chamadas = [Decimal(c["custo_usd"]) for c in chamadas if c["custo_usd"] is not None]
    return ResumoExecucao(
        iniciada_em=datetime.fromisoformat(salvo["gerado_em"]),
        provedor=salvo.get("provedor") or provedor_nome or "não registrado",
        modelo=chamadas[0]["modelo_que_respondeu"] if chamadas else (modelo or "não registrado"),
        estrategia=estrategia,
        duracao_s=sum(c["duracao_s"] for c in chamadas),
        chamadas=len(chamadas),
        tokens_entrada=sum(c["tokens_entrada"] for c in chamadas),
        tokens_saida=sum(c["tokens_saida"] for c in chamadas),
        custo_usd=sum(custos_chamadas, Decimal(0)) if len(custos_chamadas) == len(chamadas) else None,
    )  # fmt: skip


def _gravar_saidas(
    lote: Lote, pasta_m4: Path, metricas: dict, orfas: list[tuple[DecisaoPersistida, str]]
) -> dict[str, Path]:
    """Escreve só dentro de `m4/`. Nada da pasta-mãe (M3) é tocado."""
    pasta_m4.mkdir(parents=True, exist_ok=True)
    arquivos = {
        "lote_json": pasta_m4 / "lote_m4.json",
        "xlsx_conferencia": pasta_m4 / "priceflow_conferencia_m4.xlsx",
        "auditoria": pasta_m4 / "auditoria.jsonl",
        "metricas": pasta_m4 / "metricas_m4.json",
    }
    arquivos["lote_json"].write_text(lote.model_dump_json(indent=2), encoding="utf-8")
    exportar_conferencia(
        lote, arquivos["xlsx_conferencia"],
        informacoes_execucao={
            "Etapa M4 (local)": "sem chamadas à API; custo adicional de IA: US$ 0",
            "Tempo local da M4 (s)": metricas["tempo_local_s"]["total_local_s"],
            "Decisões humanas órfãs": len(orfas),
        },
    )  # fmt: skip
    arquivos["auditoria"].write_text(
        "".join(e.model_dump_json() + "\n" for e in lote.auditoria), encoding="utf-8"
    )
    arquivos["metricas"].write_text(json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8")
    return arquivos


def _processar_resposta(
    documento: DocumentoIngerido, bruta: Path, config: Configuracao, provedor_nome: str, modelo: str,
    data_referencia: date | None, regras: RegrasValidacao | None, inicio_total: float,
    extras_metricas: dict,
) -> ResultadoPipeline:  # fmt: skip
    pasta = bruta.parent
    pasta_m4 = pasta / "m4"
    extracoes, chamadas, salvo = _ler_resposta(bruta)
    if salvo.get("arquivo_sha256") != documento.arquivo_id:
        raise ErroPipeline("a resposta salva pertence a outro arquivo PDF")
    execucao = _resumo_execucao(chamadas, salvo, provedor_nome, modelo, config.estrategia_extracao)
    diario = DiarioDeDecisoes(pasta_m4 / "decisoes.jsonl")
    lote, orfas, tempos = construir_lote(documento, extracoes, execucao, data_referencia, regras, diario)
    metricas = {
        **_metricas_do_lote(lote),
        "tempo_local_s": tempos,
        "chamadas": chamadas,
        "chamadas_api_nesta_execucao": 0,
        "custo_ia_adicional_usd": "0",
        "resposta_utilizada": bruta.name,
        "decisoes_humanas_reaplicadas": len(diario.ler()) - len(orfas),
        "decisoes_humanas_orfas": len(orfas),
        **extras_metricas,
    }
    arquivos = _gravar_saidas(lote, pasta_m4, metricas, orfas)
    arquivos["extracao_bruta"] = bruta
    arquivos["decisoes"] = diario.caminho
    metricas["tempo_total_s"] = round(perf_counter() - inicio_total, 3)
    arquivos["metricas"].write_text(json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8")
    return ResultadoPipeline(lote, pasta_m4, arquivos, True, metricas, tuple(orfas))


def processar_m4(
    caminho: Path,
    config: Configuracao,
    data_referencia: date | None = None,
    resposta: Path | None = None,
    regras: RegrasValidacao | None = None,
) -> ResultadoPipeline:
    """Reprocessa localmente a resposta já salva do modelo. NUNCA chama a API."""
    inicio_total = perf_counter()
    inicio_ingestao = perf_counter()
    documento = ingerir_pdf(caminho, config)
    ingestao = round(perf_counter() - inicio_ingestao, 4)
    pasta = config.outputs_dir / documento.arquivo_id[:12]
    if resposta is None:
        candidatas = sorted(pasta.glob("extracao_bruta_*.json"))
        if not candidatas:
            raise ErroPipeline(f"não há resposta salva em {pasta}: rode a extração antes")
        if len(candidatas) > 1:
            raise ErroPipeline(
                "há mais de uma resposta salva; indique a desejada com --resposta: "
                + ", ".join(c.name for c in candidatas)
            )
        resposta = candidatas[0]
    return _processar_resposta(
        documento, resposta, config, config.ai_provider, config.ai_model, data_referencia, regras,
        inicio_total, {"ingestao_do_pdf_s": ingestao},
    )  # fmt: skip


def processar_pdf(
    caminho: Path,
    provedor: ProvedorIA,
    config: Configuracao,
    data_referencia: date | None = None,
    forcar: bool = False,
    regras: RegrasValidacao | None = None,
    progresso: Progresso | None = None,
) -> ResultadoPipeline:
    inicio_total = perf_counter()
    iniciada_em = datetime.now(UTC)
    documento = ingerir_pdf(caminho, config)
    blocos = dividir_em_blocos(documento, config)
    _avisar(progresso, etapa="ingestao", estado="concluida", paginas=len(documento.paginas), blocos=len(blocos))

    pasta = config.outputs_dir / documento.arquivo_id[:12]
    pasta.mkdir(parents=True, exist_ok=True)
    bruta = pasta / f"extracao_bruta_{_chave_configuracao(provedor, config)}.json"
    custos = RegistroCustos(config.outputs_dir / "custos.jsonl")

    reutilizou = bruta.is_file() and not forcar
    if reutilizou:
        log.info("reutilizando resposta salva: %s", bruta.name)
        _avisar(progresso, etapa="resposta_reutilizada", estado="concluida", arquivo=bruta.name)
    else:
        extracoes, chamadas = _chamar_api(blocos, provedor, config, custos, progresso)
        bruta.write_text(
            json.dumps(
                {
                    "arquivo_sha256": documento.arquivo_id,
                    "gerado_em": iniciada_em.isoformat(),
                    "provedor": provedor.nome,
                    "modelo": provedor.modelo,
                    "blocos": [
                        {
                            "pagina_inicial": b.pagina_inicial,
                            "pagina_final": b.pagina_final,
                            "extracao": e.model_dump(mode="json"),
                        }
                        for b, e in extracoes
                    ],
                    "chamadas": chamadas,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    _avisar(progresso, etapa="local", estado="iniciada")
    resultado = _processar_resposta(
        documento, bruta, config, provedor.nome, provedor.modelo, data_referencia, regras,
        inicio_total, {"gasto_acumulado_usd": str(custos.total_usd())},
    )  # fmt: skip
    _avisar(progresso, etapa="local", estado="concluida", registros=len(resultado.lote.registros))
    metricas = {
        **resultado.metricas,
        "chamadas_api_nesta_execucao": 0 if reutilizou else len(_ler_resposta(bruta)[1]),
        "custo_ia_adicional_usd": "0"
        if reutilizou
        else (
            "não medido"
            if resultado.lote.execucao is None or resultado.lote.execucao.custo_usd is None
            else str(resultado.lote.execucao.custo_usd)
        ),
        "resposta_reutilizada_do_disco": reutilizou,
    }
    resultado.arquivos["metricas"].write_text(
        json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return ResultadoPipeline(
        resultado.lote, resultado.pasta, resultado.arquivos, reutilizou, metricas, resultado.decisoes_orfas
    )  # fmt: skip
