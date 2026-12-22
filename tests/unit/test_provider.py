import pytest
from pydantic import BaseModel

from priceflow import provider
from priceflow.config import Configuracao
from priceflow.provider import (
    MotivoParada,
    ParteTexto,
    ProvedorNaoConfigurado,
    RespostaIncompleta,
    RespostaInvalida,
    RespostaRecusada,
    SolicitacaoIA,
    UsoTokens,
    criar_provedor,
)
from tests.fixtures.provedor_falso import ProvedorFalso, resposta


class Saida(BaseModel):
    nome: str


SOLICITACAO = SolicitacaoIA(instrucoes="teste", conteudo=(ParteTexto("conteúdo"),))


def test_resposta_valida():
    resultado = ProvedorFalso([resposta('{"nome": "x"}')]).gerar_estruturado(SOLICITACAO, Saida)
    assert resultado.dados == Saida(nome="x")
    assert (resultado.tentativas, resultado.uso.entrada, resultado.provedor) == (1, 10, "falso")


def test_resposta_invalida_repete_e_soma_o_uso():
    provedor = ProvedorFalso([resposta("não é json"), resposta('{"nome": "x"}')])
    resultado = provedor.gerar_estruturado(SOLICITACAO, Saida)
    assert (resultado.tentativas, resultado.uso.entrada, resultado.uso.saida) == (2, 20, 10)


def test_tentativas_sao_limitadas():
    provedor = ProvedorFalso([resposta("{}"), resposta("{}")], tentativas_validacao=2)
    with pytest.raises(RespostaInvalida) as erro:
        provedor.gerar_estruturado(SOLICITACAO, Saida)
    assert (provedor.chamadas, erro.value.tentativas, erro.value.uso.entrada) == (2, 2, 20)


@pytest.mark.parametrize(
    ("motivo", "excecao"),
    [
        (MotivoParada.RECUSA, RespostaRecusada),
        (MotivoParada.LIMITE_TOKENS, RespostaIncompleta),
        (MotivoParada.OUTRO, RespostaIncompleta),
    ],
)
def test_parada_anormal_nao_repete_mesmo_com_json_valido(motivo, excecao):
    provedor = ProvedorFalso([resposta('{"nome": "x"}', motivo)])
    with pytest.raises(excecao):
        provedor.gerar_estruturado(SOLICITACAO, Saida)
    assert provedor.chamadas == 1


def test_uso_desconhecido_nao_vira_zero():
    provedor = ProvedorFalso([resposta("{}", uso=UsoTokens()), resposta('{"nome": "x"}')])
    assert provedor.gerar_estruturado(SOLICITACAO, Saida).uso.entrada is None


def test_sem_configuracao_falha_com_mensagem_clara():
    with pytest.raises(ProvedorNaoConfigurado, match="PRICEFLOW_AI_PROVIDER"):
        criar_provedor(Configuracao(_env_file=None))


def test_troca_de_provedor_so_por_configuracao(monkeypatch):
    monkeypatch.setitem(provider._FABRICAS, "falso", lambda config: ProvedorFalso([]))
    config = Configuracao(_env_file=None, ai_provider="falso", ai_model="qualquer")
    assert isinstance(criar_provedor(config), ProvedorFalso)
