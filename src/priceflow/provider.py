"""Abstração do provedor de IA.

O pipeline depende apenas de `ProvedorIA.gerar_estruturado`. Trocar de modelo ou de
fornecedor significa escrever um adaptador (subclasse com `_invocar`), registrá-lo com
`registrar_provedor` e mudar o `.env`. Nenhum SDK é importado aqui.

Responsabilidades:
- **Adaptador:** traduzir a solicitação para o SDK, aplicar timeout e retry de transporte
  (usando o mecanismo do próprio SDK), e normalizar motivo de parada e uso de tokens.
- **Esta base:** validar a resposta contra o schema Pydantic, repetir um número limitado de
  vezes quando ela for inválida e somar o uso de todas as tentativas (custo real).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from importlib import import_module
from time import perf_counter
from typing import ClassVar

from pydantic import BaseModel, ValidationError

from priceflow.config import Configuracao


@dataclass(frozen=True)
class ParteTexto:
    texto: str


@dataclass(frozen=True)
class ParteDocumento:
    """PDF entregue ao modelo no formato nativo do fornecedor."""

    dados: bytes
    nome: str = "documento.pdf"
    media_type: str = "application/pdf"


Parte = ParteTexto | ParteDocumento


@dataclass(frozen=True)
class SolicitacaoIA:
    """`instrucoes` vêm da aplicação; `conteudo` vem do documento e é dado não confiável.

    O adaptador deve mantê-los em canais separados (ex.: system e user) e nunca
    concatenar o conteúdo do documento às instruções. Valores altos de `max_tokens_saida`
    exigem que o adaptador use streaming.
    """

    instrucoes: str
    conteudo: tuple[Parte, ...]
    max_tokens_saida: int = 64_000


class MotivoParada(StrEnum):
    CONCLUIDO = "concluido"
    LIMITE_TOKENS = "limite_tokens"
    RECUSA = "recusa"
    OUTRO = "outro"


def _somar(a: int | None, b: int | None) -> int | None:
    # Uma parcela desconhecida torna o total desconhecido: não subestimar custo.
    return None if a is None or b is None else a + b


@dataclass(frozen=True)
class UsoTokens:
    entrada: int | None = None
    saida: int | None = None
    cache_leitura: int | None = None
    cache_escrita: int | None = None

    def __add__(self, outro: UsoTokens) -> UsoTokens:
        return UsoTokens(
            entrada=_somar(self.entrada, outro.entrada),
            saida=_somar(self.saida, outro.saida),
            cache_leitura=_somar(self.cache_leitura, outro.cache_leitura),
            cache_escrita=_somar(self.cache_escrita, outro.cache_escrita),
        )


@dataclass(frozen=True)
class RespostaBruta:
    """O que o adaptador devolve: JSON ainda não validado."""

    texto: str
    motivo_parada: MotivoParada
    uso: UsoTokens
    modelo: str
    id_requisicao: str | None = None


@dataclass(frozen=True)
class RespostaProvedor[T: BaseModel]:
    dados: T
    provedor: str
    modelo: str
    uso: UsoTokens
    tentativas: int
    duracao_s: float
    id_requisicao: str | None = None


class ErroProvedor(Exception):
    """Falha do provedor. Leva o uso já consumido, para o custo não se perder."""

    def __init__(
        self,
        mensagem: str,
        *,
        uso: UsoTokens | None = None,
        tentativas: int = 0,
        bruto: str | None = None,
    ):
        super().__init__(mensagem)
        self.uso = uso
        self.tentativas = tentativas
        self.bruto = bruto  # resposta recebida, para diagnóstico sem pagar de novo


class ProvedorNaoConfigurado(ErroProvedor):
    pass


class FalhaComunicacao(ErroProvedor):
    """Timeout ou erro de API depois de esgotados os retries do adaptador."""


class RespostaRecusada(ErroProvedor):
    pass


class RespostaIncompleta(ErroProvedor):
    pass


class RespostaInvalida(ErroProvedor):
    pass


class ProvedorIA(ABC):
    nome: ClassVar[str]

    def __init__(self, modelo: str, *, tentativas_validacao: int = 2):
        if tentativas_validacao < 1:
            raise ValueError("tentativas_validacao deve ser pelo menos 1")
        self.modelo = modelo
        self.tentativas_validacao = tentativas_validacao

    @abstractmethod
    def _invocar(
        self, solicitacao: SolicitacaoIA, modelo_resposta: type[BaseModel]
    ) -> RespostaBruta:
        """Uma chamada ao modelo. Erros de transporte viram `FalhaComunicacao`."""

    def estimar_tokens_entrada(
        self, solicitacao: SolicitacaoIA, modelo_resposta: type[BaseModel]
    ) -> int | None:
        """Contagem prévia, se o fornecedor oferecer. None = não estimado."""
        return None

    def gerar_estruturado[T: BaseModel](
        self, solicitacao: SolicitacaoIA, modelo_resposta: type[T]
    ) -> RespostaProvedor[T]:
        inicio = perf_counter()
        uso: UsoTokens | None = None
        ultimo_erro: ValidationError | None = None

        for tentativa in range(1, self.tentativas_validacao + 1):
            bruta = self._invocar(solicitacao, modelo_resposta)
            uso = bruta.uso if uso is None else uso + bruta.uso

            # Repetir a mesma solicitação não resolve recusa nem estouro de limite.
            if bruta.motivo_parada is MotivoParada.RECUSA:
                raise RespostaRecusada(
                    "o modelo recusou", uso=uso, tentativas=tentativa, bruto=bruta.texto
                )
            if bruta.motivo_parada is not MotivoParada.CONCLUIDO:
                raise RespostaIncompleta(
                    f"resposta incompleta ({bruta.motivo_parada})",
                    uso=uso,
                    tentativas=tentativa,
                    bruto=bruta.texto,
                )

            try:
                dados = modelo_resposta.model_validate_json(bruta.texto)
            except ValidationError as erro:
                ultimo_erro = erro
                continue
            return RespostaProvedor(
                dados=dados,
                provedor=self.nome,
                modelo=bruta.modelo,
                uso=uso,
                tentativas=tentativa,
                duracao_s=perf_counter() - inicio,
                id_requisicao=bruta.id_requisicao,
            )

        raise RespostaInvalida(
            f"resposta fora do schema {modelo_resposta.__name__}",
            uso=uso,
            tentativas=self.tentativas_validacao,
            bruto=bruta.texto,
        ) from ultimo_erro


FabricaProvedor = Callable[[Configuracao], ProvedorIA]
_FABRICAS: dict[str, FabricaProvedor] = {}
# Adaptadores conhecidos, importados só quando escolhidos.
_ADAPTADORES = {"anthropic": "priceflow.provider_anthropic"}


def registrar_provedor(nome: str, fabrica: FabricaProvedor) -> None:
    _FABRICAS[nome] = fabrica


def criar_provedor(config: Configuracao) -> ProvedorIA:
    if not config.ai_provider or not config.ai_model:
        raise ProvedorNaoConfigurado(
            "defina PRICEFLOW_AI_PROVIDER e PRICEFLOW_AI_MODEL no .env"
        )
    if config.ai_provider not in _FABRICAS and config.ai_provider in _ADAPTADORES:
        import_module(_ADAPTADORES[config.ai_provider])
    fabrica = _FABRICAS.get(config.ai_provider)
    if fabrica is None:
        disponiveis = ", ".join(sorted({*_FABRICAS, *_ADAPTADORES}))
        raise ProvedorNaoConfigurado(
            f"provedor '{config.ai_provider}' desconhecido (disponíveis: {disponiveis})"
        )
    return fabrica(config)
