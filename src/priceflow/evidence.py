"""Verificação local das evidências indicadas pelo modelo, contra a camada de texto do PDF.

Uma evidência nasce `indicada_pela_ia`. Aqui ela só sobe para `verificada_automaticamente`
quando o código consegue comprovar, no texto da página citada, o que importa: não basta o
trecho existir. Para uma evidência de VALOR é preciso, em sequência:

1. o trecho aparece literalmente na página (comparação sem acentos de caixa e espaços);
2. o valor impresso aparece na página;
3. o código do registro localiza a linha (bloco de linhas até o próximo código da página);
4. o valor é uma célula de valor dessa linha; e
5. a associação à variação é comprovada pela estrutura da própria página: ou a posição do
   valor na linha coincide com a posição da coluna da variação no cabeçalho da tabela, ou a
   linha tem um único valor e contém os atributos que distinguem a variação.

Se qualquer passo não puder ser comprovado, a evidência vira `conferencia_visual_necessaria`
e nada é presumido. Se o valor não existe na página, ou está em coluna diferente da que o
registro afirma, há alerta crítico. Páginas sem camada de texto (imagem) sempre vão para
conferência visual. Isto NÃO substitui a leitura humana do documento: uma tabela de layout
incomum pode escapar da checagem de colunas, e nesse caso o resultado é conferência visual.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime

from priceflow.ingestion import DocumentoIngerido
from priceflow.normalization import interpretar_preco
from priceflow.schemas import (
    Alerta,
    EtapaAuditoria,
    Evidencia,
    EventoAuditoria,
    Lote,
    PapelEvidencia,
    RegistroPreco,
    Severidade,
    StatusValidacao,
    TipoPagina,
    TipoPreco,
    VerificacaoEvidencia,
)
from priceflow.trilha import agora, alerta, evento, eventos_de_alertas, trocar_alertas

CODIGOS_EVIDENCIA = frozenset({
    "EVIDENCIA_NAO_LOCALIZADA", "VALOR_AUSENTE_NA_PAGINA", "VALOR_EM_COLUNA_DIFERENTE",
    "CONFERENCIA_VISUAL_NECESSARIA",
})  # fmt: skip

_CELULA = re.compile(
    r"(?:\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2}|[–—−-]{1,2}|sob\s+consulta|a\s+consultar|consulte)\s*$",
    re.IGNORECASE,
)
_JANELA_DE_LINHAS = 5
_FORMA_DE_CODIGO = re.compile(r"[A-Za-z]{2,6}[-.]?\d{1,5}[A-Za-z]?")
_DECIDIDOS = (StatusValidacao.APROVADO, StatusValidacao.REJEITADO)


def _lit(texto: str) -> str:
    """Comparação literal tolerante: NFKC, minúsculas e espaços compactados."""
    return " ".join(unicodedata.normalize("NFKC", texto).replace("\u00ad", "").casefold().split())


def _contem_token(texto: str, token: str) -> bool:
    """O token aparece sem estar colado a letra, dígito ou separador numérico."""
    alvo = re.escape(_lit(token))
    return re.search(rf"(?<![0-9a-zà-ÿ.,]){alvo}(?![0-9a-zà-ÿ]|[.,]\d)", _lit(texto)) is not None


def _celulas_finais(linha: str) -> list[str]:
    """Células de valor no fim da linha (valor em reais, traço ou "sob consulta"), em ordem."""
    restante, achadas = " ".join(linha.split()), []
    while (m := _CELULA.search(restante)) and (m.start() == 0 or restante[m.start() - 1] == " "):
        achadas.append(m.group().strip())
        restante = restante[: m.start()].rstrip()
    return achadas[::-1]


def _trecho_na_pagina(trecho: str, texto: str) -> str | None:
    """"literal", "reconstruido" (termos na ordem, em linhas vizinhas) ou None."""
    if _lit(trecho) in _lit(texto):
        return "literal"
    termos = _lit(trecho).split()
    palavras = [(i, p) for i, linha in enumerate(texto.splitlines()) for p in _lit(linha).split()]
    for inicio, (linha0, palavra) in enumerate(palavras):
        if palavra != termos[0]:
            continue
        posicao, ultima = 1, linha0
        for linha, p in palavras[inicio + 1 :]:
            if linha - linha0 > _JANELA_DE_LINHAS:
                break
            if posicao < len(termos) and p == termos[posicao]:
                posicao, ultima = posicao + 1, linha
        if posicao == len(termos):
            return "reconstruido"
    return None


@dataclass(frozen=True)
class _Resultado:
    estado: VerificacaoEvidencia
    detalhe: str
    alerta: Alerta | None = None


def _visual(detalhe: str, alerta_: Alerta | None = None) -> _Resultado:
    return _Resultado(VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA, detalhe, alerta_)


def _ok(detalhe: str) -> _Resultado:
    return _Resultado(VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE, detalhe)


def _valor_impresso(r: RegistroPreco) -> str | None:
    vigentes = {v.texto for v in r.valores_impressos if not v.riscado}
    return next(iter(vigentes)) if len(vigentes) == 1 else None


def _cabecalho_de_colunas(
    linhas: list[str], antes_de: int, campo: str, registros: list[RegistroPreco]
) -> list[str] | None:
    """Valores do campo na ordem em que aparecem em uma linha de cabeçalho da página."""
    valores = {_lit(v) for rec in registros if (v := getattr(rec, campo))}
    if len(valores) < 2:
        return None
    for linha in linhas[:antes_de]:
        lit = _lit(linha)
        if all(v in lit for v in valores):
            return sorted(valores, key=lit.index)
    return None


def _verificar_valor(
    r: RegistroPreco, e: Evidencia, texto: str, da_pagina: list[RegistroPreco]
) -> _Resultado:
    res = _verificar_valor_sem_forma(r, e, texto, da_pagina)
    if res.estado is VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE and (
        _trecho_na_pagina(e.trecho, texto) == "reconstruido"
    ):
        return _ok(res.detalhe + "; o trecho indicado foi reconstruído de linhas vizinhas (não é literal)")
    return res


def _verificar_valor_sem_forma(
    r: RegistroPreco, e: Evidencia, texto: str, da_pagina: list[RegistroPreco]
) -> _Resultado:
    forma = _trecho_na_pagina(e.trecho, texto)
    if forma is None:
        return _visual(
            "o trecho indicado não aparece na camada de texto da página, nem literalmente nem "
            "com os termos na ordem em linhas vizinhas",
            alerta("EVIDENCIA_NAO_LOCALIZADA",
                   f"trecho citado na p{e.pagina} não localizado no texto: {e.trecho[:80]!r}",
                   Severidade.ATENCAO),
        )  # fmt: skip
    valor = _valor_impresso(r)
    if valor is None:
        return _visual("o registro não tem um único valor impresso vigente para comprovar")
    valor = re.sub(r"^\s*R\$\s*", "", valor)  # o símbolo da moeda não faz parte da célula
    numerico = interpretar_preco(valor)[0] is TipoPreco.REGULAR
    if not (_contem_token(texto, valor) if numerico else _lit(valor) in _lit(texto)):
        return _visual(
            f"o valor impresso {valor!r} não aparece na página",
            alerta("VALOR_AUSENTE_NA_PAGINA",
                   f"o valor {valor!r} do registro não existe na camada de texto da p{e.pagina}",
                   Severidade.CRITICA),
        )  # fmt: skip
    if not r.codigo:
        return _visual("registro sem código: a linha da tabela não pode ser localizada")

    linhas = texto.splitlines()
    inicio = next((i for i, linha in enumerate(linhas) if _contem_token(linha, r.codigo)), None)
    if inicio is None:
        return _visual("o código do registro não aparece na página")
    outros = {x.codigo for x in da_pagina if x.codigo and _lit(x.codigo) != _lit(r.codigo)}

    def abre_outra_linha_de_produto(linha: str) -> bool:
        primeiro = linha.split()[0] if linha.split() else ""
        return any(_contem_token(linha, c) for c in outros) or (
            _FORMA_DE_CODIGO.fullmatch(primeiro) is not None and _lit(primeiro) != _lit(r.codigo)
        )

    fim = next(
        (i for i in range(inicio + 1, len(linhas)) if abre_outra_linha_de_produto(linhas[i])),
        len(linhas),
    )
    bloco = linhas[inicio:fim]
    com_valor = [ln for ln in bloco if _lit(valor) in [_lit(c) for c in _celulas_finais(ln)]]
    if not com_valor:
        return _visual("o valor não é uma célula de valor das linhas do código")
    if len(com_valor) > 1:
        return _visual("o mesmo valor aparece em mais de uma linha do bloco do código")
    linha, celulas = com_valor[0], _celulas_finais(com_valor[0])

    for campo in ("grade_tecido", "acabamento", "configuracao"):
        valor_do_campo = getattr(r, campo)
        if not valor_do_campo:
            continue
        colunas = _cabecalho_de_colunas(linhas, inicio, campo, da_pagina)
        if colunas is None or _lit(valor_do_campo) not in colunas:
            continue
        posicao = colunas.index(_lit(valor_do_campo))
        if len(celulas) != len(colunas):
            return _visual(
                f"a linha tem {len(celulas)} valores e o cabeçalho tem {len(colunas)} colunas "
                f"({campo}): a coluna não pode ser inferida"
            )
        if _lit(celulas[posicao]) == _lit(valor):
            return _ok(
                f"código, valor e coluna conferem: '{valor_do_campo}' é a coluna "
                f"{posicao + 1} de {len(colunas)} no cabeçalho e o valor é a célula "
                f"{posicao + 1} da linha"
            )
        achada = [_lit(c) for c in celulas].index(_lit(valor)) + 1
        return _Resultado(
            VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA,
            f"o valor está na célula {achada} da linha, mas '{valor_do_campo}' é a coluna {posicao + 1}",
            alerta("VALOR_EM_COLUNA_DIFERENTE",
                   f"o valor {valor!r} está na célula {achada} da linha do código, mas a variação "
                   f"'{valor_do_campo}' corresponde à coluna {posicao + 1} do cabeçalho",
                   Severidade.CRITICA),
        )  # fmt: skip

    if len(celulas) != 1:
        return _visual("a linha tem vários valores e a página não tem cabeçalho de colunas reconhecível")
    bloco_lit = _lit(" ".join(bloco))
    atributos = [getattr(r, c) for c in ("configuracao", "medidas_cm", "acabamento", "grade_tecido")]
    faltando = [a for a in atributos if a and _lit(a) not in bloco_lit]
    if faltando:
        return _visual(f"atributo da variação não localizado na linha do código: {faltando[0]!r}")
    irmaos = [x for x in da_pagina if x.codigo and _lit(x.codigo) == _lit(r.codigo) and x is not r]
    for campo in ("configuracao", "medidas_cm", "acabamento", "grade_tecido"):
        proprio = getattr(r, campo)
        if proprio and any(getattr(x, campo) != proprio for x in irmaos):
            if _lit(proprio) not in _lit(linha):
                return _visual(
                    f"'{proprio}' distingue a variação, mas não está na mesma linha do valor"
                )
    return _ok("código, valor e atributos da variação estão na mesma linha, com um único valor")


def _verificar(
    r: RegistroPreco, e: Evidencia, documento: DocumentoIngerido, da_pagina: list[RegistroPreco]
) -> _Resultado:
    pagina = next((p for p in documento.paginas if p.numero == e.pagina), None)
    if pagina is None or pagina.tipo is TipoPagina.IMAGEM or not pagina.texto.strip():
        return _visual("a página não tem camada de texto: conferir visualmente")
    if e.papel is PapelEvidencia.VALOR:
        return _verificar_valor(r, e, pagina.texto, da_pagina)
    if _trecho_na_pagina(e.trecho, pagina.texto) is None:
        return _visual(
            "o trecho indicado não aparece na camada de texto da página",
            alerta("EVIDENCIA_NAO_LOCALIZADA",
                   f"trecho citado na p{e.pagina} não localizado no texto: {e.trecho[:80]!r}",
                   Severidade.ATENCAO),
        )  # fmt: skip
    if e.papel is PapelEvidencia.CORRECAO:
        valores = [
            v for t in re.findall(r"\d[\d.]*,\d{2}", e.trecho)
            if (v := interpretar_preco(t)[1]) is not None
        ]  # fmt: skip
        if r.preco not in valores:
            return _visual("o texto da nota não contém o valor corrigido do registro")
    return _ok(
        "texto da nota localizado literalmente na página; a associação ao registro vem das "
        "regras comerciais (código, atributos e valor anterior)"
    )


def verificar_evidencias(
    lote: Lote, documento: DocumentoIngerido, quando: datetime | None = None
) -> Lote:
    """Verifica as evidências dos registros ainda não decididos. Idempotente."""
    quando = quando or agora()
    por_pagina: dict[int, list[RegistroPreco]] = {}
    for r in lote.registros:
        for n in r.pagina_origem:
            por_pagina.setdefault(n, []).append(r)

    registros, eventos = [], []
    for r in lote.registros:
        if r.status_validacao in _DECIDIDOS:
            registros.append(r)
            continue
        novas, alertas = [], []
        for e in r.evidencias:
            if e.verificacao is VerificacaoEvidencia.CONFIRMADA_POR_PESSOA:
                novas.append(e)
                continue
            res = _verificar(r, e, documento, por_pagina.get(e.pagina, []))
            novas.append(e.com_alteracoes(verificacao=res.estado, detalhe_verificacao=res.detalhe))
            if res.alerta is not None:
                alertas.append(res.alerta)
            if res.estado is not e.verificacao or res.detalhe != e.detalhe_verificacao:
                eventos.append(_evento_evidencia(r, e, res, quando))
        if not any(
            e.papel is PapelEvidencia.VALOR and e.comprovada for e in novas
        ) and any(e.verificacao is VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA for e in novas):
            motivo = next(e.detalhe_verificacao for e in novas if e.verificacao is VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA)
            alertas.append(alerta("CONFERENCIA_VISUAL_NECESSARIA",
                f"a evidência não pôde ser comprovada automaticamente: {motivo}",
                Severidade.INFORMATIVO))  # fmt: skip
        unicos = list({(a.codigo, a.explicacao): a for a in alertas}.values())
        # o status é da validação; aqui só se retira o "consistente" que deixou de se sustentar
        novo_status = r.status_validacao
        sustenta = any(
            e.papel is PapelEvidencia.VALOR
            and e.verificacao is VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE
            for e in novas
        ) and not any(a.severidade is Severidade.CRITICA for a in unicos)
        if novo_status is StatusValidacao.CONSISTENTE and not sustenta:
            novo_status = StatusValidacao.PENDENTE
        novo = r.com_alteracoes(
            evidencias=tuple(novas),
            motivo_alerta=trocar_alertas(r.motivo_alerta, CODIGOS_EVIDENCIA, unicos),
            status_validacao=novo_status,
        )
        eventos += eventos_de_alertas(
            EtapaAuditoria.VERIFICACAO_EVIDENCIA, quando, r.id_registro,
            [a for a in r.motivo_alerta if a.codigo in CODIGOS_EVIDENCIA],
            [a for a in novo.motivo_alerta if a.codigo in CODIGOS_EVIDENCIA],
        )  # fmt: skip
        registros.append(novo)
    return lote.com_alteracoes(
        registros=tuple(registros), auditoria=(*lote.auditoria, *eventos)
    )


def _evento_evidencia(
    r: RegistroPreco, antes: Evidencia, res: _Resultado, quando: datetime
) -> EventoAuditoria:
    regra = (
        "EVIDENCIA_VERIFICADA_AUTOMATICAMENTE"
        if res.estado is VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE
        else "EVIDENCIA_PARA_CONFERENCIA_VISUAL"
    )
    return evento(
        EtapaAuditoria.VERIFICACAO_EVIDENCIA, regra, quando, id_registro=r.id_registro,
        campo="evidencia.verificacao", valor_anterior=antes.verificacao.value,
        valor_novo=res.estado.value, pagina=antes.pagina, evidencia=antes.trecho[:300],
        justificativa=res.detalhe,
    )  # fmt: skip
