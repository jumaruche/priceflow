import pytest
from pypdf import PdfReader, PdfWriter

from priceflow.config import Configuracao
from priceflow.ingestion import ErroIngestao, dividir_em_blocos, ingerir_pdf
from priceflow.schemas import TipoPagina
from tests.fixtures.pdf_sintetico import gerar_pdf_misto


def test_ingere_e_classifica_as_paginas(tmp_path):
    caminho = gerar_pdf_misto(tmp_path / "a.pdf")
    documento = ingerir_pdf(caminho, Configuracao())
    assert [p.tipo for p in documento.paginas] == [TipoPagina.TEXTUAL, TipoPagina.IMAGEM]
    assert "ZZ-2" in documento.paginas[0].texto
    assert len(documento.arquivo_id) == 64
    assert documento.conteudo == caminho.read_bytes()


def test_mesmo_conteudo_mesmo_hash(tmp_path):
    a = ingerir_pdf(gerar_pdf_misto(tmp_path / "a.pdf"), Configuracao())
    (tmp_path / "b.pdf").write_bytes(a.conteudo)
    assert ingerir_pdf(tmp_path / "b.pdf", Configuracao()).arquivo_id == a.arquivo_id


@pytest.mark.parametrize(
    ("conteudo", "trecho"),
    [(b"nao e pdf", "assinatura"), (b"%PDF-1.4 lixo sem estrutura", "inválido")],
)
def test_recusa_arquivo_invalido(tmp_path, conteudo, trecho):
    caminho = tmp_path / "x.pdf"
    caminho.write_bytes(conteudo)
    with pytest.raises(ErroIngestao, match=trecho):
        ingerir_pdf(caminho, Configuracao())


def test_recusa_ausente_grande_e_protegido(tmp_path):
    with pytest.raises(ErroIngestao, match="não encontrado"):
        ingerir_pdf(tmp_path / "nao_existe.pdf", Configuracao())

    grande = tmp_path / "grande.pdf"
    grande.write_bytes(b"%PDF-" + b"0" * (2 * 1024 * 1024))
    with pytest.raises(ErroIngestao, match="maior"):
        ingerir_pdf(grande, Configuracao(max_pdf_mb=1))

    escritor = PdfWriter(clone_from=PdfReader(gerar_pdf_misto(tmp_path / "o.pdf")))
    escritor.encrypt("senha", algorithm="RC4-128")
    with (tmp_path / "protegido.pdf").open("wb") as saida:
        escritor.write(saida)
    with pytest.raises(ErroIngestao, match="senha"):
        ingerir_pdf(tmp_path / "protegido.pdf", Configuracao())


def test_limite_de_paginas(tmp_path):
    caminho = gerar_pdf_misto(tmp_path / "a.pdf")
    with pytest.raises(ErroIngestao, match="páginas"):
        ingerir_pdf(caminho, Configuracao(max_paginas=1))


def test_estrategia_documento_envia_o_arquivo_original(tmp_path):
    documento = ingerir_pdf(gerar_pdf_misto(tmp_path / "a.pdf"), Configuracao())
    (bloco,) = dividir_em_blocos(documento, Configuracao(estrategia_extracao="documento"))
    assert (bloco.pagina_inicial, bloco.pagina_final) == (1, 2)
    assert bloco.pdf == documento.conteudo


def test_estrategia_blocos_divide_sem_perder_paginas(tmp_path):
    from io import BytesIO

    documento = ingerir_pdf(gerar_pdf_misto(tmp_path / "a.pdf"), Configuracao())
    blocos = dividir_em_blocos(documento, Configuracao(estrategia_extracao="blocos"))
    assert [(b.pagina_inicial, b.pagina_final) for b in blocos] == [(1, 1), (2, 2)]
    segundo = PdfReader(BytesIO(blocos[1].pdf))
    assert len(segundo.pages) == 1 and len(segundo.pages[0].images) == 1
