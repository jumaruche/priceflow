"""Apoio dos testes da interface (AppTest): navegação, leitura do texto visível e decisões de teste.

Sem navegador, sem rede, sem chave de API. A pessoa que decide é sempre fictícia.
"""

import re

from streamlit.testing.v1 import AppTest

from priceflow.ui import servico as sv

PESSOA = "Pessoa Fictícia de Teste"
S1, S2, S3 = "13137b7c94bb", "da10d695a07f", "c6be0404a048"
_TEXTOS = {"markdown", "title", "caption", "error", "warning", "info", "success", "header", "subheader"}
CODIGO_TECNICO = re.compile(r"\b[A-Z]{3,}(?:_[A-Z]{2,})+\b")


def texto_visivel(at: AppTest, *, com_recolhidos: bool = False) -> str:
    """Texto e rótulos de botão da tela, SEM o conteúdo das seções recolhidas (a menos que se peça)."""
    saida: list[str] = []

    def percorrer(bloco) -> None:
        for filho in bloco.children.values():
            if getattr(filho, "type", None) == "expander" and not com_recolhidos:
                continue
            if hasattr(filho, "children"):
                percorrer(filho)
            elif filho.type in _TEXTOS:
                saida.append(str(filho.value))
            elif filho.type == "button":
                saida.append(filho.label)

    percorrer(at.main)
    return " ".join(saida)


def botao(at: AppTest, rotulo: str):
    return next(b for b in at.button if b.label == rotulo)


def tem_botao(at: AppTest, rotulo: str) -> bool:
    return any(b.label == rotulo for b in at.button)


def escolher_exemplo(at: AppTest, hash12: str) -> AppTest:
    """Escolhe o exemplo (S1, S2 ou S3) e clica em "Processar tabela"."""
    rotulo = {S1: "S1", S2: "S2", S3: "S3"}[hash12]
    radio = at.radio(key="exemplo")
    radio.set_value(next(o for o in radio.options if f"S{rotulo[1]}:" in o)).run()
    botao(at, "Processar tabela").click().run()
    assert not at.exception
    return at


def informar_nome(at: AppTest, nome: str = PESSOA) -> AppTest:
    return at.text_input(key="campo_nome").set_value(nome).run()


def item_atual(at: AppTest) -> str:
    """Produto e variação do item em tela (primeiro cartão de item)."""
    for m in at.markdown:
        if 'class="pf-item"' in str(m.value):
            return re.sub(r"<[^>]+>", "|", str(m.value))
    raise AssertionError("nenhum item em conferência na tela")


def aprovar_tudo_pelo_servico(sessao: sv.Sessao, nome: str = PESSOA) -> sv.Sessao:
    """Atalho de teste: decide todos os registros pela camada de serviço (mesmas proteções da tela)."""
    for r in sessao.lote.registros:
        sessao = sv.decidir(
            sessao, "aprovar", r.id_registro, nome, "conferido (teste)",
            fonte="confirmação fictícia do fornecedor", conferiu_evidencia=True,
        )
    return sessao
