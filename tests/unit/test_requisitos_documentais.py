"""M7: requisitos documentais do case (R01–R08, R21) verificados com dados INVENTADOS.

Cada teste cita o ID da especificação. Nenhum código, produto, preço ou texto do PDF do case é usado:
o que se verifica é o comportamento genérico (preservar, não inventar, não aplicar sem permissão).
"""

from decimal import Decimal

from priceflow.schemas import OrigemPreco, Severidade, SituacaoCondicao, TipoNota
from tests.fixtures.extracoes import nota
from tests.fixtures.m4 import construir, it

D = Decimal

TEXTOS = {
    "imposto": "Preços em reais, por unidade, sem imposto X. O imposto X de 5% é destacado na nota fiscal.",
    "frete": "Preços para entrega na cidade Alfa. Para outras cidades, o frete é cotado à parte.",
    "prazo": "Prazo de produção: 45 dias úteis após a confirmação do pedido.",
    "pagamento": "Pagamento: 30% de sinal e o restante na entrega. Desconto de 3% para pagamento à vista.",
    "cliente": "Material do cliente: usar o preço da Grade 1 e somar 8%.",
    "medidas": "Medidas em centímetros, com variação de até 2 cm.",
    "vigente": "Preços sujeitos a alteração sem aviso. Vale a tabela vigente na data do pedido.",
    "legenda": "Grade 1: material A; Grade 2: material B; Grade 3: material C.",
    "nao_inclusos": "Itens decorativos não inclusos.",
}


def _lote_com(*chaves, tipos=None):
    tipos = tipos or {}
    notas = [nota(tipos.get(c, TipoNota.CONDICAO_COMERCIAL), TEXTOS[c]) for c in chaves]
    return construir([it(grade="Grade 1", valor="1.000,00"), it(grade="Grade 2", valor="1.100,00")], notas)


def test_R01_versao_e_versao_substituida_sao_preservadas_sem_inventar_a_anterior():
    lote = construir(
        [it(grade="Grade 1", valor="1.000,00")], substitui="Tabela 8",
    )
    assert lote.documento.tabela_versao == "Tabela 9"
    assert lote.documento.versao_substituida == "Tabela 8"
    assert len(lote.registros) == 1  # nenhum registro da versão anterior foi criado


def test_R01_sem_versao_substituida_o_campo_fica_nulo():
    lote = construir([it()], substitui="")
    assert lote.documento.versao_substituida is None


def test_R02_R03_R04_condicoes_comerciais_sao_registradas_sem_alterar_nem_criar_preco():
    chaves = ("imposto", "frete", "prazo", "pagamento")
    antes = construir([it(grade="Grade 1", valor="1.000,00"), it(grade="Grade 2", valor="1.100,00")])
    lote = _lote_com(*chaves)
    assert [r.preco for r in lote.registros] == [r.preco for r in antes.registros] == [D("1000.00"), D("1100.00")]
    assert [c.texto_original for c in lote.condicoes] == [TEXTOS[c] for c in chaves]  # texto original preservado
    assert all(c.situacao is SituacaoCondicao.INFORMATIVA for c in lote.condicoes)
    assert all(r.origem_preco is OrigemPreco.EXPLICITO for r in lote.registros)  # nada derivado
    assert not any(a.severidade is Severidade.CRITICA for r in lote.registros for a in r.motivo_alerta)


def test_R05_regra_de_material_do_cliente_e_registrada_mas_nao_gera_preco_derivado():
    lote = _lote_com("cliente")
    assert len(lote.registros) == 2
    assert all(r.origem_preco is not OrigemPreco.DERIVADO for r in lote.registros)
    assert D("1080.00") not in {r.preco for r in lote.registros}  # grade 1 + 8% não foi calculado
    assert any("8%" in c.texto_original for c in lote.condicoes)


def test_R06_medidas_impressas_sao_preservadas_e_a_tolerancia_fica_como_condicao():
    lote = construir(
        [it(grade="Grade 1", valor="1.000,00", medidas_cm="180 × 90 × 85")],
        [nota(TipoNota.OBSERVACAO, TEXTOS["medidas"])],
    )
    assert lote.registros[0].medidas_cm == "180 × 90 × 85"
    assert lote.condicoes[0].tipo == "observacao" and "2 cm" in lote.condicoes[0].texto_original


def test_R07_tabela_vigente_na_data_do_pedido_fica_registrada_e_a_data_de_referencia_e_explicita():
    lote = _lote_com("vigente")
    assert lote.data_referencia == lote.documento.vigencia_inicio
    assert lote.condicoes[0].texto_original == TEXTOS["vigente"]


def test_R08_legenda_de_grades_e_preservada_como_legenda():
    lote = _lote_com("legenda", tipos={"legenda": TipoNota.LEGENDA})
    (condicao,) = lote.condicoes
    assert condicao.tipo == "legenda" and "Grade 2: material B" in condicao.texto_original
    assert {r.grade_tecido for r in lote.registros} == {"Grade 1", "Grade 2"}  # identificação de grade mantida


def test_R21_observacao_nao_monetaria_nao_vira_variante():
    lote = _lote_com("nao_inclusos", tipos={"nao_inclusos": TipoNota.OBSERVACAO})
    assert len(lote.registros) == 2
    assert lote.condicoes[0].tipo == "observacao"
