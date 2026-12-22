"""Formatação, HTML seguro e imagem da página (M6). Nada de rede, nada do case."""

import hashlib
from decimal import Decimal
from pathlib import Path

import pytest

from priceflow.ui import tema
from priceflow.ui.formatos import (
    formatar_dinheiro,
    formatar_percentual,
    formatar_segundos,
    formatar_usd,
    intervalo,
)
from priceflow.ui.render import ErroDeRenderizacao, renderizar_pagina

DEMO = Path(__file__).resolve().parents[2] / "demo"
PDF_TEXTUAL = next((DEMO / "13137b7c94bb").glob("*.pdf"))
PDF_IMAGEM = next((DEMO / "c6be0404a048").glob("*.pdf"))


def test_ausencia_nunca_vira_zero():  # R12, R13
    assert formatar_dinheiro(None) == "—"
    assert formatar_usd(None) == "não medido" and formatar_segundos(None) == "não medido"
    assert formatar_percentual(0, 0) == "—"


def test_formatacao_pt_br():
    assert formatar_dinheiro(Decimal("1234567.5")) == "R$ 1.234.567,50"
    assert formatar_dinheiro(Decimal("10"), "USD") == "USD 10,00"
    assert formatar_usd(Decimal("0.062224")) == "US$ 0,0622" and formatar_usd(Decimal("12.5")) == "US$ 12,50"
    assert formatar_segundos(21.35) == "21,4 s" and formatar_segundos(125) == "2 min 05 s"
    assert intervalo(None, None) == "—"


def test_html_com_conteudo_do_pdf_e_escapado():
    ataque = '<img src=x onerror="alert(1)"><script>x</script>'
    for html in (
        tema.chip(ataque), tema.cartao(ataque, ataque, ataque), tema.trecho(ataque),
        tema.pares({ataque: ataque}), tema.faixa(ataque),
        tema.bloco_de_alerta(ataque, ataque, "critico", ataque, True),
    ):  # fmt: skip
        assert "<script>" not in html and "<img" not in html and "&lt;" in html


def test_tom_desconhecido_cai_no_neutro():
    assert "pf-neutro" in tema.chip("x", "tom-inventado")


def test_pagina_e_renderizada_com_marca_no_trecho_e_sem_alterar_o_pdf():
    antes = hashlib.sha256(PDF_TEXTUAL.read_bytes()).hexdigest()
    sem = renderizar_pagina(PDF_TEXTUAL.read_bytes(), 1)
    com = renderizar_pagina(PDF_TEXTUAL.read_bytes(), 1, ("5.250,00",))
    assert sem.png.startswith(b"\x89PNG") and sem.marcas == 0 and sem.aviso is None
    assert com.marcas == 1 and com.png != sem.png and com.aviso is None
    assert hashlib.sha256(PDF_TEXTUAL.read_bytes()).hexdigest() == antes


def test_trecho_nao_localizado_e_pagina_digitalizada_avisam_sem_marcar():
    nao = renderizar_pagina(PDF_TEXTUAL.read_bytes(), 1, ("texto que nao existe",))
    assert nao.marcas == 0 and "não foi localizado" in nao.aviso
    imagem = renderizar_pagina(PDF_IMAGEM.read_bytes(), 1, ("1.000,00",))
    assert imagem.marcas == 0 and "sem camada de texto" in imagem.aviso


def test_pagina_inexistente_e_arquivo_invalido():
    with pytest.raises(ErroDeRenderizacao, match="não existe"):
        renderizar_pagina(PDF_TEXTUAL.read_bytes(), 99)
    with pytest.raises(ErroDeRenderizacao):
        renderizar_pagina(b"nao e pdf", 1)
