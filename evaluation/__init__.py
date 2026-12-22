"""Avaliação (missão M5): compara saídas armazenadas do pipeline com o gabarito.

Este pacote é o único que lê `tests/golden/`. Fica fora de `src/`, e a aplicação nunca o importa
(há teste de guardrail). Não faz chamadas de rede e não altera as saídas que avalia.
"""
