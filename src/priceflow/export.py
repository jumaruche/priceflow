"""Exportação XLSX: planilha de conferência e planilha de publicação.

Duas planilhas, com finalidades diferentes e nunca confundidas:

- **Conferência** (`exportar_conferencia`): TODOS os registros, inclusive os pendentes,
  rejeitados e com alerta crítico, com valor impresso, valor original, preço reconciliado,
  status, evidências e alertas. É a planilha de trabalho de quem revisa. Nunca é publicada.
- **Publicação** (`exportar_publicacao`): só registros `aprovado` e aplicáveis na data de
  publicação, com o preço do período vigente nessa data. Se o lote não foi aprovado por
  inteiro, o arquivo e a aba Conferência dizem PARCIAL e listam o que ficou de fora. A publicação
  é recusada antes do início da vigência e para lote incompleto.

A conferência tem as abas Precos, Vigencias, Excecoes, Condicoes e Resumo. A publicação tem três
abas (Tabela de preços, Condições comerciais e Conferência), pensadas para quem usa a tabela. Preço
é célula numérica ou vazia, nunca texto nem zero. Todo texto é gravado como texto literal, o que
impede que o Excel interprete conteúdo do PDF como fórmula.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from priceflow.commercial import PRECEDENCIA_DE_VIGENCIA, aplicavel_em, impedimentos_de_vigencia
from priceflow.schemas import (
    AcaoRevisao,
    Lote,
    OrigemPreco,
    PapelEvidencia,
    RegistroPreco,
    Severidade,
    SituacaoCondicao,
    StatusValidacao,
    StatusPagina,
    TipoPreco,
    VerificacaoEvidencia,
)

_ILEGAIS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_CABECALHO = PatternFill("solid", fgColor="DDE6F0")
_AVISO = PatternFill("solid", fgColor="FDE9D9")
_ORDEM = {Severidade.CRITICA: 0, Severidade.ATENCAO: 1, Severidade.INFORMATIVO: 2}
_ROTULO_VERIFICACAO = {
    VerificacaoEvidencia.INDICADA_PELA_IA: "indicada pela IA (não verificada)",
    VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA: "conferência visual necessária",
    VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE: "verificada automaticamente",
    VerificacaoEvidencia.CONFIRMADA_POR_PESSOA: "confirmada por pessoa",
}


class ErroPublicacao(Exception):
    """A publicação não pode ser gerada nas condições pedidas."""


@dataclass(frozen=True)
class ResultadoPublicacao:
    arquivo: Path
    integral: bool
    incluidos: int
    excluidos: tuple[tuple[str, str], ...]  # (id_registro, motivo)


# ------------------------------------------------------------------- planilha


def _celula(planilha: Worksheet, linha: int, coluna: int, valor: Any) -> Cell:
    celula = planilha.cell(row=linha, column=coluna)
    if isinstance(valor, str):
        celula.value = _ILEGAIS.sub("", valor)
        celula.data_type = "s"  # texto literal: "=..." não vira fórmula
    elif valor is not None:
        celula.value = valor
        if isinstance(valor, date):
            celula.number_format = "dd/mm/yyyy"
    return celula


def _escrever(planilha: Worksheet, cabecalho: list[str], linhas: list[list[Any]]) -> None:
    for coluna, titulo in enumerate(cabecalho, start=1):
        celula = _celula(planilha, 1, coluna, titulo)
        celula.font, celula.fill = Font(bold=True), _CABECALHO
    for numero, linha in enumerate(linhas, start=2):
        for coluna, valor in enumerate(linha, start=1):
            _celula(planilha, numero, coluna, valor).alignment = Alignment(
                vertical="top", wrap_text=isinstance(valor, str) and len(valor) > 40
            )
    planilha.freeze_panes = "A2"
    planilha.auto_filter.ref = planilha.dimensions
    for coluna in range(1, len(cabecalho) + 1):
        tamanho = max(
            (
                len(str(linha[0].value or ""))
                for linha in planilha.iter_rows(
                    min_row=1, max_row=min(planilha.max_row, 60), min_col=coluna, max_col=coluna
                )
            ),
            default=10,
        )
        planilha.column_dimensions[get_column_letter(coluna)].width = min(max(tamanho + 2, 10), 48)


def _formatar_preco(planilha: Worksheet, coluna: int) -> None:
    for linha in range(2, planilha.max_row + 1):
        planilha.cell(row=linha, column=coluna).number_format = "#,##0.00"


# ----------------------------------------------------------------- campos comuns


def _impresso(r: RegistroPreco) -> str:
    return " ; ".join(f"{v.texto}{' (riscado)' if v.riscado else ''}" for v in r.valores_impressos)


def _verificacao(r: RegistroPreco) -> str:
    """Melhor estado das evidências de valor; o que não foi comprovado nunca aparece como tal."""
    estados = {e.verificacao for e in r.evidencias if e.papel is PapelEvidencia.VALOR}
    for estado in (
        VerificacaoEvidencia.CONFIRMADA_POR_PESSOA,
        VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE,
        VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA,
        VerificacaoEvidencia.INDICADA_PELA_IA,
    ):
        if estado in estados:
            return _ROTULO_VERIFICACAO[estado]
    return "sem evidência de valor"


def _decisao(r: RegistroPreco) -> tuple[str | None, str | None]:
    if not r.revisao:
        return None, None
    ultimo = r.revisao[-1]
    return (
        f"{ultimo.acao.value} por {ultimo.responsavel} em {ultimo.data:%Y-%m-%d %H:%M} UTC",
        ultimo.motivo + (f" (fonte: {ultimo.fonte})" if ultimo.fonte else ""),
    )


def _paginas(r: RegistroPreco) -> str:
    return ", ".join(str(p) for p in r.pagina_origem)


def _aba_vigencias(livro: Workbook, registros: list[RegistroPreco]) -> None:
    aba = livro.create_sheet("Vigencias")
    _escrever(
        aba,
        ["ID", "Código", "Produto", "Variação", "Início", "Fim", "Tipo de preço", "Preço",
         "Regra", "Justificativa", "Página", "Status do registro"],
        [
            [r.id_registro, r.codigo, r.produto, r.variacao, p.inicio, p.fim, p.tipo_preco.value,
             p.preco, p.regra, p.justificativa, _paginas(r), r.status_validacao.value]
            for r in registros
            for p in r.periodos
        ],
    )  # fmt: skip
    _formatar_preco(aba, 8)


def _aba_condicoes(livro: Workbook, lote: Lote) -> None:
    aba = livro.create_sheet("Condicoes")
    _escrever(
        aba,
        ["ID", "Tipo", "Texto original", "Parâmetros", "Página", "Situação", "Motivo",
         "Registros afetados"],
        [
            [c.id_condicao, c.tipo, c.texto_original,
             "; ".join(f"{k}: {v}" for k, v in c.parametros.items()),
             ", ".join(map(str, c.paginas)), c.situacao.value, c.motivo_situacao,
             ", ".join(c.registros_afetados)]
            for c in lote.condicoes
        ],
    )  # fmt: skip


def _aba_resumo(livro: Workbook, linhas: list[list[Any]], aviso: str) -> None:
    aba = livro.create_sheet("Resumo")
    _escrever(aba, ["Item", "Valor"], linhas)
    aba.column_dimensions["A"].width = 52
    aba.column_dimensions["B"].width = 90
    aba["A2"].fill = aba["B2"].fill = _AVISO
    aba["A2"].font = aba["B2"].font = Font(bold=True)
    aba.title = "Resumo"
    livro.properties.title = aviso


# ------------------------------------------------------------------ conferência


def exportar_conferencia(
    lote: Lote, destino: Path, *, informacoes_execucao: dict[str, Any] | None = None
) -> Path:
    """Planilha de trabalho com todos os registros. Não é para publicação."""
    livro = Workbook()
    precos = livro.active
    precos.title = "Precos"
    linhas = []
    for r in lote.registros:
        decisao, justificativa = _decisao(r)
        linhas.append([
            r.produto, r.variacao, r.preco, r.codigo, r.id_registro, r.status_validacao.value,
            r.tipo_preco.value, r.origem_preco.value if r.origem_preco else None,
            _impresso(r), r.preco_original, r.moeda, r.configuracao, r.medidas_cm, r.acabamento,
            r.grade_tecido, r.vigencia_inicio, r.vigencia_fim, _paginas(r),
            " || ".join(f"p{e.pagina}: {e.trecho}" for e in r.evidencias),
            _verificacao(r),
            " ; ".join(
                f"[{a.severidade.value}] {a.codigo}"
                for a in sorted(r.motivo_alerta, key=lambda a: _ORDEM[a.severidade])
            ),
            decisao, justificativa,
            r.vigencia_do_preco_inicio, r.vigencia_do_preco_fim,
            r.vigencia_da_variacao_inicio, r.vigencia_da_variacao_fim,
            " ; ".join(f"{m.atributo}: '{m.texto_impresso}' (marca {m.marca})" for m in r.marcas_de_nota) or None,
            r.vigencia_da_tabela_inicio, r.vigencia_da_tabela_fim,
            r.vigencia_da_promocao_inicio, r.vigencia_da_promocao_fim, r.data_de_descontinuacao,
            " ; ".join(
                f"{c.campo}: '{c.valor}' → {c.tipo.value} ({c.base})" + (" [AMBÍGUA]" if c.ambigua else "")
                for c in r.classificacao_da_variacao
            ) or None,
        ])  # fmt: skip
    _escrever(
        precos,
        ["Produto", "Variação", "Preço", "Código", "ID", "Status", "Tipo de preço",
         "Origem do preço", "Valor impresso", "Preço original (antes de correção)", "Moeda",
         "Configuração", "Medidas (cm)", "Acabamento", "Grade/Revestimento", "Vigência início",
         "Vigência fim", "Página", "Evidência (indicada pela IA)", "Verificação da evidência",
         "Alertas", "Decisão humana", "Justificativa", "Vigência do preço início",
         "Vigência do preço fim", "Vigência da variação início", "Vigência da variação fim",
         "Marcas de nota separadas (texto impresso)", "Vigência da tabela início",
         "Vigência da tabela fim", "Vigência da promoção início", "Vigência da promoção fim",
         "Data de descontinuação", "Tipo dos atributos da variação (base)"],
        linhas,
    )  # fmt: skip
    _formatar_preco(precos, 3)
    _formatar_preco(precos, 10)

    _aba_vigencias(livro, list(lote.registros))

    excecoes = livro.create_sheet("Excecoes")
    linhas_exc: list[list[Any]] = [
        ["(documento)", None, None, None, None, a.severidade.value, a.codigo, a.explicacao, None, None, None]
        for a in sorted(lote.alertas_documento, key=lambda a: _ORDEM[a.severidade])
    ]  # fmt: skip
    for r in lote.registros:
        decisao, justificativa = _decisao(r)
        for a in sorted(r.motivo_alerta, key=lambda a: _ORDEM[a.severidade]):
            linhas_exc.append([
                r.id_registro, r.codigo, r.produto, r.variacao, _paginas(r), a.severidade.value,
                a.codigo, a.explicacao, r.status_validacao.value, decisao, justificativa,
            ])  # fmt: skip
    linhas_exc.sort(key=lambda x: _ORDEM[Severidade(x[5])])
    _escrever(
        excecoes,
        ["ID", "Código", "Produto", "Variação", "Página", "Severidade", "Alerta", "Explicação",
         "Status do registro", "Decisão humana", "Justificativa"],
        linhas_exc,
    )  # fmt: skip

    _aba_condicoes(livro, lote)
    _aba_resumo(
        livro,
        _linhas_resumo_conferencia(lote, informacoes_execucao or {}),
        "PriceFlow — planilha de CONFERÊNCIA (não publicar)",
    )
    destino.parent.mkdir(parents=True, exist_ok=True)
    livro.save(destino)
    return destino


def _contagens(lote: Lote) -> dict[str, Any]:
    alertas = Counter(a.severidade for r in lote.registros for a in r.motivo_alerta)
    alertas_doc = Counter(a.severidade for a in lote.alertas_documento)
    return {
        "status": Counter(r.status_validacao.value for r in lote.registros),
        "tipos": Counter(r.tipo_preco.value for r in lote.registros),
        "alertas": alertas,
        "alertas_doc": alertas_doc,
        "evidencias": Counter(e.verificacao for r in lote.registros for e in r.evidencias),
        "condicoes": Counter((c.tipo, c.situacao.value) for c in lote.condicoes),
        "corrigidos": sum(r.origem_preco is OrigemPreco.CORRIGIDO_DOCUMENTALMENTE for r in lote.registros),
    }  # fmt: skip


def _linhas_resumo_conferencia(lote: Lote, extras: dict[str, Any]) -> list[list[Any]]:
    doc, ex, c = lote.documento, lote.execucao, _contagens(lote)
    falhas = [p for p in lote.paginas if p.status is StatusPagina.FALHA]
    linhas: list[list[Any]] = [
        ["PLANILHA DE CONFERÊNCIA", "Contém TODOS os registros, inclusive pendentes, rejeitados "
         "e com alerta. Não é planilha de publicação."],
        ["Lote aprovado por pessoa", (
            f"sim: {lote.aprovacao.responsavel} em {lote.aprovacao.data:%Y-%m-%d %H:%M} UTC"
            if lote.aprovacao else "NÃO"
        )],
        ["Documento", doc.nome_arquivo],
        ["SHA-256", doc.arquivo_id],
        ["Fornecedor (como lido)", doc.fornecedor],
        ["Versão da tabela (como lida)", doc.tabela_versao],
        ["Versão substituída (como lida)", doc.versao_substituida],
        ["Início de vigência", doc.vigencia_inicio.isoformat() if doc.vigencia_inicio else None],
        ["Fim de vigência da tabela", doc.vigencia_fim.isoformat() if doc.vigencia_fim else None],
        *[["Precedência de vigência" if i == 0 else "", t] for i, t in enumerate(PRECEDENCIA_DE_VIGENCIA)],
        ["Data de referência dos preços da aba Precos", lote.data_referencia.isoformat()],
        ["Páginas do documento", doc.total_paginas],
        ["Lote completo", "sim" if lote.completo else "NÃO: " + "; ".join(f"p{p.pagina}: {p.erro}" for p in falhas)],
        ["Registros", len(lote.registros)],
        *[[f"  status: {k}", v] for k, v in sorted(c["status"].items())],
        *[[f"  tipo de preço: {k}", v] for k, v in sorted(c["tipos"].items())],
        ["Registros com preço numérico", sum(r.preco is not None for r in lote.registros)],
        ["Preços corrigidos por nota documental", c["corrigidos"]],
        ["Alertas críticos (registros)", c["alertas"][Severidade.CRITICA]],
        ["Alertas de atenção (registros)", c["alertas"][Severidade.ATENCAO]],
        ["Alertas informativos (registros)", c["alertas"][Severidade.INFORMATIVO]],
        ["Alertas do documento", sum(c["alertas_doc"].values())],
        *[[f"  evidência: {_ROTULO_VERIFICACAO[k]}", v] for k, v in sorted(c["evidencias"].items())],
        *[[f"  condição {t}: {s}", v] for (t, s), v in sorted(c["condicoes"].items())],
        ["Eventos de auditoria", len(lote.auditoria)],
        ["Observação sobre verificação",
         "Verificação automática confere texto, código, valor e posição da coluna na camada de "
         "texto do PDF. Não substitui a conferência humana, e não mede acurácia."],
    ]  # fmt: skip
    if ex:
        linhas += [
            ["Estratégia de extração", ex.estrategia],
            ["Provedor / modelo da extração", f"{ex.provedor} / {ex.modelo}"],
            ["Chamadas à API (extração original)", ex.chamadas],
            ["Tokens de entrada / saída (extração original)", f"{ex.tokens_entrada} / {ex.tokens_saida}"],
            ["Duração das chamadas (s)", None if ex.duracao_s is None else round(ex.duracao_s, 1)],
            ["Custo estimado da extração (US$, por tabela de preços)", None if ex.custo_usd is None else float(ex.custo_usd)],
        ]  # fmt: skip
    linhas += [[k, v] for k, v in extras.items()]
    return linhas


# ------------------------------------------------------------------- publicação


def _motivo_de_exclusao(r: RegistroPreco, data: date) -> str | None:
    if r.status_validacao is not StatusValidacao.APROVADO:
        return f"não aprovado (status '{r.status_validacao.value}')"
    if falhas := impedimentos_de_vigencia(r, data):
        return f"sem vigência aplicável em {data:%d/%m/%Y}: " + "; ".join(falhas)
    return None


# ---- planilha de publicação: três abas para a equipe de compras --------------------------------

ABA_PRECOS = "Tabela de preços"
ABA_CONDICOES = "Condições comerciais"
ABA_CONFERENCIA = "Conferência"
CABECALHO_PRECOS = (
    "Código do produto", "Produto", "Variação", "Preço (R$)", "Situação", "Vigência inicial", "Vigência final",
)  # fmt: skip
VERDE_ESCURO = "24382F"
_CINZA_CLARO = "F4F6F5"
_FORMATO_REAIS = '"R$" #,##0.00'
_FORMATO_DATA = "dd/mm/yyyy"
_FORMATO_DATA_HORA = "dd/mm/yyyy hh:mm"

_SITUACAO_DO_PRECO = {
    TipoPreco.REGULAR: "Regular",
    TipoPreco.PROMOCIONAL: "Promocional",
    TipoPreco.INDISPONIVEL: "Indisponível",
    TipoPreco.SOB_CONSULTA: "Sob consulta",
    TipoPreco.SEM_VALOR_INFORMADO: "Sem valor informado",
}
# Destaque discreto só na célula "Situação" (fundo, texto): a alternância de linhas continua visível.
_DESTAQUE_SITUACAO = {
    "Promocional": ("FFF1CC", "7A5B00"),
    "Indisponível": ("F6E0E0", "8A2F2F"),
    "Sob consulta": ("E2EAF4", "2F4A6B"),
    "Sem valor informado": ("ECECEC", "555555"),
}
_ROTULO_REVISAO = {
    StatusValidacao.APROVADO: "Aprovado",
    StatusValidacao.REJEITADO: "Rejeitado",
    StatusValidacao.PENDENTE: "Pendente",
    StatusValidacao.CONSISTENTE: "Sem inconsistências, aguarda decisão",
}
_ROTULO_ACAO = {
    AcaoRevisao.APROVAR: "Aprovado",
    AcaoRevisao.REJEITAR: "Rejeitado",
    AcaoRevisao.EDITAR: "Corrigido",
    AcaoRevisao.REABRIR: "Reaberto",
}
_ROTULO_ORIGEM_DO_PRECO = {
    OrigemPreco.EXPLICITO: "Impresso na tabela",
    OrigemPreco.CORRIGIDO_DOCUMENTALMENTE: "Corrigido por nota do documento",
    OrigemPreco.DERIVADO: "Calculado por regra do documento",
    OrigemPreco.EDITADO_POR_PESSOA: "Corrigido por pessoa",
}
_ROTULO_SEVERIDADE = {Severidade.CRITICA: "Crítico", Severidade.ATENCAO: "Atenção", Severidade.INFORMATIVO: "Informativo"}
_ROTULO_TIPO_DE_NOTA = {
    "correcao": "Correção de preço",
    "promocao": "Promoção",
    "descontinuacao": "Descontinuação",
    "vigencia": "Vigência",
    "condicao_comercial": "Condição comercial",
    "legenda": "Legenda",
    "observacao": "Observação",
}
_ROTULO_SITUACAO_DA_CONDICAO = {
    SituacaoCondicao.APLICADA: "Aplicada ao preço",
    SituacaoCondicao.NAO_APLICADA: "Não aplicada",
    SituacaoCondicao.INFORMATIVA: "Informativa",
    SituacaoCondicao.NAO_AVALIADA: "Não avaliada",
}


def _normalizar_texto(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento).strip().casefold()


def descricao_da_variacao(r: RegistroPreco) -> str:
    """Tudo o que distingue a combinação, numa só coluna: configuração, medidas, acabamento e revestimento.

    Só junta o que o registro já tem (nada é inventado) e não repete a mesma informação. Partes da
    variação que não vêm desses campos (por exemplo, texto corrigido por pessoa) entram no fim.
    """
    campos = [r.configuracao, r.medidas_cm, r.acabamento, r.grade_tecido]
    partes: list[str] = []
    vistos: list[str] = []

    def juntar(texto: str | None) -> None:
        texto = (texto or "").strip()
        chave = _normalizar_texto(texto)
        if chave and not any(chave == v for v in vistos):
            partes.append(texto)
            vistos.append(chave)

    for campo in campos:
        juntar(campo)
    for parte in (r.variacao or "").split(" | "):
        chave = _normalizar_texto(parte)
        if chave and not any(chave in v for v in vistos):  # já coberta por um campo (mais completo)
            juntar(parte)
    return " | ".join(partes)


def _reais(valor: Decimal | None) -> str:
    if valor is None:
        return "sem valor"
    inteiro, centavos = f"{valor:.2f}".split(".")
    return "R$ " + f"{int(inteiro):,}".replace(",", ".") + "," + centavos


def _data(valor: date | None) -> str:
    return f"{valor:%d/%m/%Y}" if valor else ""


def _momento(valor: datetime) -> str:
    return f"{valor:%d/%m/%Y %H:%M} UTC"


def _periodos(r: RegistroPreco) -> str:
    textos = []
    for p in r.periodos:
        intervalo = (
            f"de {_data(p.inicio)} até {_data(p.fim)}" if p.inicio and p.fim
            else f"a partir de {_data(p.inicio)}" if p.inicio
            else f"até {_data(p.fim)}" if p.fim
            else "sem datas informadas"
        )
        textos.append(f"{_SITUACAO_DO_PRECO[p.tipo_preco]} {_reais(p.preco)} ({intervalo})")
    return " ; ".join(textos)


def _estilo_de_cabecalho(planilha: Worksheet, linha: int, colunas: int) -> None:
    for coluna in range(1, colunas + 1):
        celula = planilha.cell(row=linha, column=coluna)
        celula.font = Font(bold=True, color="FFFFFF")
        celula.fill = PatternFill("solid", fgColor=VERDE_ESCURO)
        celula.alignment = Alignment(vertical="center", wrap_text=True)
    planilha.row_dimensions[linha].height = 22


def _tabela(
    planilha: Worksheet, cabecalho: tuple[str, ...], linhas: list[list[Any]], *, primeira_linha: int = 1,
    largura_maxima: int = 60, quebrar: frozenset[int] = frozenset(),
) -> None:  # fmt: skip
    """Cabeçalho verde, linhas zebradas, filtro em todas as colunas, cabeçalho congelado, larguras pelo conteúdo."""
    for coluna, titulo in enumerate(cabecalho, start=1):
        _celula(planilha, primeira_linha, coluna, titulo)
    _estilo_de_cabecalho(planilha, primeira_linha, len(cabecalho))
    for n, linha in enumerate(linhas, start=primeira_linha + 1):
        zebra = PatternFill("solid", fgColor=_CINZA_CLARO) if (n - primeira_linha) % 2 == 0 else None
        for coluna, valor in enumerate(linha, start=1):
            celula = _celula(planilha, n, coluna, valor)
            celula.alignment = Alignment(vertical="top", wrap_text=coluna in quebrar)
            if zebra:
                celula.fill = zebra
    ultima = primeira_linha + max(len(linhas), 1)
    planilha.freeze_panes = planilha.cell(row=primeira_linha + 1, column=1)
    planilha.auto_filter.ref = f"A{primeira_linha}:{get_column_letter(len(cabecalho))}{ultima}"
    for coluna, titulo in enumerate(cabecalho, start=1):
        maior = max(
            [len(titulo)] + [
                max((len(parte) for parte in str(l[coluna - 1]).split("\n")), default=0)
                for l in linhas if l[coluna - 1] is not None and not isinstance(l[coluna - 1], (date, datetime, Decimal))
            ] + [10 for l in linhas if isinstance(l[coluna - 1], (date, datetime, Decimal))]
        )
        planilha.column_dimensions[get_column_letter(coluna)].width = min(max(maior + 3, 12), largura_maxima)


def _aba_tabela_de_precos(livro: Workbook, incluidos: list[RegistroPreco], data: date, integral: bool) -> None:
    aba = livro.active
    aba.title = ABA_PRECOS
    linhas: list[list[Any]] = []
    for r in incluidos:
        periodo = aplicavel_em(r, data)
        assert periodo is not None
        linhas.append([
            r.codigo, r.produto, descricao_da_variacao(r) or None, periodo.preco,
            _SITUACAO_DO_PRECO[periodo.tipo_preco], periodo.inicio, periodo.fim,
        ])  # fmt: skip
    _tabela(aba, CABECALHO_PRECOS, linhas, largura_maxima=64)
    for n in range(2, len(linhas) + 2):
        preco = aba.cell(row=n, column=4)
        preco.number_format = _FORMATO_REAIS
        preco.alignment = Alignment(horizontal="right", vertical="top")
        for coluna in (6, 7):
            aba.cell(row=n, column=coluna).number_format = _FORMATO_DATA
            aba.cell(row=n, column=coluna).alignment = Alignment(horizontal="center", vertical="top")
        situacao = aba.cell(row=n, column=5)
        if cores := _DESTAQUE_SITUACAO.get(str(situacao.value)):
            situacao.fill = PatternFill("solid", fgColor=cores[0])
            situacao.font = Font(bold=True, color=cores[1])
    aba.sheet_properties.tabColor = VERDE_ESCURO if integral else "C9A227"  # âmbar: publicação parcial


def _itens_afetados(lote: Lote, ids: tuple[str, ...]) -> str:
    nomes = []
    for i in ids:
        try:
            r = lote.registro(i)
        except KeyError:
            continue
        nomes.append(r.codigo or r.produto)
    return ", ".join(dict.fromkeys(nomes))


_ROTULO_DO_PARAMETRO = {
    "atributos_referidos": "Atributos", "valor_anterior_texto": "Valor anterior", "valor_novo_texto": "Valor novo",
    "datas_texto": "Datas", "datas": "Datas",
}  # fmt: skip


def _detalhes_da_condicao(c: Any) -> str | None:
    """Parâmetros da nota em português. Os códigos citados ficam na coluna própria, sem repetir."""
    partes = [
        f"{_ROTULO_DO_PARAMETRO.get(k, k.replace('_', ' ').capitalize())}: {v}"
        for k, v in c.parametros.items() if k != "codigos_referidos"
    ]
    return "\n".join(partes) or None


def _aba_condicoes_comerciais(livro: Workbook, lote: Lote) -> None:
    aba = livro.create_sheet(ABA_CONDICOES)
    linhas: list[list[Any]] = [
        [
            _ROTULO_TIPO_DE_NOTA.get(c.tipo, c.tipo.replace("_", " ").capitalize()),
            c.texto_original,
            _detalhes_da_condicao(c),
            ", ".join(c.codigos_referidos) or _itens_afetados(lote, c.registros_afetados) or None,
            _ROTULO_SITUACAO_DA_CONDICAO[c.situacao],
            (c.motivo_situacao[:1].upper() + c.motivo_situacao[1:]) if c.motivo_situacao else None,
            ", ".join(map(str, c.paginas)),
        ]
        for c in lote.condicoes
    ]  # fmt: skip
    if not linhas:
        linhas = [["—", "Nenhuma condição comercial ou observação foi identificada no documento.", None, None, None, None, None]]
    _tabela(
        aba, ("Tipo", "Condição (texto do documento)", "Detalhes", "Produtos citados", "Situação", "Observação do PriceFlow", "Página"),
        linhas, largura_maxima=70, quebrar=frozenset({2, 3, 4, 6}),
    )  # fmt: skip


def _historico(r: RegistroPreco) -> str | None:
    return "\n".join(
        f"{_ROTULO_ACAO[e.acao]} por {e.responsavel} em {_momento(e.data)}: {e.motivo}" + (f" (fonte: {e.fonte})" if e.fonte else "")
        for e in r.revisao
    ) or None


def _alertas_legiveis(alertas) -> str | None:
    return "\n".join(
        f"{_ROTULO_SEVERIDADE[a.severidade]}: {a.explicacao} ({a.codigo})"
        for a in sorted(alertas, key=lambda a: _ORDEM[a.severidade])
    ) or None


def _aba_conferencia(
    livro: Workbook, lote: Lote, incluidos: list[RegistroPreco], excluidos: dict[str, str], data: date, integral: bool,
) -> None:  # fmt: skip
    aba = livro.create_sheet(ABA_CONFERENCIA)
    publicados = {r.id_registro for r in incluidos}
    rejeitados = sum(r.status_validacao is StatusValidacao.REJEITADO for r in lote.registros)
    sem_decisao = sum(m.startswith("não aprovado") for m in excluidos.values()) - rejeitados
    fora_da_vigencia = len(excluidos) - sum(m.startswith("não aprovado") for m in excluidos.values())
    doc = lote.documento
    identificacao = " · ".join(
        parte for parte in (
            f"Documento: {doc.nome_arquivo}", f"Fornecedor: {doc.fornecedor}" if doc.fornecedor else "",
            f"Tabela: {doc.tabela_versao}" if doc.tabela_versao else "", f"{doc.total_paginas} página(s)",
            f"SHA-256: {doc.arquivo_id}",
        ) if parte
    )  # fmt: skip
    descricoes = Counter((r.codigo, r.produto, descricao_da_variacao(r)) for r in incluidos)
    repetidas = sum(n for n in descricoes.values() if n > 1)
    topo = [
        f"PUBLICAÇÃO {'INTEGRAL' if integral else 'PARCIAL'}: " + (
            "o lote foi aprovado por pessoa; a aba Tabela de preços traz os itens aprovados e vigentes na data."
            if integral else
            "o lote NÃO foi aprovado por inteiro. A aba Tabela de preços traz só os itens aprovados e não representa a tabela completa do fornecedor."
        ),
        "Aprovação do lote: " + (
            f"{lote.aprovacao.responsavel} em {_momento(lote.aprovacao.data)}" if lote.aprovacao else "NÃO APROVADO"
        ),
        identificacao,
        f"Preços válidos em {_data(data)}. {len(lote.registros)} itens no lote · {len(incluidos)} na planilha · "
        f"{rejeitados} rejeitados por pessoa · {sem_decisao} sem decisão · {fora_da_vigencia} aprovados fora da vigência nessa data.",
    ]  # fmt: skip
    if repetidas:
        topo.append(f"Atenção: {repetidas} linhas da Tabela de preços têm código, produto e variação idênticos. Confira pelo ID do registro.")
    for n, texto in enumerate(topo, start=1):
        _celula(aba, n, 1, texto).font = Font(bold=n <= 2, size=12 if n == 1 else 11, color=VERDE_ESCURO)
    cabecalho = (
        "Código do produto", "Produto", "Variação", "Na planilha?", "Motivo de ficar fora", "Revisão", "Última decisão por",
        "Data da decisão (UTC)", "Motivo e fonte da decisão", "Histórico de decisões", "Preço impresso no PDF",
        "Preço original lido (antes de correção)", "Origem do preço", "Períodos de preço", "Página", "Trecho do PDF (evidência)",
        "Verificação da evidência", "Alertas", "ID do registro",
    )  # fmt: skip
    linhas: list[list[Any]] = []
    for r in lote.registros:
        ultimo = r.revisao[-1] if r.revisao else None
        linhas.append([
            r.codigo, r.produto, descricao_da_variacao(r) or None,
            "Sim" if r.id_registro in publicados else "Não", excluidos.get(r.id_registro),
            _ROTULO_REVISAO[r.status_validacao], ultimo.responsavel if ultimo else None,
            ultimo.data.replace(tzinfo=None) if ultimo else None,
            (ultimo.motivo + (f" (fonte: {ultimo.fonte})" if ultimo.fonte else "")) if ultimo else None,
            _historico(r) if len(r.revisao) > 1 else None,
            _impresso(r) or None, r.preco_original, _ROTULO_ORIGEM_DO_PRECO.get(r.origem_preco) if r.origem_preco else None,
            _periodos(r) or None, _paginas(r),
            "\n".join(f"p. {e.pagina}: {e.trecho}" for e in r.evidencias) or None,
            _verificacao(r), _alertas_legiveis(r.motivo_alerta), r.id_registro,
        ])  # fmt: skip
    for a in sorted(lote.alertas_documento, key=lambda a: _ORDEM[a.severidade]):
        linha: list[Any] = [None] * len(cabecalho)
        linha[1], linha[3], linha[17] = "(aviso sobre o documento)", "—", _alertas_legiveis([a])
        linhas.append(linha)
    primeira = len(topo) + 2
    _tabela(aba, cabecalho, linhas, primeira_linha=primeira, largura_maxima=48, quebrar=frozenset({5, 9, 10, 14, 16, 18}))
    for n in range(primeira + 1, primeira + len(linhas) + 1):
        aba.cell(row=n, column=8).number_format = _FORMATO_DATA_HORA
        aba.cell(row=n, column=12).number_format = _FORMATO_REAIS
        aba.cell(row=n, column=12).alignment = Alignment(horizontal="right", vertical="top")
    aba.column_dimensions["A"].width = 20  # o texto do topo atravessa as colunas vazias ao lado


def exportar_publicacao(
    lote: Lote, pasta: Path, data_publicacao: date, *, nome_base: str = "priceflow_publicacao"
) -> ResultadoPublicacao:
    """Gera a planilha de publicação com os registros aprovados e aplicáveis na data.

    Três abas: Tabela de preços (uso operacional), Condições comerciais e Conferência (aprovação,
    pendências, rejeições, origem no PDF). O arquivo leva o sufixo `_v2` e nunca sobrescreve os
    arquivos do layout anterior (`priceflow_publicacao_*.xlsx`).
    """
    inicio = lote.documento.vigencia_inicio
    if inicio is not None and data_publicacao < inicio:
        raise ErroPublicacao(
            f"a tabela só vale a partir de {inicio:%d/%m/%Y}: publicação em "
            f"{data_publicacao:%d/%m/%Y} bloqueada"
        )
    fim = lote.documento.vigencia_fim
    if fim is not None and data_publicacao > fim:
        raise ErroPublicacao(
            f"a tabela venceu em {fim:%d/%m/%Y}: publicação em {data_publicacao:%d/%m/%Y} bloqueada"
        )
    if not lote.completo:
        raise ErroPublicacao("lote incompleto: páginas sem processamento impedem a publicação")

    incluidos, excluidos = [], []
    for r in lote.registros:
        motivo = _motivo_de_exclusao(r, data_publicacao)
        (excluidos.append((r.id_registro, motivo)) if motivo else incluidos.append(r))
    if not incluidos:
        raise ErroPublicacao("nenhum registro aprovado e aplicável na data: nada a publicar")
    nao_aprovados = [i for i, m in excluidos if m.startswith("não aprovado")]
    rejeitados = [r.id_registro for r in lote.registros if r.status_validacao is StatusValidacao.REJEITADO]
    integral = lote.aprovacao is not None and all(
        i in rejeitados for i in nao_aprovados
    )  # fmt: skip

    livro = Workbook()
    _aba_tabela_de_precos(livro, incluidos, data_publicacao, integral)
    _aba_condicoes_comerciais(livro, lote)
    _aba_conferencia(livro, lote, incluidos, dict(excluidos), data_publicacao, integral)
    livro.properties.title = f"PriceFlow — publicação {'INTEGRAL' if integral else 'PARCIAL'}"

    situacao = "INTEGRAL" if integral else "PARCIAL"
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"{nome_base}_{situacao}_{data_publicacao.isoformat()}_v2.xlsx"
    livro.save(arquivo)
    return ResultadoPublicacao(arquivo, integral, len(incluidos), tuple(excluidos))
