"""Leitura nova de um PDF pela interface local: estimativa, teto e confirmação antes de qualquer chamada paga.

Sem rede, sem chave, sem chamada paga: o provedor e o processamento são substituídos por dublês que só
registram se foram chamados. Dados: o documento sintético S1 de `demo/`. Nenhum valor de custo real.
"""

from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from priceflow.config import Configuracao
from priceflow.pipeline import EstimativaDeCusto
from priceflow.ui import servico as sv
from priceflow.ui import telas
from tests.integration.ui_apoio import S1, botao, texto_visivel

RAIZ = Path(__file__).resolve().parents[2]
APP = str(RAIZ / "app.py")
PDF = RAIZ / "demo" / S1 / "sintetico_1_tabela_textual.pdf"


def _estimativa(pior: str, teto: str) -> EstimativaDeCusto:
    return EstimativaDeCusto(
        arquivo_id="x" * 64, paginas=3, blocos=((1, 3, 1000),), pior_caso_usd=Decimal(pior),
        acumulado_usd=Decimal("0"), teto_usd=Decimal(teto), resposta_salva=False,
    )  # fmt: skip


@pytest.fixture
def dubles(tmp_path, monkeypatch):
    monkeypatch.delenv(sv.MODO_PUBLICO_ENV, raising=False)
    monkeypatch.setenv("PRICEFLOW_OUTPUTS_DIR", str(tmp_path / "out"))
    chamadas = {"estimar": 0, "processar": []}
    estado = {"estimativa": _estimativa("0.10", "0.50")}

    def estimar(pdf, provedor, config):
        chamadas["estimar"] += 1
        return estado["estimativa"]

    def processar(pdf, provedor, config, *, custo_confirmado, data_referencia=None, **_):
        chamadas["processar"].append(custo_confirmado)
        # devolve uma sessão de demonstração já salva: o dublê nunca chama a API
        copia = Configuracao(outputs_dir=sv.preparar_demonstracao(RAIZ / "demo", tmp_path / "copia"))
        (e,) = [e for e in sv.listar_execucoes(copia) if e.pdf is not None and e.hash12 == S1]
        return sv.abrir_execucao(e.pdf, copia, sv.Origem.DEMONSTRACAO)

    monkeypatch.setattr(telas, "criar_provedor", lambda config: object())
    monkeypatch.setattr(sv, "estimar", estimar)
    monkeypatch.setattr(sv, "processar_ao_vivo", processar)
    return chamadas, estado


def _com_pdf_enviado() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.file_uploader(key="upload").upload("tabela_inventada.pdf", PDF.read_bytes(), "application/pdf").run()
    assert not at.exception
    return at


def test_estimativa_aparece_antes_e_nada_e_cobrado_sem_confirmar(dubles):
    chamadas, _ = dubles
    at = _com_pdf_enviado()
    assert chamadas["estimar"] == 0 and chamadas["processar"] == []  # só enviar o arquivo não custa nada
    botao(at, "Processar tabela").click().run()
    assert chamadas["estimar"] == 1 and chamadas["processar"] == []
    visivel = " ".join(str(m.value) for m in at.markdown)
    assert "Custo estimado desta leitura" in visivel and "até US$" in visivel
    assert "Nada é cobrado até você confirmar" in visivel
    extrair = botao(at, "Processar tabela")
    assert extrair.disabled  # só liga depois de a pessoa confirmar o valor
    at.checkbox(key="confirma_gasto").check().run()
    assert not botao(at, "Processar tabela").disabled and chamadas["processar"] == []


def test_confirmado_o_gasto_a_leitura_roda_uma_vez_e_abre_a_conferencia(dubles):
    chamadas, _ = dubles
    at = _com_pdf_enviado()
    botao(at, "Processar tabela").click().run()
    at.checkbox(key="confirma_gasto").check().run()
    botao(at, "Processar tabela").click().run()
    assert chamadas["processar"] == [True]
    assert at.title[0].value == "Confira os itens"


def test_custo_acima_do_teto_bloqueia_e_nao_chama_nada(dubles):
    chamadas, estado = dubles
    estado["estimativa"] = _estimativa("0.90", "0.50")
    at = _com_pdf_enviado()
    botao(at, "Processar tabela").click().run()
    assert chamadas["processar"] == []
    assert "passa do limite" in texto_visivel(at)
    assert "até US$" in " ".join(e.value for e in at.error) and "(US$" in " ".join(e.value for e in at.error)  # mostra os dois valores
    assert not any(c.key == "confirma_gasto" for c in at.checkbox)
