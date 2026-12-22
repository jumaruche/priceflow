"""Ingestão: validar o arquivo, identificar as páginas e, se preciso, dividir em blocos.

Usa pypdf apenas para operações simples: assinatura, tamanho, senha, contagem, texto por
página e divisão. Interpretar layout, tabelas e imagens é papel do modelo, que recebe o PDF.
pypdf só é importado aqui, para que a biblioteca possa ser trocada.
"""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PyPdfError

from priceflow.config import Configuracao
from priceflow.schemas import TipoPagina


class ErroIngestao(Exception):
    """Arquivo recusado, com a razão em linguagem clara."""


@dataclass(frozen=True)
class PaginaIngerida:
    numero: int
    tipo: TipoPagina
    texto: str


@dataclass(frozen=True)
class DocumentoIngerido:
    arquivo_id: str
    nome_arquivo: str
    conteudo: bytes
    paginas: tuple[PaginaIngerida, ...]


@dataclass(frozen=True)
class BlocoDocumento:
    pagina_inicial: int
    pagina_final: int
    pdf: bytes


def _classificar(texto: str, tem_imagem: bool) -> TipoPagina:
    if not texto:
        return TipoPagina.IMAGEM  # inclui texto desenhado como vetor
    return TipoPagina.MISTA if tem_imagem else TipoPagina.TEXTUAL


def ingerir_pdf(caminho: Path, config: Configuracao) -> DocumentoIngerido:
    if not caminho.is_file():
        raise ErroIngestao(f"arquivo não encontrado: {caminho}")
    if caminho.stat().st_size > config.max_pdf_mb * 1024 * 1024:
        raise ErroIngestao(f"arquivo maior que {config.max_pdf_mb} MB")

    conteudo = caminho.read_bytes()
    if not conteudo.startswith(b"%PDF-"):
        raise ErroIngestao("o arquivo não tem assinatura de PDF")

    try:
        leitor = PdfReader(BytesIO(conteudo))
        if leitor.is_encrypted:
            raise ErroIngestao("PDF protegido por senha não é aceito")
        if not 1 <= len(leitor.pages) <= config.max_paginas:
            raise ErroIngestao(f"o PDF deve ter de 1 a {config.max_paginas} páginas")
        paginas = []
        for numero, pagina in enumerate(leitor.pages, start=1):
            texto = (pagina.extract_text() or "").strip()
            paginas.append(
                PaginaIngerida(numero, _classificar(texto, len(pagina.images) > 0), texto)
            )
    except PyPdfError as erro:
        raise ErroIngestao(f"PDF inválido ou corrompido: {erro}") from erro

    return DocumentoIngerido(
        arquivo_id=sha256(conteudo).hexdigest(),
        nome_arquivo=caminho.name,
        conteudo=conteudo,
        paginas=tuple(paginas),
    )


def dividir_em_blocos(
    documento: DocumentoIngerido, config: Configuracao
) -> tuple[BlocoDocumento, ...]:
    """Estratégia "documento": um bloco, com o arquivo original. "blocos": N páginas cada."""
    total = len(documento.paginas)
    if config.estrategia_extracao == "documento":
        return (BlocoDocumento(1, total, documento.conteudo),)

    leitor = PdfReader(BytesIO(documento.conteudo))
    blocos = []
    for inicio in range(0, total, config.paginas_por_bloco):
        fim = min(inicio + config.paginas_por_bloco, total)
        escritor = PdfWriter()
        for indice in range(inicio, fim):
            escritor.add_page(leitor.pages[indice])
        saida = BytesIO()
        escritor.write(saida)
        blocos.append(BlocoDocumento(inicio + 1, fim, saida.getvalue()))
    return tuple(blocos)
