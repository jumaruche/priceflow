"""Atalhos para testar a M4 com dados inventados."""

from datetime import UTC, date, datetime

from priceflow.commercial import aplicar_regras_comerciais
from priceflow.evidence import verificar_evidencias
from priceflow.reconciliation import reconciliar
from priceflow.schemas import Lote
from priceflow.validation import validar
from priceflow.schemas import PapelEvidencia, TrechoExtraido
from tests.fixtures.extracoes import bloco, documento, extracao, item, preco

AGORA = datetime(2030, 2, 1, 12, 0, tzinfo=UTC)

# Página textual com tabela de cinco colunas e uma linha por produto, como dado de teste.
TABELA = (
    "Tabela de teste vigência a partir de 04/01/2030\n"
    "Código Produto Configuração Medidas Grade 1 Grade 2 Grade 3\n"
    "AA-1 Sofá Alfa\n"
    "2 lugares 180 x 90 1.000,00 1.100,00 1.200,00\n"
    "BB-2 Mesa Beta\n"
    "única 100 x 60 2.000,00 2.100,00 2.200,00\n"
)


def construir(
    itens, notas=(), *, textos=None, tipos=None, paginas=(1,), vigencia="a partir de 04/01/2030",
    data_referencia: date | None = None, declaradas=None, comercial=True, evidencias=True, validacao=True,
    substitui="",
) -> Lote:
    doc = documento(len(paginas), textos if textos is not None else {1: TABELA}, tipos)
    lote = reconciliar(
        doc, [(bloco(1, len(paginas)), extracao(itens, notas, declaradas or paginas, vigencia, substitui=substitui))], data_referencia
    )
    if comercial:
        lote = aplicar_regras_comerciais(lote, AGORA)
    if evidencias:
        lote = verificar_evidencias(lote, doc, AGORA)
    if validacao:
        lote = validar(lote, quando=AGORA)
    return lote


def it(codigo="AA-1", grade="Grade 2", valor="1.100,00", trecho=None, **kw):
    """Registro da tabela TABELA: o trecho padrão é o próprio valor."""
    campos = dict(
        codigo=codigo, produto="Sofá Alfa", configuracao="2 lugares", medidas_cm="180 x 90",
        grade_tecido=grade, precos=[preco(valor)],
        evidencias=(TrechoExtraido(pagina=1, trecho=trecho or valor, papel=PapelEvidencia.VALOR),),
    )  # fmt: skip
    return item(**(campos | kw))


def tres(**no_segundo):
    """As três colunas da linha AA-1 de TABELA; `no_segundo` altera só o registro da coluna 2."""
    return [
        it(grade="Grade 1", valor="1.000,00"),
        it(**({"grade": "Grade 2", "valor": "1.100,00"} | no_segundo)),
        it(grade="Grade 3", valor="1.200,00"),
    ]
