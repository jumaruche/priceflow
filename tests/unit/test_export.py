"""Planilhas de conferência e de publicação. Dados inventados."""

import re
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


def tabela(planilha, aba):
    """Linhas de dados de uma aba da publicação como dicionários (o cabeçalho é a linha com 'Produto')."""
    linhas = textos(planilha, aba)
    topo = next(i for i, l in enumerate(linhas) if "Produto" in l or l[0] == "Tipo")
    return [dict(zip(linhas[topo], l)) for l in linhas[topo + 1 :]]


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
    produtos = [l["Código do produto"] for l in tabela(planilha, "Tabela de preços")]
    assert sorted(produtos) == ["AA-1", "BB-2"] and resultado.incluidos == 2
    assert {i for i, _ in resultado.excluidos} == {"r0003", "r0004"}
    texto = tudo(planilha)
    assert "PUBLICAÇÃO PARCIAL" in texto and "NÃO APROVADO" in texto and "INTEGRAL" not in texto
    fora = [l for l in tabela(planilha, "Conferência") if l["Na planilha?"] == "Não"]
    assert {l["ID do registro"] for l in fora} == {"r0003", "r0004"}
    assert all("não aprovado" in l["Motivo de ficar fora"] for l in fora)


def test_conferencia_continua_completa_quando_a_publicacao_e_parcial(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao(), exceto={"r0003", "r0004"})
    exportar_publicacao(lote, tmp_path, date(2030, 1, 10))
    conferencia = load_workbook(exportar_conferencia(lote, tmp_path / "c.xlsx"))
    assert len(textos(conferencia, "Precos")) - 1 == 4  # nada some da planilha de trabalho


def test_publicacao_usa_o_preco_do_periodo_vigente_na_data_de_publicacao(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao())
    durante = load_workbook(exportar_publicacao(lote, tmp_path / "a", date(2030, 1, 31)).arquivo)
    depois = load_workbook(exportar_publicacao(lote, tmp_path / "b", date(2030, 2, 1)).arquivo)
    pega = lambda p: {l["Código do produto"]: (l["Preço (R$)"], l["Situação"]) for l in tabela(p, "Tabela de preços")}  # noqa: E731
    assert pega(durante)["AA-1"] == (D("1390.00"), "Promocional")
    assert pega(depois)["AA-1"] == (D("1650.00"), "Regular")


def test_registro_descontinuado_sai_da_publicacao_apos_a_data(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao())
    antes = exportar_publicacao(lote, tmp_path / "a", date(2030, 3, 31))
    depois = exportar_publicacao(lote, tmp_path / "b", date(2030, 4, 1))
    assert "r0002" not in {i for i, _ in antes.excluidos}
    assert ("r0002", "sem vigência aplicável em 01/04/2030: variação descontinuada (último dia 31/03/2030)") in depois.excluidos
    assert "BB-2" not in [l["Código do produto"] for l in tabela(load_workbook(depois.arquivo), "Tabela de preços")]


def test_registro_sem_preco_aprovado_e_publicado_sem_valor_nunca_zero(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao())
    linhas = tabela(load_workbook(exportar_publicacao(lote, tmp_path, date(2030, 1, 10)).arquivo), "Tabela de preços")
    (consulta,) = [l for l in linhas if l["Código do produto"] == "CC-3"]
    assert consulta["Preço (R$)"] is None and consulta["Situação"] == "Sob consulta"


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


# ------------------------------------------------- publicação simples, para a equipe de compras


def mesas():
    """Mesmo código, mesmo acabamento, medidas diferentes: as variações não podem ficar iguais."""
    return construir([
        item(codigo="MS-1", produto="Mesa", medidas_cm="160 x 80", acabamento="Laca branca", grade_tecido="", precos=[preco("2.500,00")]),
        item(codigo="MS-1", produto="Mesa", medidas_cm="180 x 90", acabamento="Laca branca", grade_tecido="", precos=[preco("2.900,00")]),
        item(codigo="CD-2", produto="Cadeira", configuracao="com braço", medidas_cm="50 x 50", acabamento="Nogueira", grade_tecido="Tecido B", precos=[preco("Sob consulta")]),
        item(codigo="PF-3", produto="Pufe", grade_tecido="", precos=[preco("—")]),  # traço = indisponível
    ])  # fmt: skip


def publicar(lote, tmp_path, data=date(2030, 1, 10)):
    return load_workbook(exportar_publicacao(lote, tmp_path, data).arquivo)


def test_publicacao_tem_so_tres_abas_e_a_principal_so_sete_colunas_na_ordem_pedida(tmp_path):
    planilha = publicar(aprovar_todos(mesas()), tmp_path)
    assert planilha.sheetnames == ["Tabela de preços", "Condições comerciais", "Conferência"]
    assert [c.value for c in planilha["Tabela de preços"][1]] == [
        "Código do produto", "Produto", "Variação", "Preço (R$)", "Situação", "Vigência inicial", "Vigência final",
    ]  # fmt: skip
    principal = " ".join(str(c.value) for linha in planilha["Tabela de preços"].iter_rows() for c in linha)
    assert not re.search(r"\b[0-9a-f]{64}\b|r000\d|CLASSIFICACAO|sha", principal, re.I)  # sem hash, ID interno nem código de regra


def test_variacao_distingue_medidas_com_o_mesmo_acabamento_e_reune_os_atributos(tmp_path):
    linhas = tabela(publicar(aprovar_todos(mesas()), tmp_path), "Tabela de preços")
    mesa = [l["Variação"] for l in linhas if l["Produto"] == "Mesa"]
    assert mesa == ["160 x 80 | Laca branca", "180 x 90 | Laca branca"] and len(set(mesa)) == 2
    (cadeira,) = [l["Variação"] for l in linhas if l["Produto"] == "Cadeira"]
    assert cadeira == "com braço | 50 x 50 | Nogueira | Tecido B"  # configuração, medidas, acabamento e revestimento
    (pufe,) = [l["Variação"] for l in linhas if l["Produto"] == "Pufe"]
    assert pufe is None  # nada é inventado quando o documento não traz variação


def test_descricao_da_variacao_nao_repete_nem_inventa():
    from priceflow.export import descricao_da_variacao

    r = construir([item(codigo="X-1", configuracao="2 lugares", medidas_cm="180 x 90", acabamento="2 lugares", grade_tecido="Linho")]).registros[0]
    assert descricao_da_variacao(r) == "2 lugares | 180 x 90 | Linho"
    editado = r.com_alteracoes(variacao="2 lugares | Linho | cor especial")
    assert descricao_da_variacao(editado) == "2 lugares | 180 x 90 | Linho | cor especial"  # texto da pessoa não se perde


def test_preco_vazio_para_indisponivel_e_sob_consulta_e_situacoes_em_portugues(tmp_path):
    planilha = publicar(aprovar_todos(mesas()), tmp_path)
    por_produto = {l["Produto"]: l for l in tabela(planilha, "Tabela de preços")}
    assert por_produto["Cadeira"]["Preço (R$)"] is None and por_produto["Cadeira"]["Situação"] == "Sob consulta"
    assert por_produto["Pufe"]["Preço (R$)"] is None and por_produto["Pufe"]["Situação"] == "Indisponível"
    assert {l["Situação"] for l in tabela(planilha, "Tabela de preços")} <= {"Regular", "Promocional", "Indisponível", "Sob consulta"}
    assert all(planilha["Tabela de preços"].cell(row=r, column=4).value != 0 for r in range(2, 6))  # ausência nunca é zero


def test_formatacao_cabecalho_verde_zebra_filtro_congelado_e_formato_numerico(tmp_path):
    from openpyxl.styles import Alignment  # noqa: F401

    aba = publicar(aprovar_todos(promocao_e_descontinuacao()), tmp_path)["Tabela de preços"]
    assert all(c.fill.fgColor.rgb.endswith("24382F") and c.font.color.rgb.endswith("FFFFFF") and c.font.bold for c in aba[1])
    assert aba.freeze_panes == "A2" and aba.auto_filter.ref == f"A1:G{aba.max_row}"
    assert not aba.merged_cells.ranges
    cor = lambda linha: aba.cell(row=linha, column=1).fill.fgColor.rgb  # noqa: E731
    assert cor(2).endswith("000000") and cor(3).endswith("F4F6F5") and cor(4).endswith("000000")  # branco / cinza muito claro
    preco_aa = aba["D2"]
    assert preco_aa.number_format == '"R$" #,##0.00' and preco_aa.alignment.horizontal == "right" and isinstance(preco_aa.value, (int, float, D))
    assert aba["F2"].number_format == "dd/mm/yyyy"
    assert all(aba.column_dimensions[c].width >= 12 for c in "ABCDEFG")


def test_promocao_tem_destaque_discreto_so_na_situacao(tmp_path):
    aba = publicar(aprovar_todos(promocao_e_descontinuacao()), tmp_path, date(2030, 1, 31))["Tabela de preços"]
    (linha,) = [r for r in range(2, aba.max_row + 1) if aba.cell(row=r, column=5).value == "Promocional"]
    assert aba.cell(row=linha, column=5).fill.fgColor.rgb.endswith("FFF1CC")
    assert not aba.cell(row=linha, column=2).fill.fgColor.rgb.endswith("FFF1CC")


def test_condicoes_comerciais_consolidam_notas_em_portugues_claro(tmp_path):
    itens = [item(codigo="AA-1", precos=[preco("1.000,00")])]
    lote = construir(itens, [
        nota(TipoNota.CONDICAO_COMERCIAL, "Frete CIF. IPI incluso. Pagamento em 28 dias."),
        nota(TipoNota.OBSERVACAO, "Medidas com tolerância de 2 cm."),
    ])  # fmt: skip
    linhas = tabela(publicar(aprovar_todos(lote), tmp_path), "Condições comerciais")
    assert {l["Tipo"] for l in linhas} >= {"Condição comercial", "Observação"}
    assert any("Frete CIF" in l["Condição (texto do documento)"] for l in linhas)
    assert all(l["Situação"] in {"Aplicada ao preço", "Não aplicada", "Informativa", "Não avaliada"} for l in linhas)
    sem_notas = tabela(publicar(aprovar_todos(construir(itens)), tmp_path / "b"), "Condições comerciais")
    assert "Nenhuma condição" in sem_notas[0]["Condição (texto do documento)"]  # a aba existe e diz que não há nada


def test_conferencia_traz_aprovacao_pendencias_rejeicoes_origem_e_historico(tmp_path):
    lote = aprovar_todos(promocao_e_descontinuacao(), exceto={"r0003", "r0004"})
    lote = rejeitar(lote, "r0004", PESSOA, "fora do escopo", quando=AGORA)
    aba = publicar(lote, tmp_path)["Conferência"]
    topo = " ".join(str(aba.cell(row=r, column=1).value) for r in range(1, 6))
    assert "PUBLICAÇÃO PARCIAL" in topo and "NÃO APROVADO" in topo and "SHA-256" in topo
    linhas = tabela(publicar(lote, tmp_path / "b"), "Conferência")
    por_id = {l["ID do registro"]: l for l in linhas}
    assert por_id["r0001"]["Na planilha?"] == "Sim" and por_id["r0001"]["Revisão"] == "Aprovado"
    assert por_id["r0001"]["Última decisão por"] == PESSOA and "Trecho do PDF (evidência)" in por_id["r0001"]
    assert por_id["r0001"]["Trecho do PDF (evidência)"].startswith("p. 1:") and por_id["r0001"]["Página"] == "1"
    assert por_id["r0001"]["Períodos de preço"].startswith("Promocional R$ 1.390,00") or "R$ 1.650,00" in por_id["r0001"]["Períodos de preço"]
    assert por_id["r0004"]["Revisão"] == "Rejeitado" and por_id["r0004"]["Na planilha?"] == "Não"
    assert "não aprovado" in por_id["r0003"]["Motivo de ficar fora"] and por_id["r0003"]["Revisão"] != "Aprovado"
    aba_b = load_workbook(exportar_publicacao(lote, tmp_path / "c", date(2030, 1, 10)).arquivo)["Conferência"]
    assert aba_b.freeze_panes and aba_b.auto_filter.ref and not aba_b.merged_cells.ranges


def test_arquivo_novo_nao_sobrescreve_o_layout_anterior(tmp_path):
    antigo = tmp_path / "priceflow_publicacao_PARCIAL_2030-01-10.xlsx"
    antigo.write_bytes(b"layout anterior")
    resultado = exportar_publicacao(aprovar_todos(mesas(), exceto={"r0004"}), tmp_path, date(2030, 1, 10))
    assert antigo.read_bytes() == b"layout anterior" and resultado.arquivo != antigo and resultado.arquivo.name.endswith("_v2.xlsx")


def test_publicacao_nunca_vira_formula_nem_texto_no_preco(tmp_path):
    lote = aprovar_todos(construir([item(codigo="=1+1", produto="@SOMA(A1)", precos=[preco("1.234,50")])]))
    aba = publicar(lote, tmp_path)["Tabela de preços"]
    assert aba["A2"].data_type == "s" and aba["B2"].data_type == "s" and aba["D2"].data_type == "n"
