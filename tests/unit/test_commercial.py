"""Regras comerciais genéricas. Dados inventados; nada do PDF do case."""

from datetime import date
from decimal import Decimal

import pytest

from priceflow.commercial import ErroRegrasComerciais, aplicar_regras_comerciais, aplicavel_em
from priceflow.schemas import (
    EtapaAuditoria,
    OrigemPreco,
    PapelEvidencia,
    Severidade,
    SituacaoCondicao,
    StatusValidacao,
    TipoNota,
    TipoPreco,
)
from tests.fixtures.extracoes import item, nota, preco
from tests.fixtures.m4 import AGORA, construir

D = Decimal


def alertas(registro, codigo):
    return [a for a in registro.motivo_alerta if a.codigo == codigo]


def por_codigo(lote, codigo):
    return [r for r in lote.registros if r.codigo == codigo]


def correcao(**kw):
    base = dict(
        tipo=TipoNota.CORRECAO, texto="Onde se lê 1.000,00 leia R$ 1.200,00", pagina=1,
        codigos=["AA-1"], anterior="1.000,00", novo="R$ 1.200,00",
    )  # fmt: skip
    return nota(**(base | kw))


# --------------------------------------------------------------- correções (R16)


def test_correcao_documentada_aplica_preserva_original_e_audita():  # R16
    lote = construir([item(codigo="AA-1"), item(codigo="BB-2")], [correcao()])
    corrigido, intacto = lote.registros

    assert (corrigido.preco_original, corrigido.preco) == (D("1000.00"), D("1200.00"))
    assert corrigido.origem_preco is OrigemPreco.CORRIGIDO_DOCUMENTALMENTE
    assert [v.texto for v in corrigido.valores_impressos] == ["1.000,00"]  # impresso preservado
    assert (intacto.preco, intacto.origem_preco) == (D("1000.00"), OrigemPreco.EXPLICITO)

    ev = [e for e in corrigido.evidencias if e.papel is PapelEvidencia.CORRECAO]
    assert len(ev) == 1 and ev[0].pagina == 1 and "Onde se lê" in ev[0].trecho
    (a,) = alertas(corrigido, "PRECO_CORRIGIDO")
    assert a.severidade is Severidade.ATENCAO
    assert corrigido.status_validacao is StatusValidacao.PENDENTE  # correção exige aprovação humana

    (cond,) = lote.condicoes
    assert cond.situacao is SituacaoCondicao.APLICADA and cond.registros_afetados == (corrigido.id_registro,)
    (evento,) = [e for e in lote.auditoria if e.regra == "CORRECAO_DOCUMENTAL"]
    assert (evento.valor_anterior, evento.valor_novo, evento.pagina) == ("1000.00", "1200.00", 1)
    assert evento.etapa is EtapaAuditoria.RECONCILIACAO and evento.responsavel == "sistema"
    assert evento.id_registro == corrigido.id_registro and "Onde se lê" in evento.evidencia


def test_correcao_nao_e_aplicada_se_o_valor_anterior_nao_confere():  # R16
    lote = construir([item(codigo="AA-1")], [correcao(anterior="999,00")])
    (r,) = lote.registros
    assert r.preco == D("1000.00") and r.origem_preco is OrigemPreco.EXPLICITO
    (a,) = alertas(r, "CORRECAO_DIVERGE_DO_IMPRESSO")
    assert a.severidade is Severidade.CRITICA and r.tem_alerta_critico
    assert lote.condicoes[0].situacao is SituacaoCondicao.NAO_APLICADA
    assert any(e.regra == "CONDICAO_NAO_APLICADA_CORRECAO" for e in lote.auditoria)


def test_correcao_ambigua_nao_e_aplicada():
    itens = [item(codigo="AA-1", grade_tecido="Grade 1"), item(codigo="AA-1", grade_tecido="Grade 2")]
    lote = construir(itens, [correcao()])
    assert all(r.preco == D("1000.00") for r in lote.registros)
    assert all(alertas(r, "CORRECAO_AMBIGUA") for r in lote.registros)


def test_atributos_da_nota_escolhem_um_unico_registro():
    itens = [item(codigo="AA-1", grade_tecido="Grade 1"), item(codigo="AA-1", grade_tecido="Grade 2")]
    lote = construir(itens, [correcao(atributos="Grade 2")])
    primeiro, segundo = lote.registros
    assert primeiro.preco == D("1000.00") and segundo.preco == D("1200.00")


def test_nota_que_cita_codigo_inexistente_vira_alerta_do_documento():
    lote = construir([item(codigo="AA-1")], [correcao(codigos=["ZZ-9"])])
    assert lote.registros[0].preco == D("1000.00")
    assert [a.codigo for a in lote.alertas_documento] == ["NOTA_SEM_REGISTRO_CORRESPONDENTE"]


def test_correcao_sem_codigo_nao_e_associada_a_ninguem():
    lote = construir([item(codigo="AA-1")], [correcao(codigos=[])])
    assert lote.registros[0].preco == D("1000.00")
    assert [a.codigo for a in lote.alertas_documento] == ["NOTA_SEM_CODIGO"]


def test_duas_correcoes_para_o_mesmo_registro_nao_sao_aplicadas():
    lote = construir([item(codigo="AA-1")], [correcao(), correcao(novo="R$ 1.300,00")])
    (r,) = lote.registros
    assert r.preco == D("1000.00") and alertas(r, "CORRECAO_CONFLITANTE")
    assert all(c.situacao is SituacaoCondicao.NAO_APLICADA for c in lote.condicoes)


def test_correcao_com_valor_novo_ilegivel_nao_e_aplicada_nem_inventada():
    lote = construir([item(codigo="AA-1")], [correcao(novo="vinte")])
    (r,) = lote.registros
    assert r.preco == D("1000.00") and alertas(r, "CORRECAO_NAO_APLICADA")


# -------------------------------------------------------- promoção e vigência (R17)

PROMO = dict(
    tipo=TipoNota.PROMOCAO, texto="Preço promocional válido para pedidos até 31/01/2030",
    codigos=["AA-1"], anterior="R$ 1.650,00", novo="R$ 1.390,00", datas=["31/01/2030"],
)  # fmt: skip


def item_promocional(**kw):
    return item(
        codigo="AA-1", precos=[preco("R$ 1.650,00", riscado=True), preco("R$ 1.390,00", rotulo="*")], **kw
    )


def test_promocao_gera_periodos_e_o_preco_depende_da_data():  # R17
    lote = construir([item_promocional()], [nota(**PROMO)])
    (r,) = lote.registros
    promo, regular = r.periodos
    assert (promo.inicio, promo.fim, promo.tipo_preco, promo.preco) == (
        date(2030, 1, 4), date(2030, 1, 31), TipoPreco.PROMOCIONAL, D("1390.00"))
    assert (regular.inicio, regular.fim, regular.tipo_preco, regular.preco) == (
        date(2030, 2, 1), None, TipoPreco.REGULAR, D("1650.00"))
    assert aplicavel_em(r, date(2030, 1, 31)).preco == D("1390.00")
    assert aplicavel_em(r, date(2030, 2, 1)).preco == D("1650.00")
    assert aplicavel_em(r, date(2030, 1, 3)) is None  # antes da vigência da tabela
    assert (r.preco, r.tipo_preco) == (D("1390.00"), TipoPreco.PROMOCIONAL)
    assert r.valores_impressos[0].riscado and r.valores_impressos[0].texto == "R$ 1.650,00"
    assert not alertas(r, "VALOR_RISCADO") and alertas(r, "VALOR_RISCADO_EXPLICADO")
    assert lote.condicoes[0].situacao is SituacaoCondicao.APLICADA
    assert any(e.regra == "PROMOCAO_NO_PERIODO" and e.pagina == 1 for e in lote.auditoria)


def test_data_de_referencia_posterior_usa_o_preco_regular():  # R17
    lote = construir([item_promocional()], [nota(**PROMO)], data_referencia=date(2030, 2, 10))
    (r,) = lote.registros
    assert (r.preco, r.tipo_preco) == (D("1650.00"), TipoPreco.REGULAR)
    assert r.preco_original == D("1390.00")  # o que estava impresso como vigente


def test_correcao_datada_corrobora_o_retorno_ao_preco_regular_sem_mudar_preco():  # R17
    retorno = nota(
        TipoNota.CORRECAO, "Após 31/01/2030 o preço volta a R$ 1.650,00", codigos=["AA-1"],
        anterior="R$ 1.390,00", novo="R$ 1.650,00", datas=["31/01/2030"],
    )  # fmt: skip
    lote = construir([item_promocional()], [nota(**PROMO), retorno])
    (r,) = lote.registros
    assert r.origem_preco is OrigemPreco.EXPLICITO and r.preco == D("1390.00")
    assert lote.condicoes[1].situacao is SituacaoCondicao.APLICADA


def test_correcao_datada_sem_promocao_nao_inventa_reajuste():
    lote = construir([item(codigo="AA-1")], [correcao(datas=["01/03/2030"])])
    (r,) = lote.registros
    assert r.preco == D("1000.00") and alertas(r, "ALTERACAO_DATADA_NAO_APLICADA")
    assert lote.condicoes[0].situacao is SituacaoCondicao.NAO_APLICADA


def test_promocao_sem_periodo_documentado_nao_e_aplicada():
    lote = construir([item_promocional()], [nota(**(PROMO | {"datas": []}))])
    (r,) = lote.registros
    assert len(r.periodos) == 1 and alertas(r, "PROMOCAO_SEM_PERIODO")
    assert alertas(r, "VALOR_RISCADO")  # o riscado segue sem explicação


def test_promocao_que_diverge_do_valor_impresso_e_critica():
    lote = construir([item_promocional()], [nota(**(PROMO | {"novo": "R$ 1.111,00"}))])
    (r,) = lote.registros
    assert alertas(r, "PROMOCAO_DIVERGE_DO_IMPRESSO") and r.tem_alerta_critico
    assert r.preco == D("1390.00") and len(r.periodos) == 1


def test_promocao_sem_preco_regular_na_nota_deixa_periodo_posterior_sem_preco():
    lote = construir([item(codigo="AA-1", precos=[preco("R$ 1.390,00")])], [nota(**(PROMO | {"anterior": ""}))])
    (r,) = lote.registros
    assert r.periodos[1].preco is None and r.periodos[1].tipo_preco is TipoPreco.SEM_VALOR_INFORMADO
    assert alertas(r, "PROMOCAO_SEM_PRECO_POSTERIOR")


def test_promocao_com_inicio_documentado_cria_periodo_regular_antes():
    inicio = nota(**(PROMO | {"texto": "Promoção a partir de 15/01/2030", "datas": ["15/01/2030"]}))
    lote = construir([item_promocional()], [inicio])
    antes, promo = lote.registros[0].periodos
    assert (antes.fim, antes.preco, promo.inicio, promo.fim) == (date(2030, 1, 14), D("1650.00"), date(2030, 1, 15), None)


# --------------------------------------------------------- descontinuação (R18)


def descontinuacao(**kw):
    base = dict(
        tipo=TipoNota.DESCONTINUACAO, texto="Sai de linha em 31/03/2030. Pedidos aceitos até essa data.",
        codigos=["AA-1"], datas=["31/03/2030"],
    )  # fmt: skip
    return nota(**(base | kw))


def test_descontinuacao_bloqueia_a_aplicabilidade_apos_a_data():  # R18
    itens = [item(codigo="AA-1", grade_tecido="Grade 1"), item(codigo="AA-1", grade_tecido="Grade 2")]
    lote = construir(itens, [descontinuacao(atributos="Grade 2")])
    mantido, descontinuado = lote.registros
    assert mantido.vigencia_fim is None and descontinuado.vigencia_fim == date(2030, 3, 31)
    assert aplicavel_em(descontinuado, date(2030, 3, 31)) is not None
    assert aplicavel_em(descontinuado, date(2030, 4, 1)) is None
    assert aplicavel_em(mantido, date(2030, 4, 1)) is not None
    (a,) = alertas(descontinuado, "DESCONTINUACAO_PROGRAMADA")
    assert a.severidade is Severidade.INFORMATIVO


def test_descontinuacao_a_partir_de_termina_no_dia_anterior():
    lote = construir([item(codigo="AA-1")], [descontinuacao(texto="Descontinuado a partir de 01/04/2030", datas=["01/04/2030"])])
    assert lote.registros[0].vigencia_fim == date(2030, 3, 31)


def test_descontinuacao_sem_indicacao_de_inclusao_pede_confirmacao():
    lote = construir([item(codigo="AA-1")], [descontinuacao(texto="Descontinuado em 31/03/2030")])
    assert alertas(lote.registros[0], "DESCONTINUACAO_DATA_AMBIGUA")


def test_descontinuacao_trunca_o_ultimo_periodo_da_promocao():
    lote = construir([item_promocional()], [nota(**PROMO), descontinuacao()])
    (r,) = lote.registros
    assert [(p.inicio, p.fim) for p in r.periodos] == [
        (date(2030, 1, 4), date(2030, 1, 31)), (date(2030, 2, 1), date(2030, 3, 31))]  # fmt: skip
    assert r.vigencia_fim == date(2030, 3, 31)


def test_descontinuacoes_com_datas_diferentes_nao_sao_aplicadas():
    lote = construir([item(codigo="AA-1")], [descontinuacao(), descontinuacao(datas=["30/06/2030"])])
    (r,) = lote.registros
    assert r.vigencia_fim is None and alertas(r, "DESCONTINUACAO_CONFLITANTE")


# ------------------------------------------------------------- vigência do documento


def test_nota_de_vigencia_confirma_diverge_ou_completa_o_cabecalho():
    confirma = nota(TipoNota.VIGENCIA, "Vigência a partir de 04/01/2030", datas=["04/01/2030"])
    assert construir([item()], [confirma]).condicoes[0].situacao is SituacaoCondicao.APLICADA

    diverge = nota(TipoNota.VIGENCIA, "Vigência a partir de 10/02/2030", datas=["10/02/2030"])
    lote = construir([item()], [diverge])
    assert [a.codigo for a in lote.alertas_documento] == ["VIGENCIA_DIVERGENTE"]

    lote = construir([item()], [confirma], vigencia="")
    assert lote.documento.vigencia_inicio == date(2030, 1, 4)
    assert lote.registros[0].periodos[0].inicio == date(2030, 1, 4)


# ----------------------------------------------------------------- continuidade


def test_mesmo_codigo_com_nomes_diferentes_pede_atencao():
    lote = construir([item(codigo="AA-1", produto="Sofá Alfa"), item(codigo="AA-1", produto="Poltrona Beta", grade_tecido="Grade 2")])
    assert all(alertas(r, "PRODUTO_DIVERGENTE_ENTRE_PAGINAS") for r in lote.registros)


def test_nome_herdado_com_familia_de_codigo_diferente_e_suspeito():
    herdado = item(codigo="ZZ-7", produto="Sofá Alfa", produto_inferido_do_contexto=True)
    normais = [item(codigo="AA-1", produto="Sofá Alfa"), item(codigo="AA-2", produto="Sofá Alfa", grade_tecido="Grade 2")]
    lote = construir([*normais, herdado])
    assert alertas(lote.registros[2], "HERANCA_DE_PRODUTO_SUSPEITA")
    assert not alertas(lote.registros[0], "HERANCA_DE_PRODUTO_SUSPEITA")


def test_nome_herdado_da_mesma_familia_e_apenas_informativo():
    herdado = item(codigo="AA-3", produto="Sofá Alfa", produto_inferido_do_contexto=True)
    lote = construir([item(codigo="AA-1", produto="Sofá Alfa"), herdado])
    assert not alertas(lote.registros[1], "HERANCA_DE_PRODUTO_SUSPEITA")
    assert alertas(lote.registros[1], "PRODUTO_HERDADO")[0].severidade is Severidade.INFORMATIVO


# ------------------------------------------------------------------------ geral


def test_regras_comerciais_nao_rodam_duas_vezes_no_mesmo_lote():
    lote = construir([item(codigo="AA-1")], [correcao()], evidencias=False, validacao=False)
    with pytest.raises(ErroRegrasComerciais):
        aplicar_regras_comerciais(lote, AGORA)


def test_notas_informativas_nao_alteram_preco():
    lote = construir([item(codigo="AA-1")], [nota(TipoNota.CONDICAO_COMERCIAL, "COM = Grade 1 + 8%", codigos=["AA-1"])])
    assert lote.registros[0].preco == D("1000.00")
    assert lote.condicoes[0].situacao is SituacaoCondicao.INFORMATIVA


def test_registro_sem_nota_tem_um_periodo_com_o_inicio_da_vigencia():
    (r,) = construir([item()]).registros
    assert [(p.inicio, p.fim, p.regra) for p in r.periodos] == [(date(2030, 1, 4), None, "VIGENCIA_DO_DOCUMENTO")]


# ------------------------------- vigência do preço × vigência da variação (m5-normalizacao-semantica-v2)


def test_vigencia_do_preco_e_da_variacao_sao_campos_diferentes():  # R17 R18
    promocional = construir([item_promocional()], [nota(**PROMO)])
    (p,) = promocional.registros
    # preço em vigor: a promoção; a variação continua sem fim
    assert (p.vigencia_do_preco_inicio, p.vigencia_do_preco_fim) == (date(2030, 1, 4), date(2030, 1, 31))
    assert (p.vigencia_da_variacao_inicio, p.vigencia_da_variacao_fim) == (date(2030, 1, 4), None)
    assert p.vigencia_fim is None  # campo original: intervalo coberto pelos períodos (não muda de significado)

    saindo = construir([item(codigo="AA-1")], [descontinuacao()])
    (d,) = saindo.registros
    # o preço regular não tem fim próprio; a variação sai de linha em 31/03
    assert (d.vigencia_do_preco_inicio, d.vigencia_do_preco_fim) == (date(2030, 1, 4), None)
    assert (d.vigencia_da_variacao_inicio, d.vigencia_da_variacao_fim) == (date(2030, 1, 4), date(2030, 3, 31))
    assert d.vigencia_fim == date(2030, 3, 31)
    assert aplicavel_em(d, date(2030, 4, 1)) is None  # a aplicabilidade continua bloqueada após a descontinuação


def test_vigencia_do_preco_acompanha_a_data_de_referencia():  # R17
    lote = construir([item_promocional()], [nota(**PROMO)], data_referencia=date(2030, 2, 10))
    (r,) = lote.registros
    assert (r.vigencia_do_preco_inicio, r.vigencia_do_preco_fim) == (date(2030, 2, 1), None)
