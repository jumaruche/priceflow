"""Identidade visual do PriceFlow (Direção B, aprovada): clara, acolhedora e feita para a equipe de compras.

Paleta: fundo pêssego (#FFE6CC) com quadro creme (#FFF8F0), violeta (#3A2E8F) nos cartões de destaque,
coral (#C93A26) só na ação principal, tintas pastel (menta, manteiga, lilás, rosado) nos estados e
amarelo (#FFD84D) para marcar o trecho do PDF. Tipografia: Plus Jakarta Sans (OFL), servida da pasta
`static/` do próprio app, sem depender de serviço externo. Estados nunca dependem só de cor: cada um
tem texto. O conteúdo do PDF é dado não confiável: todo texto dinâmico passa por `html.escape` antes
de entrar em HTML.
"""

from html import escape

import streamlit as st

TONS = ("neutro", "ok", "atencao", "critico", "info", "oliva")

_CSS = """
<style>
@font-face { font-family: "Plus Jakarta Sans"; font-style: normal; font-weight: 400 800; font-display: swap;
  src: url("app/static/PlusJakartaSans-latin.woff2") format("woff2"); }
:root {
  --pessego:#FFE6CC; --creme:#FFF8F0; --superficie:#FFFFFF; --violeta:#3A2E8F; --violeta-escuro:#2C2272; --coral:#C93A26; --coral-escuro:#A82F1E;
  --tinta:#1F1B3A; --suave:#5A5675; --linha:#EADFD2; --campo:#8D84A8; --amarelo:#FFD84D;
  --menta:#D9F2E6; --menta-t:#14604A; --manteiga:#FFEDB3; --manteiga-t:#7A4B00; --lilas:#E8E2FB; --lilas-t:#3A2E8F; --rosado:#FFE0D8; --rosado-t:#9B2C1A;
  --sombra:0 10px 30px rgba(58,46,143,.07);
}
html, body, .stApp, [class*="css"], button, input, textarea, select { font-family: "Plus Jakarta Sans", "Segoe UI", system-ui, -apple-system, Arial, sans-serif; }
.stApp { background: var(--pessego); color: var(--tinta); font-variant-numeric: tabular-nums; }
/* a interface é uma jornada de três etapas: sem barra lateral, menu nem botão de publicação */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"],
[data-testid="stToolbar"], [data-testid="stAppDeployButton"], [data-testid="stHeader"], #MainMenu, footer { display: none !important; }
.block-container { background: var(--creme); border-radius: 32px; max-width: 1280px; margin: 24px auto; padding: 28px 40px 48px !important; }
h1, h2, h3 { color: var(--tinta); letter-spacing: -0.02em; line-height: 1.15; font-weight: 800 !important; }
h1 { font-size: 2.25rem !important; margin-bottom: .25rem; padding-top: 0 !important; }
h2 { font-size: 1.4rem !important; }
h3 { font-size: 1.1rem !important; }
p, li, label, .stMarkdown { font-size: 1rem; line-height: 1.55; }
a { color: var(--violeta); text-underline-offset: 4px; }

/* cabeçalho e etapas */
.pf-topo { display:flex; align-items:center; justify-content:space-between; gap:16px 32px; flex-wrap: wrap; padding: 0 0 8px 0; margin-bottom: 20px; }
.pf-marca { display:flex; align-items:center; gap:12px; font-size: 1.4rem; font-weight: 800; letter-spacing: -.02em; color: var(--tinta); }
.pf-marca svg { flex: none; }
.pf-etapas { display:flex; gap: 14px; align-items:center; font-size: .95rem; font-weight: 700; }
.pf-etapa { display:flex; align-items:center; gap:10px; color: var(--suave); }
.pf-etapa .n { width: 32px; height: 32px; border-radius: 50%; display:inline-flex; align-items:center; justify-content:center; font-size: .82rem; font-weight: 800; background: #EFE7DC; color: var(--suave); }
.pf-etapa.atual { color: var(--tinta); }
.pf-etapa.atual .n { background: var(--violeta); color: #fff; }
.pf-etapa.feita { color: var(--tinta); }
.pf-etapa.feita .n { background: var(--menta); color: var(--menta-t); }
.pf-seta { display:inline-block; width: 28px; height: 2px; background: var(--linha); font-size: 0; }

/* texto de apoio e avisos */
.pf-lead { color: var(--suave); font-size: 1.05rem; margin: 0 0 1.2rem 0; max-width: 46rem; }
.pf-nota { color: var(--suave); font-size: .9rem; }
.pf-aviso { background: var(--superficie); border-radius: 18px; padding: 14px 18px; margin: 0 0 1rem 0; font-size: .97rem; box-shadow: var(--sombra); border-left: 6px solid var(--violeta); }
.pf-aviso.atencao { border-left-color: #C99700; background: var(--manteiga); color: var(--manteiga-t); }
.pf-aviso.critico { border-left-color: var(--coral); background: var(--rosado); color: var(--rosado-t); }
.pf-aviso.ok { border-left-color: #2FB584; background: var(--menta); color: var(--menta-t); }
.pf-demo { font-size: .88rem; color: var(--manteiga-t); background: var(--manteiga); border-radius: 16px; padding: 10px 16px; margin: 0 0 22px 0; font-weight: 600; }
.pf-demo b { color: var(--manteiga-t); }

/* indicadores: número + selo */
.pf-numero { background: var(--superficie); border-radius: 24px; padding: 18px 24px; height: 100%; display:flex; align-items:center; gap:16px; box-shadow: var(--sombra); flex-wrap: wrap; }
.pf-numero .valor { font-size: 2.25rem; font-weight: 800; line-height: 1.1; letter-spacing: -.03em; color: var(--lilas-t); min-width: 48px; }
.pf-numero .rotulo { font-size: .9rem; font-weight: 700; padding: 6px 14px; border-radius: 999px; background: var(--lilas); color: var(--lilas-t); }
.pf-numero.ok .valor { color: var(--menta-t); } .pf-numero.ok .rotulo { background: var(--menta); color: var(--menta-t); }
.pf-numero.atencao { box-shadow: 0 0 0 2px #C99700, var(--sombra); }
.pf-numero.atencao .valor { color: var(--manteiga-t); } .pf-numero.atencao .rotulo { background: var(--manteiga); color: var(--manteiga-t); }

/* item em conferência */
.pf-item { background: var(--superficie); border-radius: 24px; padding: 28px 32px 26px; margin-bottom: 16px; box-shadow: var(--sombra); }
.pf-item .produto { font-size: 1.9rem; font-weight: 800; letter-spacing: -.02em; color: var(--tinta); line-height: 1.15; margin-top: 8px; }
.pf-item .variacao { color: var(--suave); font-size: 1.15rem; font-weight: 500; margin-top: 2px; }
.pf-item .preco { font-size: 2.9rem; font-weight: 800; letter-spacing: -.03em; line-height: 1.1; margin-top: 14px; color: var(--tinta); }
.pf-item .preco small { font-size: .9rem; font-weight: 500; letter-spacing: 0; color: var(--suave); margin-left: 10px; }
.pf-motivo { display:flex; gap: 14px; padding: 14px 16px; background: var(--manteiga); color: var(--manteiga-t); border-radius: 18px; margin-bottom: 10px; align-items: flex-start; }
.pf-motivo .ponto { width: 32px; height: 32px; border-radius: 50%; background: #fff; flex: none; position: relative; }
.pf-motivo .ponto::before { content:""; position:absolute; left: 14px; top: 8px; width: 4px; height: 11px; border-radius: 2px; background: currentColor; }
.pf-motivo .ponto::after { content:""; position:absolute; left: 14px; top: 22px; width: 4px; height: 4px; border-radius: 50%; background: currentColor; }
.pf-motivo .t { font-weight: 800; }
.pf-motivo .d { color: #3F3B58; font-size: .94rem; margin-top: 2px; }
.pf-motivo .s { color: var(--tinta); font-size: .94rem; margin-top: 6px; }
.pf-motivo .s b { color: inherit; font-weight: 800; }
.pf-motivo.fonte { background: var(--rosado); color: var(--rosado-t); }
.pf-rotulo-secao { font-size: .82rem; font-weight: 800; letter-spacing: .06em; text-transform: uppercase; color: var(--suave); margin: 18px 0 8px 0; }
.pf-progresso { font-size: .98rem; color: var(--tinta); font-weight: 800; margin: 4px 0 6px 0; }
.pf-chip { display:inline-block; padding: 4px 12px; border-radius: 999px; font-size: .8rem; font-weight: 700; white-space: nowrap; margin-right: 6px; }
.pf-neutro { background: #EFE7DC; color: var(--suave); }
.pf-ok { background: var(--menta); color: var(--menta-t); }
.pf-atencao { background: var(--manteiga); color: var(--manteiga-t); }
.pf-critico { background: var(--rosado); color: var(--rosado-t); }
.pf-info { background: var(--lilas); color: var(--lilas-t); }
.pf-oliva { background: var(--lilas); color: var(--lilas-t); }

/* detalhes técnicos (recolhidos) */
.pf-cartao { border-radius: 18px; padding: 14px 16px; background: #fff; height: 100%; box-shadow: var(--sombra); }
.pf-cartao .rotulo { font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; color: var(--suave); font-weight: 800; }
.pf-cartao .valor { font-size: 1.4rem; font-weight: 800; line-height: 1.25; }
.pf-cartao .nota { font-size: .78rem; color: var(--suave); margin-top: 2px; }
.pf-cartao.pequeno .valor { font-size: 1.05rem; overflow-wrap: anywhere; }
.pf-cartao.destaque { box-shadow: inset 4px 0 0 var(--violeta), var(--sombra); } .pf-cartao.critico { box-shadow: inset 4px 0 0 var(--coral), var(--sombra); } .pf-cartao.atencao { box-shadow: inset 4px 0 0 #C99700, var(--sombra); }
.pf-faixa { background: var(--lilas); color: var(--lilas-t); padding: 10px 16px; border-radius: 14px; margin: 0 0 1rem 0; font-size: .9rem; font-weight: 600; }
.pf-faixa.atencao { background: var(--manteiga); color: var(--manteiga-t); }
.pf-faixa.critico { background: var(--rosado); color: var(--rosado-t); }
.pf-faixa.info { background: var(--lilas); color: var(--lilas-t); }
.pf-par { display:flex; gap:10px; padding: 6px 0; border-bottom: 1px solid var(--linha); font-size: .88rem; }
.pf-par .k { flex: 0 0 38%; color: var(--suave); } .pf-par .v { flex: 1; overflow-wrap: anywhere; }
.pf-alerta { border-radius: 14px; padding: 10px 14px; margin-bottom: 8px; font-size: .86rem; background:#fff; box-shadow: var(--sombra); }
.pf-alerta .cod { font-family: ui-monospace, Consolas, monospace; font-size: .78rem; margin-left: 6px; }
.pf-alerta .txt { margin-top: 4px; color: var(--suave); overflow-wrap: anywhere; }
.pf-trecho { font-family: ui-monospace, Consolas, monospace; font-size: .82rem; background: #FAF5EE; border-radius: 10px; padding: 8px 10px; overflow-wrap: anywhere; white-space: pre-wrap; }

/* importação: cartão violeta com ilustração e os três passos */
.st-key-heroi { background: var(--violeta); color: #fff; border-radius: 32px; padding: 48px 52px; }
.st-key-heroi h1, .st-key-heroi p, .st-key-heroi label, .st-key-heroi [data-testid="stCaptionContainer"] { color: #fff !important; }
.st-key-heroi h1 { font-size: 2.5rem !important; }
.st-key-heroi .pf-lead { color: #fff; max-width: 30rem; }
.st-key-heroi [data-testid="stCaptionContainer"] { opacity: 1 !important; }
.st-key-heroi .pf-aviso { color: var(--tinta); }
.st-key-heroi [data-testid="stFileUploaderDropzone"] { background: #fff; border: 2px dashed var(--campo); }
.st-key-heroi [data-testid="stFileUploaderFile"] { background: #fff; border-radius: 14px; padding: 6px 10px; }
.st-key-heroi [data-testid="stFileUploaderFile"] * { color: var(--tinta) !important; }
.st-key-heroi [data-testid="stWidgetLabel"] p, .st-key-heroi [data-testid="stToggle"] p { color: #fff !important; font-weight: 700; }
.st-key-heroi a { color: #fff; }
.st-key-heroi [data-testid="stRadio"] [role="radiogroup"] { gap: 10px; }
.st-key-heroi [data-testid="stRadio"] label { background: #fff; border-radius: 16px; padding: 12px 18px; width: 100%; max-width: 520px; }
.st-key-heroi [data-testid="stRadio"] label p { color: var(--tinta) !important; font-weight: 700; }
.pf-ilustracao { display:flex; justify-content:center; align-items:center; height:100%; }
.pf-ilustracao svg { width: 100%; max-width: 360px; height: auto; }
.pf-passos { list-style:none; margin: 0; padding: 0; display:flex; flex-wrap: wrap; gap: 20px; }
.pf-passos li { flex: 1 1 260px; background: var(--superficie); border-radius: 24px; padding: 20px 24px; display:flex; gap: 16px; align-items: flex-start; box-shadow: var(--sombra); }
.pf-passos .num { width: 40px; height: 40px; border-radius: 50%; display:inline-flex; align-items:center; justify-content:center; font-weight: 800; flex: none; }
.pf-passos li:nth-child(1) .num { background: var(--lilas); color: var(--lilas-t); }
.pf-passos li:nth-child(2) .num { background: var(--manteiga); color: var(--manteiga-t); }
.pf-passos li:nth-child(3) .num { background: var(--menta); color: var(--menta-t); }
.pf-passos b { display:block; } .pf-passos span.d { font-size: .92rem; color: #3F3B58; }
.pf-custo { background: #fff; color: var(--tinta); border-radius: 18px; padding: 14px 18px; margin: 12px 0; font-weight: 600; }
.pf-custo b { font-size: 1.15rem; }

/* exportação: cartão violeta com o resumo e prévia da planilha */
.st-key-resumo_export { background: var(--violeta); color: #fff; border-radius: 32px; padding: 32px; }
.st-key-resumo_export p, .st-key-resumo_export [data-testid="stCaptionContainer"] { color: #fff !important; }
.st-key-resumo_export [data-testid="stWidgetLabel"] p { color: #fff !important; }
.st-key-resumo_export .pf-chip.pf-atencao { background: var(--manteiga); color: var(--manteiga-t); }
.pf-grade { display:flex; flex-wrap: wrap; gap: 14px; margin-bottom: 18px; }
.pf-grade > div { flex: 1 1 110px; background: rgba(255,255,255,.12); border-radius: 20px; padding: 14px 18px; }
.pf-grade .v { font-size: 2.1rem; font-weight: 800; letter-spacing: -.03em; line-height: 1.1; }
.pf-grade .r { font-size: .88rem; }
.pf-resumo-texto { font-size: 1.05rem; margin: 14px 0 18px 0; max-width: 34rem; }
.st-key-previa { background: var(--superficie); border-radius: 24px; padding: 24px 26px; box-shadow: var(--sombra); }
.pf-previa-topo { display:flex; justify-content: space-between; align-items:center; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; font-weight: 800; font-size: 1.1rem; }
.pf-previa table { width: 100%; border-collapse: collapse; }
.pf-previa th { background: #F4EFFB; text-align:left; padding: 10px 12px; font-size: .88rem; }
.pf-previa th:first-child { border-radius: 12px 0 0 12px; } .pf-previa th:last-child { border-radius: 0 12px 12px 0; text-align:right; }
.pf-previa td { padding: 10px 12px; border-bottom: 1px solid #F0E8DC; font-size: .93rem; }
.pf-previa td:last-child { text-align:right; font-weight: 700; } .pf-previa td:first-child { font-weight: 700; }

/* componentes do Streamlit */
button[kind="primary"], button[kind="primaryFormSubmit"] { background: var(--coral) !important; border: 2px solid var(--coral) !important; color: #fff !important; font-weight: 700; border-radius: 999px; min-height: 3rem; padding: 0 1.6rem; }
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover { background: var(--coral-escuro) !important; border-color: var(--coral-escuro) !important; }
button[kind="primary"]:disabled, button[kind="primaryFormSubmit"]:disabled { background: #E9E3EE !important; border-color: #E9E3EE !important; color: var(--suave) !important; cursor: not-allowed; }
button[kind="primary"] p, button[kind="primaryFormSubmit"] p, button[kind="primary"] span { color: inherit !important; font-weight: 700; }
button[kind="secondary"], button[kind="secondaryFormSubmit"] { border-radius: 999px; border: 2px solid var(--violeta); background: var(--superficie); color: var(--violeta); min-height: 3rem; font-weight: 700; padding: 0 1.4rem; }
button[kind="secondary"] p, button[kind="secondaryFormSubmit"] p { color: var(--violeta) !important; font-weight: 700; }
[data-testid="stForm"] button[kind="secondaryFormSubmit"], [data-testid="stForm"] button[kind="primaryFormSubmit"] { padding: 0 .5rem; }
[data-testid="stForm"] button p { white-space: nowrap; overflow: visible; text-overflow: clip; font-size: .93rem; }
button[kind="secondary"]:hover, button[kind="secondaryFormSubmit"]:hover { background: var(--lilas); border-color: var(--violeta); color: var(--violeta); }
button[kind="tertiary"] { color: var(--suave); border: none; background: transparent; min-height: 2rem; font-size: .85rem; text-decoration: underline; }
button:focus-visible, input:focus-visible, a:focus-visible, [role="radio"]:focus-visible { outline: 3px solid var(--violeta) !important; outline-offset: 3px; }
[data-testid="stForm"] { background: var(--superficie); border: 0; border-radius: 24px; padding: 22px 24px; box-shadow: var(--sombra); }
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="select"] > div { border-radius: 14px !important; }
[data-baseweb="input"] { border: 2px solid var(--campo) !important; background: #fff !important; }
[data-baseweb="input"] input { padding: 0 14px; font-weight: 500; color: var(--tinta); }
[data-testid="stWidgetLabel"] p { font-weight: 700; color: var(--tinta); }
[data-testid="stProgress"] > div > div > div { background: #EFE7DC !important; border-radius: 999px; height: .85rem; }
[data-testid="stProgress"] > div > div > div > div { background: var(--violeta) !important; border-radius: 999px; }
[data-testid="stButtonGroup"] [role="radiogroup"] { background: #EFE7DC; border-radius: 999px; padding: 4px; gap: 4px; border: 0; }
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] { border-radius: 999px !important; border: 0 !important; font-weight: 700; color: var(--suave); background: transparent; padding: 6px 20px; min-height: 2.6rem; box-shadow: none; }
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] p { color: inherit !important; font-weight: 700; }
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][aria-checked="true"] { background: #fff !important; color: var(--violeta) !important; box-shadow: 0 2px 8px rgba(58,46,143,.12); }
[data-testid="stFileUploaderDropzone"] { background: #fff; border: 2px dashed var(--campo); }
.st-key-heroi [data-testid="stFileUploaderFile"] { background: #fff; border-radius: 14px; padding: 6px 10px; }
.st-key-heroi [data-testid="stFileUploaderFile"] * { color: var(--tinta) !important; }
.st-key-heroi [data-testid="stWidgetLabel"] p, .st-key-heroi [data-testid="stToggle"] p { color: #fff !important; font-weight: 700; }
.st-key-heroi a { color: #fff; }
.st-key-heroi [data-testid="stRadio"] [role="radiogroup"] { gap: 10px; }
.st-key-heroi [data-testid="stRadio"] label { background: #fff; border-radius: 16px; padding: 12px 18px; width: 100%; max-width: 520px; }
.st-key-heroi [data-testid="stRadio"] label p { color: var(--tinta) !important; font-weight: 700; }
.pf-ilustracao { display:flex; justify-content:center; align-items:center; height:100%; }
.pf-ilustracao svg { width: 100%; max-width: 360px; height: auto; }
.pf-passos { list-style:none; margin: 0; padding: 0; display:flex; flex-wrap: wrap; gap: 20px; }
.pf-passos li { flex: 1 1 260px; background: var(--superficie); border-radius: 24px; padding: 20px 24px; display:flex; gap: 16px; align-items: flex-start; box-shadow: var(--sombra); }
.pf-passos .num { width: 40px; height: 40px; border-radius: 50%; display:inline-flex; align-items:center; justify-content:center; font-weight: 800; flex: none; }
.pf-passos li:nth-child(1) .num { background: var(--lilas); color: var(--lilas-t); }
.pf-passos li:nth-child(2) .num { background: var(--manteiga); color: var(--manteiga-t); }
.pf-passos li:nth-child(3) .num { background: var(--menta); color: var(--menta-t); }
.pf-passos b { display:block; } .pf-passos span.d { font-size: .92rem; color: #3F3B58; }
.pf-custo { background: #fff; color: var(--tinta); border-radius: 18px; padding: 14px 18px; margin: 12px 0; font-weight: 600; }
.pf-custo b { font-size: 1.15rem; }

/* exportação: cartão violeta com o resumo e prévia da planilha */
.st-key-resumo_export { background: var(--violeta); color: #fff; border-radius: 32px; padding: 32px; }
.st-key-resumo_export p, .st-key-resumo_export [data-testid="stCaptionContainer"] { color: #fff !important; }
.st-key-resumo_export [data-testid="stWidgetLabel"] p { color: #fff !important; }
.st-key-resumo_export .pf-chip.pf-atencao { background: var(--manteiga); color: var(--manteiga-t); }
.pf-grade { display:flex; flex-wrap: wrap; gap: 14px; margin-bottom: 18px; }
.pf-grade > div { flex: 1 1 110px; background: rgba(255,255,255,.12); border-radius: 20px; padding: 14px 18px; }
.pf-grade .v { font-size: 2.1rem; font-weight: 800; letter-spacing: -.03em; line-height: 1.1; }
.pf-grade .r { font-size: .88rem; }
.pf-resumo-texto { font-size: 1.05rem; margin: 14px 0 18px 0; max-width: 34rem; }
.st-key-previa { background: var(--superficie); border-radius: 24px; padding: 24px 26px; box-shadow: var(--sombra); }
.pf-previa-topo { display:flex; justify-content: space-between; align-items:center; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; font-weight: 800; font-size: 1.1rem; }
.pf-previa table { width: 100%; border-collapse: collapse; }
.pf-previa th { background: #F4EFFB; text-align:left; padding: 10px 12px; font-size: .88rem; }
.pf-previa th:first-child { border-radius: 12px 0 0 12px; } .pf-previa th:last-child { border-radius: 0 12px 12px 0; text-align:right; }
.pf-previa td { padding: 10px 12px; border-bottom: 1px solid #F0E8DC; font-size: .93rem; }
.pf-previa td:last-child { text-align:right; font-weight: 700; } .pf-previa td:first-child { font-weight: 700; }

/* componentes do Streamlit */
button[kind="primary"], button[kind="primaryFormSubmit"] { background: var(--coral) !important; border: 2px solid var(--coral) !important; color: #fff !important; font-weight: 700; border-radius: 999px; min-height: 3rem; padding: 0 1.6rem; }
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover { background: var(--coral-escuro) !important; border-color: var(--coral-escuro) !important; }
button[kind="primary"]:disabled, button[kind="primaryFormSubmit"]:disabled { background: #E9E3EE !important; border-color: #E9E3EE !important; color: var(--suave) !important; cursor: not-allowed; }
button[kind="primary"] p, button[kind="primaryFormSubmit"] p, button[kind="primary"] span { color: inherit !important; font-weight: 700; }
button[kind="secondary"], button[kind="secondaryFormSubmit"] { border-radius: 999px; border: 2px solid var(--violeta); background: var(--superficie); color: var(--violeta); min-height: 3rem; font-weight: 700; padding: 0 1.4rem; }
button[kind="secondary"] p, button[kind="secondaryFormSubmit"] p { color: var(--violeta) !important; font-weight: 700; }
[data-testid="stForm"] button[kind="secondaryFormSubmit"], [data-testid="stForm"] button[kind="primaryFormSubmit"] { padding: 0 .5rem; }
[data-testid="stForm"] button p { white-space: nowrap; overflow: visible; text-overflow: clip; font-size: .93rem; }
button[kind="secondary"]:hover, button[kind="secondaryFormSubmit"]:hover { background: var(--lilas); border-color: var(--violeta); color: var(--violeta); }
button[kind="tertiary"] { color: var(--suave); border: none; background: transparent; min-height: 2rem; font-size: .85rem; text-decoration: underline; }
button:focus-visible, input:focus-visible, a:focus-visible, [role="radio"]:focus-visible { outline: 3px solid var(--violeta) !important; outline-offset: 3px; }
[data-testid="stForm"] { background: var(--superficie); border: 0; border-radius: 24px; padding: 22px 24px; box-shadow: var(--sombra); }
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="select"] > div { border-radius: 14px !important; }
[data-baseweb="input"] { border: 2px solid var(--campo) !important; background: #fff !important; }
[data-baseweb="input"] input { padding: 0 14px; font-weight: 500; color: var(--tinta); }
[data-testid="stWidgetLabel"] p { font-weight: 700; color: var(--tinta); }
[data-testid="stProgress"] > div > div > div { background: #EFE7DC !important; border-radius: 999px; height: .85rem; }
[data-testid="stProgress"] > div > div > div > div { background: var(--violeta) !important; border-radius: 999px; }
[data-testid="stSegmentedControl"] [role="group"], [data-testid="stSegmentedControl"] > div { background: #EFE7DC; border-radius: 999px; padding: 4px; gap: 4px; border: 0; }
[data-testid="stSegmentedControl"] button { border-radius: 999px !important; border: 0 !important; font-weight: 700; color: var(--suave); background: transparent; padding: 8px 18px; min-height: 2.6rem; }
[data-testid="stSegmentedControl"] button[aria-checked="true"], [data-testid="stSegmentedControl"] button[aria-pressed="true"], [data-testid="stSegmentedControl"] button[data-testid="stSegmentedControlOptionActive"] { background: #fff !important; color: var(--violeta) !important; box-shadow: 0 2px 8px rgba(58,46,143,.12); }
[data-testid="stFileUploaderDropzone"] { background: var(--superficie); border: 2px dashed var(--campo); border-radius: 24px; padding: 28px 24px; }
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--violeta); }
[data-testid="stFileUploaderDropzoneInstructions"] span, [data-testid="stFileUploaderDropzoneInstructions"] small { font-size: 0 !important; line-height: 0; display: block; }
[data-testid="stFileUploaderDropzoneInstructions"] span::before { content: "Arraste o PDF da tabela de preços até aqui"; font-size: 1.05rem; line-height: 1.4; color: var(--tinta); font-weight: 800; }
[data-testid="stFileUploaderDropzoneInstructions"] small::before { content: "Somente arquivos PDF"; font-size: .85rem; line-height: 1.4; color: var(--suave); font-weight: 500; }
[data-testid="stFileUploaderDropzone"] button[kind="secondary"] { font-size: 0 !important; background: var(--coral); border-color: var(--coral); }
[data-testid="stFileUploaderDropzone"] button[kind="secondary"] [data-testid="stMarkdownContainer"] { display: none; }
[data-testid="stFileUploaderDropzone"] button[kind="secondary"] [data-testid="stIconMaterial"], [data-testid="stFileUploaderDropzone"] button[kind="secondary"] svg { color: #fff !important; fill: #fff; }
[data-testid="stFileUploaderDropzone"] button[kind="secondary"]::after { content: "Escolher PDF"; font-size: .95rem; font-weight: 700; color: #fff; margin-left: 8px; }
[data-testid="stColumn"]:has(.pf-pdf-marker) { position: sticky; top: 1rem; align-self: flex-start; max-height: calc(100vh - 2rem); overflow-y: auto; background: #EFEAFD; border-radius: 28px; padding: 22px; }
[data-testid="stExpander"] { background: var(--superficie); border: 0; border-radius: 18px; box-shadow: var(--sombra); }
[data-testid="stExpander"] summary { font-weight: 700; }
[data-testid="stAlert"] { border-radius: 18px; }
@media (max-width: 760px) {
  .block-container { padding: 18px 16px 32px !important; margin: 10px; border-radius: 28px; }
  .pf-topo { flex-direction: column; align-items: flex-start; gap: 12px; }
  .pf-etapas { gap: 8px; font-size: .85rem; } .pf-etapa { gap: 6px; } .pf-etapa .n { width: 26px; height: 26px; } .pf-seta { display:none; }
  .pf-item { padding: 20px; } .pf-item .produto { font-size: 1.5rem; } .pf-item .preco { font-size: 2.3rem; }
  .st-key-heroi, .st-key-resumo_export { padding: 28px 22px; border-radius: 28px; }
  h1 { font-size: 1.7rem !important; } .st-key-heroi h1 { font-size: 1.9rem !important; }
  [data-testid="stColumn"]:has(.pf-pdf-marker) { position: static; max-height: none; padding: 16px; }
}
</style>
"""


def aplicar_tema() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


# ------------------------------------------------------------------ jornada (topo e etapas)

ETAPAS = ("Importar", "Conferir", "Exportar")

_LOGO = (
    '<svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true"><circle cx="17" cy="17" r="17" fill="#3A2E8F"/>'
    '<path d="M17 17V0a17 17 0 0 1 17 17z" fill="#FF8A5B"/><rect x="9" y="19" width="16" height="4" rx="2" fill="#fff"/></svg>'
)

_ILUSTRACAO = (
    '<svg viewBox="0 0 320 210" role="img" aria-label="Ilustração: uma tabela em PDF com uma linha destacada e uma planilha verificada">'
    '<circle cx="262" cy="46" r="26" fill="#FFD84D"/><circle cx="70" cy="170" r="34" fill="#6B58D8"/>'
    '<rect x="46" y="34" width="150" height="140" rx="16" fill="#fff"/>'
    '<rect x="62" y="54" width="92" height="9" rx="4.5" fill="#E8E2FB"/><rect x="62" y="74" width="118" height="9" rx="4.5" fill="#E8E2FB"/>'
    '<rect x="56" y="96" width="130" height="20" rx="6" fill="#FFD84D"/><rect x="62" y="102" width="70" height="8" rx="4" fill="#3A2E8F"/>'
    '<rect x="62" y="130" width="104" height="9" rx="4.5" fill="#E8E2FB"/><rect x="62" y="148" width="80" height="9" rx="4.5" fill="#E8E2FB"/>'
    '<rect x="152" y="92" width="136" height="104" rx="16" fill="#D9F2E6"/>'
    '<path d="M152 126h136M152 160h136M196 92v104M242 92v104" stroke="#fff" stroke-width="3"/>'
    '<circle cx="286" cy="96" r="18" fill="#FF8A5B"/><path d="M277 96l6 6 10-12" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>'
    '<path d="M232 210c-6-26 2-46 22-60-2 22-8 42-22 60z" fill="#2FB584"/></svg>'
)

_PASSOS = (
    ("Envie o PDF", "O arquivo original nunca é alterado."),
    ("Veja a estimativa", "Mostramos o custo previsto e o limite de gasto antes de ler."),
    ("Confirme e confira", "A leitura só roda depois do seu OK. Depois você confere item a item."),
)


def topo(etapa_atual: int) -> str:
    """Marca do PriceFlow e as três etapas da jornada. `etapa_atual` vai de 0 a 2."""
    passos = []
    for i, nome in enumerate(ETAPAS):
        estado = "atual" if i == etapa_atual else "feita" if i < etapa_atual else ""
        marca = "✓" if i < etapa_atual else str(i + 1)
        atributo = ' aria-current="step"' if i == etapa_atual else ""
        passos.append(f'<div class="pf-etapa {estado}"{atributo}><span class="n">{marca}</span>{escape(nome)}</div>')
    etapas = '<span class="pf-seta">›</span>'.join(passos)
    return (
        f'<div class="pf-topo"><div class="pf-marca">{_LOGO}PriceFlow</div>'
        f'<nav class="pf-etapas" aria-label="Etapas">{etapas}</nav></div>'
    )


def ilustracao() -> str:
    return f'<div class="pf-ilustracao">{_ILUSTRACAO}</div>'


def passos_da_importacao() -> str:
    itens = "".join(
        f'<li><span class="num">{i}</span><div><b>{escape(t)}</b><span class="d">{escape(d)}</span></div></li>'
        for i, (t, d) in enumerate(_PASSOS, 1)
    )
    return f'<ol class="pf-passos">{itens}</ol>'


def custo_estimado(valor: str, teto: str | None = None) -> str:
    """Cartão claro com a estimativa de custo mostrada antes de qualquer chamada paga."""
    limite = f" O limite de gasto configurado é {escape(teto)}." if teto else ""
    return (
        f'<div class="pf-custo">Custo estimado desta leitura: <b>até {escape(valor)}</b>, cobrado pelo serviço de IA.{limite} '
        "Nada é cobrado até você confirmar.</div>"
    )


def numero(rotulo: str, valor: str | int, tom: str | None = None) -> str:
    classe = f" {tom}" if tom in ("atencao", "ok") else ""
    return f'<div class="pf-numero{classe}"><div class="valor">{escape(str(valor))}</div><div class="rotulo">{escape(rotulo)}</div></div>'


def aviso(texto: str, tom: str = "neutro", *, ja_seguro: bool = False) -> str:
    conteudo = texto if ja_seguro else escape(texto)
    classe = {"atencao": " atencao", "critico": " critico", "ok": " ok"}.get(tom, "")
    return f'<div class="pf-aviso{classe}">{conteudo}</div>'


def aviso_de_demonstracao(texto: str) -> str:
    return f'<div class="pf-demo">{escape(texto)}</div>'


def item(produto: str, variacao: str, preco: str, nota_do_preco: str = "", selos: str = "") -> str:
    """Cartão do item em conferência. `selos` é HTML já montado por `chip`."""
    nota = f"<small>{escape(nota_do_preco)}</small>" if nota_do_preco else ""
    return (
        f'<div class="pf-item">{selos}<div class="produto">{escape(produto)}</div>'
        f'<div class="variacao">{escape(variacao)}</div><div class="preco">{escape(preco)}{nota}</div></div>'
    )


def motivo(titulo: str, detalhe: str, *, exige_fonte: bool = False, sugestao: str = "") -> str:
    """Um erro sinalizado: o que foi visto (título), por quê (detalhe) e o que fazer (sugestão)."""
    classe = " fonte" if exige_fonte else ""
    detalhe_html = f'<div class="d">{escape(detalhe)}</div>' if detalhe else ""
    sugestao_html = f'<div class="s"><b>O que fazer:</b> {escape(sugestao)}</div>' if sugestao else ""
    return (
        f'<div class="pf-motivo{classe}"><span class="ponto" aria-hidden="true"></span><div><div class="t">{escape(titulo)}</div>'
        f"{detalhe_html}{sugestao_html}</div></div>"
    )


def resumo_da_exportacao(numeros: tuple[tuple[str, int], ...], selo: str, texto_html: str) -> str:
    """Cartão violeta da etapa Exportar. `selo` e `texto_html` chegam prontos e já escapados."""
    grade = "".join(f'<div><div class="v">{valor}</div><div class="r">{escape(rotulo)}</div></div>' for rotulo, valor in numeros)
    return f'<div class="pf-grade">{grade}</div>{selo}<p class="pf-resumo-texto">{texto_html}</p>'


def previa_da_planilha(nome_arquivo: str, linhas: list[tuple[str, str, str]], rodape: str) -> str:
    corpo = "".join(f"<tr><td>{escape(p)}</td><td>{escape(v)}</td><td>{escape(pr)}</td></tr>" for p, v, pr in linhas)
    if not linhas:
        corpo = '<tr><td colspan="3">A aba Tabela de preços ainda não tem linhas.</td></tr>'
    return (
        f'<div class="pf-previa"><div class="pf-previa-topo"><span>Prévia da planilha</span>{chip(nome_arquivo, "info")}</div>'
        f"<table><thead><tr><th>Produto</th><th>Variação</th><th>Preço</th></tr></thead><tbody>{corpo}</tbody></table>"
        f'<p class="pf-nota" style="margin-top:12px">{escape(rodape)}</p></div>'
    )


# ------------------------------------------------------- componentes dos detalhes técnicos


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
