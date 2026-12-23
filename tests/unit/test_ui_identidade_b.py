"""Identidade visual B (aprovada): sugestão junto de cada erro, prévia da planilha, fonte própria e contraste.

Sem navegador e sem API. Dados inventados.
"""

import re
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook

from priceflow.ui import linguagem, tema
from priceflow.ui import servico as sv

RAIZ = Path(__file__).resolve().parents[2]


def test_todo_erro_sinalizado_tem_o_que_fazer_em_linguagem_simples():
    padrao = re.compile(r"\b[A-Z]{3,}_[A-Z_]{3,}\b")
    for codigo in (*linguagem._MENSAGENS, "CODIGO_NOVO_SEM_TRADUCAO"):
        m = linguagem.mensagem_do_alerta(codigo)
        assert m.titulo and m.sugestao, codigo
        assert not padrao.search(m.titulo + m.detalhe + m.sugestao), codigo


def test_sugestao_respeita_o_que_a_tela_permite():
    # vigência não é campo editável na tela: a sugestão não manda "corrigir" a data
    datas = linguagem.sugestao_do_alerta("VIGENCIA_DIVERGENTE")
    assert "rejeite" in datas.lower() and "não são editadas" in datas
    # preço: pode corrigir; classificação ambígua: confirmar, corrigir ou confirmar junto
    assert "Corrigir" in linguagem.sugestao_do_alerta("PRECO_ATIPICO")
    assert "juntos" in linguagem.sugestao_do_alerta("CLASSIFICACAO_DE_VARIACAO_AMBIGUA")
    # sugestão é apoio: nunca decide por ninguém
    assert "aprovado automaticamente" not in linguagem.SUGESTAO_GERAL.lower()
    # exige fonte: a sugestão não oferece confirmar sem fonte
    assert "Sem ela" in linguagem.SUGESTAO_DA_FONTE


def test_motivo_mostra_erro_motivo_e_sugestao_e_escapa_texto_do_pdf():
    html = tema.motivo("Preço <script>x</script>", "valor & detalhe", sugestao="Use Corrigir <b>já</b>")
    assert "<script>" not in html and "<b>já</b>" not in html
    assert "&lt;script&gt;" in html and "O que fazer:" in html and "valor &amp; detalhe" in html
    assert "O que fazer" not in tema.motivo("Só título", "")


def test_resumo_da_exportacao_escapa_rotulos_e_mantem_numeros():
    html = tema.resumo_da_exportacao((("Itens <i>", 3), ("Sem decisão", 0)), tema.chip("PUBLICAÇÃO PARCIAL", "atencao"), "texto pronto")
    assert ">3<" in html and ">0<" in html and "&lt;i&gt;" in html and "PUBLICAÇÃO PARCIAL" in html


def _planilha(tmp_path, linhas):
    livro = Workbook()
    aba = livro.active
    aba.title = "Precos"
    aba.append(["Produto", "Variação", "Preço"])
    for linha in linhas:
        aba.append(linha)
    destino = tmp_path / "p.xlsx"
    livro.save(destino)
    return destino


def test_previa_da_planilha_formata_dinheiro_exato_e_nunca_zera_ausencia(tmp_path):  # R12, R13
    arquivo = _planilha(tmp_path, [["Mesa Inventada", "Carvalho", Decimal("1234.50")], ["Cadeira Inventada", None, None], ["Banco", "A", 10]])
    linhas, total = sv.previa_da_planilha(arquivo, limite=2)
    assert total == 3 and len(linhas) == 2
    assert linhas[0] == ("Mesa Inventada", "Carvalho", "R$ 1.234,50")
    assert linhas[1] == ("Cadeira Inventada", "—", "—")  # ausência continua ausência, nunca R$ 0,00
    assert all("0,00" not in preco for _p, _v, preco in linhas)


def test_previa_da_planilha_vazia(tmp_path):
    assert sv.previa_da_planilha(_planilha(tmp_path, []), 8) == ([], 0)
    html = tema.previa_da_planilha("x.xlsx", [], "rodapé")
    assert "ainda não tem linhas" in html


def test_fonte_propria_servida_pelo_app_sem_servico_externo():
    fonte = RAIZ / "static" / "PlusJakartaSans-latin.woff2"
    assert fonte.is_file() and fonte.read_bytes()[:4] == b"wOF2"
    assert "app/static/PlusJakartaSans-latin.woff2" in tema._CSS
    config = (RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert "enableStaticServing = true" in config
    assert "fonts.googleapis.com" not in tema._CSS and "fonts.gstatic.com" not in tema._CSS


def _luminancia(cor: str) -> float:
    canais = [int(cor[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contraste(a: str, b: str) -> float:
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize(
    ("texto", "fundo"),
    [
        ("#FFFFFF", "#3A2E8F"),  # texto no cartão violeta
        ("#FFFFFF", "#C93A26"),  # botão principal
        ("#1F1B3A", "#FFF8F0"),  # texto no quadro creme
        ("#5A5675", "#FFF8F0"),  # texto de apoio
        ("#14604A", "#D9F2E6"),  # selo menta
        ("#7A4B00", "#FFEDB3"),  # selo manteiga
        ("#3A2E8F", "#E8E2FB"),  # selo lilás
        ("#9B2C1A", "#FFE0D8"),  # selo rosado
        ("#3F3B58", "#FFEDB3"),  # detalhe do erro
        ("#5A5675", "#E9E3EE"),  # botão desativado
    ],
)
def test_pares_de_cor_da_paleta_tem_contraste_de_texto(texto, fundo):
    assert _contraste(texto, fundo) >= 4.5
    for cor in (texto, fundo):
        assert cor.lstrip("#").upper() in tema._CSS.upper() or cor == "#FFFFFF" or cor.upper() == "#3F3B58"
