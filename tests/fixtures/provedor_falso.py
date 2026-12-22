"""Provedor sem rede, para testes. Devolve respostas programadas."""

from pydantic import BaseModel

from priceflow.provider import (
    MotivoParada,
    ProvedorIA,
    RespostaBruta,
    SolicitacaoIA,
    UsoTokens,
)


class ProvedorFalso(ProvedorIA):
    nome = "falso"

    def __init__(self, respostas: list[RespostaBruta], **kwargs):
        super().__init__("modelo-falso", **kwargs)
        self._respostas = list(respostas)
        self.chamadas = 0

    def _invocar(
        self, solicitacao: SolicitacaoIA, modelo_resposta: type[BaseModel]
    ) -> RespostaBruta:
        self.chamadas += 1
        return self._respostas.pop(0)


def resposta(
    texto: str,
    motivo: MotivoParada = MotivoParada.CONCLUIDO,
    uso: UsoTokens = UsoTokens(entrada=10, saida=5, cache_leitura=0, cache_escrita=0),
) -> RespostaBruta:
    return RespostaBruta(texto=texto, motivo_parada=motivo, uso=uso, modelo="modelo-falso")
