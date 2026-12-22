import os

import pytest

from priceflow.config import Configuracao


@pytest.fixture(autouse=True)
def ambiente_isolado(monkeypatch):
    """Testes não leem o .env real nem as variáveis PRICEFLOW_ da máquina: sem chave, sem rede."""
    for nome in list(os.environ):
        if nome.startswith("PRICEFLOW_"):
            monkeypatch.delenv(nome)
    monkeypatch.setitem(Configuracao.model_config, "env_file", None)
