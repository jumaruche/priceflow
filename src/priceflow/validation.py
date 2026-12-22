"""Motor de validação determinístico: gera alertas (informativo, atenção, crítico) e o status.

Todas as regras são locais, sem IA. Duas decisões de projeto:

- Anomalia não é erro. Preço atípico, por exemplo, é só uma comparação estatística entre
  variações comparáveis, configurável, que pede conferência. Nenhuma regra corrige valor.
- O motor é idempotente: ele apaga os alertas que lhe pertencem e os recalcula. Registros
  `aprovado` e `rejeitado` já têm decisão humana e não são alterados.

Status resultante: `consistente` só se não há alerta de atenção ou crítico e existe evidência
de valor verificada automaticamente. Qualquer outra situação é `pendente`. `consistente` NÃO é
aprovação: a aprovação é sempre uma decisão humana registrada.
"""

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from priceflow.normalization import interpretar_preco
from priceflow.schemas import (
    AcaoRevisao,
    Alerta,
    EtapaAuditoria,
    Lote,
    OrigemPreco,
    PapelEvidencia,
    RegistroPreco,
    Severidade,
    SituacaoCondicao,
    StatusPagina,
    StatusValidacao,
    TIPOS_COM_VALOR,
    TipoPreco,
    VerificacaoEvidencia,
)
from priceflow.trilha import agora, alerta, evento, eventos_de_alertas, normalizar, trocar_alertas

CODIGOS_VALIDACAO = frozenset({
    "SEM_EVIDENCIA", "PRODUTO_NAO_IDENTIFICADO", "SEM_CODIGO", "CAMPO_OBRIGATORIO_AUSENTE",
    "SEM_VALOR_INFORMADO", "PRECO_SOB_CONSULTA", "PRECO_INVALIDO", "MOEDA_NAO_DOCUMENTADA",
    "MOEDA_DIFERENTE", "SEM_VIGENCIA", "CHAVE_DUPLICADA_IDENTICA", "CHAVE_DUPLICADA_CONFLITANTE",
    "CHAVE_DUPLICADA_EM_VIGENCIAS_DISTINTAS", "PROMOCAO_NAO_MENOR", "PRECO_DIVERGE_DO_IMPRESSO",
    "CORRECAO_INCONSISTENTE", "PRECO_ATIPICO", "PERIODOS_SOBREPOSTOS", "FORA_DE_VIGENCIA_NA_DATA",
    "FORMATO_DE_VALOR_ATIPICO", "PRECO_ATIPICO_POUCA_REFERENCIA", "SEM_REFERENCIA_PARA_VALIDAR_PRECO",
    "CLASSIFICACAO_DE_VARIACAO_AMBIGUA",
})  # fmt: skip
CODIGOS_DOCUMENTO = frozenset({"LOTE_INCOMPLETO", "SEM_REGISTROS"})
_DECIDIDOS = (StatusValidacao.APROVADO, StatusValidacao.REJEITADO)


@dataclass(frozen=True)
class RegrasValidacao:
    """Parâmetros das heurísticas. Os valores padrão são ponto de partida, não verdade."""

    razao_atipica: Decimal = Decimal("3")
    minimo_comparaveis: int = 2  # outros registros no grupo, além do avaliado
    moeda_esperada: str = "BRL"


def _valor(texto: str) -> Decimal | None:
    tipo, valor, reconhecido = interpretar_preco(texto)
    return valor if reconhecido and tipo is TipoPreco.REGULAR else None


def _sobrepoe(a: tuple[date | None, date | None], b: tuple[date | None, date | None]) -> bool:
    (ai, af), (bi, bf) = a, b
    return (ai is None or bf is None or ai <= bf) and (bi is None or af is None or bi <= af)


def _por_registro(lote: Lote, regras: RegrasValidacao) -> dict[str, list[Alerta]]:
    achados: dict[str, list[Alerta]] = defaultdict(list)

    def add(r: RegistroPreco, codigo: str, texto: str, sev: Severidade) -> None:
        achados[r.id_registro].append(alerta(codigo, texto, sev))

    ativos = [r for r in lote.registros if r.status_validacao is not StatusValidacao.REJEITADO]

    for r in lote.registros:
        if not any(e.papel is PapelEvidencia.VALOR for e in r.evidencias):
            add(r, "SEM_EVIDENCIA", "nenhuma evidência de valor foi indicada para o registro", Severidade.CRITICA)
        if r.produto == "NÃO IDENTIFICADO":
            add(r, "PRODUTO_NAO_IDENTIFICADO", "nome do produto não identificado", Severidade.CRITICA)
        if r.codigo is None:
            add(r, "SEM_CODIGO", "item sem código impresso", Severidade.ATENCAO)
            if not r.variacao:
                add(r, "CAMPO_OBRIGATORIO_AUSENTE", "sem código e sem variação: o item não é identificável", Severidade.CRITICA)
        if r.tipo_preco is TipoPreco.SEM_VALOR_INFORMADO:
            add(r, "SEM_VALOR_INFORMADO", "nenhum valor utilizável para o item", Severidade.ATENCAO)
        elif r.tipo_preco is TipoPreco.SOB_CONSULTA:
            add(r, "PRECO_SOB_CONSULTA", "preço sob consulta: não há valor numérico", Severidade.INFORMATIVO)
        precos = [r.preco, *(p.preco for p in r.periodos)]
        if any(p is not None and p <= 0 for p in precos):
            add(r, "PRECO_INVALIDO", "preço zero ou negativo", Severidade.CRITICA)
        if r.preco is not None:
            if r.moeda is None:
                add(r, "MOEDA_NAO_DOCUMENTADA", "moeda não identificada no documento", Severidade.ATENCAO)
            elif r.moeda != regras.moeda_esperada:
                add(r, "MOEDA_DIFERENTE", f"moeda {r.moeda}, esperada {regras.moeda_esperada}", Severidade.ATENCAO)
        if r.vigencia_inicio is None:
            add(r, "SEM_VIGENCIA", "início de vigência não identificado", Severidade.ATENCAO)

        # integridade monetária
        impressos = {v for x in r.valores_impressos if (v := _valor(x.texto)) is not None}
        permitidos = impressos | {p.preco for p in r.periodos if p.preco is not None}
        if (
            r.origem_preco is OrigemPreco.EXPLICITO
            and r.preco is not None
            and permitidos
            and r.preco not in permitidos
        ):
            add(r, "PRECO_DIVERGE_DO_IMPRESSO", f"preço {r.preco} não coincide com nenhum valor impresso ou período documentado", Severidade.CRITICA)
        regular = [p for p in r.periodos if p.tipo_preco is TipoPreco.REGULAR and p.preco]
        for promo in (p for p in r.periodos if p.tipo_preco is TipoPreco.PROMOCIONAL and p.preco):
            ref = [p.preco for p in regular] + [v for v in impressos if v != promo.preco]
            if any(promo.preco >= v for v in ref):
                add(r, "PROMOCAO_NAO_MENOR", f"preço promocional {promo.preco} não é menor que o regular", Severidade.ATENCAO)
                break

        # períodos do próprio registro
        intervalos = [(p.inicio, p.fim) for p in r.periodos]
        if any(
            _sobrepoe(a, b)
            for i, a in enumerate(intervalos)
            for b in intervalos[i + 1 :]
        ):
            add(r, "PERIODOS_SOBREPOSTOS", "períodos de vigência do registro se sobrepõem", Severidade.CRITICA)
        if r.periodos and not any(
            (p.inicio is None or p.inicio <= lote.data_referencia)
            and (p.fim is None or lote.data_referencia <= p.fim)
            for p in r.periodos
        ):
            add(r, "FORA_DE_VIGENCIA_NA_DATA", f"nenhum período vale em {lote.data_referencia:%d/%m/%Y}", Severidade.INFORMATIVO)

    # tipo do atributo da variação não sustentado pelo documento
    for r in lote.registros:
        ambiguas = [c for c in r.classificacao_da_variacao if c.ambigua]
        if ambiguas:
            add(r, "CLASSIFICACAO_DE_VARIACAO_AMBIGUA",
                "tipo do atributo não confirmado pelo documento: "
                + "; ".join(f"{c.campo}='{c.valor}' ({c.observacao})" for c in ambiguas),
                Severidade.ATENCAO)  # fmt: skip

    # correções documentadas x preço atual
    for c in lote.condicoes:
        if c.tipo == "correcao" and c.situacao is SituacaoCondicao.APLICADA and not c.datas:
            esperado = _valor(c.valor_novo_texto or "")
            for id_registro in c.registros_afetados:
                r = lote.registro(id_registro)
                if r.origem_preco is not OrigemPreco.EDITADO_POR_PESSOA and (
                    r.origem_preco is not OrigemPreco.CORRIGIDO_DOCUMENTALMENTE or r.preco != esperado
                ):
                    add(r, "CORRECAO_INCONSISTENTE", f"a correção {c.id_condicao} documenta {esperado}, mas o preço do registro é {r.preco}", Severidade.CRITICA)

    # duplicidade de chave
    grupos: dict[tuple[str, ...], list[RegistroPreco]] = defaultdict(list)
    for r in ativos:
        grupos[r.chave_logica].append(r)
    for grupo in grupos.values():
        if len(grupo) < 2:
            continue
        assinaturas = {(r.tipo_preco, r.preco, r.periodos) for r in grupo}
        intervalos = [(r.vigencia_inicio, r.vigencia_fim) for r in grupo]
        sobrepostos = any(_sobrepoe(a, b) for i, a in enumerate(intervalos) for b in intervalos[i + 1 :])
        if len(assinaturas) == 1:
            codigo, sev, texto = "CHAVE_DUPLICADA_IDENTICA", Severidade.ATENCAO, "a mesma chave lógica aparece {n} vezes com o mesmo preço"
        elif sobrepostos:
            codigo, sev, texto = "CHAVE_DUPLICADA_CONFLITANTE", Severidade.CRITICA, "a mesma chave lógica aparece {n} vezes com preços diferentes e vigências que se sobrepõem"
        else:
            codigo, sev, texto = "CHAVE_DUPLICADA_EM_VIGENCIAS_DISTINTAS", Severidade.INFORMATIVO, "a mesma chave lógica aparece {n} vezes, em vigências que não se sobrepõem"
        for r in grupo:
            add(r, codigo, texto.format(n=len(grupo)) + f" ({', '.join(x.id_registro for x in grupo if x is not r)})", sev)

    # formato do valor impresso: "2.350" entre valores que sempre trazem centavos é ambíguo
    numericos = [
        (r, v.texto)
        for r in ativos
        for v in r.valores_impressos
        if not v.riscado and _valor(v.texto) is not None
    ]  # fmt: skip
    com_centavos = [r for r, t in numericos if re.search(r",\d{2}\s*$", t.strip())]
    if numericos and len(com_centavos) / len(numericos) >= 0.8:
        for r, texto in numericos:
            if r not in com_centavos:
                add(r, "FORMATO_DE_VALOR_ATIPICO",
                    f"o valor {texto!r} foi impresso sem centavos, ao contrário da maioria "
                    "do documento; confira se o valor foi lido com o separador correto",
                    Severidade.ATENCAO)  # fmt: skip

    # preço atípico: apenas entre variações comparáveis (mesmo código, configuração e medidas)
    comparaveis: dict[tuple[str, str, str], list[RegistroPreco]] = defaultdict(list)
    for r in ativos:
        if r.codigo and r.preco is not None and r.tipo_preco in TIPOS_COM_VALOR:
            comparaveis[(normalizar(r.codigo), normalizar(r.configuracao), normalizar(r.medidas_cm))].append(r)
    for grupo in comparaveis.values():
        for r in grupo:
            outros = [x.preco for x in grupo if x is not r and x.preco]
            if not r.preco or r.preco <= 0:
                continue
            if len(outros) < regras.minimo_comparaveis:
                # referência insuficiente para a regra principal: verificação complementar, sem limite novo.
                if not outros:
                    add(r, "SEM_REFERENCIA_PARA_VALIDAR_PRECO",
                        "não há outra variação comparável (mesmo código, configuração e medidas) com "
                        "preço numérico: a razoabilidade do preço NÃO pôde ser verificada por comparação",
                        Severidade.INFORMATIVO)  # fmt: skip
                else:
                    unico = outros[0]
                    razao = max(r.preco / unico, unico / r.preco)
                    if razao >= regras.razao_atipica:
                        add(r, "PRECO_ATIPICO_POUCA_REFERENCIA",
                            f"preço {r.preco} difere {razao:.1f}x do único preço comparável ({unico}); "
                            f"menos de {regras.minimo_comparaveis} referências: heurística fraca, "
                            "confira com a fonte", Severidade.ATENCAO)  # fmt: skip
                continue
            mediana = statistics.median(outros)
            razao = max(r.preco / mediana, mediana / r.preco)
            if razao >= regras.razao_atipica:
                add(r, "PRECO_ATIPICO",
                    f"preço {r.preco} difere {razao:.1f}x da mediana ({mediana:.2f}) de "
                    f"{len(outros)} variações comparáveis; heurística de conferência, não "
                    "afirma que há erro", Severidade.ATENCAO)  # fmt: skip
    return achados


def _status(r: RegistroPreco, alertas: tuple[Alerta, ...]) -> StatusValidacao:
    if any(a.severidade in (Severidade.CRITICA, Severidade.ATENCAO) for a in alertas):
        return StatusValidacao.PENDENTE
    if any(e.acao is AcaoRevisao.EDITAR for e in r.revisao):
        return StatusValidacao.PENDENTE  # edição humana precisa de aprovação humana
    verificado = any(
        e.papel is PapelEvidencia.VALOR
        and e.verificacao is VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE
        for e in r.evidencias
    )
    return StatusValidacao.CONSISTENTE if verificado else StatusValidacao.PENDENTE


def validar(
    lote: Lote, regras: RegrasValidacao | None = None, quando: datetime | None = None
) -> Lote:
    """Recalcula alertas de validação e status dos registros ainda não decididos."""
    regras, quando = regras or RegrasValidacao(), quando or agora()
    achados = _por_registro(lote, regras)
    registros, eventos = [], []
    for r in lote.registros:
        if r.status_validacao in _DECIDIDOS:
            registros.append(r)
            continue
        alertas = trocar_alertas(r.motivo_alerta, CODIGOS_VALIDACAO, achados.get(r.id_registro, []))
        status = _status(r, alertas)
        novo = r.com_alteracoes(motivo_alerta=alertas, status_validacao=status)
        registros.append(novo)
        eventos += eventos_de_alertas(
            EtapaAuditoria.VALIDACAO, quando, r.id_registro,
            [a for a in r.motivo_alerta if a.codigo in CODIGOS_VALIDACAO],
            [a for a in novo.motivo_alerta if a.codigo in CODIGOS_VALIDACAO],
            estado_anterior=r.status_validacao.value, estado_posterior=status.value,
        )  # fmt: skip
        if status is not r.status_validacao:
            eventos.append(
                evento(
                    EtapaAuditoria.VALIDACAO, "STATUS_DA_VALIDACAO", quando,
                    id_registro=r.id_registro, campo="status_validacao",
                    valor_anterior=r.status_validacao.value, valor_novo=status.value,
                    estado_anterior=r.status_validacao.value, estado_posterior=status.value,
                    justificativa="resultado das regras de validação e da verificação de evidências",
                )  # fmt: skip
            )

    doc: list[Alerta] = []
    falhas = [p for p in lote.paginas if p.status is StatusPagina.FALHA]
    if not lote.completo:
        doc.append(alerta("LOTE_INCOMPLETO", "páginas sem processamento completo: " + "; ".join(f"p{p.pagina}: {p.erro}" for p in falhas) if falhas else "nem todas as páginas foram processadas", Severidade.CRITICA))  # fmt: skip
    if not lote.registros:
        doc.append(alerta("SEM_REGISTROS", "nenhum registro de preço foi extraído", Severidade.CRITICA))
    return lote.com_alteracoes(
        registros=tuple(registros),
        alertas_documento=trocar_alertas(lote.alertas_documento, CODIGOS_DOCUMENTO, doc),
        auditoria=(*lote.auditoria, *eventos),
    )
