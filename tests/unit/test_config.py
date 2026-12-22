from priceflow.config import Configuracao


def test_le_ambiente_e_nao_expoe_a_chave(monkeypatch):
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", "valor-ficticio-de-teste")
    monkeypatch.setenv("PRICEFLOW_AI_MODEL", "modelo-x")
    config = Configuracao(_env_file=None)

    assert config.ai_model == "modelo-x"
    assert config.ai_api_key.get_secret_value() == "valor-ficticio-de-teste"
    assert "valor-ficticio-de-teste" not in repr(config)
    assert "valor-ficticio-de-teste" not in config.model_dump_json()


def test_variavel_vazia_conta_como_ausente(monkeypatch):
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", "")
    assert Configuracao(_env_file=None).ai_api_key is None
