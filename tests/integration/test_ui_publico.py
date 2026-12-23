"""Demonstração pública (`app_publico.py`) de ponta a ponta com AppTest.

Sem navegador, sem rede, sem chave de API, sem chamada paga. A pessoa que decide é fictícia.
"""

import json
import tempfile
from pathlib import Path

import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from priceflow.ui import servico as sv
from priceflow.ui.telas import TELAS

RAIZ = Path(__file__).resolve().parents[2]
APP = str(RAIZ / "app_publico.py")
PESSOA = "Pessoa Fictícia de Teste"
S1 = "13137b7c94bb"
HASHES_DEMO = {"13137b7c94bb", "da10d695a07f", "c6be0404a048"}


@pytest.fixture
def ambiente(monkeypatch, tmp_path):
    """Isola o processo: modo público (restaurado no fim), temporários e saídas em pastas do teste."""
    monkeypatch.setenv(sv.MODO_PUBLICO_ENV, "1")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    monkeypatch.setenv("PRICEFLOW_OUTPUTS_DIR", str(tmp_path / "out_local"))
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", "chave-ficticia-que-nao-pode-ser-usada")
    return tmp_path


def iniciar() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def ir_para(at: AppTest, tela: str) -> AppTest:
    return at.sidebar.radio[0].set_value(tela).run()


def botao(at: AppTest, rotulo: str):
    return next(b for b in at.button if b.label == rotulo)


def abrir_s1(at: AppTest) -> AppTest:
    cartoes = [b for b in at.button if b.label == "Abrir"]
    assert len(cartoes) == 3
    next(b for b in cartoes if b.key.endswith(S1)).click().run()
    assert not at.exception
    return at


def textos(at: AppTest) -> str:
    partes = [*at.markdown, *at.caption, *at.error, *at.warning, *at.info, *at.success]
    return " ".join(str(p.value) for p in partes)


def pasta_da_sessao(at: AppTest) -> Path:
    return at.session_state["pasta_de_sessao"].caminho


def test_inicia_em_demonstracao_com_os_tres_documentos_e_aviso_claro(ambiente):
    at = iniciar()
    assert at.session_state["publico"] is True and at.session_state["demonstracao"] is True
    assert len(at.sidebar.toggle) == 0  # não há como sair da demonstração
    cartoes = [b for b in at.button if b.label == "Abrir"]
    assert {b.key.rsplit("_", 1)[-1] for b in cartoes} == HASHES_DEMO
    t = textos(at)
    assert "Demonstração pública" in t and "geradas anteriormente" in t and "sintéticos" in t
    assert "sk-" not in t and "chave-ficticia" not in t


def test_nao_ha_envio_de_pdf_nem_extracao_ao_vivo_em_nenhuma_tela(ambiente):
    at = iniciar()
    for tela in TELAS:
        ir_para(at, tela)
        assert not at.exception
        assert len(at.get("file_uploader")) == 0
        assert "Extrair com a API" not in textos(at)
    abrir_s1(iniciar())  # abrir uma execução armazenada continua funcionando


def test_trava_do_servidor_vale_mesmo_se_a_tela_fosse_contornada(ambiente):
    config = sv.configuracao_publica(ambiente / "x")
    with pytest.raises(sv.ErroInterface):
        sv.guardar_pdf("a.pdf", b"%PDF-1.4", config)
    assert config.ai_api_key is None  # a chave do ambiente nunca chega à demonstração


def test_dois_visitantes_nao_compartilham_pasta_nem_decisoes(ambiente):
    a, b = abrir_s1(iniciar()), abrir_s1(iniciar())
    assert pasta_da_sessao(a) != pasta_da_sessao(b)
    a.sidebar.text_input[0].set_value(PESSOA).run()
    ir_para(a, TELAS[2])
    a.text_area[0].set_value("decisão do visitante A")
    botao(a, "Rejeitar").click().run()
    assert not a.exception and not a.error

    diario_a = pasta_da_sessao(a) / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    diario_b = pasta_da_sessao(b) / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    assert len([json.loads(l) for l in diario_a.read_text(encoding="utf-8").splitlines()]) == 1
    assert not diario_b.exists()

    ir_para(b, TELAS[1])  # o painel de B não conta a rejeição de A
    assert b.session_state["sessao"].lote.registros == abrir_s1(iniciar()).session_state["sessao"].lote.registros


def test_reiniciar_afeta_so_a_propria_sessao(ambiente):
    a, b = abrir_s1(iniciar()), abrir_s1(iniciar())
    for at in (a, b):
        at.sidebar.text_input[0].set_value(PESSOA).run()
        ir_para(at, TELAS[2])
        at.text_area[0].set_value("teste")
        botao(at, "Rejeitar").click().run()
    diario_a = pasta_da_sessao(a) / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    diario_b = pasta_da_sessao(b) / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    assert diario_a.is_file() and diario_b.is_file()

    botao(a, "Reiniciar demonstração").click().run()

    assert not diario_a.exists() and a.session_state["sessao"] is None
    assert diario_b.is_file()


def test_preco_suspeito_nao_e_aprovado_sem_fonte_na_demonstracao_publica(ambiente):  # R11
    at = abrir_s1(iniciar())
    at.sidebar.text_input[0].set_value(PESSOA).run()
    ir_para(at, TELAS[2])
    exige = next(f for f in sv.fila_de_conferencia(at.session_state["sessao"].lote) if f["exige_fonte"])
    at.session_state["registro_atual"] = exige["id"]
    at.run()
    at.text_area[0].set_value("tentativa sem fonte")
    botao(at, "Aprovar").click().run()
    assert any("informe a fonte que o resolve" in e.value for e in at.error)
    assert not (pasta_da_sessao(at) / "_demonstracao" / S1 / "m4" / "decisoes.jsonl").exists()


def test_planilha_de_conferencia_e_gerada_na_pasta_da_sessao_e_abre(ambiente):
    at = abrir_s1(iniciar())
    ir_para(at, TELAS[5])
    botao(at, "Gerar planilha de conferência").click().run()
    assert not at.exception
    (planilha,) = (pasta_da_sessao(at) / "_demonstracao" / S1 / "m6").glob("priceflow_conferencia_DEMONSTRACAO_*.xlsx")
    assert load_workbook(planilha).sheetnames
    assert not (ambiente / "out_local").exists()  # nada vai para as saídas locais do servidor


def test_nenhuma_chamada_paga_e_registrada(ambiente):
    at = abrir_s1(iniciar())
    ir_para(at, TELAS[5])
    botao(at, "Gerar planilha de conferência").click().run()
    assert not list(ambiente.rglob("custos.jsonl"))
