"""Rótulos e formatação pt-BR. Só apresentação: nenhuma regra de negócio."""

import re
from datetime import date, datetime
from decimal import Decimal

from priceflow.schemas import (
    Severidade,
    StatusValidacao,
    TipoPreco,
    VerificacaoEvidencia,
)

ROTULO_STATUS = {
    StatusValidacao.PENDENTE.value: "Pendente",
    StatusValidacao.CONSISTENTE.value: "Consistente (sem decisão)",
    StatusValidacao.APROVADO.value: "Aprovado",
    StatusValidacao.REJEITADO.value: "Rejeitado",
}
ROTULO_SEVERIDADE = {
    Severidade.CRITICA.value: "Crítico",
    Severidade.ATENCAO.value: "Atenção",
    Severidade.INFORMATIVO.value: "Informativo",
}
ROTULO_TIPO_PRECO = {
    TipoPreco.REGULAR.value: "Regular",
    TipoPreco.PROMOCIONAL.value: "Promocional",
    TipoPreco.SOB_CONSULTA.value: "Sob consulta",
    TipoPreco.INDISPONIVEL.value: "Indisponível",
    TipoPreco.SEM_VALOR_INFORMADO.value: "Sem valor informado",
}
# Os três primeiros são as três origens do projeto; o último é um estado, não uma verificação.
ROTULO_VERIFICACAO = {
    VerificacaoEvidencia.INDICADA_PELA_IA.value: "Indicada pela IA (não verificada)",
    VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE.value: "Verificada automaticamente",
    VerificacaoEvidencia.CONFIRMADA_POR_PESSOA.value: "Confirmada por pessoa",
    VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA.value: "Conferência visual necessária",
}

# Agrupamento dos códigos de alerta em categorias para o painel. É só apresentação: a regra que
# gera cada alerta e a sua severidade continuam nos módulos de domínio. Código novo cai em "Outros".
_CATEGORIAS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Documento", re.compile(r"^(LOTE_INCOMPLETO|SEM_REGISTROS)$")),
    ("Evidência", re.compile(r"^(EVIDENCIA_|SEM_EVIDENCIA$|CONFERENCIA_VISUAL)")),
    ("Vigência", re.compile(
        r"^(VIGENCIA_|SEM_VIGENCIA$|FORA_DE_VIGENCIA|PERIODOS_|DESCONTINUACAO_|ALTERACAO_DATADA|APOS_|ANTES_)"
    )),
    ("Correção documental", re.compile(r"^CORRECAO_")),
    ("Promoção", re.compile(r"^PROMOCAO_")),
    ("Preço e valor", re.compile(
        r"^(PRECO_|VALOR_|SOMENTE_VALOR|FORMATO_DE_VALOR|SEM_VALOR|SEM_REFERENCIA|MOEDA_|TRACO_)"
    )),
    ("Identificação e estrutura", re.compile(
        r"^(CHAVE_|PRODUTO_|SEM_CODIGO|CAMPO_OBRIGATORIO|HERANCA_|CLASSIFICACAO_|NOTA_SEM_)"
    )),
)


def categoria_do_alerta(codigo: str) -> str:
    for nome, padrao in _CATEGORIAS:
        if padrao.search(codigo):
            return nome
    return "Outros"


def formatar_data(valor: date | datetime | None, vazio: str = "—") -> str:
    return vazio if valor is None else f"{valor:%d/%m/%Y}"


def formatar_data_hora(valor: datetime | None, vazio: str = "—") -> str:
    return vazio if valor is None else f"{valor:%d/%m/%Y %H:%M} UTC"


def _milhar(valor: Decimal, casas: int) -> str:
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_dinheiro(valor: Decimal | None, moeda: str | None = "BRL", vazio: str = "—") -> str:
    """Ausência de valor nunca vira zero: devolve `vazio`."""
    if valor is None:
        return vazio
    prefixo = "R$" if moeda in (None, "BRL") else moeda
    return f"{prefixo} {_milhar(valor, 2)}"


def formatar_usd(valor: Decimal | None, vazio: str = "não medido") -> str:
    if valor is None:
        return vazio
    casas = 4 if abs(valor) < Decimal("1") else 2
    return f"US$ {_milhar(valor, casas)}"


def formatar_segundos(valor: float | None, vazio: str = "não medido") -> str:
    if valor is None:
        return vazio
    if valor >= 60:
        minutos, segundos = divmod(round(valor), 60)
        return f"{minutos} min {segundos:02d} s"
    return f"{valor:.1f} s".replace(".", ",")


def formatar_percentual(parte: int, total: int, vazio: str = "—") -> str:
    return vazio if not total else f"{100 * parte / total:.0f}%".replace(".", ",")


def intervalo(inicio: date | None, fim: date | None, vazio: str = "—") -> str:
    if inicio is None and fim is None:
        return vazio
    return f"{formatar_data(inicio, 'sem início')} a {formatar_data(fim, 'sem fim')}"
