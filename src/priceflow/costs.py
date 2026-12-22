"""Custo estimado por tabela de preços e registro acumulado das chamadas.

O valor é calculado a partir do uso informado pela API e da tabela abaixo; não é a fatura.
Modelo fora da tabela fica sem estimativa, nunca com custo zero.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from priceflow.provider import UsoTokens

# US$ por milhão de tokens: entrada, saída, leitura de cache, escrita de cache (5 min).
# Fonte: platform.claude.com/docs/en/about-claude/pricing, consultada em 21/12/2026.
_TABELA = {
    "claude-sonnet-5-5": ("2", "10", "0.10", "2.50"),
    "claude-sonnet-5": ("2", "10", "0.20", "2.50"),
}
_MILHAO = Decimal(1_000_000)


def calcular_usd(modelo: str, uso: UsoTokens) -> Decimal | None:
    precos = _TABELA.get(modelo)
    parcelas = (uso.entrada, uso.saida, uso.cache_leitura, uso.cache_escrita)
    if precos is None or uso.entrada is None or uso.saida is None:
        return None
    total = sum(
        Decimal(preco) * (tokens or 0) for preco, tokens in zip(precos, parcelas, strict=True)
    )
    return (total / _MILHAO).quantize(Decimal("0.000001"))


class RegistroCustos:
    """Arquivo JSON Lines com uma linha por chamada paga."""

    def __init__(self, caminho: Path):
        self.caminho = caminho

    def linhas(self) -> list[dict]:
        if not self.caminho.is_file():
            return []
        return [json.loads(x) for x in self.caminho.read_text(encoding="utf-8").splitlines() if x]

    def total_usd(self) -> Decimal:
        """Soma do que pôde ser calculado. Chamadas sem uso informado não entram."""
        return sum(
            (Decimal(x["custo_usd"]) for x in self.linhas() if x["custo_usd"] is not None),
            Decimal(0),
        )

    def registrar(self, *, finalidade: str, modelo: str, uso: UsoTokens | None, erro: str = ""):
        custo = None if uso is None else calcular_usd(modelo, uso)
        linha = {
            "quando": datetime.now(UTC).isoformat(timespec="seconds"),
            "finalidade": finalidade,
            "modelo": modelo,
            "tokens_entrada": None if uso is None else uso.entrada,
            "tokens_saida": None if uso is None else uso.saida,
            "custo_usd": None if custo is None else str(custo),
            "erro": erro,
        }
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with self.caminho.open("a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(linha, ensure_ascii=False) + "\n")
