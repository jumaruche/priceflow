from decimal import Decimal

from priceflow.costs import RegistroCustos, calcular_usd
from priceflow.provider import UsoTokens


def test_custo_pela_tabela():
    uso = UsoTokens(entrada=1_000_000, saida=1_000_000, cache_leitura=1_000_000, cache_escrita=0)
    assert calcular_usd("claude-sonnet-5-5", uso) == Decimal("12.100000")  # 2 + 10 + 0,10


def test_modelo_desconhecido_ou_uso_incompleto_nao_vira_zero():
    assert calcular_usd("modelo-inexistente", UsoTokens(entrada=10, saida=10)) is None
    assert calcular_usd("claude-sonnet-5-5", UsoTokens(entrada=None, saida=10)) is None


def test_registro_acumula_e_ignora_chamada_sem_custo(tmp_path):
    registro = RegistroCustos(tmp_path / "custos.jsonl")
    assert registro.total_usd() == 0
    registro.registrar(finalidade="a", modelo="claude-sonnet-5-5", uso=UsoTokens(entrada=1_000_000, saida=0))
    registro.registrar(finalidade="b", modelo="claude-sonnet-5-5", uso=None, erro="timeout")
    assert registro.total_usd() == Decimal("2")
    assert [x["erro"] for x in registro.linhas()] == ["", "timeout"]
