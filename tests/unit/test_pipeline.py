import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from priceflow.config import Configuracao
from priceflow.costs import RegistroCustos
from priceflow.pipeline import ErroPipeline, OrcamentoExcedido, processar_m4, processar_pdf
from priceflow.review import DecisaoPersistida, DiarioDeDecisoes
from priceflow.provider import FalhaComunicacao, MotivoParada
from tests.fixtures.extracoes import extracao, item
from tests.fixtures.pdf_sintetico import gerar_pdf_misto
from tests.fixtures.provedor_falso import ProvedorFalso, resposta


class ProvedorComEstimativa(ProvedorFalso):
    def __init__(self, respostas, tokens=1000, **kw):
        super().__init__(respostas, **kw)
        self.modelo = "claude-sonnet-5-5"
        self._tokens = tokens

    def estimar_tokens_entrada(self, solicitacao, modelo_resposta):
        return self._tokens


EXTRACAO = extracao([item(pagina=1, codigo="AA-1"), item(pagina=2, codigo="AA-2")], paginas=(1, 2))


def resposta_valida():
    return resposta(EXTRACAO.model_dump_json())


@pytest.fixture
def ambiente(tmp_path):
    config = Configuracao(outputs_dir=tmp_path / "out", ai_max_tokens=2000)
    return config, gerar_pdf_misto(tmp_path / "a.pdf")


def test_gera_json_xlsx_e_metricas(ambiente):
    config, pdf = ambiente
    provedor = ProvedorComEstimativa([resposta_valida()])
    resultado = processar_pdf(pdf, provedor, config)

    assert [r.codigo for r in resultado.lote.registros] == ["AA-1", "AA-2"]
    assert resultado.lote.completo and resultado.lote.execucao.chamadas == 1
    assert resultado.lote.execucao.tokens_entrada == 10 and resultado.lote.execucao.tokens_saida == 5
    for chave in ("lote_json", "xlsx_conferencia", "auditoria", "metricas", "extracao_bruta"):
        assert resultado.arquivos[chave].is_file()
    assert resultado.pasta.name == "m4"  # saídas da M4 ficam em subpasta própria
    assert json.loads(resultado.arquivos["lote_json"].read_text(encoding="utf-8"))["registros"]
    linhas = RegistroCustos(config.outputs_dir / "custos.jsonl").linhas()
    assert len(linhas) == 1 and linhas[0]["finalidade"] == "extracao"


def test_reprocessar_nao_chama_a_api_de_novo(ambiente):
    config, pdf = ambiente
    provedor = ProvedorComEstimativa([resposta_valida(), resposta_valida()])
    processar_pdf(pdf, provedor, config)
    segundo = processar_pdf(pdf, provedor, config)
    assert provedor.chamadas == 1 and segundo.reutilizou_resposta
    assert len(RegistroCustos(config.outputs_dir / "custos.jsonl").linhas()) == 1

    processar_pdf(pdf, provedor, config, forcar=True)
    assert provedor.chamadas == 2


def test_orcamento_bloqueia_antes_da_chamada(ambiente):
    config, pdf = ambiente
    provedor = ProvedorComEstimativa([resposta_valida()], tokens=1_000_000)
    with pytest.raises(OrcamentoExcedido, match="teto"):
        processar_pdf(pdf, provedor, config.model_copy(update={"max_custo_usd": 0.01}))
    assert provedor.chamadas == 0


def test_sem_estimativa_nao_chama(ambiente):
    config, pdf = ambiente
    provedor = ProvedorFalso([resposta_valida()])  # não sabe contar tokens
    with pytest.raises(OrcamentoExcedido, match="estimar"):
        processar_pdf(pdf, provedor, config)
    assert provedor.chamadas == 0


def test_acumulado_conta_para_o_teto(ambiente):
    config, pdf = ambiente
    RegistroCustos(config.outputs_dir / "custos.jsonl").registrar(
        finalidade="x", modelo="claude-sonnet-5-5", uso=_uso(entrada=450_000_000)
    )  # US$ 900 já gastos
    provedor = ProvedorComEstimativa([resposta_valida()])
    with pytest.raises(OrcamentoExcedido):
        processar_pdf(pdf, provedor, config)


def _uso(entrada):
    from priceflow.provider import UsoTokens

    return UsoTokens(entrada=entrada, saida=0)


def test_falha_nao_gera_arquivos_como_se_completo(ambiente):
    config, pdf = ambiente

    class Falha(ProvedorComEstimativa):
        def _invocar(self, solicitacao, modelo_resposta):
            raise FalhaComunicacao("fora do ar")

    with pytest.raises(FalhaComunicacao):
        processar_pdf(pdf, Falha([]), config)
    assert not list(config.outputs_dir.rglob("*.xlsx")) and not list(config.outputs_dir.rglob("lote_m4.json"))
    assert RegistroCustos(config.outputs_dir / "custos.jsonl").linhas()[0]["erro"] == "fora do ar"


def test_resposta_incompleta_guarda_o_texto_para_diagnostico(ambiente):
    config, pdf = ambiente
    provedor = ProvedorComEstimativa([resposta('{"paginas": [', MotivoParada.LIMITE_TOKENS)])
    with pytest.raises(Exception, match="incompleta"):
        processar_pdf(pdf, provedor, config)
    assert (config.outputs_dir / "ultima_resposta_com_erro.txt").read_text(encoding="utf-8") == '{"paginas": ['


def test_estrategia_blocos_chama_uma_vez_por_bloco(ambiente):
    config, pdf = ambiente
    config = config.model_copy(update={"estrategia_extracao": "blocos", "paginas_por_bloco": 1})
    pagina = extracao([item(pagina=1, codigo="AA-1")], paginas=(1,)).model_dump_json()
    provedor = ProvedorComEstimativa([resposta(pagina), resposta(pagina)])
    resultado = processar_pdf(pdf, provedor, config)
    assert provedor.chamadas == 2 and resultado.lote.completo
    assert [r.pagina_origem for r in resultado.lote.registros] == [(1,), (2,)]
    # modelo fora da tabela de preços: custo desconhecido, nunca zero
    assert resultado.lote.execucao.custo_usd is None
    assert all(c["custo_usd"] is None for c in resultado.metricas["chamadas"])


# ------------------------------------------------------------------------- M4 local


def extrair_uma_vez(ambiente):
    config, pdf = ambiente
    provedor = ProvedorComEstimativa([resposta_valida()])
    primeiro = processar_pdf(pdf, provedor, config)
    return config, pdf, primeiro


def test_processar_m4_nao_chama_a_api_e_nao_toca_na_resposta_original(ambiente):
    config, pdf, primeiro = extrair_uma_vez(ambiente)
    bruta = primeiro.arquivos["extracao_bruta"]
    antes = (bruta.read_bytes(), bruta.stat().st_mtime_ns)
    custos_antes = (config.outputs_dir / "custos.jsonl").read_bytes()

    resultado = processar_m4(pdf, config)  # sem provedor: não há como chamar a API
    assert (bruta.read_bytes(), bruta.stat().st_mtime_ns) == antes
    assert (config.outputs_dir / "custos.jsonl").read_bytes() == custos_antes  # nenhum gasto novo
    assert resultado.metricas["chamadas_api_nesta_execucao"] == 0
    assert resultado.metricas["custo_ia_adicional_usd"] == "0"
    assert all(a.parent in (bruta.parent, bruta.parent / "m4") for a in resultado.arquivos.values())
    assert [p.name for p in bruta.parent.iterdir() if p.is_file()] == [bruta.name]  # a pasta-mãe só tem a resposta


def test_processar_m4_e_reproduzivel(ambiente):
    config, pdf, primeiro = extrair_uma_vez(ambiente)
    a = processar_m4(pdf, config)
    b = processar_m4(pdf, config)
    assert [r.model_dump() for r in a.lote.registros] == [r.model_dump() for r in b.lote.registros]
    assert a.lote.registros == primeiro.lote.registros


def test_metricas_da_m4_trazem_contagens_tempos_e_custo_zero(ambiente):
    config, pdf, _ = extrair_uma_vez(ambiente)
    m = processar_m4(pdf, config).metricas
    assert m["registros"] == 2 and sum(m["por_status"].values()) == 2
    assert set(m["alertas_por_severidade"]) == {"informativo", "atencao", "critica"}
    assert set(m["tempo_local_s"]) >= {"conversao_s", "regras_comerciais_s", "verificacao_de_evidencias_s", "validacao_s", "total_local_s"}
    assert m["decisoes_humanas_orfas"] == 0 and m["lote_completo"] is True
    gravado = json.loads(Path(m_path(config)).read_text(encoding="utf-8"))
    assert gravado["registros"] == 2


def m_path(config):
    return next(config.outputs_dir.rglob("metricas_m4.json"))


def test_processar_m4_sem_resposta_salva_ou_com_varias_pede_instrucao(ambiente):
    config, pdf = ambiente
    with pytest.raises(ErroPipeline, match="rode a extração"):
        processar_m4(pdf, config)
    config, pdf, primeiro = extrair_uma_vez(ambiente)
    bruta = primeiro.arquivos["extracao_bruta"]
    (bruta.parent / "extracao_bruta_outra.json").write_text(bruta.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ErroPipeline, match="--resposta"):
        processar_m4(pdf, config)
    assert processar_m4(pdf, config, resposta=bruta).lote.registros


def test_resposta_de_outro_pdf_e_recusada(ambiente, tmp_path):
    config, pdf, primeiro = extrair_uma_vez(ambiente)
    bruta = primeiro.arquivos["extracao_bruta"]
    dados = json.loads(bruta.read_text(encoding="utf-8"))
    dados["arquivo_sha256"] = "0" * 64
    bruta.write_text(json.dumps(dados), encoding="utf-8")
    with pytest.raises(ErroPipeline, match="outro arquivo"):
        processar_m4(pdf, config)


def test_decisoes_gravadas_voltam_ao_reprocessar_e_orfas_sao_declaradas(ambiente):
    config, pdf, primeiro = extrair_uma_vez(ambiente)
    diario = DiarioDeDecisoes(primeiro.pasta / "decisoes.jsonl")
    lote = processar_m4(pdf, config).lote
    diario.registrar(lote, DecisaoPersistida(
        tipo="rejeitar", id_registro="r0001", responsavel="Revisora de Teste (fictícia)",
        data=datetime(2030, 3, 1, tzinfo=UTC), motivo="linha de teste"))  # fmt: skip
    reprocessado = processar_m4(pdf, config)
    assert reprocessado.lote.registro("r0001").status_validacao.value == "rejeitado"
    assert reprocessado.metricas["decisoes_humanas_reaplicadas"] == 1 and not reprocessado.decisoes_orfas

    with diario.caminho.open("a", encoding="utf-8") as arq:  # decisão de um registro que não existe mais
        arq.write(DecisaoPersistida(tipo="rejeitar", id_registro="r0099", chave_logica=("x",),
                                    responsavel="Revisora de Teste (fictícia)", data=datetime(2030, 3, 1, tzinfo=UTC),
                                    motivo="órfã").model_dump_json() + "\n")  # fmt: skip
    de_novo = processar_m4(pdf, config)
    assert len(de_novo.decisoes_orfas) == 1 and de_novo.metricas["decisoes_humanas_orfas"] == 1


def test_auditoria_jsonl_tem_um_evento_por_linha(ambiente):
    config, pdf, primeiro = extrair_uma_vez(ambiente)
    linhas = primeiro.arquivos["auditoria"].read_text(encoding="utf-8").splitlines()
    assert len(linhas) == len(primeiro.lote.auditoria) > 0
    assert {json.loads(l)["etapa"] for l in linhas} <= {"reconciliacao", "validacao", "verificacao_evidencia", "revisao"}
