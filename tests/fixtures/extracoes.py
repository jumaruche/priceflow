"""Construtores de extrações do modelo (dados inventados) para os testes."""

from priceflow.ingestion import BlocoDocumento, DocumentoIngerido, PaginaIngerida
from priceflow.schemas import (
    CabecalhoExtraido,
    ExtracaoBloco,
    ItemExtraido,
    NotaExtraida,
    PaginaDeclarada,
    PapelEvidencia,
    PrecoImpresso,
    SituacaoPagina,
    TipoNota,
    TipoPagina,
    TrechoExtraido,
)


def preco(texto: str, riscado: bool = False, rotulo: str = "") -> PrecoImpresso:
    return PrecoImpresso(texto=texto, riscado=riscado, rotulo=rotulo)


def item(pagina=1, codigo="ZZ-1", produto="Produto Teste", precos=None, **extra) -> ItemExtraido:
    campos = dict(
        pagina=pagina, codigo=codigo, produto=produto, produto_inferido_do_contexto=False,
        configuracao="", medidas_cm="", acabamento="", grade_tecido="Grade A",
        precos=tuple(precos if precos is not None else [preco("1.000,00")]),
        evidencias=(TrechoExtraido(pagina=pagina, trecho=f"{codigo} 1.000,00", papel=PapelEvidencia.VALOR),),
    )  # fmt: skip
    return ItemExtraido(**(campos | extra))


def nota(
    tipo=TipoNota.CONDICAO_COMERCIAL, texto="texto da nota", pagina=1, codigos=(),
    atributos="", anterior="", novo="", datas=(),
) -> NotaExtraida:  # fmt: skip
    return NotaExtraida(
        pagina=pagina, tipo=tipo, texto=texto, codigos_referidos=tuple(codigos),
        atributos_referidos=atributos, valor_anterior_texto=anterior, valor_novo_texto=novo,
        datas_texto=tuple(datas),
    )  # fmt: skip


def extracao(
    itens=(), notas=(), paginas=(1,), vigencia="a partir de 04/01/2030", moeda="R$", substitui="",
) -> ExtracaoBloco:  # fmt: skip
    return ExtracaoBloco(
        paginas=tuple(PaginaDeclarada(pagina=p, situacao=SituacaoPagina.COM_ITENS, observacao="") for p in paginas),
        cabecalho=CabecalhoExtraido(
            fornecedor="Fornecedor Imaginário", tabela_versao="Tabela 9",
            versao_substituida=substitui, vigencia_texto=vigencia, moeda_texto=moeda,
        ),
        itens=tuple(itens), notas=tuple(notas), contexto_para_proximo_bloco="",
    )  # fmt: skip


def documento(total_paginas=1, textos=None, tipos=None) -> DocumentoIngerido:
    """`textos` e `tipos` são dicionários {numero_da_pagina: valor}; o padrão é página textual vazia."""
    textos, tipos = textos or {}, tipos or {}
    return DocumentoIngerido(
        arquivo_id="a" * 64,
        nome_arquivo="teste.pdf",
        conteudo=b"",
        paginas=tuple(
            PaginaIngerida(n, tipos.get(n, TipoPagina.TEXTUAL), textos.get(n, ""))
            for n in range(1, total_paginas + 1)
        ),
    )


def bloco(inicial=1, final=1) -> BlocoDocumento:
    return BlocoDocumento(inicial, final, b"")
