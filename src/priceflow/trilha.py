"""Auxiliares comuns às etapas da M4: alertas, eventos de auditoria e texto normalizado.

Cada etapa é dona de um conjunto de códigos de alerta. Ao rodar de novo, apaga só os seus
códigos e recalcula, o que torna a etapa idempotente. Os eventos de auditoria descrevem
apenas o que mudou.
"""

import re
import unicodedata
from collections.abc import Iterable
from datetime import UTC, datetime

from priceflow.schemas import Alerta, EtapaAuditoria, EventoAuditoria, Severidade


def agora() -> datetime:
    return datetime.now(UTC)


def alerta(codigo: str, explicacao: str, severidade: Severidade) -> Alerta:
    return Alerta(codigo=codigo, explicacao=explicacao, severidade=severidade)


def normalizar(texto: str | None) -> str:
    """Minúsculas, sem acentos, pontuação vira espaço e espaços são compactados."""
    if not texto:
        return ""
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^0-9a-z]+", " ", sem_acento.casefold()).split())


def tokens(texto: str | None) -> frozenset[str]:
    return frozenset(normalizar(texto).split())


def trocar_alertas(
    atuais: Iterable[Alerta], codigos_da_etapa: Iterable[str], novos: Iterable[Alerta]
) -> tuple[Alerta, ...]:
    """Mantém os alertas de outras etapas e substitui os da etapa."""
    donos = set(codigos_da_etapa)
    mantidos = [a for a in atuais if a.codigo not in donos]
    return (*mantidos, *novos)


def evento(
    etapa: EtapaAuditoria, regra: str, quando: datetime, **campos: object
) -> EventoAuditoria:
    return EventoAuditoria(etapa=etapa, regra=regra, quando=quando, **campos)  # type: ignore[arg-type]


def eventos_de_alertas(
    etapa: EtapaAuditoria,
    quando: datetime,
    id_registro: str | None,
    antes: Iterable[Alerta],
    depois: Iterable[Alerta],
    *,
    estado_anterior: str | None = None,
    estado_posterior: str | None = None,
) -> list[EventoAuditoria]:
    """Um evento por alerta que apareceu ou sumiu."""
    a = {(x.codigo, x.severidade, x.explicacao) for x in antes}
    d = {(x.codigo, x.severidade, x.explicacao) for x in depois}
    eventos = []
    for codigo, severidade, explicacao in sorted(d - a):
        eventos.append(
            evento(
                etapa, codigo, quando, id_registro=id_registro, campo="motivo_alerta",
                valor_novo=f"{severidade.value}: {explicacao}",
                estado_anterior=estado_anterior, estado_posterior=estado_posterior,
            )  # fmt: skip
        )
    for codigo, severidade, explicacao in sorted(a - d):
        eventos.append(
            evento(
                etapa, codigo, quando, id_registro=id_registro, campo="motivo_alerta",
                valor_anterior=f"{severidade.value}: {explicacao}",
                estado_anterior=estado_anterior, estado_posterior=estado_posterior,
            )  # fmt: skip
        )
    return eventos
