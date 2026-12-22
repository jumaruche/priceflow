"""Identidade visual: neutra e corporativa (verde-oliva, branco, cinza e grafite).

Cores de estado são usadas com critério: verde para decidido/ok, âmbar para atenção, vermelho
só para crítico, azul-ardósia para informação. O conteúdo do PDF é dado não confiável: todo
texto dinâmico passa por `html.escape` antes de entrar em HTML.
"""

from html import escape

import streamlit as st

TONS = ("neutro", "ok", "atencao", "critico", "info", "oliva")

_CSS = """
<style>
:root {
  --oliva-700:#4F5B2A; --oliva-600:#5F6E32; --oliva-100:#E8ECD9; --oliva-50:#F3F5EA;
  --grafite-900:#23272B; --grafite-700:#3A4046; --cinza-600:#5E656B; --cinza-400:#9AA0A5;
  --cinza-200:#DADDD8; --cinza-100:#ECEEEA; --cinza-50:#F6F7F4;
}
html, body, [class*="css"] { color: var(--grafite-900); }
.block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1500px; }
h1 { font-size: 1.65rem !important; font-weight: 650 !important; letter-spacing: -0.01em; color: var(--grafite-900); }
h2 { font-size: 1.15rem !important; font-weight: 650 !important; color: var(--grafite-900); margin-top: 1.4rem; }
h3 { font-size: 0.95rem !important; font-weight: 650 !important; color: var(--grafite-700); text-transform: uppercase; letter-spacing: .04em; }
[data-testid="stSidebar"] { background: var(--cinza-50); border-right: 1px solid var(--cinza-200); }
[data-testid="stSidebar"] h1 { font-size: 1.25rem !important; margin-bottom: 0; }
.pf-lead { color: var(--cinza-600); font-size: 0.95rem; margin: -0.2rem 0 1.1rem 0; max-width: 62rem; }
.pf-chip { display:inline-block; padding: 2px 9px; border-radius: 999px; font-size: 0.74rem; font-weight: 600;
  letter-spacing: .01em; border: 1px solid transparent; white-space: nowrap; }
.pf-neutro { background: var(--cinza-100); color: var(--grafite-700); border-color: var(--cinza-200); }
.pf-ok { background: #E4EFE6; color: #2F6B3F; border-color: #C3DCC8; }
.pf-atencao { background: #FBF1DC; color: #7D5200; border-color: #EBD6A4; }
.pf-critico { background: #F8E3E0; color: #9C2F24; border-color: #EBBFB9; }
.pf-info { background: #E6EEF3; color: #39566B; border-color: #C5D5E0; }
.pf-oliva { background: var(--oliva-100); color: var(--oliva-700); border-color: #CBD3AE; }
.pf-cartao { border: 1px solid var(--cinza-200); border-radius: 8px; padding: 14px 16px; background: #fff; height: 100%; }
.pf-cartao .rotulo { font-size: 0.72rem; text-transform: uppercase; letter-spacing: .05em; color: var(--cinza-600); font-weight: 600; }
.pf-cartao .valor { font-size: 1.7rem; font-weight: 650; line-height: 1.25; color: var(--grafite-900); }
.pf-cartao .nota { font-size: 0.78rem; color: var(--cinza-600); margin-top: 2px; }
.pf-cartao.pequeno .valor { font-size: 1.1rem; overflow-wrap: anywhere; }
.pf-cartao.destaque { border-left: 4px solid var(--oliva-600); }
.pf-cartao.critico { border-left: 4px solid #9C2F24; }
.pf-cartao.atencao { border-left: 4px solid #B7791F; }
.pf-faixa { border: 1px solid var(--cinza-200); border-left: 4px solid var(--oliva-600); background: var(--oliva-50);
  padding: 10px 14px; border-radius: 6px; margin: 0 0 1rem 0; font-size: 0.9rem; }
.pf-faixa.atencao { border-left-color: #B7791F; background: #FDF7E8; }
.pf-faixa.critico { border-left-color: #9C2F24; background: #FBEDEB; }
.pf-faixa.info { border-left-color: #39566B; background: #EEF3F6; }
.pf-par { display:flex; gap:10px; padding: 5px 0; border-bottom: 1px solid var(--cinza-100); font-size: 0.88rem; }
.pf-par .k { flex: 0 0 38%; color: var(--cinza-600); }
.pf-par .v { flex: 1; color: var(--grafite-900); overflow-wrap: anywhere; }
.pf-alerta { border: 1px solid var(--cinza-200); border-radius: 6px; padding: 8px 12px; margin-bottom: 8px; font-size: 0.86rem; background:#fff; }
.pf-alerta .cod { font-family: ui-monospace, Consolas, monospace; font-size: 0.78rem; color: var(--grafite-700); margin-left: 6px; }
.pf-alerta .txt { margin-top: 4px; color: var(--grafite-700); overflow-wrap: anywhere; }
.pf-trecho { font-family: ui-monospace, Consolas, monospace; font-size: 0.82rem; background: var(--cinza-50);
  border: 1px solid var(--cinza-200); border-radius: 4px; padding: 6px 8px; overflow-wrap: anywhere; white-space: pre-wrap; }
.pf-marca { font-size: 0.78rem; color: var(--cinza-600); }
div[data-testid="stMetric"] { border: 1px solid var(--cinza-200); border-radius: 8px; padding: 10px 14px; background:#fff; }
[data-testid="stColumn"]:has(.pf-pdf-marker) { position: sticky; top: 3.2rem; align-self: flex-start; max-height: calc(100vh - 4rem); overflow-y: auto; }
button[kind="primary"], button[kind="primaryFormSubmit"] { background: var(--oliva-700) !important; border-color: var(--oliva-700) !important; color: #fff !important; }
</style>
"""


def aplicar_tema() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def chip(texto: str, tom: str = "neutro") -> str:
    tom = tom if tom in TONS else "neutro"
    return f'<span class="pf-chip pf-{tom}">{escape(str(texto))}</span>'


def cartao(rotulo: str, valor: str, nota: str | None = None, tom: str | None = None, *, pequeno: bool = False) -> str:
    classe = f" {tom}" if tom in ("destaque", "critico", "atencao") else ""
    classe += " pequeno" if pequeno else ""
    extra = f'<div class="nota">{escape(nota)}</div>' if nota else ""
    return (
        f'<div class="pf-cartao{classe}"><div class="rotulo">{escape(rotulo)}</div>'
        f'<div class="valor">{escape(str(valor))}</div>{extra}</div>'
    )


def faixa(html_ou_texto: str, tom: str = "oliva", *, ja_seguro: bool = False) -> str:
    conteudo = html_ou_texto if ja_seguro else escape(html_ou_texto)
    classe = {"atencao": " atencao", "critico": " critico", "info": " info"}.get(tom, "")
    return f'<div class="pf-faixa{classe}">{conteudo}</div>'


def pares(itens: dict[str, str]) -> str:
    return "".join(
        f'<div class="pf-par"><div class="k">{escape(str(k))}</div><div class="v">{escape(str(v))}</div></div>'
        for k, v in itens.items()
    )


def bloco_de_alerta(codigo: str, severidade_rotulo: str, tom: str, explicacao: str, exige_fonte: bool) -> str:
    fonte = " " + chip("exige fonte para aprovar", "critico") if exige_fonte else ""
    return (
        f'<div class="pf-alerta">{chip(severidade_rotulo, tom)}<span class="cod">{escape(codigo)}</span>{fonte}'
        f'<div class="txt">{escape(explicacao)}</div></div>'
    )


def trecho(texto: str) -> str:
    return f'<div class="pf-trecho">{escape(texto)}</div>'


TOM_STATUS = {"aprovado": "ok", "rejeitado": "neutro", "pendente": "atencao", "consistente": "info"}
TOM_SEVERIDADE = {"critica": "critico", "atencao": "atencao", "informativo": "info"}
TOM_VERIFICACAO = {
    "verificada_automaticamente": "ok", "confirmada_por_pessoa": "ok",
    "indicada_pela_ia": "atencao", "conferencia_visual_necessaria": "atencao",
}  # fmt: skip
TOM_ORIGEM = {"ao_vivo": "oliva", "armazenada": "info", "demonstracao": "atencao"}
