"""Gera PDFs sintéticos em tempo de teste. Dados inventados, sem relação com o case."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def gerar_pdf_misto(destino: Path) -> Path:
    """Página 1 com texto; página 2 só com a imagem de um texto (simula digitalização)."""
    imagem = Image.new("RGB", (400, 100), "white")
    ImageDraw.Draw(imagem).text((20, 40), "Item ZZ-1  Valor R$ 10", fill="black")

    pdf = Canvas(str(destino))
    pdf.drawString(72, 720, "Item ZZ-2  Valor R$ 20")
    pdf.showPage()
    pdf.drawImage(ImageReader(imagem), 72, 600, width=400, height=100)
    pdf.showPage()
    pdf.save()
    return destino


def gerar_pdf_tabela(destino: Path) -> Path:
    """Tabela inventada: valor riscado na página 1 e item só-imagem na página 2."""
    pdf = Canvas(str(destino))
    pdf.drawString(72, 760, "Fornecedor Imaginario - Tabela de teste - valores em R$")
    pdf.drawString(72, 720, "Codigo   Produto            Valor")
    pdf.drawString(72, 700, "ZZ-10    Aparador Teste     1.234")
    pdf.drawString(72, 680, "ZZ-11    Cabideiro Teste")
    pdf.drawString(230, 680, "500")
    pdf.line(228, 684, 250, 684)  # traço sobre o valor antigo
    pdf.drawString(270, 680, "450")
    pdf.showPage()

    imagem = Image.new("RGB", (1200, 300), "white")
    desenho = ImageDraw.Draw(imagem)
    fonte = ImageFont.load_default(size=40)
    desenho.text((40, 60), "Codigo      Produto            Valor", fill="black", font=fonte)
    desenho.text((40, 150), "YY-20       Banqueta Teste     2.750", fill="black", font=fonte)
    pdf.drawImage(ImageReader(imagem), 72, 560, width=450, height=112)
    pdf.showPage()
    pdf.save()
    return destino


def gerar_pdf_m4(destino: Path) -> Path:
    """Três páginas inventadas: tabela por colunas, notas e uma página só imagem."""
    pdf = Canvas(str(destino))
    linhas1 = [
        "Fornecedor Imaginario - Tabela no 5 - vigencia a partir de 04/01/2030",
        "Valores em R$ por unidade",
        "Codigo Produto Config Grade 1 Grade 2 Grade 3",
        "AA-1 Sofa Alfa",
        "2 lugares 1.000,00 1.100,00 1.200,00",
        "BB-2 Mesa Beta",
        "unica 2.000,00 2.100,00 2.200,00",
        "CC-3 Banqueta Gama",
        "unica 1.650,00 1.390,00",
    ]
    for n, linha in enumerate(linhas1):
        pdf.drawString(72, 760 - 20 * n, linha)
    pdf.showPage()
    linhas2 = [
        "Notas e correcoes",
        "AA-1 Grade 3: onde se le 1.200,00 leia R$ 1.250,00",
        "CC-3: preco promocional R$ 1.390,00 valido para pedidos ate 31/01/2030",
        "BB-2 Grade 1: sai de linha em 31/03/2030. Pedidos aceitos ate essa data.",
    ]
    for n, linha in enumerate(linhas2):
        pdf.drawString(72, 760 - 20 * n, linha)
    pdf.showPage()
    imagem = Image.new("RGB", (1200, 200), "white")
    ImageDraw.Draw(imagem).text(
        (40, 60), "DD-4  Aparador Delta  750,00", fill="black", font=ImageFont.load_default(size=40)
    )
    pdf.drawImage(ImageReader(imagem), 72, 600, width=450, height=75)
    pdf.showPage()
    pdf.save()
    return destino
