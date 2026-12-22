"""Verifica a biblioteca de PDF instalada. Ainda não testa código do PriceFlow."""

from io import BytesIO

from pypdf import PdfReader, PdfWriter

from tests.fixtures.pdf_sintetico import gerar_pdf_misto


def test_distingue_pagina_textual_de_digitalizada(tmp_path):
    textual, imagem = PdfReader(gerar_pdf_misto(tmp_path / "misto.pdf")).pages
    assert "ZZ-2" in textual.extract_text()
    assert imagem.extract_text().strip() == ""
    assert len(imagem.images) == 1


def test_separa_um_bloco_preservando_o_conteudo(tmp_path):
    original = PdfReader(gerar_pdf_misto(tmp_path / "misto.pdf"))
    saida = BytesIO()
    escritor = PdfWriter()
    escritor.add_page(original.pages[1])
    escritor.write(saida)

    bloco = PdfReader(saida)
    assert len(bloco.pages) == 1
    assert len(bloco.pages[0].images) == 1
