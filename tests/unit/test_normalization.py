from datetime import date
from decimal import Decimal

import pytest

from priceflow.normalization import extrair_datas, interpretar_preco
from priceflow.schemas import TipoPreco


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("1.389,00", "1389.00"),
        ("R$ 2.350", "2350.00"),  # milhar, não 2,35
        ("R$2.350,50", "2350.50"),
        ("7490", "7490.00"),
        ("1.234,5", "1234.50"),
        ("  980,00  ", "980.00"),
        ("1390*", "1390.00"),
        ("1.234.567", "1234567.00"),
    ],
)
def test_valores_em_reais(texto, esperado):
    assert interpretar_preco(texto) == (TipoPreco.REGULAR, Decimal(esperado), True)


@pytest.mark.parametrize("texto", ["-", "–", "—", "−"])
def test_traco_e_indisponivel(texto):
    assert interpretar_preco(texto) == (TipoPreco.INDISPONIVEL, None, True)


@pytest.mark.parametrize("texto", ["sob consulta", "Sob Consulta", "A consultar", "consulte."])
def test_sob_consulta(texto):
    assert interpretar_preco(texto) == (TipoPreco.SOB_CONSULTA, None, True)


@pytest.mark.parametrize("texto", ["", "   ", "*"])
def test_vazio_e_ausencia_nunca_zero(texto):
    assert interpretar_preco(texto) == (TipoPreco.SEM_VALOR_INFORMADO, None, True)


@pytest.mark.parametrize("texto", ["2.35", "12,345", "1.23.456", "abc", "R$", "-10", "10 20"])
def test_formato_incerto_nao_e_adivinhado(texto):
    assert interpretar_preco(texto) == (TipoPreco.SEM_VALOR_INFORMADO, None, False)


def test_datas():
    assert extrair_datas("válida a partir de 04/01/2027") == [date(2027, 1, 4)]
    assert extrair_datas("vigência: 4 de Janeiro de 2027") == [date(2027, 1, 4)]
    assert extrair_datas("de 01/02/2030 até 5 de março de 2030") == [
        date(2030, 2, 1),
        date(2030, 3, 5),
    ]
    assert extrair_datas("31/02/2027") == []
    assert extrair_datas("sem data") == []


# ------------------------------------------------ marcas de nota (m5-normalizacao-semantica-v2)

from priceflow.normalization import separar_marcas_de_nota  # noqa: E402


@pytest.mark.parametrize(
    ("texto", "limpo", "marcas"),
    [
        ("Acabamento X*", "Acabamento X", ("*",)),
        ("Acabamento X *", "Acabamento X", ("*",)),
        ("Tecido Y**", "Tecido Y", ("*", "*")),
        ("Tecido Y†", "Tecido Y", ("†",)),
        ("Tecido Y¹", "Tecido Y", ("¹",)),
        ("Grade 2", "Grade 2", ()),  # número comum não é marca
        ("Linho (1)", "Linho (1)", ()),
        ("Cor *clara", "Cor *clara", ()),  # só marca no fim
        ("*", "*", ()),  # atributo só de marca não é esvaziado
    ],
)
def test_marca_de_nota_sai_do_atributo_sem_alterar_o_resto(texto, limpo, marcas):
    assert separar_marcas_de_nota(texto) == (limpo, marcas)
