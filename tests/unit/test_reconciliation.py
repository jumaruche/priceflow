from datetime import date
from decimal import Decimal

import pytest

from priceflow.reconciliation import ErroReconciliacao, reconciliar
from priceflow.schemas import (
    Lote,
    SituacaoCondicao,
    SituacaoPagina,
    StatusValidacao,
    TipoNota,
    TipoPreco,
    VerificacaoEvidencia,
)
from tests.fixtures.extracoes import bloco, documento, extracao, item, nota, preco


def um_registro(**kw):
    lote = reconciliar(documento(), [(bloco(), extracao([item(**kw)]))])
    return lote, lote.registros[0]


def codigos(registro):
    return {a.codigo for a in registro.motivo_alerta}


def test_texto_vazio_vira_nulo_e_preco_vira_decimal():
    _, r = um_registro(codigo="", configuracao="", medidas_cm="", acabamento="")
    assert (r.codigo, r.configuracao, r.medidas_cm, r.acabamento) == (None, None, None, None)
    assert r.preco == r.preco_original == Decimal("1000.00")
    assert r.variacao == "Grade A"


def test_preco_impresso_e_preservado():
    _, r = um_registro(precos=[preco("1.000,00", rotulo="à vista")])
    assert [(v.texto, v.riscado, v.rotulo) for v in r.valores_impressos] == [("1.000,00", False, "à vista")]


def test_conversao_deixa_tudo_pendente_e_evidencia_apenas_indicada_pela_ia():
    lote, r = um_registro()
    assert r.status_validacao is StatusValidacao.PENDENTE
    assert all(e.verificacao is VerificacaoEvidencia.INDICADA_PELA_IA for e in r.evidencias)
    assert lote.registros[0].origem_preco.value == "explicito"
    assert r.id_registro == "r0001"


@pytest.mark.parametrize(
    ("texto", "tipo"), [("—", TipoPreco.INDISPONIVEL), ("Sob consulta", TipoPreco.SOB_CONSULTA)]
)
def test_ausencia_tem_tipo_proprio_e_nunca_zero(texto, tipo):
    _, r = um_registro(precos=[preco(texto)])
    assert (r.tipo_preco, r.preco, r.origem_preco) == (tipo, None, None)


def test_sem_valor_impresso_fica_sem_preco_nunca_zero():
    _, r = um_registro(precos=[])
    assert r.tipo_preco is TipoPreco.SEM_VALOR_INFORMADO and r.preco is None


def test_valor_riscado_nao_e_o_vigente_e_pede_atencao():
    _, r = um_registro(precos=[preco("1.650,00", riscado=True), preco("1.390,00", rotulo="promoção")])
    assert r.preco == Decimal("1390.00") and r.tipo_preco is TipoPreco.PROMOCIONAL
    assert "VALOR_RISCADO" in codigos(r) and not r.tem_alerta_critico
    assert len(r.valores_impressos) == 2


def test_somente_riscado_e_valores_conflitantes_ficam_sem_preco():
    _, so_riscado = um_registro(precos=[preco("500", riscado=True)])
    assert so_riscado.preco is None and "SOMENTE_VALOR_RISCADO" in codigos(so_riscado)
    _, conflito = um_registro(precos=[preco("100"), preco("200")])
    assert conflito.preco is None and "VALOR_AMBIGUO" in codigos(conflito)


def test_formato_nao_reconhecido_nao_e_adivinhado():
    _, r = um_registro(precos=[preco("2.35")])
    assert r.preco is None and "VALOR_NAO_RECONHECIDO" in codigos(r)


def test_nota_vira_condicao_tipada_e_a_conversao_nao_altera_valor():
    extr = extracao(
        [item(codigo="AA-1"), item(codigo="BB-2")],
        [nota(TipoNota.CORRECAO, "onde se lê 100 leia 200", pagina=1, codigos=["aa-1"])],
    )
    lote = reconciliar(documento(), [(bloco(), extr)])
    assert all(r.preco == Decimal("1000.00") for r in lote.registros)
    (condicao,) = lote.condicoes
    assert (condicao.tipo, condicao.id_condicao, condicao.codigos_referidos) == ("correcao", "c001", ("aa-1",))
    assert condicao.situacao is SituacaoCondicao.NAO_AVALIADA  # quem avalia é o motor comercial


def test_notas_comuns_viram_condicoes_informativas():
    extr = extracao([item(codigo="AA-1")], [nota(codigos=["AA-1"]), nota(texto="   ")])
    lote = reconciliar(documento(), [(bloco(), extr)])
    assert len(lote.condicoes) == 1 and not lote.registros[0].tem_alerta_critico
    assert lote.condicoes[0].situacao is SituacaoCondicao.INFORMATIVA


def test_vigencia_e_moeda_do_cabecalho():
    lote, r = um_registro()
    assert lote.data_referencia == date(2030, 1, 4) and r.vigencia_inicio == date(2030, 1, 4)
    assert r.moeda == "BRL"


def test_sem_vigencia_e_sem_moeda_ficam_nulos_e_a_validacao_alerta():
    lote = reconciliar(documento(), [(bloco(), extracao([item()], vigencia="", moeda=""))])
    assert lote.registros[0].moeda is None and lote.registros[0].vigencia_inicio is None


def test_paginas_relativas_ao_bloco_viram_paginas_do_documento():
    extr = extracao([item(pagina=2)], paginas=(1, 2))
    lote = reconciliar(documento(4), [(bloco(3, 4), extr)])
    assert lote.registros[0].pagina_origem == (4,)
    assert lote.registros[0].evidencias[0].pagina == 4
    assert [p.pagina for p in lote.paginas if p.status.value == "processada"] == [3, 4]
    assert not lote.completo  # páginas 1 e 2 não foram declaradas


def test_pagina_inexistente_no_bloco_e_recusada():
    with pytest.raises(ErroReconciliacao, match="página 3"):
        reconciliar(documento(2), [(bloco(1, 2), extracao([item(pagina=3)], paginas=(1, 2)))])


def test_pagina_ilegivel_deixa_o_lote_incompleto():
    extr = extracao([item()])
    ilegivel = extr.paginas[0].model_copy(update={"situacao": SituacaoPagina.ILEGIVEL, "observacao": "borrada"})
    lote = reconciliar(documento(), [(bloco(), extr.model_copy(update={"paginas": (ilegivel,)}))])
    assert not lote.completo and "ilegível" in lote.paginas[0].erro


def test_dois_blocos_juntam_itens_e_cabecalho():
    primeiro = extracao([item(pagina=1, codigo="AA-1")], vigencia="")
    segundo = extracao([item(pagina=1, codigo="BB-1")], vigencia="04/01/2030")
    lote = reconciliar(documento(2), [(bloco(1, 1), primeiro), (bloco(2, 2), segundo)])
    assert [r.pagina_origem for r in lote.registros] == [(1,), (2,)]
    assert lote.documento.vigencia_inicio == date(2030, 1, 4) and lote.completo


def test_lote_serializa_e_recarrega():
    lote, _ = um_registro()
    assert Lote.model_validate_json(lote.model_dump_json()) == lote


# ------------------------------------------------ marcas de nota (m5-normalizacao-semantica-v2)


def test_marca_de_nota_sai_do_atributo_e_o_texto_impresso_e_preservado():  # R17
    _, r = um_registro(acabamento="Acabamento X*", grade_tecido="")
    assert r.acabamento == "Acabamento X" and r.variacao == "Acabamento X"
    (m,) = r.marcas_de_nota
    assert (m.atributo, m.texto_impresso, m.marca, m.id_condicao) == ("acabamento", "Acabamento X*", "*", None)


def test_marca_e_ligada_a_nota_da_mesma_pagina_que_comeca_por_ela():  # R17
    lote = reconciliar(
        documento(),
        [(bloco(), extracao([item(acabamento="Acabamento X*", grade_tecido="")],
                            [nota(texto="* Promoção válida até 31/01/2030.")]))],
    )  # fmt: skip
    (m,) = lote.registros[0].marcas_de_nota
    assert m.id_condicao == lote.condicoes[0].id_condicao


def test_marca_nao_e_ligada_se_ha_duas_notas_candidatas():  # R17
    lote = reconciliar(
        documento(),
        [(bloco(), extracao([item(acabamento="Acabamento X*", grade_tecido="")],
                            [nota(texto="* nota um"), nota(texto="* nota dois")]))],
    )  # fmt: skip
    assert lote.registros[0].marcas_de_nota[0].id_condicao is None


def test_atributo_sem_marca_nao_tem_marcas_de_nota():
    _, r = um_registro()
    assert r.marcas_de_nota == ()
