"""Adaptador da API da Anthropic (Claude): PDF nativo com saída estruturada.

Único módulo que importa o SDK. O retry de transporte é o do próprio SDK; a validação do
schema é feita localmente pela classe base, independentemente da garantia do fornecedor.
"""

from base64 import standard_b64encode
from typing import Any

import anthropic
from pydantic import BaseModel

from priceflow.config import Configuracao
from priceflow.provider import (
    FalhaComunicacao,
    MotivoParada,
    ParteDocumento,
    ProvedorIA,
    ProvedorNaoConfigurado,
    RespostaBruta,
    SolicitacaoIA,
    UsoTokens,
    registrar_provedor,
)

# Se o modelo recusar por política, a própria API repete a chamada em um modelo alternativo.
# O modelo que respondeu fica registrado nas métricas.
_BETA_FALLBACK = "server-side-fallback-2026-07-01"

_PARADAS = {
    "end_turn": MotivoParada.CONCLUIDO,
    "max_tokens": MotivoParada.LIMITE_TOKENS,
    "refusal": MotivoParada.RECUSA,
}


class ProvedorAnthropic(ProvedorIA):
    nome = "anthropic"

    def __init__(self, config: Configuracao, cliente: Any = None):
        if cliente is None and config.ai_api_key is None:
            raise ProvedorNaoConfigurado("defina PRICEFLOW_AI_API_KEY no .env")
        super().__init__(config.ai_model, tentativas_validacao=config.ai_tentativas_validacao)
        self.effort = config.ai_effort
        if cliente is None:
            workspace = config.ai_workspace_id
            cliente = anthropic.Anthropic(
                api_key=config.ai_api_key.get_secret_value(),
                timeout=config.ai_timeout_s,
                max_retries=config.ai_max_retries,
                default_headers={"anthropic-workspace-id": workspace} if workspace else None,
            )
        self._cliente = cliente

    def _parametros(
        self, solicitacao: SolicitacaoIA, modelo_resposta: type[BaseModel]
    ) -> dict[str, Any]:
        conteudo: list[dict[str, Any]] = []
        for parte in solicitacao.conteudo:
            if isinstance(parte, ParteDocumento):
                conteudo.append(
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": parte.media_type,
                            "data": standard_b64encode(parte.dados).decode("ascii"),
                        },
                    }
                )
            else:
                conteudo.append({"type": "text", "text": parte.texto})
        return {
            "model": self.modelo,
            "system": solicitacao.instrucoes,
            "messages": [{"role": "user", "content": conteudo}],
            "output_config": {
                "effort": self.effort,
                "format": {
                    "type": "json_schema",
                    "schema": anthropic.transform_schema(modelo_resposta),
                },
            },
        }

    def estimar_tokens_entrada(
        self, solicitacao: SolicitacaoIA, modelo_resposta: type[BaseModel]
    ) -> int:
        try:
            contagem = self._cliente.messages.count_tokens(
                **self._parametros(solicitacao, modelo_resposta)
            )
        except anthropic.APIError as erro:
            raise FalhaComunicacao(f"contagem de tokens falhou: {erro}") from erro
        return contagem.input_tokens

    def _invocar(
        self, solicitacao: SolicitacaoIA, modelo_resposta: type[BaseModel]
    ) -> RespostaBruta:
        try:
            with self._cliente.beta.messages.stream(
                **self._parametros(solicitacao, modelo_resposta),
                max_tokens=solicitacao.max_tokens_saida,
                betas=[_BETA_FALLBACK],
                fallbacks="default",
            ) as fluxo:
                mensagem = fluxo.get_final_message()
        except anthropic.APIStatusError as erro:
            raise FalhaComunicacao(f"erro {erro.status_code} da API: {erro.message}") from erro
        except anthropic.APIError as erro:
            raise FalhaComunicacao(f"falha de comunicação: {erro}") from erro

        uso = mensagem.usage
        return RespostaBruta(
            texto="".join(b.text for b in mensagem.content if b.type == "text"),
            motivo_parada=_PARADAS.get(mensagem.stop_reason, MotivoParada.OUTRO),
            uso=UsoTokens(
                entrada=uso.input_tokens,
                saida=uso.output_tokens,  # inclui os tokens de raciocínio
                cache_leitura=uso.cache_read_input_tokens or 0,
                cache_escrita=uso.cache_creation_input_tokens or 0,
            ),
            modelo=mensagem.model,
            id_requisicao=mensagem.id,
        )


registrar_provedor(ProvedorAnthropic.nome, ProvedorAnthropic)
