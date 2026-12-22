"""Conversão da extração do modelo em `Lote` do domínio (primeira etapa da reconciliação).

Faz apenas a conversão determinística:
- texto vazio vira `None` (o contrato do modelo não admite nulos, o domínio sim);
- página relativa ao bloco vira página do documento;
- valores impressos viram `Decimal` e tipo de preço;
- notas viram condições com campos tipados, ainda `nao_avaliada`.

Todos os registros saem `pendente`. Correções, promoções e vigências são aplicadas por
`commercial.py`, a verificação de evidências por `evidence.py` e a validação por
`validation.py`. Aqui só ficam os alertas de interpretação do valor impresso.
"""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from priceflow.ingestion import BlocoDocumento, DocumentoIngerido
from priceflow.normalization import (
    extrair_datas,
    extrair_periodo_de_vigencia,
    interpretar_preco,
    separar_marcas_de_nota,
)
from priceflow.variacoes import classificar
from priceflow.schemas import (
    Alerta,
    CondicaoComercial,
    DocumentoMeta,
    Evidencia,
    ExtracaoBloco,
    ItemExtraido,
    Lote,
    MarcaDeNota,
    NotaExtraida,
    OrigemPreco,
    RegistroPreco,
    ResultadoPagina,
    Severidade,
    SituacaoCondicao,
    SituacaoPagina,
    StatusPagina,
    StatusValidacao,
    TipoNota,
    TipoPreco,
    ValorImpresso,
)

_NOTAS_QUE_ALTERAM_PRECO = {TipoNota.CORRECAO, TipoNota.PROMOCAO, TipoNota.DESCONTINUACAO}


class ErroReconciliacao(Exception):
    """A resposta do modelo não pôde ser ligada ao documento (ex.: página inexistente)."""


def _nulo(texto: str) -> str | None:
    texto = texto.strip()
    return texto or None


def _critico(codigo: str, explicacao: str) -> Alerta:
    return Alerta(codigo=codigo, explicacao=explicacao, severidade=Severidade.CRITICA)


def _atencao(codigo: str, explicacao: str) -> Alerta:
    return Alerta(codigo=codigo, explicacao=explicacao, severidade=Severidade.ATENCAO)


def _informativo(codigo: str, explicacao: str) -> Alerta:
    return Alerta(codigo=codigo, explicacao=explicacao, severidade=Severidade.INFORMATIVO)


def _pagina_do_documento(bloco: BlocoDocumento, relativa: int) -> int:
    total = bloco.pagina_final - bloco.pagina_inicial + 1
    if not 1 <= relativa <= total:
        raise ErroReconciliacao(
            f"o modelo citou a página {relativa}, mas o bloco "
            f"{bloco.pagina_inicial}-{bloco.pagina_final} tem {total}"
        )
    return bloco.pagina_inicial + relativa - 1


def _cabecalho(extracoes: Sequence[tuple[BlocoDocumento, ExtracaoBloco]]) -> dict[str, str | None]:
    """Primeiro valor não vazio de cada campo, na ordem dos blocos."""
    campos = ("fornecedor", "tabela_versao", "versao_substituida", "vigencia_texto", "moeda_texto")
    return {
        campo: next(
            (v for _, e in extracoes if (v := _nulo(getattr(e.cabecalho, campo)))), None
        )
        for campo in campos
    }


def _resultados_paginas(
    documento: DocumentoIngerido, extracoes: Sequence[tuple[BlocoDocumento, ExtracaoBloco]]
) -> tuple[ResultadoPagina, ...]:
    declaradas = {}
    for bloco, extracao in extracoes:
        for declaracao in extracao.paginas:
            declaradas[_pagina_do_documento(bloco, declaracao.pagina)] = declaracao
    resultados = []
    for pagina in documento.paginas:
        declaracao = declaradas.get(pagina.numero)
        if declaracao is None:
            erro = "o modelo não declarou esta página"
        elif declaracao.situacao is SituacaoPagina.ILEGIVEL:
            erro = f"página ilegível: {declaracao.observacao}".strip(": ")
        else:
            erro = None
        resultados.append(
            ResultadoPagina(
                pagina=pagina.numero,
                tipo=pagina.tipo,
                status=StatusPagina.FALHA if erro else StatusPagina.PROCESSADA,
                erro=erro,
            )
        )
    return tuple(resultados)


def _condicao(
    bloco: BlocoDocumento, nota: NotaExtraida, numero: int
) -> CondicaoComercial | None:
    texto = _nulo(nota.texto)
    if texto is None:
        return None
    parametros = {
        "codigos_referidos": ", ".join(nota.codigos_referidos),
        "atributos_referidos": nota.atributos_referidos,
        "valor_anterior_texto": nota.valor_anterior_texto,
        "valor_novo_texto": nota.valor_novo_texto,
        "datas_texto": ", ".join(nota.datas_texto),
    }
    return CondicaoComercial(
        id_condicao=f"c{numero:03d}",
        tipo=nota.tipo.value,
        texto_original=texto,
        parametros={k: v.strip() for k, v in parametros.items() if v and v.strip()},
        paginas=(_pagina_do_documento(bloco, nota.pagina),),
        codigos_referidos=tuple(c.strip() for c in nota.codigos_referidos if c.strip()),
        atributos_referidos=_nulo(nota.atributos_referidos),
        valor_anterior_texto=_nulo(nota.valor_anterior_texto),
        valor_novo_texto=_nulo(nota.valor_novo_texto),
        datas=tuple(extrair_datas(" ; ".join(nota.datas_texto))),
        situacao=(
            SituacaoCondicao.NAO_AVALIADA
            if nota.tipo in _NOTAS_QUE_ALTERAM_PRECO or nota.tipo is TipoNota.VIGENCIA
            else SituacaoCondicao.INFORMATIVA
        ),
    )


def _preco_do_item(item: ItemExtraido) -> tuple[TipoPreco, Decimal | None, list[Alerta], str | None]:
    """Escolhe o valor a registrar; o que não for inequívoco fica sem preço e com alerta."""
    alertas: list[Alerta] = []
    vigentes = [p for p in item.precos if not p.riscado]
    riscados = [p for p in item.precos if p.riscado]
    if riscados:
        alertas.append(
            _atencao(
                "VALOR_RISCADO",
                "há valor riscado impresso no item; é tratado como histórico a menos que "
                "uma promoção ou correção documentada o explique",
            )
        )

    interpretados = [(p, *interpretar_preco(p.texto)) for p in vigentes]
    for p, _tipo, _valor, reconhecido in interpretados:
        if not reconhecido:
            alertas.append(
                _critico("VALOR_NAO_RECONHECIDO", f"formato de valor não reconhecido: {p.texto!r}")
            )
    distintos = {(tipo, valor) for _, tipo, valor, ok in interpretados if ok}

    if len(distintos) == 1:
        tipo, valor = next(iter(distintos))
        origem = interpretados[0][0]
        if tipo is TipoPreco.REGULAR and "promo" in origem.rotulo.casefold():
            tipo = TipoPreco.PROMOCIONAL
        if tipo is TipoPreco.INDISPONIVEL:
            alertas.append(
                _atencao("TRACO_COMO_INDISPONIVEL", "traço interpretado como indisponível")
            )
        return tipo, valor, alertas, _nulo(origem.rotulo)
    if len(distintos) > 1:
        alertas.append(_critico("VALOR_AMBIGUO", "mais de um valor vigente impresso para o item"))
    elif not vigentes and item.precos:
        alertas.append(_critico("SOMENTE_VALOR_RISCADO", "só há valor riscado para o item"))
    return TipoPreco.SEM_VALOR_INFORMADO, None, alertas, None


def _registro(
    bloco: BlocoDocumento,
    item: ItemExtraido,
    meta: DocumentoMeta,
    moeda: str | None,
    vigencia_inicio: date | None,
    numero: int,
) -> RegistroPreco:
    pagina = _pagina_do_documento(bloco, item.pagina)
    tipo, valor, alertas, _ = _preco_do_item(item)

    evidencias, paginas = [], {pagina}
    for trecho in item.evidencias:
        pagina_trecho = _pagina_do_documento(bloco, trecho.pagina)
        if texto := _nulo(trecho.trecho):
            evidencias.append(Evidencia(pagina=pagina_trecho, papel=trecho.papel, trecho=texto))
            paginas.add(pagina_trecho)

    marcas: list[MarcaDeNota] = []

    def limpar(atributo: str, impresso: str) -> str | None:
        """Atributo sem marca de nota; a marca e o texto impresso ficam em `marcas_de_nota`."""
        texto = _nulo(impresso)
        if texto is None:
            return None
        limpo, achadas = separar_marcas_de_nota(texto)
        marcas.extend(
            MarcaDeNota(atributo=atributo, texto_impresso=texto, marca=m) for m in achadas
        )
        return limpo

    produto = limpar("produto", item.produto)
    configuracao = limpar("configuracao", item.configuracao)
    acabamento = limpar("acabamento", item.acabamento)
    grade_tecido = limpar("grade_tecido", item.grade_tecido)
    if produto is not None and item.produto_inferido_do_contexto:
        alertas.append(
            _informativo("PRODUTO_HERDADO", "nome do produto herdado do contexto da página")
        )
    codigo = _nulo(item.codigo)

    partes = [configuracao, acabamento, grade_tecido]
    variacao = " | ".join(p for p in partes if p) or (_nulo(item.medidas_cm) or "")

    return RegistroPreco(
        id_registro=f"r{numero:04d}",
        arquivo_id=meta.arquivo_id,
        fornecedor=meta.fornecedor,
        tabela_versao=meta.tabela_versao,
        codigo=codigo,
        produto=produto or "NÃO IDENTIFICADO",
        configuracao=configuracao,
        medidas_cm=_nulo(item.medidas_cm),
        variacao=variacao,
        acabamento=acabamento,
        grade_tecido=grade_tecido,
        marcas_de_nota=tuple(marcas),
        valores_impressos=tuple(
            ValorImpresso(texto=p.texto.strip(), riscado=p.riscado, rotulo=_nulo(p.rotulo))
            for p in item.precos
        ),
        preco_original=valor,
        preco=valor,
        moeda=moeda,
        tipo_preco=tipo,
        origem_preco=OrigemPreco.EXPLICITO if valor is not None else None,
        vigencia_inicio=vigencia_inicio,
        status_validacao=StatusValidacao.PENDENTE,
        motivo_alerta=tuple(alertas),
        pagina_origem=tuple(sorted(paginas)),
        evidencias=tuple(evidencias),
    )


def _ligar_marcas(registro: RegistroPreco, condicoes: Sequence[CondicaoComercial]) -> RegistroPreco:
    """Liga cada marca à nota da mesma página que começa por ela, se for uma só."""
    if not registro.marcas_de_nota:
        return registro
    ligadas = []
    for m in registro.marcas_de_nota:
        candidatas = [
            c for c in condicoes
            if c.texto_original.lstrip().startswith(m.marca)
            and set(c.paginas) & set(registro.pagina_origem)
        ]  # fmt: skip
        ligadas.append(
            m.com_alteracoes(id_condicao=candidatas[0].id_condicao) if len(candidatas) == 1 else m
        )
    return registro.com_alteracoes(marcas_de_nota=tuple(ligadas))


def reconciliar(
    documento: DocumentoIngerido,
    extracoes: Sequence[tuple[BlocoDocumento, ExtracaoBloco]],
    data_referencia: date | None = None,
) -> Lote:
    cabecalho = _cabecalho(extracoes)
    periodo = extrair_periodo_de_vigencia(cabecalho["vigencia_texto"] or "")
    vigencia_inicio, vigencia_fim = periodo.inicio, periodo.fim
    moeda_texto = (cabecalho["moeda_texto"] or "").casefold()
    moeda = "BRL" if any(s in moeda_texto for s in ("r$", "brl", "real", "reais")) else None

    meta = DocumentoMeta(
        arquivo_id=documento.arquivo_id,
        nome_arquivo=documento.nome_arquivo,
        total_paginas=len(documento.paginas),
        fornecedor=cabecalho["fornecedor"],
        tabela_versao=cabecalho["tabela_versao"],
        versao_substituida=cabecalho["versao_substituida"],
        vigencia_inicio=vigencia_inicio,
        vigencia_fim=vigencia_fim,
    )

    condicoes: list[CondicaoComercial] = []
    for bloco, extracao in extracoes:
        for nota in extracao.notas:
            condicao = _condicao(bloco, nota, len(condicoes) + 1)
            if condicao is not None:
                condicoes.append(condicao)

    registros = [
        _registro(bloco, item, meta, moeda, vigencia_inicio, numero)
        for numero, (bloco, item) in enumerate(
            ((b, i) for b, e in extracoes for i in e.itens), start=1
        )
    ]
    registros = [_ligar_marcas(r, condicoes) for r in registros]
    textos = {p.numero: p.texto for p in documento.paginas}
    registros = [r.com_alteracoes(classificacao_da_variacao=classificar(r, textos)) for r in registros]
    alertas_documento = ()
    if periodo.ambiguo:
        alertas_documento = (
            Alerta(
                codigo="VIGENCIA_DA_TABELA_AMBIGUA", severidade=Severidade.ATENCAO,
                explicacao="o texto de vigência do cabeçalho tem data cujo papel (início ou fim) "
                "não foi identificado; o fim da vigência da tabela não foi inferido",
            ),
        )  # fmt: skip
    return Lote(
        alertas_documento=alertas_documento,
        documento=meta,
        data_referencia=data_referencia or vigencia_inicio or date.today(),
        registros=tuple(registros),
        condicoes=tuple(condicoes),
        paginas=_resultados_paginas(documento, extracoes),
    )
