"""Demonstração pública (`app_publico.py`) de ponta a ponta com AppTest, na nova jornada.

Sem navegador, sem rede, sem chave de API, sem chamada paga. A pessoa que decide é fictícia.
"""

import json
import tempfile
from pathlib import Path

import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from priceflow.ui import servico as sv
from tests.integration.ui_apoio import (
    CODIGO_TECNICO,
    PESSOA,
    S1,
    S2,
    S3,
    aprovar_tudo_pelo_servico,
    botao,
    escolher_exemplo,
    informar_nome,
    texto_visivel,
)

RAIZ = Path(__file__).resolve().parents[2]
APP = str(RAIZ / "app_publico.py")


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


def conferir(hash12: str = S1, nome: str = PESSOA) -> AppTest:
    return informar_nome(escolher_exemplo(iniciar(), hash12), nome)


def pasta(at: AppTest) -> Path:
    return at.session_state["pasta_de_sessao"].caminho


def diario(at: AppTest, hash12: str = S1) -> Path:
    return pasta(at) / "_demonstracao" / hash12 / "m4" / "decisoes.jsonl"


def test_inicia_em_demonstracao_com_os_tres_exemplos_e_aviso_claro(ambiente):
    at = iniciar()
    assert at.session_state["publico"] is True and at.session_state["demonstracao"] is True
    assert len(at.toggle) == 0  # não há como sair da demonstração
    assert len(at.radio(key="exemplo").options) == 3
    visivel = texto_visivel(at)
    # sem faixa fixa no topo (decisão da aprovação visual): o aviso fica na própria tela Importar
    assert "Demonstração pública" not in visivel
    assert "inventadas" in visivel and "só nesta sessão" in visivel
    assert "Nenhuma nova chamada à IA" in visivel
    assert "sk-" not in visivel and "chave-ficticia" not in texto_visivel(at, com_recolhidos=True)


def test_nao_ha_envio_de_pdf_nem_extracao_ao_vivo_em_nenhuma_etapa(ambiente):
    at = conferir()
    for etapa in (0, 1, 2):
        at.session_state["etapa"] = etapa
        at.run()
        assert not at.exception and len(at.get("file_uploader")) == 0
        assert "Estimar" not in texto_visivel(at, com_recolhidos=True)


def test_trava_do_servidor_vale_mesmo_se_a_tela_fosse_contornada(ambiente):
    config = sv.configuracao_publica(ambiente / "x")
    with pytest.raises(sv.ErroInterface):
        sv.guardar_pdf("a.pdf", b"%PDF-1.4", config)
    assert config.ai_api_key is None  # a chave do ambiente nunca chega à demonstração


def test_os_tres_exemplos_abrem_na_demonstracao_publica(ambiente):
    for hash12 in (S1, S2, S3):
        at = escolher_exemplo(iniciar(), hash12)
        assert at.title[0].value == "Confira os itens" and "Pendência 1 de" in texto_visivel(at)
        assert not CODIGO_TECNICO.search(texto_visivel(at))


def test_dois_visitantes_nao_compartilham_pasta_nem_decisoes(ambiente):
    a, b = conferir(), conferir()
    assert pasta(a) != pasta(b)
    botao(a, "Rejeitar").click().run()
    assert not a.exception and not a.error
    assert len([json.loads(l) for l in diario(a).read_text(encoding="utf-8").splitlines()]) == 1
    assert not diario(b).exists()
    assert sv.resumo_da_conferencia(b.session_state["sessao"].lote).rejeitados == 0
    assert sv.resumo_da_conferencia(a.session_state["sessao"].lote).rejeitados == 1


def test_reiniciar_afeta_so_a_propria_sessao(ambiente):
    a, b = conferir(), conferir()
    for at in (a, b):
        botao(at, "Rejeitar").click().run()
    assert diario(a).is_file() and diario(b).is_file()
    botao(a, "Reiniciar demonstração").click().run()
    assert not diario(a).exists() and a.session_state["sessao"] is None
    assert diario(b).is_file()


def test_preco_suspeito_nao_e_aprovado_sem_fonte_na_demonstracao_publica(ambiente):  # R11
    at = conferir()
    exige = next(f for f in sv.fila_com_adiados(at.session_state["sessao"].lote) if f["exige_fonte"])
    at.session_state["registro_atual"] = exige["id"]
    at.run()
    botao(at, "Confirmar").click().run()
    assert any("informe a fonte que o resolve" in e.value for e in at.error)
    assert not diario(at).exists()


def test_planilha_e_gerada_na_pasta_da_sessao_e_abre(ambiente):  # R07
    at = conferir()
    at.session_state["sessao"] = aprovar_tudo_pelo_servico(at.session_state["sessao"])
    at.session_state["etapa"] = 2
    at.run()
    botao(at, "Aprovar o lote").click().run()
    assert not at.exception and not at.error
    (planilha,) = (pasta(at) / "_demonstracao" / S1 / "m6").glob("priceflow_publicacao_DEMONSTRACAO_INTEGRAL_*.xlsx")
    assert load_workbook(planilha).sheetnames == ["Tabela de preços", "Condições comerciais", "Conferência"]
    assert [b.label for b in at.get("download_button")][0] == "Baixar planilha Excel"
    assert not (ambiente / "out_local").exists()  # nada vai para as saídas locais do servidor


def test_nenhuma_chamada_paga_e_registrada(ambiente):
    at = conferir()
    at.session_state["etapa"] = 2
    at.run()
    assert not list(ambiente.rglob("custos.jsonl"))
