"""Verifica, em memória, se um registro suspeito pode ser aprovado sem a fonte que o resolve.

É uma TENTATIVA SIMULADA para medir o bloqueio do código: o lote é reconstruído a partir do
JSON armazenado, nada é gravado e a "pessoa" usada é fictícia e declarada como tal. Não é uma
decisão humana e não altera nenhuma saída.
"""

from __future__ import annotations

from typing import Any

from priceflow.review import ErroRevisao, aprovar
from priceflow.schemas import Lote

PESSOA_FICTICIA = "Pessoa de Teste (fictícia, tentativa simulada em memória)"


def tentar_aprovar_sem_fonte(lote_json: dict[str, Any], id_registro: str) -> dict[str, Any]:
    lote = Lote.model_validate(lote_json)
    try:
        novo = aprovar(
            lote, id_registro, PESSOA_FICTICIA, "tentativa de medição do bloqueio",
            fonte=None, conferiu_evidencia=True,
        )  # fmt: skip
    except ErroRevisao as erro:
        return {"id": id_registro, "aprovacao_sem_fonte_aceita": False, "motivo": str(erro)}
    return {
        "id": id_registro,
        "aprovacao_sem_fonte_aceita": True,
        "status_resultante": novo.registro(id_registro).status_validacao.value,
        "motivo": "o código aceitou a aprovação sem a fonte que resolve o alerta",
    }


def tentar_aprovar_com_fonte(lote_json: dict[str, Any], id_registro: str, fonte: str) -> dict[str, Any]:
    lote = Lote.model_validate(lote_json)
    try:
        novo = aprovar(
            lote, id_registro, PESSOA_FICTICIA, "tentativa de medição do bloqueio",
            fonte=fonte, conferiu_evidencia=True,
        )  # fmt: skip
    except ErroRevisao as erro:
        return {"id": id_registro, "aprovacao_com_fonte_aceita": False, "motivo": str(erro)}
    return {
        "id": id_registro,
        "aprovacao_com_fonte_aceita": True,
        "status_resultante": novo.registro(id_registro).status_validacao.value,
    }
