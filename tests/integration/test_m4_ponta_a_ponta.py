"""M4 de ponta a ponta com PDF sintético e modelo falso: nenhuma chamada real, nada do case.

Percorre: extração (falsa) -> reconciliação comercial -> verificação de evidências em texto
real de PDF -> validação -> conferência humana (pessoa fictícia) -> exportações.
"""

import json
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from priceflow.__main__ import main
from priceflow.config import Configuracao
from priceflow.export import exportar_publicacao
from priceflow.pipeline import processar_m4, processar_pdf
from priceflow.review import aprovar, aprovar_em_massa, aprovar_lote, rejeitar
from priceflow.schemas import (
    OrigemPreco,
    PapelEvidencia,
    StatusValidacao,
    TipoNota,
    TipoPreco,
    TrechoExtraido,
    VerificacaoEvidencia as V,
)
from tests.fixtures.extracoes import extracao, item, nota, preco
from tests.fixtures.pdf_sintetico import gerar_pdf_m4
from tests.fixtures.provedor_falso import ProvedorFalso, resposta

PESSOA = "Revisora de Teste (fictícia)"
D = Decimal


class Provedor(ProvedorFalso):
    def __init__(self, respostas):
        super().__init__(respostas)
        self.modelo = "claude-sonnet-5-5"

    def estimar_tokens_entrada(self, solicitacao, modelo_resposta):
        return 1000


def linha(pagina, codigo, produto, grade, valor, config="2 lugares", trecho=None, **extra):
    return item(
        pagina=pagina, codigo=codigo, produto=produto, configuracao=config, medidas_cm="",
        grade_tecido=grade, precos=[preco(valor)],
        evidencias=(TrechoExtraido(pagina=pagina, trecho=trecho or valor, papel=PapelEvidencia.VALOR),), **extra,
    )  # fmt: skip


def resposta_do_modelo():
    itens = [
        linha(1, "AA-1", "Sofa Alfa", "Grade 1", "1.000,00"),
        linha(1, "AA-1", "Sofa Alfa", "Grade 2", "1.100,00"),
        linha(1, "AA-1", "Sofa Alfa", "Grade 3", "1.200,00"),
        linha(1, "BB-2", "Mesa Beta", "Grade 1", "2.000,00", config="unica"),
        linha(1, "BB-2", "Mesa Beta", "Grade 2", "2.100,00", config="unica"),
        linha(1, "BB-2", "Mesa Beta", "Grade 3", "2.200,00", config="unica"),
        item(pagina=1, codigo="CC-3", produto="Banqueta Gama", configuracao="unica", medidas_cm="",
             grade_tecido="", precos=[preco("1.650,00", riscado=True), preco("1.390,00", rotulo="*")],
             evidencias=(TrechoExtraido(pagina=1, trecho="CC-3 unica 1.650,00 1.390,00", papel=PapelEvidencia.VALOR),)),
        linha(3, "DD-4", "Aparador Delta", "", "750,00", config=""),
    ]  # fmt: skip
    notas = [
        nota(TipoNota.CORRECAO, "AA-1 Grade 3: onde se le 1.200,00 leia R$ 1.250,00", pagina=2,
             codigos=["AA-1"], atributos="Grade 3", anterior="1.200,00", novo="R$ 1.250,00"),
        nota(TipoNota.PROMOCAO, "CC-3: preco promocional R$ 1.390,00 valido para pedidos ate 31/01/2030",
             pagina=2, codigos=["CC-3"], anterior="R$ 1.650,00", novo="R$ 1.390,00", datas=["31/01/2030"]),
        nota(TipoNota.DESCONTINUACAO, "BB-2 Grade 1: sai de linha em 31/03/2030. Pedidos aceitos ate essa data.",
             pagina=2, codigos=["BB-2"], atributos="Grade 1", datas=["31/03/2030"]),
    ]  # fmt: skip
    return resposta(extracao(itens, notas, paginas=(1, 2, 3), vigencia="a partir de 04/01/2030").model_dump_json())


@pytest.fixture
def cenario(tmp_path):
    config = Configuracao(outputs_dir=tmp_path / "out", ai_max_tokens=2000)
    pdf = gerar_pdf_m4(tmp_path / "tabela.pdf")
    provedor = Provedor([resposta_do_modelo()])
    resultado = processar_pdf(pdf, provedor, config)
    return config, pdf, provedor, resultado


def reg(lote, codigo, grade):
    (r,) = [r for r in lote.registros if r.codigo == codigo and (r.grade_tecido or "") == grade]
    return r


def test_regras_comerciais_sobre_um_pdf_real(cenario):
    lote = cenario[3].lote
    corrigido = reg(lote, "AA-1", "Grade 3")
    assert (corrigido.preco_original, corrigido.preco) == (D("1200.00"), D("1250.00"))
    assert corrigido.origem_preco is OrigemPreco.CORRIGIDO_DOCUMENTALMENTE
    assert reg(lote, "AA-1", "Grade 2").preco == D("1100.00")

    promo = reg(lote, "CC-3", "")
    assert [(p.tipo_preco, p.preco) for p in promo.periodos] == [(TipoPreco.PROMOCIONAL, D("1390.00")), (TipoPreco.REGULAR, D("1650.00"))]
    assert reg(lote, "BB-2", "Grade 1").vigencia_fim == date(2030, 3, 31)
    assert reg(lote, "BB-2", "Grade 2").vigencia_fim is None


def test_evidencias_sao_verificadas_no_texto_real_do_pdf(cenario):
    lote = cenario[3].lote
    estados = {(r.codigo, r.grade_tecido or ""): [e.verificacao for e in r.evidencias] for r in lote.registros}
    assert estados[("AA-1", "Grade 2")] == [V.VERIFICADA_AUTOMATICAMENTE]
    assert estados[("BB-2", "Grade 3")] == [V.VERIFICADA_AUTOMATICAMENTE]
    assert V.VERIFICADA_AUTOMATICAMENTE in estados[("AA-1", "Grade 3")]  # inclui a nota de correção
    assert estados[("DD-4", "")] == [V.CONFERENCIA_VISUAL_NECESSARIA]  # página só imagem
    assert estados[("CC-3", "")][0] is V.CONFERENCIA_VISUAL_NECESSARIA  # duas células e quatro colunas: sem inferência
    assert reg(lote, "DD-4", "").status_validacao is StatusValidacao.PENDENTE


def test_so_a_primeira_chamada_usa_a_api_e_o_resto_e_local(cenario):
    config, pdf, provedor, primeiro = cenario
    bruta = primeiro.arquivos["extracao_bruta"]
    conteudo = bruta.read_bytes()
    processar_m4(pdf, config)
    assert provedor.chamadas == 1 and bruta.read_bytes() == conteudo


def test_conferencia_humana_ate_a_publicacao(cenario, tmp_path):
    config, pdf, provedor, primeiro = cenario
    lote = primeiro.lote
    consistentes = [r.id_registro for r in lote.registros if r.status_validacao is StatusValidacao.CONSISTENTE]
    assert consistentes, "o cenário deve ter registros consistentes"

    lote, recusados = aprovar_em_massa(lote, consistentes, PESSOA, "valores conferidos no PDF")
    assert not recusados
    pendentes = [r for r in lote.registros if r.status_validacao is StatusValidacao.PENDENTE]
    assert pendentes  # correção, promoção e página digitalizada seguem para pessoa

    parcial = exportar_publicacao(lote, tmp_path / "pub1", date(2030, 1, 10))
    assert not parcial.integral and parcial.incluidos == len(consistentes)

    for r in pendentes:
        lote = aprovar(lote, r.id_registro, PESSOA, "conferi a página no PDF", fonte="PDF original, conferido por pessoa", conferiu_evidencia=True)
    lote = aprovar_lote(lote, PESSOA, "lote conferido por inteiro")
    integral = exportar_publicacao(lote, tmp_path / "pub2", date(2030, 1, 10))
    assert integral.integral and integral.incluidos == len(lote.registros)
    precos = {(l[0], l[3]) for l in [[c.value for c in row] for row in load_workbook(integral.arquivo)["Tabela de preços"].iter_rows(min_row=2)]}
    assert ("AA-1", D("1250.00")) in precos and ("CC-3", D("1390.00")) in precos

    depois = exportar_publicacao(lote, tmp_path / "pub3", date(2030, 4, 2))
    assert ("r0004", "sem vigência aplicável em 02/04/2030: variação descontinuada (último dia 31/03/2030)") in depois.excluidos  # BB-2 Grade 1 saiu de linha


def test_cli_local_revisar_publicar_sem_api(cenario, monkeypatch, capsys):
    config, pdf, provedor, primeiro = cenario
    monkeypatch.setenv("PRICEFLOW_OUTPUTS_DIR", str(config.outputs_dir))
    assert main(["m4", str(pdf)]) == 0
    assert main(["revisar", str(pdf), "listar"]) == 0
    assert main(["revisar", str(pdf), "ver", "r0001"]) == 0
    assert main(["revisar", str(pdf), "aprovar", "r0001", "--responsavel", "sistema", "--motivo", "x"]) == 1  # não é pessoa
    assert main(["revisar", str(pdf), "aprovar", "r0001", "--responsavel", PESSOA, "--motivo", "conferido"]) == 0
    decisoes = (primeiro.pasta / "decisoes.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(decisoes) == 1 and json.loads(decisoes[0])["responsavel"] == PESSOA
    assert main(["publicar", str(pdf), "--data", "2030-01-10"]) == 0
    assert main(["publicar", str(pdf), "--data", "2030-01-03"]) == 1  # antes da vigência
    assert any("PARCIAL" in p.name for p in primeiro.pasta.glob("*.xlsx"))
    assert provedor.chamadas == 1
    capsys.readouterr()


def test_rejeicao_humana_tira_o_registro_da_publicacao_e_fica_na_conferencia(cenario, tmp_path):
    from priceflow.export import exportar_conferencia

    lote = cenario[3].lote
    lote = rejeitar(lote, "r0002", PESSOA, "linha repetida")
    conferencia = load_workbook(exportar_conferencia(lote, tmp_path / "c.xlsx"))
    assert [c.value for c in conferencia["Precos"]["F"]][2] == "rejeitado"
    assert len(list(conferencia["Precos"].iter_rows(min_row=2))) == len(lote.registros)
