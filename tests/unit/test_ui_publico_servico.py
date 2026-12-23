"""Hospedagem pública (servico.py): pasta exclusiva por visitante, sem chave, sem custo, sem envio de PDF.

Sem API, sem rede, sem navegador. Dados inventados.
"""

import os
import time
from pathlib import Path

import pytest

from priceflow.ui import servico as sv

RAIZ = Path(__file__).resolve().parents[2]
S1 = "13137b7c94bb"


@pytest.fixture
def publico(monkeypatch, tmp_path):
    monkeypatch.setenv(sv.MODO_PUBLICO_ENV, "1")
    monkeypatch.setattr(sv.tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    return tmp_path


def test_modo_publico_so_vale_com_a_variavel_do_servidor(monkeypatch):
    monkeypatch.delenv(sv.MODO_PUBLICO_ENV, raising=False)
    assert not sv.modo_publico()
    monkeypatch.setenv(sv.MODO_PUBLICO_ENV, "0")
    assert not sv.modo_publico()
    monkeypatch.setenv(sv.MODO_PUBLICO_ENV, "1")
    assert sv.modo_publico()


def test_ativar_modo_publico_define_a_variavel(monkeypatch):
    monkeypatch.delenv(sv.MODO_PUBLICO_ENV, raising=False)
    sv.ativar_modo_publico()
    try:
        assert sv.modo_publico()
    finally:
        os.environ.pop(sv.MODO_PUBLICO_ENV, None)


def test_pastas_de_sessao_sao_distintas_e_ficam_no_diretorio_temporario(publico):
    a, b = sv.PastaDeSessao(), sv.PastaDeSessao()
    assert a.caminho != b.caminho
    assert a.caminho.is_dir() and b.caminho.is_dir()
    assert a.caminho.parent == b.caminho.parent == publico / "tmp" / "priceflow_publico"
    assert a.caminho.name.startswith("sessao_")


def test_reiniciar_uma_sessao_nao_afeta_a_outra(publico):
    pasta_a, pasta_b = sv.PastaDeSessao().caminho, sv.PastaDeSessao().caminho
    for pasta in (pasta_a, pasta_b):
        sv.preparar_demonstracao(RAIZ / "demo", pasta / "_demonstracao")
    marca_b = pasta_b / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    marca_b.parent.mkdir(parents=True, exist_ok=True)
    marca_b.write_text('{"tipo": "rejeitar"}\n', encoding="utf-8")
    marca_a = pasta_a / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    marca_a.parent.mkdir(parents=True, exist_ok=True)
    marca_a.write_text('{"tipo": "rejeitar"}\n', encoding="utf-8")

    sv.preparar_demonstracao(RAIZ / "demo", pasta_a / "_demonstracao", reiniciar=True)

    assert not marca_a.exists()  # A foi reiniciada
    assert marca_b.read_text(encoding="utf-8") == '{"tipo": "rejeitar"}\n'  # B intacta


def test_encerrar_apaga_so_a_pasta_da_propria_sessao(publico):
    a, b = sv.PastaDeSessao(), sv.PastaDeSessao()
    (a.caminho / "x.txt").write_text("a", encoding="utf-8")
    a.encerrar()
    assert not a.caminho.exists() and b.caminho.is_dir()


def test_pasta_e_apagada_quando_o_objeto_da_sessao_e_descartado(publico):
    pasta = sv.PastaDeSessao()
    caminho = pasta.caminho
    del pasta
    import gc

    gc.collect()
    assert not caminho.exists()


def test_limpeza_de_pastas_antigas_preserva_as_recentes(publico):
    base = sv.pasta_base_publica()
    recente, antiga = sv.PastaDeSessao(), sv.PastaDeSessao()
    outra = base / "nao_e_sessao"
    outra.mkdir()
    velha = time.time() - 10 * 3600
    os.utime(antiga.caminho, (velha, velha))
    os.utime(outra, (velha, velha))
    assert sv.limpar_pastas_antigas(base) == 1
    assert recente.caminho.is_dir() and not antiga.caminho.exists() and outra.is_dir()


def test_limpeza_sem_pasta_base_nao_falha(publico):
    assert sv.limpar_pastas_antigas(publico / "inexistente") == 0


def test_configuracao_publica_ignora_env_e_chave(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("PRICEFLOW_AI_API_KEY=chave-ficticia-que-nao-deve-aparecer\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", "chave-ficticia-do-ambiente")
    config = sv.configuracao_publica(tmp_path / "saida")
    assert config.ai_api_key is None and config.ai_workspace_id is None
    assert config.outputs_dir == tmp_path / "saida"


def test_extracao_ao_vivo_e_envio_de_pdf_sao_recusados_no_servidor(publico):
    config = sv.configuracao_publica(publico / "saida")
    with pytest.raises(sv.ErroInterface, match="desativado"):
        sv.guardar_pdf("x.pdf", b"%PDF-1.4", config)
    with pytest.raises(sv.ErroInterface, match="desativado"):
        sv.estimar(publico / "x.pdf", object(), config)  # type: ignore[arg-type]
    with pytest.raises(sv.ErroInterface, match="desativado"):
        sv.processar_ao_vivo(publico / "x.pdf", object(), config, custo_confirmado=True)  # type: ignore[arg-type]
    assert not (publico / "saida").exists()  # nada foi criado


def test_fora_do_modo_publico_o_envio_de_pdf_continua_funcionando(monkeypatch, tmp_path):
    from tests.fixtures.pdf_sintetico import gerar_pdf_m4

    monkeypatch.delenv(sv.MODO_PUBLICO_ENV, raising=False)
    pdf = gerar_pdf_m4(tmp_path / "novo.pdf")
    config = sv.Configuracao(_env_file=None, outputs_dir=tmp_path / "out")  # type: ignore[call-arg]
    assert sv.guardar_pdf("novo.pdf", pdf.read_bytes(), config).is_file()
