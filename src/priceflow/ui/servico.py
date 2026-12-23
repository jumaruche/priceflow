"""Serviço da interface: funções puras que montam o que a tela mostra e encaminham decisões.

Nada aqui decide regra de negócio. Cada função chama o módulo de domínio que já existe
(`pipeline`, `review`, `commercial`, `export`) e só organiza o resultado para exibição.
Este módulo não importa Streamlit nem pypdfium2, por isso é testado sem navegador.

Três origens de execução, sempre rotuladas na tela:

- `AO_VIVO`: a API foi chamada nesta sessão (custo registrado em `outputs/custos.jsonl`);
- `ARMAZENADA`: resposta salva de uma execução anterior, reprocessada localmente (sem API);
- `DEMONSTRACAO`: execução armazenada que acompanha o projeto, aberta numa CÓPIA dos dados,
  para que as decisões de teste nunca se misturem com as decisões reais.
"""

import hashlib
import hmac
import json
import os
import re
import shutil
import tempfile
import threading
import time
import weakref
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from priceflow.commercial import impedimentos_de_vigencia
from priceflow.config import Configuracao
from priceflow.export import ResultadoPublicacao, exportar_conferencia, exportar_publicacao
from priceflow.ingestion import DocumentoIngerido, ingerir_pdf
from priceflow.pipeline import (
    EstimativaDeCusto,
    Progresso,
    estimar_custo,
    processar_m4,
    processar_pdf,
)
from priceflow.provider import ProvedorIA
from priceflow.review import (
    DecisaoPersistida,
    DiarioDeDecisoes,
    ErroRevisao,
    detalhar,
    listar_pendencias,
)
from priceflow.schemas import (
    CODIGOS_QUE_EXIGEM_CONFIRMACAO,
    Lote,
    PapelEvidencia,
    RegistroPreco,
    Severidade,
    StatusPagina,
    StatusValidacao,
    TIPOS_COM_VALOR,
    TipoPreco,
)
from priceflow.trilha import normalizar
from priceflow.ui.formatos import (
    ROTULO_STATUS,
    ROTULO_TIPO_PRECO,
    ROTULO_VERIFICACAO,
    categoria_do_alerta,
    formatar_dinheiro,
    intervalo,
)

CODIGO_AMBIGUIDADE = "CLASSIFICACAO_DE_VARIACAO_AMBIGUA"
_ORDEM_SEVERIDADE = {Severidade.CRITICA.value: 0, Severidade.ATENCAO.value: 1, Severidade.INFORMATIVO.value: 2}
_HASH12 = re.compile(r"^[0-9a-f]{12}$")
_ABERTOS = (StatusValidacao.PENDENTE, StatusValidacao.CONSISTENTE)


class ErroInterface(Exception):
    """A ação pedida não pode ser feita neste estado; a mensagem vai para a tela."""


class Origem(StrEnum):
    AO_VIVO = "ao_vivo"
    ARMAZENADA = "armazenada"
    DEMONSTRACAO = "demonstracao"


ROTULO_ORIGEM = {
    Origem.AO_VIVO: "Processado ao vivo (API chamada nesta sessão)",
    Origem.ARMAZENADA: "Recuperado de execução anterior (resposta salva; API não chamada)",
    Origem.DEMONSTRACAO: "Demonstração: execução armazenada, em cópia dos dados",
}


@dataclass(frozen=True)
class Sessao:
    """Estado de uma conferência aberta. Imutável: cada decisão devolve uma nova sessão."""

    config: Configuracao
    caminho_pdf: Path
    documento: DocumentoIngerido
    lote: Lote
    pasta: Path  # `outputs/<hash>/m4/`
    origem: Origem
    metricas: dict
    orfas: tuple = ()
    data_referencia: date | None = None

    @property
    def diario(self) -> DiarioDeDecisoes:
        return DiarioDeDecisoes(self.pasta / "decisoes.jsonl")

    @property
    def pasta_de_exportacao(self) -> Path:
        return self.pasta.parent / "m6"

    def com_lote(self, lote: Lote) -> "Sessao":
        return replace(self, lote=lote)


# --------------------------------------------------------------------------- arquivos


def _nome_seguro(nome: str) -> str:
    base = Path(nome.replace("\\", "/")).name
    limpo = re.sub(r"[^A-Za-z0-9._\-]+", "_", base).strip("._") or "documento"
    return limpo if limpo.lower().endswith(".pdf") else f"{limpo}.pdf"


def guardar_pdf(nome: str, conteudo: bytes, config: Configuracao) -> Path:
    """Guarda uma cópia do PDF enviado em `outputs/<hash>/`. O arquivo do usuário não é tocado.

    A pasta é a mesma que o pipeline usa (hash do conteúdo), então a resposta salva de uma
    execução anterior do mesmo PDF é encontrada. Arquivo inválido não fica guardado.
    """
    exigir_modo_local("o envio de PDF")
    pasta = config.outputs_dir / hashlib.sha256(conteudo).hexdigest()[:12]
    destino = pasta / _nome_seguro(nome)
    if destino.is_file() and destino.read_bytes() == conteudo:
        return destino
    existia = pasta.exists()
    pasta.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(conteudo)
    try:
        ingerir_pdf(destino, config)
    except Exception:
        destino.unlink(missing_ok=True)
        if not existia and not any(pasta.iterdir()):
            pasta.rmdir()
        raise
    return destino


@dataclass(frozen=True)
class ExecucaoArmazenada:
    hash12: str
    pasta: Path
    pdf: Path | None
    nome: str
    fornecedor: str | None
    versao: str | None
    registros: int | None
    gerada_em: datetime | None
    modelo: str | None
    custo_usd: Decimal | None
    decisoes: int
    descricao: str | None = None
    titulo: str | None = None


def _procurar_pdf(pasta: Path, hash12: str, extras: tuple[Path, ...]) -> Path | None:
    for candidato in sorted(pasta.glob("*.pdf")):
        return candidato
    for diretorio in extras:
        for candidato in sorted(diretorio.glob("*.pdf")) if diretorio.is_dir() else ():
            if hashlib.sha256(candidato.read_bytes()).hexdigest().startswith(hash12):
                return candidato
    return None


def listar_execucoes(config: Configuracao, procurar_pdf_em: tuple[Path, ...] = ()) -> list[ExecucaoArmazenada]:
    """Processamentos que já têm resposta salva (nenhum custo para abrir de novo)."""
    saida = []
    if not config.outputs_dir.is_dir():
        return saida
    for pasta in sorted(config.outputs_dir.iterdir()):
        if not (pasta.is_dir() and _HASH12.match(pasta.name)):
            continue
        respostas = sorted(pasta.glob("extracao_bruta_*.json"))
        if not respostas:
            continue
        try:
            bruta = json.loads(respostas[0].read_text(encoding="utf-8"))
            lote_json = pasta / "m4" / "lote_m4.json"
            lote = json.loads(lote_json.read_text(encoding="utf-8")) if lote_json.is_file() else {}
        except (OSError, ValueError):
            continue
        documento = lote.get("documento", {})
        custos = [c.get("custo_usd") for c in bruta.get("chamadas", [])]
        custo = sum((Decimal(c) for c in custos), Decimal(0)) if custos and all(custos) else None
        descricao = titulo = None
        if (pasta / "demonstracao.json").is_file():
            manifesto = json.loads((pasta / "demonstracao.json").read_text(encoding="utf-8"))
            descricao, titulo = manifesto.get("descricao"), manifesto.get("titulo")
        pdf = _procurar_pdf(pasta, pasta.name, procurar_pdf_em)
        saida.append(ExecucaoArmazenada(
            hash12=pasta.name, pasta=pasta, pdf=pdf,
            nome=documento.get("nome_arquivo") or (pdf.name if pdf else pasta.name),
            fornecedor=documento.get("fornecedor"), versao=documento.get("tabela_versao"),
            registros=len(lote["registros"]) if "registros" in lote else None,
            gerada_em=datetime.fromisoformat(bruta["gerado_em"]) if bruta.get("gerado_em") else None,
            modelo=bruta.get("modelo"), custo_usd=custo,
            decisoes=len(DiarioDeDecisoes(pasta / "m4" / "decisoes.jsonl").ler()),
            descricao=descricao, titulo=titulo,
        ))  # fmt: skip
    return saida


# ------------------------------------------------------------------------- demonstração


def preparar_demonstracao(origem: Path, destino: Path, *, reiniciar: bool = False) -> Path:
    """Copia `demo/` para uma pasta de trabalho. O original nunca é alterado.

    As decisões feitas na demonstração ficam na cópia (`decisoes.jsonl` dentro dela). Com
    `reiniciar`, a cópia é recriada a partir do original e as decisões de teste são descartadas.
    """
    if not origem.is_dir():
        raise ErroInterface(f"pasta de demonstração não encontrada: {origem}")
    if destino.resolve() == origem.resolve() or origem.resolve() in destino.resolve().parents:
        raise ErroInterface("a cópia de trabalho não pode ficar dentro da pasta de demonstração")
    if reiniciar and destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True, exist_ok=True)
    for pasta in sorted(origem.iterdir()):
        if pasta.is_dir() and _HASH12.match(pasta.name) and not (destino / pasta.name).exists():
            shutil.copytree(pasta, destino / pasta.name)
    return destino


# ------------------------------------------------------------------ hospedagem pública
#
# A hospedagem pública (`app_publico.py`) roda em modo demonstração: sem chave de API, sem
# extração ao vivo, sem envio de PDF arbitrário, e com uma pasta temporária EXCLUSIVA por visitante.
# A leitura paga pública é uma EXCEÇÃO deliberada: só existe quando quem administra a hospedagem
# liga `PRICEFLOW_LEITURA_PUBLICA=1` nos Secrets, junto com a chave. A chave vem só do ambiente da
# hospedagem (nunca do código, do `.env` ou do Git) e o gasto tem tetos no servidor.

MODO_PUBLICO_ENV = "PRICEFLOW_MODO_PUBLICO"
LEITURA_PUBLICA_ENV = "PRICEFLOW_LEITURA_PUBLICA"  # liga a leitura paga na hospedagem pública
CODIGO_DE_ACESSO_ENV = "PRICEFLOW_CODIGO_DE_ACESSO"  # opcional: sem ele, qualquer visitante pode enviar PDF
TETO_GLOBAL_ENV = "PRICEFLOW_TETO_GLOBAL_PUBLICO_USD"
LEITURAS_POR_SESSAO_ENV = "PRICEFLOW_LEITURAS_POR_SESSAO"
TETO_GLOBAL_PADRAO_USD = Decimal("5.00")  # escolha de projeto, ajustável nos Secrets; não é medida
LEITURAS_POR_SESSAO_PADRAO = 2
MAX_PDF_MB_PUBLICO = 5
MAX_PAGINAS_PUBLICO = 30
_VERDADEIROS = frozenset({"1", "true", "sim", "yes", "on"})
IDADE_MAXIMA_DE_PASTA_S = 6 * 3600


def modo_publico() -> bool:
    """Verdadeiro no processo da hospedagem pública. É uma trava do SERVIDOR, não da tela."""
    return os.environ.get(MODO_PUBLICO_ENV, "").strip().lower() in _VERDADEIROS


def ativar_modo_publico() -> None:
    os.environ[MODO_PUBLICO_ENV] = "1"


def leitura_publica_ativa() -> bool:
    """Leitura paga liberada na hospedagem pública: modo público + opt-in explícito + chave no ambiente."""
    return (
        modo_publico()
        and os.environ.get(LEITURA_PUBLICA_ENV, "").strip().lower() in _VERDADEIROS
        and bool(os.environ.get("PRICEFLOW_AI_API_KEY", "").strip())
    )


def codigo_de_acesso_exigido() -> bool:
    return bool(os.environ.get(CODIGO_DE_ACESSO_ENV, "").strip())


def codigo_de_acesso_confere(digitado: str) -> bool:
    """Comparação em tempo constante. Sem código configurado, ninguém é liberado por aqui."""
    esperado = os.environ.get(CODIGO_DE_ACESSO_ENV, "").strip()
    return bool(esperado) and hmac.compare_digest(digitado.strip().encode(), esperado.encode())


def leituras_por_sessao() -> int:
    try:
        return max(0, int(os.environ.get(LEITURAS_POR_SESSAO_ENV, "").strip() or LEITURAS_POR_SESSAO_PADRAO))
    except ValueError:
        return LEITURAS_POR_SESSAO_PADRAO


def teto_global_publico() -> Decimal:
    try:
        return Decimal(os.environ.get(TETO_GLOBAL_ENV, "").strip() or TETO_GLOBAL_PADRAO_USD)
    except ArithmeticError:
        return TETO_GLOBAL_PADRAO_USD


_TRAVA_DO_ORCAMENTO = threading.Lock()


def _arquivo_do_orcamento() -> Path:
    return Path(tempfile.gettempdir()) / "priceflow_orcamento_publico.json"


def gasto_global_publico() -> Decimal:
    """Gasto acumulado (reservado ou medido) pelas leituras públicas desde que o servidor subiu."""
    try:
        return Decimal(json.loads(_arquivo_do_orcamento().read_text(encoding="utf-8"))["gasto_usd"])
    except (OSError, ValueError, KeyError, ArithmeticError):
        return Decimal(0)


def _gravar_gasto(valor: Decimal) -> None:
    arquivo = _arquivo_do_orcamento()
    temporario = arquivo.with_suffix(".tmp")
    temporario.write_text(json.dumps({"gasto_usd": str(max(valor, Decimal(0)))}), encoding="utf-8")
    temporario.replace(arquivo)


def reservar_gasto_publico(pior_caso_usd: Decimal) -> None:
    """Reserva o pior caso no orçamento global ANTES da chamada paga; recusa se passar do teto."""
    with _TRAVA_DO_ORCAMENTO:
        gasto, teto = gasto_global_publico(), teto_global_publico()
        if gasto + pior_caso_usd > teto:
            raise ErroInterface(
                "o limite de uso da leitura automática nesta demonstração foi atingido. Use os exemplos de demonstração "
                "ou peça a quem administra o PriceFlow para ampliar o limite"
            )
        _gravar_gasto(gasto + pior_caso_usd)


def acertar_gasto_publico(reservado_usd: Decimal, real_usd: Decimal | None) -> None:
    """Troca a reserva pelo custo medido, quando conhecido e menor. Sem medida, a reserva fica (conservador)."""
    if real_usd is None or real_usd >= reservado_usd:
        return
    with _TRAVA_DO_ORCAMENTO:
        _gravar_gasto(gasto_global_publico() - reservado_usd + real_usd)


def exigir_modo_local(acao: str) -> None:
    """Recusa, no servidor, o que gera custo ou aceita arquivo de terceiros na hospedagem pública.

    A leitura paga pública ligada pelos Secrets (`leitura_publica_ativa`) é a única exceção.
    """
    if modo_publico() and not leitura_publica_ativa():
        raise ErroInterface(f"{acao} está desativado nesta demonstração pública (sem chave de API e sem envio de arquivos)")


def configuracao_publica(outputs_dir: Path) -> Configuracao:
    """Configuração da demonstração pública: ignora `.env` e, salvo a leitura pública ligada, qualquer chave.

    Com a leitura pública ligada a chave vem só do ambiente da hospedagem, e o PDF e as páginas têm limites menores.
    """
    if leitura_publica_ativa():
        return Configuracao(  # type: ignore[call-arg]
            _env_file=None, outputs_dir=outputs_dir, max_pdf_mb=MAX_PDF_MB_PUBLICO, max_paginas=MAX_PAGINAS_PUBLICO
        )
    return Configuracao(_env_file=None, ai_api_key=None, ai_workspace_id=None, outputs_dir=outputs_dir)  # type: ignore[call-arg]


def pasta_base_publica() -> Path:
    return Path(tempfile.gettempdir()) / "priceflow_publico"


class PastaDeSessao:
    """Pasta temporária exclusiva de um visitante (nome aleatório, permissão só do dono).

    Quando o objeto é descartado (fim da sessão) ou o processo termina, a pasta é apagada.
    """

    def __init__(self, base: Path | None = None) -> None:
        base = base or pasta_base_publica()
        base.mkdir(parents=True, exist_ok=True)
        self.caminho = Path(tempfile.mkdtemp(prefix="sessao_", dir=base))
        self._limpeza = weakref.finalize(self, shutil.rmtree, str(self.caminho), True)

    def encerrar(self) -> None:
        self._limpeza()


def limpar_pastas_antigas(base: Path | None = None, idade_maxima_s: float = IDADE_MAXIMA_DE_PASTA_S, agora: float | None = None) -> int:
    """Apaga pastas de sessão abandonadas (reserva caso o fim da sessão não tenha limpado)."""
    base = base or pasta_base_publica()
    if not base.is_dir():
        return 0
    agora = time.time() if agora is None else agora
    apagadas = 0
    for pasta in base.iterdir():
        try:
            if pasta.is_dir() and pasta.name.startswith("sessao_") and agora - pasta.stat().st_mtime > idade_maxima_s:
                shutil.rmtree(pasta, ignore_errors=True)
                apagadas += 1
        except OSError:
            continue
    return apagadas


# -------------------------------------------------------------------------- abrir lote


def abrir_execucao(
    pdf: Path, config: Configuracao, origem: Origem = Origem.ARMAZENADA,
    data_referencia: date | None = None,
) -> Sessao:  # fmt: skip
    """Reprocessa localmente a resposta salva. NUNCA chama a API."""
    if origem is Origem.AO_VIVO:
        raise ErroInterface("execução ao vivo só nasce de `processar_ao_vivo`")
    resultado = processar_m4(pdf, config, data_referencia)
    return Sessao(
        config=config, caminho_pdf=pdf, documento=ingerir_pdf(pdf, config), lote=resultado.lote,
        pasta=resultado.pasta, origem=origem, metricas=resultado.metricas,
        orfas=resultado.decisoes_orfas, data_referencia=data_referencia,
    )  # fmt: skip


def estimar(pdf: Path, provedor: ProvedorIA, config: Configuracao) -> EstimativaDeCusto:
    exigir_modo_local("a extração com a API")
    return estimar_custo(pdf, provedor, config)


def processar_ao_vivo(
    pdf: Path, provedor: ProvedorIA, config: Configuracao, *, custo_confirmado: bool,
    data_referencia: date | None = None, forcar: bool = False, progresso: Progresso | None = None,
    pior_caso_usd: Decimal | None = None,
) -> Sessao:  # fmt: skip
    """Extrai com a API. Só roda com a confirmação do gasto; usa o teto e o registro de custos.

    Se já existe resposta salva (e não se pede `forcar`), o pipeline a reutiliza: a sessão sai
    como `ARMAZENADA`, porque a API não foi chamada.
    """
    exigir_modo_local("a extração com a API")
    if not custo_confirmado:
        raise ErroInterface("confirme o gasto estimado antes de chamar a API")
    publica = modo_publico()
    if publica:  # no servidor: sem estimativa não há reserva, e sem reserva não há chamada
        if pior_caso_usd is None:
            raise ErroInterface("a estimativa de custo é obrigatória na leitura pública")
        reservar_gasto_publico(pior_caso_usd)
    resultado = processar_pdf(pdf, provedor, config, data_referencia, forcar, progresso=progresso)
    if publica and pior_caso_usd is not None:
        acertar_gasto_publico(pior_caso_usd, Decimal(0) if resultado.reutilizou_resposta else resultado.lote.execucao.custo_usd if resultado.lote.execucao else None)
    return Sessao(
        config=config, caminho_pdf=pdf, documento=ingerir_pdf(pdf, config), lote=resultado.lote,
        pasta=resultado.pasta, origem=Origem.ARMAZENADA if resultado.reutilizou_resposta else Origem.AO_VIVO,
        metricas=resultado.metricas, orfas=resultado.decisoes_orfas, data_referencia=data_referencia,
    )  # fmt: skip


# ------------------------------------------------------------------------ identificação


def identificacao(sessao: Sessao) -> dict[str, str]:
    """Documento, fornecedor, versão e vigências, como o pipeline os identificou."""
    d = sessao.lote.documento
    return {
        "Arquivo": d.nome_arquivo,
        "SHA-256": d.arquivo_id,
        "Páginas": str(d.total_paginas),
        "Fornecedor": d.fornecedor or "não identificado",
        "Versão da tabela": d.tabela_versao or "não identificada",
        "Versão substituída": d.versao_substituida or "—",
        "Vigência da tabela": (
            intervalo(d.vigencia_inicio, d.vigencia_fim) if (d.vigencia_inicio or d.vigencia_fim)
            else "não identificada"
        ),
        "Data de referência": f"{sessao.lote.data_referencia:%d/%m/%Y}",
    }


# ---------------------------------------------------------------------------- indicadores


@dataclass(frozen=True)
class Indicadores:
    """Tudo calculado do lote e das métricas medidas; `None` é 'não medido', nunca zero."""

    registros: int
    por_status: dict[str, int]
    aguardando_decisao: int
    criticos_abertos: int
    alertas_por_severidade: dict[str, int]
    alertas_por_categoria: dict[str, dict[str, int]]
    alertas_por_codigo: tuple[tuple[str, str, str, int], ...]  # (código, severidade, categoria, n)
    evidencias_por_estado: dict[str, int]
    registros_com_valor_verificado: int
    registros_sem_evidencia_de_valor: int
    paginas_total: int
    paginas_processadas: int
    lote_completo: bool
    lote_aprovado: bool
    custo_usd: Decimal | None
    custo_adicional_nesta_sessao: str
    chamadas: int | None
    tokens_entrada: int | None
    tokens_saida: int | None
    latencia_ia_s: float | None
    latencia_por_chamada_s: tuple[float, ...]
    tempo_local_s: float | None
    modelo: str | None


def indicadores(sessao: Sessao) -> Indicadores:
    lote = sessao.lote
    status = Counter(r.status_validacao.value for r in lote.registros)
    alertas = [a for r in lote.registros for a in r.motivo_alerta] + list(lote.alertas_documento)
    por_codigo = Counter((a.codigo, a.severidade.value) for a in alertas)
    por_categoria: dict[str, dict[str, int]] = {}
    for a in alertas:
        celula = por_categoria.setdefault(categoria_do_alerta(a.codigo), {s.value: 0 for s in Severidade})
        celula[a.severidade.value] += 1
    evidencias = Counter(e.verificacao.value for r in lote.registros for e in r.evidencias)
    com_valor = [
        [e for e in r.evidencias if e.papel is PapelEvidencia.VALOR] for r in lote.registros
    ]
    execucao, metricas = lote.execucao, sessao.metricas
    chamadas = metricas.get("chamadas") or []
    local = (metricas.get("tempo_local_s") or {}).get("total_local_s")
    return Indicadores(
        registros=len(lote.registros),
        por_status={s.value: status.get(s.value, 0) for s in StatusValidacao},
        aguardando_decisao=len(listar_pendencias(lote)),
        criticos_abertos=len(lote.pendencias_criticas),
        alertas_por_severidade={s.value: sum(a.severidade is s for a in alertas) for s in Severidade},
        alertas_por_categoria=dict(sorted(por_categoria.items())),
        alertas_por_codigo=tuple(
            (c, s, categoria_do_alerta(c), n)
            for (c, s), n in sorted(por_codigo.items(), key=lambda x: (_ORDEM_SEVERIDADE[x[0][1]], -x[1], x[0][0]))
        ),
        evidencias_por_estado=dict(evidencias),
        registros_com_valor_verificado=sum(any(e.comprovada for e in v) for v in com_valor),
        registros_sem_evidencia_de_valor=sum(not v for v in com_valor),
        paginas_total=lote.documento.total_paginas,
        paginas_processadas=sum(p.status is StatusPagina.PROCESSADA for p in lote.paginas),
        lote_completo=lote.completo,
        lote_aprovado=lote.aprovacao is not None,
        custo_usd=None if execucao is None else execucao.custo_usd,
        custo_adicional_nesta_sessao=str(metricas.get("custo_ia_adicional_usd", "não medido")),
        chamadas=None if execucao is None else execucao.chamadas,
        tokens_entrada=None if execucao is None else execucao.tokens_entrada,
        tokens_saida=None if execucao is None else execucao.tokens_saida,
        latencia_ia_s=None if execucao is None else execucao.duracao_s,
        latencia_por_chamada_s=tuple(float(c["duracao_s"]) for c in chamadas),
        tempo_local_s=local,
        modelo=None if execucao is None else execucao.modelo,
    )  # fmt: skip


# -------------------------------------------------------------------- tabela consolidada


def _texto_preco(r: RegistroPreco, valor: Decimal | None) -> str:
    if valor is not None:
        return formatar_dinheiro(valor, r.moeda)
    if r.tipo_preco in TIPOS_COM_VALOR:
        return "—"
    return ROTULO_TIPO_PRECO[r.tipo_preco.value]  # sem valor por natureza: o texto diz por quê


def _pior_severidade(r: RegistroPreco) -> str | None:
    return min((a.severidade.value for a in r.motivo_alerta), key=_ORDEM_SEVERIDADE.__getitem__, default=None)


def _vigente(r: RegistroPreco, data: date) -> str:
    falhas = impedimentos_de_vigencia(r, data)
    return "Sim" if not falhas else "Não: " + "; ".join(falhas)


def linhas_consolidadas(lote: Lote, data: date | None = None) -> list[dict[str, Any]]:
    """Uma linha por registro, inclusive indisponíveis, sob consulta e pendentes."""
    data = data or lote.data_referencia
    linhas = []
    for r in lote.registros:
        linhas.append({
            "id": r.id_registro,
            "página": ", ".join(map(str, r.pagina_origem)),
            "código": r.codigo or "",
            "produto": r.produto,
            "configuração": r.configuracao or "",
            "medidas (cm)": r.medidas_cm or "",
            "variação": r.variacao,
            "acabamento": r.acabamento or "",
            "grade/tecido": r.grade_tecido or "",
            "preço impresso": " ; ".join(
                f"{v.texto}{' (riscado)' if v.riscado else ''}" for v in r.valores_impressos
            ) or "—",
            "preço original": _texto_preco(r, r.preco_original),
            "preço reconciliado": _texto_preco(r, r.preco),
            "tipo de preço": ROTULO_TIPO_PRECO.get(r.tipo_preco.value, r.tipo_preco.value),
            "status": ROTULO_STATUS[r.status_validacao.value],
            "status_valor": r.status_validacao.value,
            "severidade": _pior_severidade(r) or "",
            "alertas": ", ".join(sorted({a.codigo for a in r.motivo_alerta})),
            "vigência da tabela": intervalo(r.vigencia_da_tabela_inicio, r.vigencia_da_tabela_fim),
            "vigência do preço": intervalo(r.vigencia_do_preco_inicio, r.vigencia_do_preco_fim),
            "vigência da promoção": intervalo(r.vigencia_da_promocao_inicio, r.vigencia_da_promocao_fim),
            "vigência da variação": intervalo(r.vigencia_da_variacao_inicio, r.vigencia_da_variacao_fim),
            "descontinuação": "—" if r.data_de_descontinuacao is None else f"{r.data_de_descontinuacao:%d/%m/%Y}",
            "vigente em": _vigente(r, data),
            "evidência": _melhor_verificacao(r),
            "decisão": _ultima_decisao(r),
        })  # fmt: skip
    return linhas


def _melhor_verificacao(r: RegistroPreco) -> str:
    estados = {e.verificacao.value for e in r.evidencias if e.papel is PapelEvidencia.VALOR}
    for estado in ("confirmada_por_pessoa", "verificada_automaticamente",
                   "conferencia_visual_necessaria", "indicada_pela_ia"):  # fmt: skip
        if estado in estados:
            return ROTULO_VERIFICACAO[estado]
    return "Sem evidência de valor"


def _ultima_decisao(r: RegistroPreco) -> str:
    if not r.revisao:
        return ""
    u = r.revisao[-1]
    return f"{u.acao.value} por {u.responsavel} em {u.data:%d/%m/%Y %H:%M} UTC"


def filtrar(
    linhas: list[dict[str, Any]], *, busca: str = "", status: tuple[str, ...] = (),
    tipos: tuple[str, ...] = (), severidades: tuple[str, ...] = (), codigos: tuple[str, ...] = (),
    paginas: tuple[int, ...] = (), vigentes: str = "todos",
) -> list[dict[str, Any]]:  # fmt: skip
    """Busca por texto (sem acento nem caixa) e filtros combinados (E entre eles)."""
    termos = normalizar(busca).split()
    saida = []
    for linha in linhas:
        if termos:
            palheiro = normalizar(" ".join(str(linha[c]) for c in (
                "id", "código", "produto", "configuração", "medidas (cm)", "variação",
                "acabamento", "grade/tecido", "alertas")))  # fmt: skip
            if not all(t in palheiro for t in termos):
                continue
        if status and linha["status_valor"] not in status:
            continue
        if tipos and linha["tipo de preço"] not in tipos:
            continue
        if severidades and linha["severidade"] not in severidades:
            continue
        if codigos and not set(codigos) & set(filter(None, linha["alertas"].split(", "))):
            continue
        if paginas and not set(paginas) & {int(p) for p in linha["página"].split(", ")}:
            continue
        if vigentes == "sim" and linha["vigente em"] != "Sim":
            continue
        if vigentes == "nao" and linha["vigente em"] == "Sim":
            continue
        saida.append(linha)
    return saida


# --------------------------------------------------------------------- fila e detalhe


def fila_de_conferencia(lote: Lote) -> list[dict[str, Any]]:
    """Registros sem decisão, os de pior alerta primeiro (ordem de `listar_pendencias`)."""
    return [
        {
            "id": r.id_registro, "código": r.codigo or "", "produto": r.produto,
            "variação": r.variacao, "página": ", ".join(map(str, r.pagina_origem)),
            "status": ROTULO_STATUS[r.status_validacao.value], "severidade": _pior_severidade(r) or "",
            "alertas": ", ".join(sorted({a.codigo for a in r.motivo_alerta})),
            "exige_fonte": r.exige_fonte_para_aprovar,
        }
        for r in listar_pendencias(lote)
    ]  # fmt: skip


def detalhe(sessao: Sessao, id_registro: str) -> dict[str, Any]:
    """`review.detalhar` mais o que a tela precisa para decidir, sem decidir nada."""
    base = detalhar(sessao.lote, id_registro, sessao.documento)
    r = sessao.lote.registro(id_registro)
    base["campos"] = {
        "Código": r.codigo or "—", "Produto": r.produto, "Configuração": r.configuracao or "—",
        "Medidas (cm)": r.medidas_cm or "—", "Variação": r.variacao,
        "Acabamento": r.acabamento or "—", "Grade/Tecido": r.grade_tecido or "—",
        "Tipo de preço": ROTULO_TIPO_PRECO.get(r.tipo_preco.value, r.tipo_preco.value),
        "Preço impresso": " ; ".join(
            f"{v.texto}{' (riscado)' if v.riscado else ''}" for v in r.valores_impressos) or "—",
        "Preço original": _texto_preco(r, r.preco_original),
        "Preço reconciliado": _texto_preco(r, r.preco),
        "Origem do preço": r.origem_preco.value if r.origem_preco else "—",
        "Moeda": r.moeda or "não documentada",
    }  # fmt: skip
    base["vigencias"] = {
        "Tabela": intervalo(r.vigencia_da_tabela_inicio, r.vigencia_da_tabela_fim),
        "Preço em vigor": intervalo(r.vigencia_do_preco_inicio, r.vigencia_do_preco_fim),
        "Promoção": intervalo(r.vigencia_da_promocao_inicio, r.vigencia_da_promocao_fim),
        "Variação": intervalo(r.vigencia_da_variacao_inicio, r.vigencia_da_variacao_fim),
        "Descontinuação": "—" if r.data_de_descontinuacao is None else f"{r.data_de_descontinuacao:%d/%m/%Y}",
        f"Vigente em {sessao.lote.data_referencia:%d/%m/%Y}": _vigente(r, sessao.lote.data_referencia),
    }  # fmt: skip
    base["periodos"] = [
        {"início": p.inicio, "fim": p.fim, "tipo": ROTULO_TIPO_PRECO.get(p.tipo_preco.value, p.tipo_preco.value),
         "preço": formatar_dinheiro(p.preco, r.moeda), "regra": p.regra or "", "justificativa": p.justificativa or ""}
        for p in r.periodos
    ]  # fmt: skip
    base["exige_fonte_para_aprovar"] = r.exige_fonte_para_aprovar
    base["alertas_que_exigem_fonte"] = [a.codigo for a in r.alertas_que_exigem_fonte]
    base["evidencia_de_valor_comprovada"] = any(
        e.papel is PapelEvidencia.VALOR and e.comprovada for e in r.evidencias
    )
    base["tem_evidencia_de_valor"] = any(e.papel is PapelEvidencia.VALOR for e in r.evidencias)
    base["decidido"] = r.status_validacao in (StatusValidacao.APROVADO, StatusValidacao.REJEITADO)
    base["status_rotulo"] = ROTULO_STATUS[r.status_validacao.value]
    base["paginas"] = list(r.pagina_origem)
    base["trechos_de_valor"] = [(e.pagina, e.trecho) for e in r.evidencias if e.papel is PapelEvidencia.VALOR]
    return base


# -------------------------------------------------------------------------- decisões


def _agora() -> datetime:
    return datetime.now(UTC)


def _registrar(sessao: Sessao, decisao: DecisaoPersistida) -> Sessao:
    """Aplica pela revisão e grava no diário. Decisão bloqueada levanta e não é gravada."""
    return sessao.com_lote(sessao.diario.registrar(sessao.lote, decisao))


def _exigir_pessoa(responsavel: str) -> str:
    nome = (responsavel or "").strip()
    if not nome:
        raise ErroInterface("identifique quem está decidindo: informe o seu nome na etapa Conferir")
    return nome


def decidir(
    sessao: Sessao, acao: str, id_registro: str, responsavel: str, motivo: str, *,
    fonte: str | None = None, conferiu_evidencia: bool = False,
    alteracoes: dict[str, Any] | None = None, pagina: int | None = None, trecho: str | None = None,
) -> Sessao:  # fmt: skip
    """Encaminha a decisão para `review` (que aplica todas as proteções) e a persiste."""
    if acao not in {"aprovar", "rejeitar", "editar", "reabrir", "confirmar_evidencia"}:
        raise ErroInterface(f"ação desconhecida: {acao}")
    nome = _exigir_pessoa(responsavel)
    return _registrar(sessao, DecisaoPersistida(
        tipo=acao, id_registro=id_registro, responsavel=nome, data=_agora(), motivo=motivo or "",
        fonte=(fonte or "").strip() or None, conferiu_evidencia=conferiu_evidencia,
        alteracoes=alteracoes or None, pagina=pagina, trecho=trecho or None,
    ))  # fmt: skip


def aprovar_o_lote(sessao: Sessao, responsavel: str, observacao: str | None = None) -> Sessao:
    nome = _exigir_pessoa(responsavel)
    return _registrar(sessao, DecisaoPersistida(
        tipo="aprovar_lote", responsavel=nome, data=_agora(), motivo=observacao or "",
    ))  # fmt: skip


# ------------------------------------------------------------------ conferência agrupada


@dataclass(frozen=True)
class GrupoDeClassificacao:
    """Registros que compartilham, comprovadamente, a mesma ambiguidade de tipo de atributo.

    Contexto igual = mesmo documento, mesmas páginas de origem e, para cada atributo ambíguo,
    o mesmo campo, o mesmo tipo atribuído, a mesma base e a mesma observação do validador.
    """

    id_grupo: str
    paginas: tuple[int, ...]
    atributos: tuple[tuple[str, str, str, str], ...]  # (campo, tipo, base, observação)
    elegiveis: tuple[str, ...]
    excluidos: tuple[tuple[str, str], ...]  # (id, por que fica na revisão individual)


def _chave_de_contexto(r: RegistroPreco) -> tuple:
    atributos = tuple(sorted(
        (c.campo, c.tipo.value, c.base, c.observacao or "")
        for c in r.classificacao_da_variacao if c.ambigua
    ))  # fmt: skip
    return (r.arquivo_id, tuple(r.pagina_origem), atributos)


def _motivo_de_exclusao_do_grupo(r: RegistroPreco) -> str | None:
    """Só a ambiguidade de tipo pode ser decidida em grupo; qualquer outra coisa é individual."""
    outros = [
        a for a in r.motivo_alerta
        if a.codigo != CODIGO_AMBIGUIDADE and a.severidade is not Severidade.INFORMATIVO
    ]
    if outros:
        return "tem outro alerta além da ambiguidade de tipo: " + ", ".join(sorted({a.codigo for a in outros}))
    if r.exige_fonte_para_aprovar:
        return "exige fonte para aprovar: " + ", ".join(a.codigo for a in r.alertas_que_exigem_fonte)
    if any(a.codigo in CODIGOS_QUE_EXIGEM_CONFIRMACAO for a in r.motivo_alerta):
        return "preço suspeito sem confirmação do fornecedor"
    if not any(e.papel is PapelEvidencia.VALOR and e.comprovada for e in r.evidencias):
        return "a evidência do valor ainda não foi verificada: confira individualmente"
    return None


def grupos_de_classificacao(lote: Lote) -> list[GrupoDeClassificacao]:
    """Grupos com pelo menos dois registros elegíveis. Recalculado do lote atual."""
    membros: dict[tuple, list[RegistroPreco]] = {}
    for r in lote.registros:
        if r.status_validacao in _ABERTOS and any(a.codigo == CODIGO_AMBIGUIDADE for a in r.motivo_alerta):
            membros.setdefault(_chave_de_contexto(r), []).append(r)
    grupos = []
    for chave, registros in membros.items():
        elegiveis, excluidos = [], []
        for r in registros:
            motivo = _motivo_de_exclusao_do_grupo(r)
            (excluidos.append((r.id_registro, motivo)) if motivo else elegiveis.append(r.id_registro))
        if len(elegiveis) < 2:
            continue
        identificador = hashlib.sha256(repr(chave).encode()).hexdigest()[:10]
        grupos.append(GrupoDeClassificacao(
            id_grupo=identificador, paginas=chave[1], atributos=chave[2],
            elegiveis=tuple(elegiveis), excluidos=tuple(excluidos),
        ))  # fmt: skip
    return sorted(grupos, key=lambda g: (-len(g.elegiveis), g.id_grupo))


def membros_do_grupo(lote: Lote, grupo: GrupoDeClassificacao, *, excluidos: bool = False) -> list[dict[str, Any]]:
    """Todos os registros afetados, para a pessoa ver antes de confirmar."""
    ids = [i for i, _ in grupo.excluidos] if excluidos else list(grupo.elegiveis)
    motivos = dict(grupo.excluidos)
    linhas = []
    for id_registro in ids:
        r = lote.registro(id_registro)
        linha = {
            "id": r.id_registro, "código": r.codigo or "", "produto": r.produto, "variação": r.variacao,
            "página": ", ".join(map(str, r.pagina_origem)),
            "atributo em dúvida": "; ".join(f"{c.campo} = {c.valor}" for c in r.classificacao_da_variacao if c.ambigua),
            "preço": _texto_preco(r, r.preco), "evidência": _melhor_verificacao(r),
        }  # fmt: skip
        if excluidos:
            linha["por que fica na revisão individual"] = motivos[id_registro]
        linhas.append(linha)
    return linhas


def decidir_em_grupo(
    sessao: Sessao, id_grupo: str, ids_confirmados: tuple[str, ...], responsavel: str,
    justificativa: str, *, conferiu_todos: bool,
) -> tuple[Sessao, list[str]]:  # fmt: skip
    """Aprova, um a um, os registros do grupo. Cada aprovação é individual e identificada.

    A pessoa precisa ter visto e confirmado TODOS os registros afetados (o conjunto é conferido
    contra o lote atual, não contra o que a tela mandou). Cada decisão passa por `review.aprovar`
    e grava a marca do grupo no motivo. Nada aqui resolve anomalia de preço nem divergência
    comercial: esses registros nem entram no grupo.
    """
    nome = _exigir_pessoa(responsavel)
    if not (justificativa or "").strip():
        raise ErroInterface("a decisão em grupo exige justificativa")
    if not conferiu_todos:
        raise ErroInterface("confirme que conferiu todos os registros do grupo")
    grupo = next((g for g in grupos_de_classificacao(sessao.lote) if g.id_grupo == id_grupo), None)
    if grupo is None:
        raise ErroInterface("o grupo mudou ou não existe mais: recarregue a conferência agrupada")
    if set(ids_confirmados) != set(grupo.elegiveis):
        raise ErroInterface("os registros confirmados não são os do grupo atual: revise a lista")
    campos = ", ".join(sorted({a[0] for a in grupo.atributos}))
    motivo = (
        f"[decisão em grupo {grupo.id_grupo}: {len(grupo.elegiveis)} registros; "
        f"ambiguidade de tipo em '{campos}'; páginas {', '.join(map(str, grupo.paginas))}] "
        f"{justificativa.strip()}"
    )
    aprovados: list[str] = []
    for id_registro in grupo.elegiveis:
        try:
            sessao = _registrar(sessao, DecisaoPersistida(
                tipo="aprovar", id_registro=id_registro, responsavel=nome, data=_agora(), motivo=motivo,
            ))  # fmt: skip
        except ErroRevisao as erro:
            raise ErroInterface(
                f"{len(aprovados)} de {len(grupo.elegiveis)} aprovados; parou em {id_registro}: {erro}"
            ) from erro
        aprovados.append(id_registro)
    return sessao, aprovados


# --------------------------------------------------------------- jornada simplificada (M8)
#
# Visão operacional da mesma conferência: quantos itens, quantos precisam de atenção, a fila com
# "conferir depois" e a aprovação explícita, em lote, dos itens consistentes. Nenhuma regra nova:
# cada aprovação passa por `review.aprovar` e é gravada, uma a uma, em `decisoes.jsonl`.


@dataclass(frozen=True)
class ResumoDaConferencia:
    """Os três números da conferência, mais o que falta para o lote poder ser aprovado."""

    encontrados: int
    sem_inconsistencias: int  # consistentes em lote + confirmados por pessoa
    atencao: int  # precisam de decisão individual (pendentes e consistentes que não entram em lote)
    confirmados: int
    rejeitados: int
    consistentes_a_confirmar: int  # consistentes elegíveis ao lote: a validação passou, falta a pessoa
    lote_completo: bool
    lote_aprovado: bool

    @property
    def aguardando_decisao(self) -> int:
        return self.atencao + self.consistentes_a_confirmar


def resumo_da_conferencia(lote: Lote) -> ResumoDaConferencia:
    contagem = Counter(r.status_validacao for r in lote.registros)
    em_lote = len(consistentes_para_aprovar(lote))
    aprovados = contagem[StatusValidacao.APROVADO]
    abertos = contagem[StatusValidacao.PENDENTE] + contagem[StatusValidacao.CONSISTENTE]
    return ResumoDaConferencia(
        encontrados=len(lote.registros), sem_inconsistencias=em_lote + aprovados,
        atencao=abertos - em_lote, confirmados=aprovados, rejeitados=contagem[StatusValidacao.REJEITADO],
        consistentes_a_confirmar=em_lote, lote_completo=lote.completo, lote_aprovado=lote.aprovacao is not None,
    )  # fmt: skip


def fila_com_adiados(lote: Lote, adiados: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Itens que pedem decisão individual, os de pior alerta primeiro e os "conferir depois" no fim.

    Os consistentes elegíveis à aprovação em lote não entram aqui: a pessoa os confirma de uma vez.
    """
    em_lote = set(consistentes_para_aprovar(lote))
    fila = [f for f in fila_de_conferencia(lote) if f["id"] not in em_lote]
    pedidos = [i for i in dict.fromkeys(adiados) if any(f["id"] == i for f in fila)]
    return [f for f in fila if f["id"] not in pedidos] + [f for i in pedidos for f in fila if f["id"] == i]


def grupo_do_registro(lote: Lote, id_registro: str) -> GrupoDeClassificacao | None:
    """Grupo seguro (mesma dúvida de tipo da variação) a que o registro pertence, se houver."""
    return next((g for g in grupos_de_classificacao(lote) if id_registro in g.elegiveis), None)


def _motivo_de_exclusao_do_lote_consistente(r: RegistroPreco) -> str | None:
    if r.status_validacao is not StatusValidacao.CONSISTENTE:
        return "não está consistente"
    if any(a.severidade is not Severidade.INFORMATIVO for a in r.motivo_alerta):
        return "tem alerta que exige decisão individual"
    if r.exige_fonte_para_aprovar or any(a.codigo in CODIGOS_QUE_EXIGEM_CONFIRMACAO for a in r.motivo_alerta):
        return "exige fonte para aprovar"
    if not any(e.papel is PapelEvidencia.VALOR and e.comprovada for e in r.evidencias):
        return "a evidência do valor não foi verificada: confira individualmente"
    return None


def consistentes_para_aprovar(lote: Lote) -> tuple[str, ...]:
    """Itens que a validação automática deixou consistentes e que podem ser aprovados em lote."""
    return tuple(r.id_registro for r in lote.registros if _motivo_de_exclusao_do_lote_consistente(r) is None)


def aprovar_consistentes(
    sessao: Sessao, ids_confirmados: tuple[str, ...], responsavel: str, justificativa: str = "",
    *, conferiu_todos: bool,
) -> tuple[Sessao, list[str]]:  # fmt: skip
    """Aprovação explícita, item a item, dos registros consistentes. Consistência não é aprovação.

    A pessoa confirma o conjunto exato (comparado com o lote atual, não com o que a tela enviou).
    Cada decisão passa por `review.aprovar`, é identificada e grava a marca do lote no motivo.
    """
    nome = _exigir_pessoa(responsavel)
    if not conferiu_todos:
        raise ErroInterface("confirme que conferiu os itens listados")
    atuais = consistentes_para_aprovar(sessao.lote)
    if not atuais:
        raise ErroInterface("não há itens consistentes para confirmar")
    if set(ids_confirmados) != set(atuais):
        raise ErroInterface("os itens confirmados não são os do lote atual: revise a lista")
    motivo = f"[aprovação explícita em lote de {len(atuais)} itens consistentes] " + (
        (justificativa or "").strip() or "Itens sem inconsistências, conferidos pela pessoa responsável."
    )
    aprovados: list[str] = []
    for id_registro in atuais:
        try:
            sessao = _registrar(sessao, DecisaoPersistida(
                tipo="aprovar", id_registro=id_registro, responsavel=nome, data=_agora(), motivo=motivo,
            ))  # fmt: skip
        except ErroRevisao as erro:
            raise ErroInterface(
                f"{len(aprovados)} de {len(atuais)} aprovados; parou em {id_registro}: {erro}"
            ) from erro
        aprovados.append(id_registro)
    return sessao, aprovados


def preco_para_exibir(r: RegistroPreco) -> str:
    """Preço do item em uma linha: valor, ou o tipo quando não há valor (nunca zero)."""
    return _texto_preco(r, r.preco)


def produtos_da_tabela(lote: Lote) -> list[dict[str, Any]]:
    """Tabela simples de todos os produtos: só o que a equipe precisa para achar um item."""
    return [
        {
            "id": r.id_registro, "Produto": r.produto, "Variação": r.variacao or "—",
            "Preço": preco_para_exibir(r), "Página": ", ".join(map(str, r.pagina_origem)),
            "situacao_valor": r.status_validacao.value,
        }
        for r in lote.registros
    ]  # fmt: skip


# ----------------------------------------------------------------------------- exportação


def data_sugerida_de_publicacao(lote: Lote, hoje: date) -> date:
    """Só uma sugestão para o campo de data; quem bloqueia datas inválidas é `export`."""
    inicio, fim = lote.documento.vigencia_inicio, lote.documento.vigencia_fim
    if inicio is not None and hoje < inicio:
        return inicio
    if fim is not None and hoje > fim:
        return fim
    return hoje


def _marca_da_origem(sessao: Sessao) -> str:
    return "_DEMONSTRACAO" if sessao.origem is Origem.DEMONSTRACAO else ""


def gerar_conferencia(sessao: Sessao) -> Path:
    """Planilha de conferência completa (todos os registros). Nunca é planilha de publicação."""
    sessao.pasta_de_exportacao.mkdir(parents=True, exist_ok=True)
    destino = sessao.pasta_de_exportacao / (
        f"priceflow_conferencia{_marca_da_origem(sessao)}_{sessao.lote.documento.arquivo_id[:12]}.xlsx"
    )
    exportar_conferencia(
        sessao.lote, destino,
        informacoes_execucao={
            "Origem da execução": ROTULO_ORIGEM[sessao.origem],
            "Gerada pela interface em": f"{_agora():%Y-%m-%d %H:%M} UTC",
        },
    )  # fmt: skip
    return destino


def gerar_publicacao(sessao: Sessao, data_publicacao: date) -> ResultadoPublicacao:
    """Planilha de publicação pela regra de `export` (aprovados e aplicáveis na data)."""
    return exportar_publicacao(
        sessao.lote, sessao.pasta_de_exportacao, data_publicacao,
        nome_base=f"priceflow_publicacao{_marca_da_origem(sessao)}",
    )  # fmt: skip


def previa_de_publicacao(sessao: Sessao, data_publicacao: date) -> ResultadoPublicacao:
    """Mesma regra de `gerar_publicacao`, escrita em pasta temporária que é descartada."""
    with tempfile.TemporaryDirectory() as pasta:
        resultado = exportar_publicacao(sessao.lote, Path(pasta), data_publicacao)
        return replace(resultado, arquivo=Path(resultado.arquivo.name))


def previa_da_planilha(arquivo: Path, limite: int = 8) -> tuple[list[tuple[str, str, str]], int]:
    """Primeiras linhas da aba Tabela de preços de uma planilha já gerada: (produto, variação, preço) e o total.

    Só leitura, só para a prévia na tela: o dinheiro é lido como texto exato da célula (nunca float).
    Ausência continua ausência ("—"), nunca zero.
    """
    livro = load_workbook(arquivo, read_only=True, data_only=True)
    try:
        aba = livro["Tabela de preços"] if "Tabela de preços" in livro.sheetnames else livro["Precos"]  # layout anterior
        cabecalho = [str(c or "") for c in next(aba.iter_rows(min_row=1, max_row=1, values_only=True))]
        colunas = [cabecalho.index(n) for n in ("Produto", "Variação", next(c for c in cabecalho if c.startswith("Preço")))]
        linhas = [
            tuple(l[i] for i in colunas)
            for l in aba.iter_rows(min_row=2, values_only=True)
            if any(c is not None for c in l)
        ]
    finally:
        livro.close()

    def preco(valor: Any) -> str:
        if valor is None:
            return "—"
        try:
            return formatar_dinheiro(Decimal(str(valor)), "BRL")
        except ArithmeticError:
            return str(valor)

    previa = [(str(p or "—"), str(v or "—"), preco(pr)) for p, v, pr in linhas[:limite]]
    return previa, len(linhas)
