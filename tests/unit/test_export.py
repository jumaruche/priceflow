"""Planilhas de conferência e de publicação. Dados inventados."""

from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from priceflow.export import ErroPublicacao, exportar_conferencia, exportar_publicacao
from priceflow.review import aprovar, aprovar_lote, rejeitar
from priceflow.schemas import TipoNota
from tests.fixtures.extracoes import item, nota, preco
from tests.fixtures.m4 import AGORA, construir, tres

PESSOA = "Revisora de Teste (fictícia)"
D = Decimal


def textos(planilha, aba):
    return [[c.value for c in linha] for linha in planilha[aba].iter_rows()]


def tudo(planilha):
    return " ".join(str(c.value) for aba in planilha for linha in aba.iter_rows() for c in linha)


def promocao_e_descontinuacao():
    promo = nota(
        TipoNota.PROMOCAO, "Promoção válida até 31/01/2030", codigos=["AA-1"],
        anterior="R$ 1.650,00", novo="R$ 1.390,00", datas=["31/01/2030"],
    )  # fmt: skip
    desc = nota(TipoNota.DESCONTINUACAO, "Sai de linha em 31/03/2030", codigos=["BB-2"], datas=["31/03/2030"])
    itens = [
        item(codigo="AA-1", precos=[preco("R$ 1.650,00", riscado=True), preco("R$ 1.390,00")]),
        item(codigo="BB-2", precos=[preco("2.000,00")]),
        item(codigo="CC-3", precos=[preco("Sob consulta")]),
        item(codigo="DD-4", precos=[preco("4.000,00")]),
    ]  # fmt: skip
    return construir(itens, [promo, desc])


def aprovar_todos(lote, exceto=()):
    for r in lote.registros:
        if r.id_registro not in exceto:
            lote = aprovar(lote, r.id_registro, PESSOA, "conferido", fonte="documento", conferiu_evidencia=True, quando=AGORA)
    return lote


# --------------------------------------------------------------------- conferência


@pytest.fixture
def conferencia(tmp_path):
    itens = [
        item(codigo="AA-1", produto="Mesa", precos=[preco("1.234,50")]),
        item(codigo="AA-2", produto="=1+1", precos=[preco("Sob consulta")]),
        item(codigo="AA-3", produto="@SOMA(A1)", precos=[preco("—")]),
        item(codigo="AA-4", produto="Cadeira\x07", precos=[]),
    ]  # fmt: skip
    lote = construir(itens)
    lote = rejeitar(lote, "r0004", PESSOA, "linha sem valor", quando=AGORA)
    return lote, load_workbook(exportar_conferencia(lote, tmp_path / "saida" / "c.xlsx"))


def test_abas_e_tres_colunas_obrigatorias(conferencia):
    _, planilha = conferencia
    assert planilha.sheetnames == ["Precos", "Vigencias", "Excecoes", "Condicoes", "Resumo"]
    assert [c.value for c in planilha["Precos"][1]][:3] == ["Produto", "Variação", "Preço"]


def test_conferencia_preserva_todos_os_registros_inclusive_pendentes_e_rejeitados(conferencia):
    lote, planilha = conferencia
    linhas = textos(planilha, "Precos")[1:]
    assert len(linhas) == len(lote.registros) == 4
    status = [l[5] for l in linhas]
    assert "rejeitado" in status and "pendente" in status
    assert "Decisão humana" in [c.value for c in planilha["Precos"][1]]
    assert any(l[21] and PESSOA in l[21] for l in linhas)  # quem decidiu aparece


def test_preco_e_numerico_ou_vazio_nunca_texto_ou_zero(conferencia):
    _, planilha = conferencia
    valores = [planilha["Precos"].cell(row=r, column=3).value for r in range(2, 6)]
    assert valores[0] == D("1234.50") and not isinstance(valores[0], str)
    assert valores[1:] == [None, None, None]


def test_conteudo_do_pdf_nunca_vira_formula_e_caractere_ilegal_e_removido(conferencia):
    _, planilha = conferencia
    for linha in (3, 4):
        celula = planilha["Precos"].cell(row=linha, column=1)
        assert celula.data_type == "s" and celula.value[0] in "=@"
    assert planilha["Precos"].cell(row=5, column=1).value == "Cadeira"


def test_conferencia_distingue_impresso_original_e_reconciliado(tmp_path):
    correcao = nota(TipoNota.CORRECAO, "Onde se lê 1.000,00 leia R$ 1.200,00", codigos=["AA-1"], anterior="1.000,00", novo="R$ 1.200,00")
    lote = construir([item(codigo="AA-1")], [correcao])
    planilha = load_workbook(exportar_conferencia(lote, tmp_path / "c.xlsx"))
    cab = [c.value for c in planilha["Precos"][1]]
    linha = dict(zip(cab, [c.value for c in planilha["Precos"][2]]))
    assert linha["Valor impresso"] == "1.000,00"
    assert linha["Preço original (antes de correção)"] == D("1000.00") and linha["Preço"] == D("1200.00")
    assert linha["Origem do preço"] == "corrigido_documentalmente"


def test_conferencia_rotula_os_tres_estados_de_evidencia(tmp_path):
    lote = construir(tres(), textos={})  # conferência visual
    lote = aprovar(lote, "r0001", PESSOA, "conferi", conferiu_evidencia=True, quando=AGORA)
    planilha = load_workbook(exportar_conferencia(lote, tmp_path / "c.xlsx"))
    coluna = [c.value for c in planilha["Precos"][1]].index("Verificação da evidência")
    rotulos = [planilha["Precos"].cell(row=r, column=coluna + 1).value for r in range(2, 5)]
    assert rotulos == ["confirmada por pessoa", "conferência visual necessária", "conferência visual necessária"]
    assert "verificada automaticamente" in [c.value for c in load_workbook(exportar_conferencia(construir(tres()), tmp_path / "d.xlsx"))["Precos"]["T"]]
    assert "indicada pela IA (não verificada)" in [c.value for c in load_workbook(exportar_conferencia(construir(tres(), evidencias=False), tmp_path / "e.xlsx"))["Precos"]["T"]]


def test_excecoes_lista_alertas_do_registro_e_do_documento_por_severidade(tmp_path):
    lote = construir([item(codigo="AA-1")], [nota(TipoNota.CORRECAO, "x", codigos=["ZZ-9"], anterior="1,00", novo="2,00")])
    linhas = textos(load_workbook(exportar_conferencia(lote, tmp_path / "c.xlsx")), "Excecoes")[1:]
    assert any(l[0] == "(documento)" and l[6] == "NOTA_SEM_REGISTRO_CORRESPONDENTE" for l in linhas)
    ordem = {"critica": 0, "atencao": 1, "informativo": 2}
    severidades = [ordem[l[5]] for l in linhas]
    assert severidades == sorted(severidades)


def test_vigencias_tem_uma_linha_por_periodo_com_datas_de_verdade(tmp_path):
    planilha = load_workbook(exportar_conferencia(promocao_e_descontinuacao(), tmp_path / "c.xlsx"))
    linhas = textos(planilha, "Vigencias")
    cab, dados = linhas[0], linhas[1:]
    promo = [dict(zip(cab, l)) for l in dados if l[1] == "AA-1"]
    assert [(p["Tipo de preço"], p["Preço"]) for p in promo] == [("promocional", D("1390.00")), ("regular", D("1650.00"))]
    assert promo[0]["Início"].date() == date(2030, 1, 4) and promo[0]["Fim"].date() == date(2030, 1, 31)
    assert promo[1]["Fim"] is None
    assert any(l[1] == "BB-2" and l[5].date() == date(2030, 3, 31) for l in dados)


def test_condicoes_mostram_situacao_e_motivo(tmp_path):
    planilha = load_workbook(exportar_conferencia(promocao_e_descontinuacao(), tmp_path / "c.xlsx"))
    cab, *dados = textos(planilha, "Condicoes")
    assert {(l[1], l[5]) for l in dados} == {("promocao", "aplicada"), ("descontinuacao", "aplicada")}
    assert all(l[6] for l in dados)


def test_resumo_da_conferencia_declara_que_nao_e_publicacao_e_nao_mede_acuracia(tmp_path):
    texto = tudo(load_workbook(exportar_conferencia(promocao_e_descontinuacao(), tmp_path / "c.xlsx")))
    assert "PLANILHA DE CONFERÊNCIA" in texto and "Não é planilha de publicação" in texto
    assert "Lote aprovado por pessoa" in texto and "NÃO" in texto and "não mede acurácia" in texto


# --------------------------------------------------------------------- publicação


def test_publicacao_antes_do_inicio_da_vigencia_e_bloqueada(tmp_path):  # R07
    lote = aprovar_todos(promocao_e_descontinuacao())
    with pytest.raises(ErroPublicacao, match="04/01/2030"):
        exportar_publicacao(lote, tmp_path, date(2030, 1, 3))
    assert not list(tmp_path.glob("*.xlsx"))


def test_publicacao_parcial_so_leva_aprovados_e_se_declara_parcial(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao(), exceto={"r0003", "r0004"})
    resultado = exportar_publicacao(lote, tmp_path, date(2030, 1, 10))
    assert not resultado.integral and "PARCIAL" in resultado.arquivo.name and "INTEGRAL" not in resultado.arquivo.name
    planilha = load_workbook(resultado.arquivo)
    produtos = [l[3] for l in textos(planilha, "Precos")[1:]]
    assert sorted(produtos) == ["AA-1", "BB-2"] and resultado.incluidos == 2
    assert {i for i, _ in resultado.excluidos} == {"r0003", "r0004"}
    texto = tudo(planilha)
    assert "PUBLICAÇÃO PARCIAL" in texto and "NÃO APROVADO" in texto and "INTEGRAL" not in texto
    excecoes = textos(planilha, "Excecoes")[1:]
    assert {l[0] for l in excecoes} == {"r0003", "r0004"} and all("não aprovado" in l[4] for l in excecoes)


def test_conferencia_continua_completa_quando_a_publicacao_e_parcial(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao(), exceto={"r0003", "r0004"})
    exportar_publicacao(lote, tmp_path, date(2030, 1, 10))
    conferencia = load_workbook(exportar_conferencia(lote, tmp_path / "c.xlsx"))
    assert len(textos(conferencia, "Precos")) - 1 == 4  # nada some da planilha de trabalho


def test_publicacao_usa_o_preco_do_periodo_vigente_na_data_de_publicacao(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao())
    durante = load_workbook(exportar_publicacao(lote, tmp_path / "a", date(2030, 1, 31)).arquivo)
    depois = load_workbook(exportar_publicacao(lote, tmp_path / "b", date(2030, 2, 1)).arquivo)
    pega = lambda p: {l[3]: (l[2], l[4]) for l in textos(p, "Precos")[1:]}  # noqa: E731
    assert pega(durante)["AA-1"] == (D("1390.00"), "promocional")
    assert pega(depois)["AA-1"] == (D("1650.00"), "regular")


def test_registro_descontinuado_sai_da_publicacao_apos_a_data(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao())
    antes = exportar_publicacao(lote, tmp_path / "a", date(2030, 3, 31))
    depois = exportar_publicacao(lote, tmp_path / "b", date(2030, 4, 1))
    assert "r0002" not in {i for i, _ in antes.excluidos}
    assert ("r0002", "sem vigência aplicável em 01/04/2030: variação descontinuada (último dia 31/03/2030)") in depois.excluidos
    assert "BB-2" not in [l[3] for l in textos(load_workbook(depois.arquivo), "Precos")[1:]]


def test_registro_sem_preco_aprovado_e_publicado_sem_valor_nunca_zero(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao())
    linhas = textos(load_workbook(exportar_publicacao(lote, tmp_path, date(2030, 1, 10)).arquivo), "Precos")[1:]
    (consulta,) = [l for l in linhas if l[3] == "CC-3"]
    assert consulta[2] is None and consulta[4] == "sob_consulta"


def test_so_lote_aprovado_por_inteiro_gera_publicacao_integral(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao(), exceto={"r0004"})
    lote = rejeitar(lote, "r0004", PESSOA, "fora do escopo", quando=AGORA)
    parcial = exportar_publicacao(lote, tmp_path / "a", date(2030, 1, 10))
    assert not parcial.integral  # todos decididos, mas o lote ainda não foi aprovado

    lote = aprovar_lote(lote, PESSOA, "lote conferido", quando=AGORA)
    integral = exportar_publicacao(lote, tmp_path / "b", date(2030, 1, 10))
    assert integral.integral and "INTEGRAL" in integral.arquivo.name
    texto = tudo(load_workbook(integral.arquivo))
    assert "PUBLICAÇÃO INTEGRAL" in texto and PESSOA in texto and "PARCIAL" not in texto.replace("PARCIAL:", "")


def test_publicacao_de_lote_incompleto_ou_sem_aprovados_e_recusada(tmp_path):
    incompleto = construir(tres(), paginas=(1, 2), declaradas=(1,))
    incompleto = aprovar_todos(incompleto)
    with pytest.raises(ErroPublicacao, match="incompleto"):
        exportar_publicacao(incompleto, tmp_path, date(2030, 1, 10))
    with pytest.raises(ErroPublicacao, match="nada a publicar"):
        exportar_publicacao(construir(tres()), tmp_path, date(2030, 1, 10))


def test_publicacao_nao_leva_preco_suspeito_sem_confirmacao_do_fornecedor(tmp_path):  # R11
    """O registro suspeito fica pendente, não é aprovável sem fonte e portanto não é publicado."""
    from priceflow.schemas import Alerta, Severidade, StatusValidacao

    lote = construir(tres())
    r = lote.registros[1]
    alerta = Alerta(codigo="PRECO_ATIPICO", explicacao="teste", severidade=Severidade.ATENCAO)
    lote = lote.com_alteracoes(registros=tuple(
        r.com_alteracoes(motivo_alerta=(*r.motivo_alerta, alerta), status_validacao=StatusValidacao.PENDENTE) if x is r else x
        for x in lote.registros
    ))  # fmt: skip
    for i in ("r0001", "r0003"):
        lote = aprovar(lote, i, PESSOA, "conferido")
    with pytest.raises(Exception, match="PRECO_ATIPICO"):
        aprovar(lote, "r0002", PESSOA, "conferido", conferiu_evidencia=True)
    resultado = exportar_publicacao(lote, tmp_path, date(2030, 6, 1))
    assert not resultado.integral
    assert resultado.incluidos == 2
    assert [m for i, m in resultado.excluidos if i == "r0002"] == ["não aprovado (status 'pendente')"]
