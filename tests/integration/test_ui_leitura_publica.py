"""Leitura paga na hospedagem pública: opt-in pelos Secrets, código de acesso, limites por visita e aviso.

Sem rede, sem chave real, sem chamada paga: o provedor e o processamento são dublês. A chave é fictícia
e nunca pode aparecer na tela. Dados: o documento sintético S1 de `demo/`.
"""

import tempfile
from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from priceflow.config import Configuracao
from priceflow.pipeline import EstimativaDeCusto
from priceflow.provider import ErroProvedor
from priceflow.ui import servico as sv
from priceflow.ui import telas
from tests.integration.ui_apoio import S1, botao, texto_visivel

RAIZ = Path(__file__).resolve().parents[2]
APP = str(RAIZ / "app_publico.py")
PDF = RAIZ / "demo" / S1 / "sintetico_1_tabela_textual.pdf"
CHAVE = "chave-ficticia-que-nunca-aparece-na-tela"


@pytest.fixture
def publico_com_leitura(tmp_path, monkeypatch):
    monkeypatch.setenv(sv.MODO_PUBLICO_ENV, "1")
    monkeypatch.setenv(sv.LEITURA_PUBLICA_ENV, "1")
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", CHAVE)
    for nome in (sv.CODIGO_DE_ACESSO_ENV, sv.TETO_GLOBAL_ENV, sv.LEITURAS_POR_SESSAO_ENV):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    chamadas = {"estimar": 0, "processar": []}

    def estimar(pdf, provedor, config):
        chamadas["estimar"] += 1
        return EstimativaDeCusto(
            arquivo_id="x" * 64, paginas=3, blocos=((1, 3, 1000),), pior_caso_usd=Decimal("0.10"),
            acumulado_usd=Decimal("0"), teto_usd=Decimal("1.00"), resposta_salva=False,
        )  # fmt: skip

    def processar(pdf, provedor, config, *, custo_confirmado, data_referencia=None, **extra):
        chamadas["processar"].append((custo_confirmado, extra.get("pior_caso_usd")))
        copia = Configuracao(outputs_dir=sv.preparar_demonstracao(RAIZ / "demo", tmp_path / "copia"))
        (e,) = [e for e in sv.listar_execucoes(copia) if e.pdf is not None and e.hash12 == S1]
        return sv.abrir_execucao(e.pdf, copia, sv.Origem.DEMONSTRACAO)

    monkeypatch.setattr(telas, "criar_provedor", lambda config: object())
    monkeypatch.setattr(sv, "estimar", estimar)
    monkeypatch.setattr(sv, "processar_ao_vivo", processar)
    return chamadas


def _fora_dos_exemplos() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    at.session_state["demonstracao"] = False  # equivale a escolher "Enviar meu PDF"
    at.run()
    return at


def _com_pdf() -> AppTest:
    at = _fora_dos_exemplos()
    at.file_uploader(key="upload").upload("tabela_inventada.pdf", PDF.read_bytes(), "application/pdf").run()
    assert not at.exception
    return at


def test_comeca_nos_exemplos_e_so_com_a_leitura_ligada_aparece_a_opcao_de_enviar_pdf(publico_com_leitura, monkeypatch):
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert at.session_state["demonstracao"] is True and at.session_state["modo_importar"] == telas.MODO_EXEMPLO
    assert len(at.get("button_group")) == 1  # "Enviar meu PDF" / "Ver um exemplo", sempre visíveis
    monkeypatch.delenv(sv.LEITURA_PUBLICA_ENV)
    sem_opt_in = AppTest.from_file(APP, default_timeout=60).run()
    assert "modo_importar" not in sem_opt_in.session_state and len(sem_opt_in.get("button_group")) == 0  # sem o opt-in não há como enviar PDF


def test_envio_de_pdf_mostra_aviso_de_privacidade_e_limites_sem_expor_a_chave(publico_com_leitura):
    at = _fora_dos_exemplos()
    assert len(at.get("file_uploader")) == 1
    visivel = texto_visivel(at, com_recolhidos=True)
    assert "enviado ao serviço de IA" in visivel and "pasta temporária" in visivel and "limite total de uso" in visivel
    assert f"{sv.MAX_PDF_MB_PUBLICO} MB" in visivel and "leitura(s) por visita" in visivel
    assert CHAVE not in visivel and "PRICEFLOW_AI_API_KEY" not in visivel


def test_com_codigo_de_acesso_o_envio_so_abre_com_o_codigo_certo(publico_com_leitura, monkeypatch):
    monkeypatch.setenv(sv.CODIGO_DE_ACESSO_ENV, "abre-te-sesamo")
    at = _fora_dos_exemplos()
    assert len(at.get("file_uploader")) == 0 and at.text_input[0].label == "Código de acesso"
    at.text_input[0].set_value("errado")
    botao(at, "Liberar o envio de PDF").click().run()
    assert not at.exception and len(at.get("file_uploader")) == 0 and any("incorreto" in e.value for e in at.error)
    at.text_input[0].set_value("abre-te-sesamo")
    botao(at, "Liberar o envio de PDF").click().run()
    assert len(at.get("file_uploader")) == 1


def test_leitura_paga_pede_estimativa_e_confirmacao_e_manda_o_pior_caso_ao_servidor(publico_com_leitura):
    chamadas = publico_com_leitura
    at = _com_pdf()
    assert chamadas["estimar"] == 0 and chamadas["processar"] == []
    botao(at, "Processar tabela").click().run()
    assert chamadas["estimar"] == 1 and chamadas["processar"] == []
    at.checkbox(key="confirma_gasto").check().run()
    botao(at, "Processar tabela").click().run()
    assert chamadas["processar"] == [(True, Decimal("0.10"))]  # o servidor reserva este valor no orçamento global
    assert at.title[0].value == "Confira os itens" and CHAVE not in texto_visivel(at, com_recolhidos=True)


def test_limite_de_leituras_por_visita_bloqueia_a_proxima_sem_chamar_nada(publico_com_leitura, monkeypatch):
    chamadas = publico_com_leitura
    monkeypatch.setenv(sv.LEITURAS_POR_SESSAO_ENV, "1")
    at = _com_pdf()
    botao(at, "Processar tabela").click().run()
    at.checkbox(key="confirma_gasto").check().run()
    botao(at, "Processar tabela").click().run()
    assert at.session_state["leituras_pagas"] == 1 and len(chamadas["processar"]) == 1
    at.session_state["etapa"] = 0
    at.session_state["sessao"] = None
    at.run()
    at.file_uploader(key="upload").upload("outra_inventada.pdf", PDF.read_bytes() + b"\n%x", "application/pdf").run()
    assert "já usou as leituras" in texto_visivel(at) and len(chamadas["processar"]) == 1


def test_credito_esgotado_vira_mensagem_clara_sem_texto_do_provedor_com_codigo():
    msg = telas._mensagem_de_erro(ErroProvedor("Your credit balance is too low to access the API"))
    assert "crédito" in msg and "exemplos de demonstração" in msg and "balance" not in msg
    assert "não respondeu" in telas._mensagem_de_erro(ErroProvedor("timeout"))
