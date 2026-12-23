"""Linguagem da equipe de compras: tradução dos códigos técnicos para mensagens simples.

Só apresentação: nenhuma regra de negócio, nenhuma decisão. O código técnico, o motivo original do
validador e a severidade continuam no registro e aparecem nos detalhes técnicos e na planilha.
Código novo (ainda sem tradução) cai numa mensagem genérica que manda conferir no PDF: nunca
some da tela nem é escondido.
"""

import re
from dataclasses import dataclass

CONFERIR_NO_PDF = "Confira esta informação no PDF"


@dataclass(frozen=True)
class Mensagem:
    """Um erro sinalizado: o que foi visto (título), por quê (detalhe) e o que a pessoa pode fazer (sugestão)."""

    titulo: str
    detalhe: str
    sugestao: str = ""


_GENERICA = Mensagem(CONFERIR_NO_PDF, "Há um aviso automático para este item. Compare com a página do PDF ao lado.")

_MENSAGENS: dict[str, Mensagem] = {
    "CLASSIFICACAO_DE_VARIACAO_AMBIGUA": Mensagem(
        "Confirme o tipo desta variação",
        "O documento não diz se este valor é acabamento, tecido, cor ou outra característica.",
    ),
    "PRECO_ATIPICO_POUCA_REFERENCIA": Mensagem(
        "Este preço é muito diferente de outro semelhante",
        "Há poucos itens parecidos para comparar. Confirme se o valor está certo.",
    ),
    "PRECO_ATIPICO": Mensagem(
        "Este preço é muito diferente de outro semelhante",
        "O valor foge do padrão dos itens parecidos. Confirme se está certo.",
    ),
    "SEM_REFERENCIA_PARA_VALIDAR_PRECO": Mensagem(
        "Não há preço parecido para comparar", "Confirme o valor diretamente no PDF.",
    ),
    "FORMATO_DE_VALOR_ATIPICO": Mensagem(
        "O valor está escrito de um jeito pouco comum", "Confira se o número foi lido corretamente.",
    ),
    "VALOR_AMBIGUO": Mensagem("O valor pode ter mais de uma leitura", "Confira o número no PDF."),
    "VALOR_NAO_RECONHECIDO": Mensagem("O valor não foi reconhecido", "Confira o número no PDF."),
    "VALOR_EM_COLUNA_DIFERENTE": Mensagem(
        "O valor aparece em outra coluna", "Confira se o preço pertence a este item.",
    ),
    "PRECO_INVALIDO": Mensagem("O preço lido não é válido", "Confira o número no PDF."),
    "PRODUTO_HERDADO": Mensagem(
        "Nome do produto repetido da linha acima",
        "O nome não aparece nesta linha; usamos o da linha anterior. Confirme se está certo.",
    ),
    "HERANCA_DE_PRODUTO_SUSPEITA": Mensagem(
        "Confirme o nome do produto", "O nome pode ter sido repetido da linha anterior por engano.",
    ),
    "PRODUTO_NAO_IDENTIFICADO": Mensagem("Produto não identificado", "Informe ou confirme o nome do produto."),
    "PRODUTO_DIVERGENTE_ENTRE_PAGINAS": Mensagem(
        "Nome do produto diferente entre páginas", "Confira qual nome está certo.",
    ),
    "SEM_CODIGO": Mensagem("Item sem código", "Confira se o código existe no PDF."),
    "CAMPO_OBRIGATORIO_AUSENTE": Mensagem("Falta uma informação do item", "Confira o PDF e corrija se necessário."),
    "CONFERENCIA_VISUAL_NECESSARIA": Mensagem(CONFERIR_NO_PDF, "A leitura automática não conseguiu confirmar o valor na página."),
    "EVIDENCIA_PARA_CONFERENCIA_VISUAL": Mensagem(CONFERIR_NO_PDF, "A leitura automática não conseguiu confirmar o valor na página."),
    "EVIDENCIA_NAO_LOCALIZADA": Mensagem(CONFERIR_NO_PDF, "Não encontramos o trecho do valor na página."),
    "VALOR_AUSENTE_NA_PAGINA": Mensagem(CONFERIR_NO_PDF, "O valor não foi encontrado na página indicada."),
    "SEM_EVIDENCIA": Mensagem(CONFERIR_NO_PDF, "Não há trecho do PDF ligado a este valor."),
    "PROMOCAO_DIVERGE_DO_IMPRESSO": Mensagem(
        "O preço promocional não confere com o impresso", "Compare o valor com o que está escrito no PDF.",
    ),
    "PRECO_DIVERGE_DO_IMPRESSO": Mensagem(
        "O preço final difere do impresso", "Compare o valor com o que está escrito no PDF.",
    ),
    "PROMOCAO_CONFLITANTE": Mensagem("Há promoções que se contradizem", "Confira qual vale para este item."),
    "PROMOCAO_E_CORRECAO_CONFLITANTES": Mensagem(
        "Promoção e correção se contradizem", "Confira qual preço vale para este item.",
    ),
    "PROMOCAO_MULTIPLOS_REGISTROS": Mensagem("Promoção ligada a mais de um item", "Confira se vale para este item."),
    "PROMOCAO_NAO_MENOR": Mensagem("O preço promocional não é menor que o normal", "Confira os dois valores."),
    "PROMOCAO_SEM_PERIODO": Mensagem("Promoção sem datas", "Confira por quanto tempo ela vale."),
    "PROMOCAO_SEM_PRECO_POSTERIOR": Mensagem("Promoção sem o preço que volta depois", "Confira o preço após o fim da promoção."),
    "PROMOCAO_NAO_APLICADA": Mensagem("Há uma promoção que não foi aplicada", "Confira se ela vale para este item."),
    "PRECO_CORRIGIDO": Mensagem(
        "O documento traz uma correção de preço", "Confira se o preço final está certo.",
    ),
    "CORRECAO_DOCUMENTAL": Mensagem("O documento traz uma correção de preço", "Confira se o preço final está certo."),
    "CORRECAO_AMBIGUA": Mensagem("Não está claro a qual item a correção se refere", "Confira no PDF."),
    "CORRECAO_CONFLITANTE": Mensagem("Há correções que se contradizem", "Confira qual vale."),
    "CORRECAO_DIVERGE_DO_IMPRESSO": Mensagem("A correção não confere com o impresso", "Compare com o PDF."),
    "CORRECAO_INCONSISTENTE": Mensagem("A correção parece inconsistente", "Compare com o PDF."),
    "CORRECAO_NAO_APLICADA": Mensagem("Há uma correção que não foi aplicada", "Confira se ela vale para este item."),
    "ALTERACAO_DATADA_NAO_APLICADA": Mensagem("Há uma alteração com data que não foi aplicada", "Confira se vale hoje."),
    "TRACO_COMO_INDISPONIVEL": Mensagem(
        "Traço no lugar do preço", "O PDF mostra um traço; tratamos como indisponível. Confirme.",
    ),
    "PRECO_SOB_CONSULTA": Mensagem("Preço sob consulta", "Não há valor para publicar. Confirme."),
    "SEM_VALOR_INFORMADO": Mensagem("Item sem valor informado", "Confira se o PDF realmente não traz preço."),
    "SOMENTE_VALOR_RISCADO": Mensagem("Só há um valor riscado", "Confira qual é o preço vigente."),
    "VALOR_RISCADO": Mensagem("Há um valor riscado", "Confira qual é o preço vigente."),
    "VALOR_RISCADO_EXPLICADO": Mensagem("Há um valor riscado", "Confira qual é o preço vigente."),
    "DESCONTINUACAO_PROGRAMADA": Mensagem("Produto será descontinuado", "Confira a data e se o item deve ser publicado."),
    "DESCONTINUACAO_CONFLITANTE": Mensagem("Informações de descontinuação se contradizem", "Confira no PDF."),
    "DESCONTINUACAO_DATA_AMBIGUA": Mensagem("A data de descontinuação não está clara", "Confira no PDF."),
    "FORA_DE_VIGENCIA_NA_DATA": Mensagem("Este item não vale na data escolhida", "Ele não entra na planilha desta data."),
    "SEM_VIGENCIA": Mensagem("Falta a data de validade da tabela", "Confira no PDF."),
    "VIGENCIA_DIVERGENTE": Mensagem("As datas de validade não batem", "Confira no PDF."),
    "VIGENCIA_DA_TABELA_AMBIGUA": Mensagem("A validade da tabela não está clara", "Confira no PDF."),
    "VIGENCIA_DA_TABELA_FIM": Mensagem("A tabela tem data de fim", "Confira se ainda vale."),
    "PERIODOS_SOBREPOSTOS": Mensagem("Há períodos de preço que se sobrepõem", "Confira qual vale em cada data."),
    "ANTES_DA_PROMOCAO": Mensagem("Preço anterior à promoção", "Confira as datas."),
    "APOS_A_PROMOCAO": Mensagem("Preço posterior à promoção", "Confira as datas."),
    "PROMOCAO_APLICADA": Mensagem("Promoção aplicada", "Confira se o preço promocional está certo."),
    "PROMOCAO_NO_PERIODO": Mensagem("Promoção dentro do período", "Confira se o preço promocional está certo."),
    "MOEDA_DIFERENTE": Mensagem("Moeda diferente do restante da tabela", "Confira no PDF."),
    "MOEDA_NAO_DOCUMENTADA": Mensagem("A moeda não está escrita no documento", "Confira se é a esperada."),
    "CHAVE_DUPLICADA_CONFLITANTE": Mensagem("Item repetido com preços diferentes", "Confira qual preço vale."),
    "CHAVE_DUPLICADA_EM_VIGENCIAS_DISTINTAS": Mensagem("Item repetido em períodos diferentes", "Confira as datas."),
    "CHAVE_DUPLICADA_IDENTICA": Mensagem("Item repetido", "Confira se a repetição é intencional."),
    "NOTA_SEM_CODIGO": Mensagem("Há uma observação sem código de produto", "Confira se ela vale para este item."),
    "NOTA_SEM_REGISTRO_CORRESPONDENTE": Mensagem("Observação sem item correspondente", "Confira no PDF."),
    "LOTE_INCOMPLETO": Mensagem("Algumas páginas não foram processadas", "O lote não pode ser aprovado até que todas sejam lidas."),
    "SEM_REGISTROS": Mensagem("Nenhum item encontrado", "Confira se o PDF é uma tabela de preços."),
}

EXIGE_FONTE = "Para confirmar, informe a fonte (por exemplo, a confirmação do fornecedor)."

SITUACAO = {
    "pendente": "Precisa de atenção",
    "consistente": "Sem inconsistências",
    "aprovado": "Confirmado",
    "rejeitado": "Rejeitado",
}


SUGESTAO_GERAL = "Compare com a página do PDF ao lado. Se estiver certo, confirme; se não, use Corrigir."
SUGESTAO_DA_FONTE = "Escreva a fonte no campo abaixo e confirme. Sem ela, só dá para corrigir, rejeitar ou deixar para depois."

_SUGESTOES_EXATAS: dict[str, str] = {
    "CLASSIFICACAO_DE_VARIACAO_AMBIGUA": (
        "Veja no PDF o que este valor representa. Se o tipo estiver certo, confirme; se não, use Corrigir. "
        "Itens com a mesma dúvida podem ser confirmados juntos, um a um, mais abaixo."
    ),
    "LOTE_INCOMPLETO": "Volte ao início e processe o documento de novo. Enquanto houver páginas sem leitura, o lote não pode ser aprovado.",
    "SEM_REGISTROS": "Volte ao início e envie uma tabela de preços em PDF.",
    "PRECO_SOB_CONSULTA": "Não há valor para publicar. Rejeite o item ou peça o preço ao fornecedor e registre a fonte.",
    "SEM_VALOR_INFORMADO": "Rejeite o item se o PDF realmente não traz preço, ou use Corrigir se o preço existir e não foi lido.",
}

# Sugestões por assunto do código (a ordem importa: vale a primeira que combinar).
_SUGESTOES_POR_ASSUNTO: tuple[tuple[tuple[str, ...], str], ...] = (
    (("EVIDENCIA", "CONFERENCIA_VISUAL", "VALOR_AUSENTE_NA_PAGINA"), (
        "Procure o valor na página ao lado, marque “Conferi este valor no PDF” e confirme. Se o valor estiver diferente, use Corrigir."
    )),
    (("DUPLICADA",), "Veja qual preço vale e rejeite o item repetido que não vale. Se for o certo, confirme."),
    (("VIGENCIA", "PERIODO", "DESCONTINUACAO", "ANTES_DA", "APOS_A", "DATADA"), (
        "As datas não são editadas aqui. Confira no PDF: se estiverem certas, confirme; se não, rejeite o item e peça a tabela corrigida ao fornecedor."
    )),
    (("PRODUTO", "CODIGO", "NOTA_SEM"), "Veja o nome no PDF. Se estiver errado, use Corrigir e ajuste o campo; se estiver certo, confirme."),
    (("PRECO", "VALOR", "PROMOCAO", "CORRECAO", "RISCADO", "TRACO", "MOEDA"), (
        "Compare o preço com a página do PDF ao lado. Se o número estiver errado, use Corrigir e digite o preço certo; se estiver certo, confirme."
    )),
)


def sugestao_do_alerta(codigo: str) -> str:
    """O que fazer diante do alerta. Texto de apoio: a decisão continua sendo da pessoa."""
    if codigo in _SUGESTOES_EXATAS:
        return _SUGESTOES_EXATAS[codigo]
    for assuntos, texto in _SUGESTOES_POR_ASSUNTO:
        if any(a in codigo for a in assuntos):
            return texto
    return SUGESTAO_GERAL


def mensagem_do_alerta(codigo: str) -> Mensagem:
    base = _MENSAGENS.get(codigo, _GENERICA)
    return Mensagem(base.titulo, base.detalhe, sugestao_do_alerta(codigo))


def motivos_simples(alertas: list[dict], exigem_fonte: set[str] | None = None, limite: int = 3) -> tuple[list[Mensagem], int]:
    """Motivos da dúvida em linguagem simples, do mais grave ao menos grave, sem repetir título.

    Alertas só informativos não são motivo de dúvida: ficam nos detalhes técnicos. Devolve os
    `limite` primeiros motivos e quantos ficaram de fora.
    """
    ordem = {"critica": 0, "atencao": 1, "informativo": 2}
    vistos: set[str] = set()
    motivos: list[Mensagem] = []
    for a in sorted(alertas, key=lambda x: ordem.get(x["severidade"], 3)):
        if a["severidade"] == "informativo" and a["codigo"] not in (exigem_fonte or set()):
            continue
        m = mensagem_do_alerta(a["codigo"])
        if m.titulo in vistos:
            continue
        vistos.add(m.titulo)
        motivos.append(m)
    return motivos[:limite], max(0, len(motivos) - limite)


_CODIGO = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")


def sem_codigos_tecnicos(texto: str) -> str:
    """Troca códigos de alerta que apareçam numa mensagem de erro pelo texto em linguagem simples."""
    return _CODIGO.sub(lambda m: mensagem_do_alerta(m.group(0)).titulo, texto)
