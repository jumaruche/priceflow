"""Exportação XLSX: planilha de conferência e planilha de publicação.

Duas planilhas, com finalidades diferentes e nunca confundidas:

- **Conferência** (`exportar_conferencia`): TODOS os registros, inclusive os pendentes,
  rejeitados e com alerta crítico, com valor impresso, valor original, preço reconciliado,
  status, evidências e alertas. É a planilha de trabalho de quem revisa. Nunca é publicada.
- **Publicação** (`exportar_publicacao`): só registros `aprovado` e aplicáveis na data de
  publicação, com o preço do período vigente nessa data. Se o lote não foi aprovado por
  inteiro, o arquivo e a aba Resumo dizem PARCIAL e listam o que ficou de fora. A publicação
  é recusada antes do início da vigência e para lote incompleto.

Abas: Precos, Vigencias, Excecoes, Condicoes e Resumo. Preço é célula numérica ou vazia, nunca
texto nem zero. Todo texto é gravado como texto literal, o que impede que o Excel interprete
conteúdo do PDF como fórmula.
"""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from priceflow.commercial import PRECEDENCIA_DE_VIGENCIA, aplicavel_em, impedimentos_de_vigencia
from priceflow.schemas import (
    Lote,
    OrigemPreco,
    PapelEvidencia,
    RegistroPreco,
    Severidade,
    StatusValidacao,
    StatusPagina,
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


def exportar_publicacao(
    lote: Lote, pasta: Path, data_publicacao: date, *, nome_base: str = "priceflow_publicacao"
) -> ResultadoPublicacao:
    """Gera a planilha de publicação com os registros aprovados e aplicáveis na data."""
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
    precos = livro.active
    precos.title = "Precos"
    linhas = []
    for r in incluidos:
        periodo = aplicavel_em(r, data_publicacao)
        assert periodo is not None
        aprovacao = r.revisao[-1]
        linhas.append([
            r.produto, r.variacao, periodo.preco, r.codigo, periodo.tipo_preco.value, r.moeda,
            r.configuracao, r.medidas_cm, r.acabamento, r.grade_tecido, periodo.inicio,
            periodo.fim, _paginas(r), f"{aprovacao.responsavel}", aprovacao.data.date(),
        ])  # fmt: skip
    _escrever(
        precos,
        ["Produto", "Variação", "Preço", "Código", "Tipo de preço", "Moeda", "Configuração",
         "Medidas (cm)", "Acabamento", "Grade/Revestimento", "Vigência início", "Vigência fim",
         "Página", "Aprovado por", "Data da aprovação"],
        linhas,
    )  # fmt: skip
    _formatar_preco(precos, 3)

    _aba_vigencias(livro, incluidos)

    excecoes = livro.create_sheet("Excecoes")
    _escrever(
        excecoes,
        ["ID", "Código", "Produto", "Variação", "Motivo da exclusão da publicação"],
        [
            [i, (r := lote.registro(i)).codigo, r.produto, r.variacao, motivo]
            for i, motivo in excluidos
        ],
    )  # fmt: skip
    _aba_condicoes(livro, lote)

    situacao = "INTEGRAL" if integral else "PARCIAL"
    linhas_resumo: list[list[Any]] = [
        [f"PUBLICAÇÃO {situacao}",
         "Lote aprovado por pessoa; contém os registros aprovados aplicáveis na data."
         if integral else
         "PARCIAL: o lote NÃO foi aprovado por inteiro. Esta planilha contém apenas registros "
         "aprovados; não representa a tabela completa do fornecedor."],  # fmt: skip
        ["Data de publicação", data_publicacao.isoformat()],
        ["Documento", lote.documento.nome_arquivo],
        ["SHA-256", lote.documento.arquivo_id],
        ["Aprovação do lote", (
            f"{lote.aprovacao.responsavel} em {lote.aprovacao.data:%Y-%m-%d %H:%M} UTC"
            if lote.aprovacao else "NÃO APROVADO"
        )],
        ["Registros no lote", len(lote.registros)],
        ["Registros publicados", len(incluidos)],
        ["Registros fora da publicação", len(excluidos)],
        ["  não aprovados", len(nao_aprovados) - len([i for i in nao_aprovados if i in rejeitados])],
        ["  rejeitados por pessoa", len(rejeitados)],
        ["  aprovados fora de vigência na data", len(excluidos) - len(nao_aprovados)],
    ]  # fmt: skip
    _aba_resumo(livro, linhas_resumo, f"PriceFlow — publicação {situacao}")

    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"{nome_base}_{situacao}_{data_publicacao.isoformat()}.xlsx"
    livro.save(arquivo)
    return ResultadoPublicacao(arquivo, integral, len(incluidos), tuple(excluidos))
