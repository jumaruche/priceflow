"""Adaptador da Anthropic com cliente simulado: nenhuma chamada real é feita."""

import base64
from contextlib import contextmanager
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import BaseModel

from priceflow.config import Configuracao
from priceflow.provider import (
    FalhaComunicacao,
    ParteDocumento,
    ParteTexto,
    ProvedorNaoConfigurado,
    RespostaIncompleta,
    RespostaRecusada,
    SolicitacaoIA,
    criar_provedor,
)
from priceflow.provider_anthropic import ProvedorAnthropic


class Saida(BaseModel):
    nome: str


def mensagem(texto='{"nome": "x"}', parada="end_turn"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=texto)],
        stop_reason=parada,
        usage=SimpleNamespace(
            input_tokens=100, output_tokens=20, cache_read_input_tokens=None, cache_creation_input_tokens=None
        ),
        model="claude-sonnet-5-5",
        id="msg_teste",
    )


class ClienteSimulado:
    def __init__(self, resposta=None, erro=None):
        self.chamadas, self._resposta, self._erro = [], resposta, erro
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))
        self.messages = SimpleNamespace(count_tokens=self._contar)

    @contextmanager
    def _stream(self, **kwargs):
        self.chamadas.append(kwargs)
        if self._erro:
            raise self._erro
        yield SimpleNamespace(get_final_message=lambda: self._resposta)

    def _contar(self, **kwargs):
        self.chamadas.append({"contagem": kwargs})
        return SimpleNamespace(input_tokens=777)


SOLICITACAO = SolicitacaoIA(
    instrucoes="instruções", conteudo=(ParteDocumento(b"%PDF-teste"), ParteTexto("pedido")), max_tokens_saida=1234
)


def provedor(cliente):
    return ProvedorAnthropic(Configuracao(ai_model="claude-sonnet-5-5", ai_effort="low"), cliente=cliente)


def test_monta_a_requisicao_com_pdf_nativo_e_schema():
    cliente = ClienteSimulado(mensagem())
    resultado = provedor(cliente).gerar_estruturado(SOLICITACAO, Saida)

    (chamada,) = cliente.chamadas
    documento, texto = chamada["messages"][0]["content"]  # documento antes do texto
    assert documento["type"] == "document" and texto == {"type": "text", "text": "pedido"}
    assert base64.b64decode(documento["source"]["data"]) == b"%PDF-teste"
    assert documento["source"]["media_type"] == "application/pdf"
    assert chamada["system"] == "instruções" and chamada["max_tokens"] == 1234
    assert chamada["output_config"]["effort"] == "low"
    formato = chamada["output_config"]["format"]
    assert formato["type"] == "json_schema" and formato["schema"]["properties"]["nome"]
    assert chamada["fallbacks"] == "default" and "thinking" not in chamada

    assert resultado.dados == Saida(nome="x")
    assert (resultado.uso.entrada, resultado.uso.saida, resultado.uso.cache_leitura) == (100, 20, 0)
    assert (resultado.modelo, resultado.id_requisicao) == ("claude-sonnet-5-5", "msg_teste")


def test_contagem_previa_usa_a_mesma_requisicao():
    cliente = ClienteSimulado()
    assert provedor(cliente).estimar_tokens_entrada(SOLICITACAO, Saida) == 777
    enviado = cliente.chamadas[0]["contagem"]
    assert enviado["messages"][0]["content"][0]["type"] == "document" and "max_tokens" not in enviado


@pytest.mark.parametrize(
    ("parada", "excecao"), [("max_tokens", RespostaIncompleta), ("refusal", RespostaRecusada)]
)
def test_parada_anormal(parada, excecao):
    with pytest.raises(excecao):
        provedor(ClienteSimulado(mensagem(parada=parada))).gerar_estruturado(SOLICITACAO, Saida)


def test_erro_da_api_vira_falha_de_comunicacao():
    erro = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://exemplo.invalido"))
    with pytest.raises(FalhaComunicacao):
        provedor(ClienteSimulado(erro=erro)).gerar_estruturado(SOLICITACAO, Saida)


def test_exige_chave_e_e_criado_pela_configuracao():
    with pytest.raises(ProvedorNaoConfigurado, match="API_KEY"):
        ProvedorAnthropic(Configuracao(ai_model="m"))
    config = Configuracao(ai_provider="anthropic", ai_model="m", ai_api_key="chave-ficticia")
    assert isinstance(criar_provedor(config), ProvedorAnthropic)
