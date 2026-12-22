"""Gera os PDFs sintéticos e os gabaritos por construção.

Uso: python -m evaluation.sinteticos.gerar
Saída: evaluation/sinteticos/pdf/*.pdf (ignorados pelo Git), evaluation/sinteticos/esperado/*.json
e evaluation/sinteticos/manifesto.json. Determinístico (semente fixa). Requer reportlab e pillow
(requirements-dev.txt). Não chama API.
"""

from __future__ import annotations

import hashlib
import io
import json
import random
import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from evaluation.sinteticos.definicoes import Documento, documentos, registros_esperados

PASTA = Path(__file__).resolve().parent
LARGURA, ALTURA = A4


def _data(d) -> str:
    return d.strftime("%d/%m/%Y")


# ---------------------------------------------------------------- S1: tabela textual


def _s1(d: Documento, destino: Path) -> None:
    pdf = Canvas(str(destino), pagesize=A4, invariant=1)
    colunas = list(d.linhas[0].opcao)
    xs = (50, 110, 250, 340, 410, 480)

    def cabecalho(pagina: int, y: float) -> float:
        pdf.setFont("Helvetica-Bold", 9)
        for x, t in zip(xs, ("Código", "Produto", "Medidas (cm)", *colunas), strict=False):
            pdf.drawString(x, y, t)
        pdf.setFont("Helvetica", 9)
        return y - 16

    # página 1: cabeçalho e condições
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(50, 800, f"{d.fornecedor} — Lista de preços nº {d.tabela}")
    pdf.setFont("Helvetica", 9)
    textos = [
        f"Vigência a partir de {_data(d.vigencia_inicio)}. Valores em reais (R$), por unidade, IPI incluso nos preços.",
        "Pagamento: 50% de sinal e 50% na entrega. Desconto de 5% para pagamento à vista.",
        "Prazo de entrega: 30 dias corridos. Frete por conta do cliente.",
    ]
    for n, t in enumerate(textos):
        pdf.drawString(50, 780 - 14 * n, t)
    y = cabecalho(1, 700)
    for l in (x for x in d.linhas if x.pagina == 1):
        y = _linha_s1(pdf, l, xs, y)
    pdf.showPage()
    # página 2: continuação
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(50, 800, "Rack Tulipa e Cômoda Brumário (continuação)")
    y = cabecalho(2, 770)
    for l in (x for x in d.linhas if x.pagina == 2):
        y = _linha_s1(pdf, l, xs, y)
    pdf.showPage()
    # página 3: notas
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(50, 800, "Notas e correções")
    pdf.setFont("Helvetica", 9)
    for n, (_, t) in enumerate(d.notas):
        pdf.drawString(50, 775 - 16 * n, t)
    pdf.showPage()
    pdf.save()


def _linha_s1(pdf: Canvas, l, xs, y: float) -> float:
    pdf.drawString(xs[0], y, l.codigo)
    if l.produto_impresso:
        pdf.drawString(xs[1], y, l.produto + (f" {l.configuracao}" if l.configuracao else ""))
    elif l.configuracao:
        pdf.drawString(xs[1], y, l.configuracao)
    pdf.drawString(xs[2], y, l.medidas_cm or "")
    for x, valor in zip(xs[3:], l.opcao.values(), strict=False):
        pdf.drawString(x, y, valor)
    return y - 16


# ---------------------------------------------------------------- S2: cartões em blocos


def _cartao(pdf: Canvas, x: float, y: float, titulo: str, l_itens, nota_marca: dict[str, str]) -> float:
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(x, y, titulo)
    y -= 15
    for l in l_itens:
        pdf.setFont("Helvetica", 8)
        info = f"{l.codigo}  ·  {l.medidas_cm}" if l.medidas_cm else l.codigo
        pdf.drawString(x, y, info)
        y -= 12
        for opcao, valor in l.opcao.items():
            marca = nota_marca.get(f"{l.codigo}|{opcao}", "")
            pdf.drawString(x, y, f"{opcao}{marca} " + ". " * 12)
            pdf.drawRightString(x + 230, y, valor)
            y -= 12
        y -= 6
    return y - 10


def _s2(d: Documento, destino: Path) -> None:
    pdf = Canvas(str(destino), pagesize=A4, invariant=1)
    marcas = {"ORV-30|Pátina cinza": "*"}
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(50, 800, f"{d.fornecedor} — Tabela {d.tabela}")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(50, 783, f"Tabela válida de {_data(d.vigencia_inicio)} a {_data(d.vigencia_fim_tabela)}. Valores em R$ por unidade.")
    pdf.drawString(50, 770, "IPI incluso nos preços. Frete CIF. Prazo de produção: 30 dias úteis.")
    por_codigo = {l.codigo: l for l in d.linhas}
    # página 1: coluna esquerda e direita
    _cartao(pdf, 50, 730, "Banco Orvalho", [por_codigo["ORV-30"]], marcas)
    y = _cartao(pdf, 310, 730, "Console Cerrado", [por_codigo["CER-90"]], marcas)
    _cartao(pdf, 310, y - 10, "Mesa de jantar Cerrado", [por_codigo["CER-200"]], marcas)
    pdf.showPage()
    # página 2
    pdf.setFont("Helvetica", 9)
    pdf.drawString(50, 800, f"{d.fornecedor} — Tabela {d.tabela} (continuação)")
    _cartao(pdf, 50, 770, "Mesa de jantar Cerrado (continuação)", [por_codigo["CER-220"]], marcas)
    _cartao(pdf, 310, 770, "Luminária Pétala", [por_codigo["PET-01"]], marcas)
    pdf.setFont("Helvetica", 8)
    for n, (_, t) in enumerate(d.notas):
        pdf.drawString(50, 300 - 14 * n, t)
    pdf.showPage()
    pdf.save()


# ---------------------------------------------------------------- S3: digitalizado


def _fonte(tamanho: int) -> ImageFont.ImageFont:
    return ImageFont.load_default(size=tamanho)


def _pagina_s3(d: Documento, numero: int, semente: int) -> Image.Image:
    rnd = random.Random(semente)
    img = Image.new("L", (1240, 1754), 245)
    desenho = ImageDraw.Draw(img)
    f, fb = _fonte(28), _fonte(34)
    colunas = list(d.linhas[0].opcao)
    desenho.text((80, 90), f"{d.fornecedor} - Tabela {d.tabela}", fill=20, font=fb)
    if numero == 1:
        desenho.text((80, 150), f"Valida de {_data(d.vigencia_inicio)} a {_data(d.vigencia_fim_tabela)}", fill=30, font=f)
    xs = (60, 200, 650, 840, 1030)
    y = 260
    for x, t in zip(xs, ("Codigo", "Produto", *colunas), strict=False):
        desenho.text((x, y), t, fill=15, font=fb)
    y += 70
    for l in (x for x in d.linhas if x.pagina == numero):
        desenho.text((xs[0], y), l.codigo, fill=25, font=f)
        if l.produto_impresso:
            desenho.text((xs[1], y), f"{l.produto} {l.medidas_cm or ''}".strip(), fill=25, font=f)
        else:
            desenho.text((xs[1], y), f"{l.medidas_cm or ''}", fill=25, font=f)
        for x, v in zip(xs[2:], l.opcao.values(), strict=False):
            desenho.text((x, y), v.replace("—", "-"), fill=25, font=f)
        y += 70
    if numero == 2:
        y_nota = 1500
        for _, t in d.notas:
            for parte in textwrap.wrap(t, 62):
                desenho.text((80, y_nota), parte, fill=30, font=_fonte(26))
                y_nota += 36
    # ruído, rotação leve, desfoque e compressão: simula digitalização
    pixels = img.load()
    for _ in range(20000):
        px, py = rnd.randrange(img.width), rnd.randrange(img.height)
        pixels[px, py] = rnd.randrange(120, 250)
    img = img.rotate(rnd.uniform(-1.4, 1.4), resample=Image.BICUBIC, fillcolor=240)
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=62)
    return Image.open(io.BytesIO(buf.getvalue()))


def _s3(d: Documento, destino: Path) -> None:
    pdf = Canvas(str(destino), pagesize=A4, invariant=1)
    for n in range(1, d.paginas + 1):
        pdf.drawImage(ImageReader(_pagina_s3(d, n, semente=7 + n)), 0, 0, width=LARGURA, height=ALTURA)
        pdf.showPage()
    pdf.save()


RENDERIZADORES = {"S1": _s1, "S2": _s2, "S3": _s3}


# ---------------------------------------------------------------- gabarito por construção


def gabarito_de(d: Documento, sha256: str) -> dict[str, Any]:
    regs = registros_esperados(d)
    return {
        "metadados": {
            "schema_version": "1.0",
            "descricao": "Gabarito sintético POR CONSTRUÇÃO: escrito junto com o documento a partir dos dados "
            "inventados, nunca de saída de modelo ou do pipeline.",
            "arquivo": d.arquivo, "sha256": sha256, "fornecedor": d.fornecedor, "tabela": d.tabela,
            "vigencia_inicio": d.vigencia_inicio.isoformat(), "moeda": "BRL",
            "referencia_preco": d.vigencia_inicio.isoformat(), "paginas": d.paginas,
            "pagina_digitalizada": list(d.digitalizadas), "layout": d.layout,
            "descricao_do_layout": d.descricao_layout,
        },
        "contagens_esperadas": {
            "familias": len({r["produto"] for r in regs}), "codigos": len({r["codigo"] for r in regs}),
            "combinacoes": len(regs),
            "precos_numericos": sum(r["preco_impresso_centavos"] is not None for r in regs),
            "sob_consulta": sum(r["tipo_preco"] == "sob_consulta" for r in regs),
            "indisponiveis": sum(r["tipo_preco"] == "indisponivel" for r in regs),
            "combinacoes_por_pagina": {
                str(p): sum(r["pagina_origem"] == p for r in regs) for p in sorted({r["pagina_origem"] for r in regs})
            },
        },
        "condicoes_comerciais": d.condicoes,
        "registros": regs,
        "vigencias_especiais": [
            {"id": p["id"], "preco_centavos": p["preco"], "inicio": p["inicio"].isoformat(),
             "fim": p["fim"].isoformat() if p["fim"] else None, "tipo": p["tipo"], "pagina": p["pagina"]}
            for p in d.periodos
        ],
    }


def gerar_tudo(raiz: Path = PASTA) -> dict[str, Any]:
    (raiz / "pdf").mkdir(parents=True, exist_ok=True)
    (raiz / "esperado").mkdir(exist_ok=True)
    manifesto: dict[str, Any] = {"documentos": []}
    from priceflow.config import Configuracao
    from priceflow.ingestion import ingerir_pdf

    for d in documentos():
        caminho = raiz / "pdf" / d.arquivo
        RENDERIZADORES[d.id](d, caminho)
        sha = hashlib.sha256(caminho.read_bytes()).hexdigest()
        esperado = gabarito_de(d, sha)
        (raiz / "esperado" / f"{d.id}.json").write_text(json.dumps(esperado, ensure_ascii=False, indent=2), encoding="utf-8")
        ing = ingerir_pdf(caminho, Configuracao(_env_file=None))
        manifesto["documentos"].append(
            {
                "id": d.id, "arquivo": d.arquivo, "layout": d.layout, "sha256": sha, "paginas": d.paginas,
                "combinacoes_esperadas": esperado["contagens_esperadas"]["combinacoes"],
                "tipos_de_pagina_na_ingestao_local": {str(p.numero): p.tipo.value for p in ing.paginas},
                "caracteres_de_texto_por_pagina": {str(p.numero): len(p.texto) for p in ing.paginas},
                "excecoes_planejadas": sorted(
                    {a for ex in d.excecoes.values() for a in ex.get("alertas", [])}
                ),
                "descricao_do_layout": d.descricao_layout,
            }
        )
    (raiz / "manifesto.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifesto


if __name__ == "__main__":
    m = gerar_tudo()
    for doc in m["documentos"]:
        print(doc["id"], doc["arquivo"], doc["combinacoes_esperadas"], doc["tipos_de_pagina_na_ingestao_local"])
