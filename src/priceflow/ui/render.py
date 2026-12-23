"""Imagem de uma página do PDF, com o trecho de evidência marcado quando for localizado.

Único módulo que importa pypdfium2 (BSD-3-Clause/Apache-2.0). O PDF original só é lido: a
imagem é gerada em memória. A marca é uma ajuda visual feita pela busca de texto do PDF; ela
não verifica nada e não substitui a conferência da pessoa. Em página sem camada de texto
(digitalizada) não há marca, e a tela avisa.
"""

import threading
from dataclasses import dataclass
from io import BytesIO

import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageDraw

_TRAVA = threading.Lock()  # o pdfium não é seguro entre threads
MAX_MARCAS = 6


@dataclass(frozen=True)
class PaginaRenderizada:
    png: bytes
    largura: int
    altura: int
    marcas: int  # quantos trechos foram marcados
    aviso: str | None = None


class ErroDeRenderizacao(Exception):
    pass


def _retangulos(textpage, inicio: int, quantidade: int) -> list[tuple[float, float, float, float]]:
    """Une as caixas dos caracteres do trecho em um retângulo por linha (coordenadas do PDF)."""
    linhas: list[list[float]] = []
    for indice in range(inicio, inicio + quantidade):
        esquerda, baixo, direita, topo = textpage.get_charbox(indice)
        if direita <= esquerda or topo <= baixo:
            continue
        centro = (baixo + topo) / 2
        if linhas and linhas[-1][1] <= centro <= linhas[-1][3] and esquerda >= linhas[-1][0] - 1:
            linhas[-1][2] = max(linhas[-1][2], direita)
            linhas[-1][1] = min(linhas[-1][1], baixo)
            linhas[-1][3] = max(linhas[-1][3], topo)
        else:
            linhas.append([esquerda, baixo, direita, topo])
    return [tuple(r) for r in linhas]


def _sem_margem_em_branco(imagem: Image.Image, folga: int = 28) -> Image.Image:
    """Recorta o branco ao redor do conteúdo para que o texto fique legível na tela. Só visual."""
    caixa = ImageChops.difference(imagem, Image.new("RGB", imagem.size, (255, 255, 255))).getbbox()
    if caixa is None:
        return imagem
    esq, topo, dir_, base = caixa
    return imagem.crop((max(esq - folga, 0), max(topo - folga, 0), min(dir_ + folga, imagem.width), min(base + folga, imagem.height)))


def renderizar_pagina(
    conteudo: bytes, pagina: int, trechos: tuple[str, ...] = (), escala: float = 2.0
) -> PaginaRenderizada:  # fmt: skip
    """Renderiza a página (1 = primeira). `trechos` são procurados no texto e marcados."""
    with _TRAVA:
        try:
            pdf = pdfium.PdfDocument(conteudo)
        except Exception as erro:  # noqa: BLE001 - arquivo ilegível para o pdfium
            raise ErroDeRenderizacao(f"não foi possível abrir o PDF: {erro}") from erro
        try:
            if not 1 <= pagina <= len(pdf):
                raise ErroDeRenderizacao(f"a página {pagina} não existe (o PDF tem {len(pdf)})")
            pg = pdf[pagina - 1]
            imagem: Image.Image = pg.render(scale=escala).to_pil().convert("RGB")
            altura_pdf = pg.get_height()
            marcas, aviso = 0, None
            alvo = [t.strip() for t in trechos if t and t.strip()]
            if alvo:
                texto = pg.get_textpage()
                if not texto.get_text_range().strip():
                    aviso = "Página sem camada de texto: a marca do trecho não é possível; confira visualmente."
                else:
                    camada = Image.new("RGBA", imagem.size, (0, 0, 0, 0))
                    desenho = ImageDraw.Draw(camada)
                    for trecho in alvo:
                        busca = texto.search(trecho)
                        while marcas < MAX_MARCAS and (achado := busca.get_next()):
                            for esq, bx, dir_, topo in _retangulos(texto, *achado):
                                desenho.rectangle(
                                    [esq * escala - 2, (altura_pdf - topo) * escala - 2,
                                     dir_ * escala + 2, (altura_pdf - bx) * escala + 2],
                                    fill=(255, 216, 77, 120), outline=(168, 120, 0, 255), width=2,
                                )  # fmt: skip
                            marcas += 1
                    imagem = Image.alpha_composite(imagem.convert("RGBA"), camada).convert("RGB")
                    if not marcas:
                        aviso = "O trecho indicado não foi localizado no texto desta página; confira visualmente."
            imagem = _sem_margem_em_branco(imagem)
            saida = BytesIO()
            imagem.save(saida, format="PNG")
            return PaginaRenderizada(saida.getvalue(), imagem.width, imagem.height, marcas, aviso)
        finally:
            pdf.close()
