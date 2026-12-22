"""v3 (`m5-reconciliacao-semantica-v3`): vigência da tabela, tipo dos atributos, anomalias e promoções.

Dados inventados; nada do PDF do case nem dos sintéticos.
"""

from datetime import date
from decimal import Decimal

import pytest

from priceflow.commercial import PRECEDENCIA_DE_VIGENCIA, impedimentos_de_vigencia
from priceflow.export import ErroPublicacao, exportar_publicacao
from priceflow.normalization import extrair_periodo_de_vigencia
from priceflow.review import ErroRevisao, aprovar
from priceflow.schemas import CODIGOS_QUE_EXIGEM_CONFIRMACAO, Severidade, SituacaoCondicao, StatusValidacao, TipoDeAtributo, TipoNota
from priceflow.validation import validar
from priceflow.variacoes import classificar, rotulos_do_texto
from tests.fixtures.extracoes import item, nota, preco
from tests.fixtures.m4 import AGORA, construir

D = Decimal
PESSOA = "Pessoa Fictícia de Teste"


def alertas(r):
    return {a.codigo: a.severidade for a in r.motivo_alerta}


# ----------------------------------------------------------- 1. vigência da tabela


@pytest.mark.parametrize(
    "texto, inicio, fim, ambiguo",
    [
        ("Tabela válida de 10/03/2030 a 30/09/2030.", date(2030, 3, 10), date(2030, 9, 30), False),
        ("Valida de 01/04/2030 a 31/10/2030", date(2030, 4, 1), date(2030, 10, 31), False),
        ("vigência de 1 de março de 2030 até 31 de agosto de 2030", date(2030, 3, 1), date(2030, 8, 31), False),
        ("Vigência a partir de 15/02/2030.", date(2030, 2, 15), None, False),
        ("válida até 30/09/2030", None, date(2030, 9, 30), False),  # só fim: o início não é inventado
        ("10/03/2030 e 30/09/2030", date(2030, 3, 10), None, True),  # papel da segunda data desconhecido
        ("de 30/09/2030 a 10/03/2030", date(2030, 9, 30), None, True),  # fim antes do início: descartado
        ("", None, None, False),
    ],
)
def test_texto_de_vigencia_separa_inicio_e_fim_sem_adivinhar(texto, inicio, fim, ambiguo):  # R17
    p = extrair_periodo_de_vigencia(texto)
    assert (p.inicio, p.fim, p.ambiguo) == (inicio, fim, ambiguo)


def test_fim_da_vigencia_da_tabela_e_preservado_e_encurta_o_ultimo_periodo():  # R17
    lote = construir([item(codigo="AA-1")], vigencia="Tabela válida de 04/01/2030 a 30/06/2030")
    (r,) = lote.registros
    assert lote.documento.vigencia_inicio == date(2030, 1, 4) and lote.documento.vigencia_fim == date(2030, 6, 30)
    assert (r.vigencia_da_tabela_inicio, r.vigencia_da_tabela_fim) == (date(2030, 1, 4), date(2030, 6, 30))
    assert r.periodos[-1].fim == date(2030, 6, 30)
    assert r.vigencia_fim == date(2030, 6, 30)  # campo original: intervalo coberto pelos períodos
    assert r.vigencia_do_preco_fim == date(2030, 6, 30)
    assert r.vigencia_da_variacao_fim is None and r.data_de_descontinuacao is None  # não são a mesma coisa
    assert r.vigencia_da_promocao_inicio is None


def test_data_ambigua_no_cabecalho_gera_alerta_de_documento_e_nao_inventa_fim():  # R17
    lote = construir([item()], vigencia="10/03/2030 e 30/09/2030")
    assert lote.documento.vigencia_fim is None
    (a,) = [x for x in lote.alertas_documento if x.codigo == "VIGENCIA_DA_TABELA_AMBIGUA"]
    assert a.severidade is Severidade.ATENCAO


def test_nota_de_vigencia_completa_o_fim_e_aponta_divergencia_com_o_cabecalho():  # R17
    sem_fim = construir(
        [item()], [nota(TipoNota.VIGENCIA, "Tabela válida de 04/01/2030 a 30/06/2030", datas=["04/01/2030", "30/06/2030"])]
    )
    assert sem_fim.documento.vigencia_fim == date(2030, 6, 30)
    diverge = construir(
        [item()], [nota(TipoNota.VIGENCIA, "Válida de 04/01/2030 a 31/07/2030", datas=["04/01/2030", "31/07/2030"])],
        vigencia="de 04/01/2030 a 30/06/2030",
    )
    assert diverge.documento.vigencia_fim == date(2030, 6, 30)  # o cabeçalho prevalece
    assert "VIGENCIA_DIVERGENTE" in {a.codigo for a in diverge.alertas_documento}


def test_preco_publicavel_so_se_todas_as_condicoes_temporais_valem():  # R17 R18
    promo = nota(TipoNota.PROMOCAO, "Promoção válida até 31/01/2030", codigos=["AA-1"], anterior="R$ 1.650,00", novo="R$ 1.390,00", datas=["31/01/2030"])
    desc = nota(TipoNota.DESCONTINUACAO, "Sai de linha em 31/03/2030", codigos=["BB-2"], datas=["31/03/2030"])
    itens = [
        item(codigo="AA-1", precos=[preco("R$ 1.650,00", riscado=True), preco("R$ 1.390,00")]),
        item(codigo="BB-2", precos=[preco("2.000,00")]),
    ]
    lote = construir(itens, [promo, desc], vigencia="de 04/01/2030 a 30/06/2030")
    aa, bb = lote.registros
    assert impedimentos_de_vigencia(aa, date(2030, 1, 20)) == []
    assert impedimentos_de_vigencia(aa, date(2030, 3, 1)) == []  # volta ao regular, ainda na tabela
    assert any("depois do fim da vigência da tabela" in m for m in impedimentos_de_vigencia(aa, date(2030, 7, 1)))
    assert any("antes do início" in m for m in impedimentos_de_vigencia(aa, date(2030, 1, 3)))
    assert impedimentos_de_vigencia(bb, date(2030, 3, 31)) == []
    assert any("variação descontinuada" in m for m in impedimentos_de_vigencia(bb, date(2030, 4, 1)))
    # a descontinuação (31/03) vence a tabela (30/06): é o limite mais curto
    assert bb.vigencia_da_variacao_fim == date(2030, 3, 31) and bb.data_de_descontinuacao == date(2030, 3, 31)
    assert bb.periodos[-1].fim == date(2030, 3, 31)
    # vigência da promoção, do preço e da variação são campos diferentes
    assert (aa.vigencia_da_promocao_fim, aa.vigencia_da_variacao_fim) == (date(2030, 1, 31), None)


def test_publicacao_depois_do_fim_da_tabela_e_bloqueada_e_o_motivo_aparece(tmp_path):  # R17
    lote = construir([item(codigo="AA-1"), item(codigo="BB-2")], vigencia="de 04/01/2030 a 30/06/2030")
    for r in lote.registros:
        lote = aprovar(lote, r.id_registro, PESSOA, "conferido", fonte="documento", conferiu_evidencia=True, quando=AGORA)
    with pytest.raises(ErroPublicacao, match="venceu em 30/06/2030"):
        exportar_publicacao(lote, tmp_path, date(2030, 7, 1))


def test_precedencia_de_vigencia_esta_registrada():
    assert len(PRECEDENCIA_DE_VIGENCIA) >= 4 and "Tabela" in PRECEDENCIA_DE_VIGENCIA[0]


# ----------------------------------------------------------- 2. tipo dos atributos da variação


def test_rotulos_so_contam_como_palavra_inteira_e_sem_acento():
    assert rotulos_do_texto("Código Produto Tecido Preço") == {TipoDeAtributo.TECIDO}
    assert rotulos_do_texto("Acabamentos disponíveis") == {TipoDeAtributo.ACABAMENTO}
    assert rotulos_do_texto("Corpo de madeira, decoração") == frozenset()  # 'cor' dentro de outra palavra não conta


def test_atributo_com_rotulo_no_documento_nao_e_ambiguo():  # R09
    lote = construir([item(grade_tecido="Linho")], textos={1: "Código Produto Tecido\nZZ-1 Linho 1.000,00"})
    (c,) = [c for c in lote.registros[0].classificacao_da_variacao if c.campo == "grade_tecido"]
    assert (c.tipo, c.base, c.ambigua) == (TipoDeAtributo.TECIDO, "rotulo_no_documento", False)
    assert "CLASSIFICACAO_DE_VARIACAO_AMBIGUA" not in alertas(lote.registros[0])


def test_coluna_sem_cabecalho_preserva_o_valor_marca_ambiguidade_e_vai_para_revisao():  # R09
    lote = construir(
        [item(grade_tecido="Opção X", precos=[preco("1.000,00")])],
        textos={1: "Código Produto Opção X\nZZ-1 Produto 1.000,00"},
    )
    (r,) = lote.registros
    assert r.grade_tecido == "Opção X"  # nada foi movido nem renomeado
    (c,) = [c for c in r.classificacao_da_variacao if c.campo == "grade_tecido"]
    assert (c.tipo, c.ambigua, c.base) == (TipoDeAtributo.INDEFINIDO, True, "sem_rotulo_no_documento")
    assert alertas(r)["CLASSIFICACAO_DE_VARIACAO_AMBIGUA"] is Severidade.ATENCAO
    assert r.status_validacao is StatusValidacao.PENDENTE


def test_documento_que_rotula_outro_tipo_nao_sustenta_o_campo_usado():  # R09
    lote = construir([item(acabamento="Algo", grade_tecido="")], textos={1: "Código Produto Tecido Preço\nZZ-1 1.000,00"})
    (c,) = [c for c in lote.registros[0].classificacao_da_variacao if c.campo == "acabamento"]
    assert (c.ambigua, c.base) == (True, "rotulo_de_outro_tipo")


def test_pagina_sem_camada_de_texto_nao_afirma_ambiguidade_nem_confirma_o_tipo():  # R19
    lote = construir([item(grade_tecido="Opção Y")], textos={1: ""})
    (c,) = [c for c in lote.registros[0].classificacao_da_variacao if c.campo == "grade_tecido"]
    assert (c.ambigua, c.base) == (False, "pagina_sem_camada_de_texto")


def test_valor_com_forma_de_dimensao_em_campo_de_acabamento_e_ambiguo():  # R09
    lote = construir([item(acabamento="180 × 90", grade_tecido="")], textos={1: "Acabamento 180 × 90"})
    (c,) = [c for c in lote.registros[0].classificacao_da_variacao if c.campo == "acabamento"]
    assert (c.tipo, c.ambigua) == (TipoDeAtributo.DIMENSAO, True)


def test_configuracao_e_medidas_nao_sao_conferidas_por_rotulo():
    lote = construir([item(configuracao="2 lugares", medidas_cm="180 x 90")], textos={1: "texto sem rótulos"})
    por_campo = {c.campo: c for c in lote.registros[0].classificacao_da_variacao}
    assert not por_campo["configuracao"].ambigua and por_campo["medidas_cm"].tipo is TipoDeAtributo.DIMENSAO


def test_classificar_e_funcao_pura_do_registro_e_do_texto():
    lote = construir([item(grade_tecido="Linho")], textos={1: "Tecido"}, validacao=False)
    r = lote.registros[0]
    assert classificar(r, {1: "Tecido"}) == classificar(r, {1: "Tecido"})


# ----------------------------------------------------------- 3. anomalias com pouca referência


def _familia(*precos_txt, **kw):
    return [item(codigo="AA-1", grade_tecido=f"Opção {i}", precos=[preco(t)], **kw) for i, t in enumerate(precos_txt)]


def test_com_uma_unica_referencia_preco_muito_diferente_e_sinalizado_e_exige_fonte():  # R11
    lote = construir(_familia("6.210,00", "548,90"))
    for r in lote.registros:
        assert alertas(r)["PRECO_ATIPICO_POUCA_REFERENCIA"] is Severidade.ATENCAO
        assert r.status_validacao is StatusValidacao.PENDENTE
    assert "PRECO_ATIPICO_POUCA_REFERENCIA" in CODIGOS_QUE_EXIGEM_CONFIRMACAO
    with pytest.raises(ErroRevisao, match="fonte"):
        aprovar(lote, lote.registros[1].id_registro, PESSOA, "ok", conferiu_evidencia=True, quando=AGORA)  # sem fonte


def test_com_uma_referencia_e_preco_proximo_nao_ha_alerta():  # R11
    lote = construir(_familia("1.000,00", "1.200,00"))
    assert all("PRECO_ATIPICO_POUCA_REFERENCIA" not in alertas(r) for r in lote.registros)


def test_sem_nenhuma_referencia_registra_a_impossibilidade_sem_inventar_limite():  # R11
    (r,) = construir(_familia("1.000,00")).registros
    assert alertas(r)["SEM_REFERENCIA_PARA_VALIDAR_PRECO"] is Severidade.INFORMATIVO
    assert "PRECO_ATIPICO_POUCA_REFERENCIA" not in alertas(r) and "PRECO_ATIPICO" not in alertas(r)


def test_regra_principal_com_duas_referencias_continua_como_antes():  # R11
    lote = construir(_familia("1.000,00", "1.100,00", "9.000,00"))
    assert alertas(lote.registros[2])["PRECO_ATIPICO"] is Severidade.ATENCAO
    assert all("PRECO_ATIPICO_POUCA_REFERENCIA" not in alertas(r) for r in lote.registros)


def test_validacao_continua_idempotente_com_os_alertas_novos():
    lote = construir(_familia("6.210,00", "548,90"))
    assert validar(lote, quando=AGORA).registros == lote.registros


# ----------------------------------------------------------- 4. promoções


def _promo(**kw):
    base = dict(
        tipo=TipoNota.PROMOCAO, texto="Promoção válida até 31/01/2030", pagina=1, codigos=["AA-1"],
        anterior="R$ 1.650,00", novo="R$ 1.390,00", datas=["31/01/2030"],
    )  # fmt: skip
    return nota(**(base | kw))


def test_promocao_so_e_aplicada_quando_a_nota_identifica_uma_unica_variacao():  # R17
    itens = [
        item(codigo="AA-1", grade_tecido="Grade 1", precos=[preco("R$ 1.650,00", riscado=True), preco("R$ 1.390,00")]),
        item(codigo="AA-1", grade_tecido="Grade 2", precos=[preco("R$ 1.650,00", riscado=True), preco("R$ 1.390,00")]),
    ]
    lote = construir(itens, [_promo()])
    for r in lote.registros:
        assert alertas(r)["PROMOCAO_MULTIPLOS_REGISTROS"] is Severidade.CRITICA
        assert r.periodos[0].tipo_preco.value != "promocional" and r.vigencia_da_promocao_inicio is None
        assert r.status_validacao is StatusValidacao.PENDENTE
    assert lote.condicoes[0].situacao is SituacaoCondicao.NAO_APLICADA


def test_promocao_com_a_variacao_identificada_na_nota_continua_aplicada():  # R17
    itens = [
        item(codigo="AA-1", grade_tecido="Grade 1", precos=[preco("R$ 1.650,00", riscado=True), preco("R$ 1.390,00")]),
        item(codigo="AA-1", grade_tecido="Grade 2", precos=[preco("R$ 1.650,00", riscado=True), preco("R$ 1.390,00")]),
    ]
    lote = construir(itens, [_promo(atributos="Grade 1")])
    um, dois = lote.registros
    assert um.periodos[0].tipo_preco.value == "promocional" and um.vigencia_da_promocao_fim == date(2030, 1, 31)
    assert dois.periodos[0].tipo_preco.value != "promocional"


def test_promocao_divergente_do_impresso_continua_nao_aplicada_e_pendente():  # R17
    lote = construir([item(codigo="AA-1", precos=[preco("R$ 1.650,00")])], [_promo()])
    (r,) = lote.registros
    assert alertas(r)["PROMOCAO_DIVERGE_DO_IMPRESSO"] is Severidade.CRITICA
    assert r.preco == D("1650.00") and r.status_validacao is StatusValidacao.PENDENTE
