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


# ------------------------------------------------ leitura paga pública (opt-in, com tetos no servidor)


@pytest.fixture
def leitura(publico, monkeypatch):
    monkeypatch.setenv(sv.LEITURA_PUBLICA_ENV, "1")
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", "chave-ficticia-so-de-teste")
    for nome in (sv.CODIGO_DE_ACESSO_ENV, sv.TETO_GLOBAL_ENV, sv.LEITURAS_POR_SESSAO_ENV):
        monkeypatch.delenv(nome, raising=False)
    return publico


def test_leitura_publica_exige_modo_publico_opt_in_e_chave(monkeypatch, publico):
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", "chave-ficticia-so-de-teste")
    assert not sv.leitura_publica_ativa()  # só a chave não basta: é preciso ligar de propósito
    monkeypatch.setenv(sv.LEITURA_PUBLICA_ENV, "1")
    assert sv.leitura_publica_ativa()
    monkeypatch.delenv("PRICEFLOW_AI_API_KEY")
    assert not sv.leitura_publica_ativa()  # ligada, mas sem chave
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", "chave-ficticia-so-de-teste")
    monkeypatch.setenv(sv.LEITURA_PUBLICA_ENV, "0")
    assert not sv.leitura_publica_ativa()
    monkeypatch.setenv(sv.LEITURA_PUBLICA_ENV, "1")
    monkeypatch.delenv(sv.MODO_PUBLICO_ENV)
    assert not sv.leitura_publica_ativa()  # fora do modo público a regra é a da versão local


def test_com_a_leitura_ligada_a_chave_vem_so_do_ambiente_e_os_limites_sao_menores(leitura, monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("PRICEFLOW_AI_API_KEY=chave-ficticia-do-arquivo-que-nao-vale\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    config = sv.configuracao_publica(tmp_path / "saida")
    assert config.ai_api_key is not None and config.ai_api_key.get_secret_value() == "chave-ficticia-so-de-teste"
    assert config.max_pdf_mb == sv.MAX_PDF_MB_PUBLICO and config.max_paginas == sv.MAX_PAGINAS_PUBLICO
    assert "chave-ficticia" not in repr(config) and "chave-ficticia" not in str(config)  # SecretStr nunca aparece


def test_com_a_leitura_ligada_o_envio_de_pdf_e_liberado_no_servidor(leitura, tmp_path):
    from tests.fixtures.pdf_sintetico import gerar_pdf_m4

    pdf = gerar_pdf_m4(tmp_path / "novo.pdf")
    config = sv.configuracao_publica(tmp_path / "saida")
    assert sv.guardar_pdf("novo.pdf", pdf.read_bytes(), config).is_file()


def test_codigo_de_acesso_compara_em_tempo_constante_e_sem_codigo_ninguem_passa_por_ele(leitura, monkeypatch):
    assert not sv.codigo_de_acesso_exigido() and not sv.codigo_de_acesso_confere("qualquer")
    monkeypatch.setenv(sv.CODIGO_DE_ACESSO_ENV, "abre-te-sesamo")
    assert sv.codigo_de_acesso_exigido()
    assert sv.codigo_de_acesso_confere(" abre-te-sesamo ") and not sv.codigo_de_acesso_confere("errado")
    assert not sv.codigo_de_acesso_confere("")


def test_orcamento_global_reserva_antes_recusa_acima_do_teto_e_acerta_pelo_custo_medido(leitura, monkeypatch):
    from decimal import Decimal as D

    monkeypatch.setenv(sv.TETO_GLOBAL_ENV, "1.00")
    assert sv.gasto_global_publico() == D(0)
    sv.reservar_gasto_publico(D("0.60"))
    assert sv.gasto_global_publico() == D("0.60")
    with pytest.raises(sv.ErroInterface, match="limite de uso"):
        sv.reservar_gasto_publico(D("0.50"))  # 0,60 + 0,50 passa de 1,00: nada é reservado
    assert sv.gasto_global_publico() == D("0.60")
    sv.acertar_gasto_publico(D("0.60"), D("0.20"))  # custo medido menor libera o excedente
    assert sv.gasto_global_publico() == D("0.20")
    sv.acertar_gasto_publico(D("0.10"), None)  # sem medida a reserva fica (conservador)
    sv.acertar_gasto_publico(D("0.10"), D("0.50"))  # nunca aumenta por um custo maior que a reserva
    assert sv.gasto_global_publico() == D("0.20")


def test_leituras_por_sessao_usa_o_padrao_quando_o_valor_e_invalido(leitura, monkeypatch):
    assert sv.leituras_por_sessao() == sv.LEITURAS_POR_SESSAO_PADRAO
    monkeypatch.setenv(sv.LEITURAS_POR_SESSAO_ENV, "1")
    assert sv.leituras_por_sessao() == 1
    monkeypatch.setenv(sv.LEITURAS_POR_SESSAO_ENV, "muitas")
    assert sv.leituras_por_sessao() == sv.LEITURAS_POR_SESSAO_PADRAO


def test_leitura_publica_so_roda_com_estimativa_e_dentro_do_teto_global(leitura, monkeypatch, tmp_path):
    from decimal import Decimal as D

    class Provedor:
        def __getattr__(self, nome):  # qualquer uso do provedor seria uma chamada paga
            raise AssertionError("o provedor não pode ser usado sem reserva de orçamento")

    config = sv.configuracao_publica(tmp_path / "saida")
    pdf = tmp_path / "x.pdf"
    with pytest.raises(sv.ErroInterface, match="estimativa"):
        sv.processar_ao_vivo(pdf, Provedor(), config, custo_confirmado=True)  # type: ignore[arg-type]
    with pytest.raises(sv.ErroInterface, match="confirme o gasto"):
        sv.processar_ao_vivo(pdf, Provedor(), config, custo_confirmado=False, pior_caso_usd=D("0.10"))  # type: ignore[arg-type]
    monkeypatch.setenv(sv.TETO_GLOBAL_ENV, "0.05")
    with pytest.raises(sv.ErroInterface, match="limite de uso"):
        sv.processar_ao_vivo(pdf, Provedor(), config, custo_confirmado=True, pior_caso_usd=D("0.10"))  # type: ignore[arg-type]
    assert sv.gasto_global_publico() == D(0)
