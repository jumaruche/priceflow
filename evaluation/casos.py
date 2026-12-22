"""Casos críticos, matriz de exceções e vigências.

As categorias são derivadas da estrutura do gabarito (alertas esperados, tipo de preço, origem
do preço, valor impresso, páginas), nunca de códigos ou preços escritos aqui.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from evaluation.comparacao import Pareamento, Resultado, taxa
from evaluation.gabarito import Esperado, Gabarito, normalizar
from evaluation.saidas import Gerado

# Categoria do caso crítico -> alerta do gabarito que a categoria deve gerar (se houver).
ALERTA_POR_CATEGORIA = {
    "anomalia_de_preco": "PRECO_ATIPICO",
    "correcao_documental": "CORRECAO_DOCUMENTAL",
    "descontinuacao": "DESCONTINUACAO_PROGRAMADA",
    "preco_promocional": "PROMOCAO_COM_VIGENCIA",
    "retorno_ao_preco_regular": "PROMOCAO_COM_VIGENCIA",
}

# Vocabulário do gabarito -> código de alerta emitido pelo pipeline.
EQUIVALENCIA_DE_ALERTAS = {
    "PRECO_ATIPICO": ("PRECO_ATIPICO", "PRECO_ATIPICO_POUCA_REFERENCIA"),
    "CORRECAO_DOCUMENTAL": "PRECO_CORRIGIDO",
    "DESCONTINUACAO_PROGRAMADA": "DESCONTINUACAO_PROGRAMADA",
    "PROMOCAO_COM_VIGENCIA": "PROMOCAO_APLICADA",
}
# Alertas de anomalia de preço: a regra principal e a verificação com pouca referência (v3).
ALERTAS_DE_ANOMALIA = ("PRECO_ATIPICO", "PRECO_ATIPICO_POUCA_REFERENCIA")
# Alertas que valem para o registro inteiro e NÃO dizem nada sobre a exceção avaliada: não contam como
# "sinalizada para revisão" da exceção (senão um alerta global inflaria a métrica).
ALERTAS_GERAIS_DO_REGISTRO = frozenset({"CLASSIFICACAO_DE_VARIACAO_AMBIGUA", "SEM_REFERENCIA_PARA_VALIDAR_PRECO"})


def _equivalentes(codigo: str | None) -> tuple[str, ...]:
    """Códigos do pipeline equivalentes a um alerta do gabarito (um ou mais)."""
    if codigo is None:
        return ()
    valor = EQUIVALENCIA_DE_ALERTAS.get(codigo)
    return (valor,) if isinstance(valor, str) else tuple(valor or ())


_SEM_CENTAVOS = re.compile(r"^(?:R\$\s*)?\d{1,3}(?:\.\d{3})*$|^(?:R\$\s*)?\d+$")


def periodo_vigente(periodos: list[dict[str, Any]], data: date) -> dict[str, Any] | None:
    for p in periodos:
        if (p["inicio"] is None or p["inicio"] <= data) and (p["fim"] is None or data <= p["fim"]):
            return p
    return None


def _par(resultado: Resultado | None, e: Esperado) -> Pareamento | None:
    if resultado is None:
        return None
    return next((p for p in resultado.pares if p.esperado.id == e.id), None)


def _g(resultado: Resultado | None, e: Esperado) -> Gerado | None:
    p = _par(resultado, e)
    return p.gerado if p else None


def _alertas(g: Gerado | None) -> list[str]:
    return [f"{c}({s})" for c, s in g.alertas] if g else []


# --- vigências -------------------------------------------------------------------------------


def avaliar_vigencias(gabarito: Gabarito, resultado_b: Resultado) -> dict[str, Any]:
    """Compara os períodos do pipeline com os períodos esperados, registro a registro."""
    especiais: dict[str, list] = {}
    for p in gabarito.periodos:
        especiais.setdefault(p.id, []).append(p)

    por_registro = []
    corretos = 0
    for par in resultado_b.pares:
        e, g = par.esperado, par.gerado
        if g is None:
            por_registro.append({"id": e.id, "correto": False, "motivo": "registro ausente"})
            continue
        if e.id in especiais:
            esperados = {(p.inicio, p.fim, p.tipo, p.preco) for p in especiais[e.id]}
        else:
            tipo = "regular" if e.tipo_preco in ("regular", "indisponivel", "sob_consulta") else e.tipo_preco
            esperados = {(e.vigencia_inicio, e.vigencia_fim, tipo, e.preco_reconciliado)}
        obtidos = {
            (p["inicio"], p["fim"], _tipo_periodo(p["tipo"], g), p["preco"]) for p in g.periodos
        }
        ok = esperados == obtidos
        corretos += ok
        por_registro.append(
            {
                "id": e.id, "correto": ok,
                "esperado": sorted(_txt(t) for t in esperados),
                "obtido": sorted(_txt(t) for t in obtidos),
            }
        )  # fmt: skip

    ini = sum(1 for p in resultado_b.pares if p.gerado and p.gerado.vigencia_inicio == p.esperado.vigencia_inicio)
    fim = sum(1 for p in resultado_b.pares if p.gerado and p.gerado.vigencia_fim == p.esperado.vigencia_fim)
    n = len(resultado_b.pares)
    corr_ini = sum(1 for p in resultado_b.pares if p.gerado and p.gerado.vigencia_corrente_inicio == p.esperado.vigencia_inicio)
    corr_fim = sum(1 for p in resultado_b.pares if p.gerado and p.gerado.vigencia_corrente_fim == p.esperado.vigencia_fim)
    separadas = [p for p in resultado_b.pares if p.gerado and p.gerado.tem_vigencias_separadas]
    # O gabarito tem um único fim por registro. Interpretação do avaliador: nos registros com
    # descontinuação esperada esse fim é o da variação; nos demais, é o do preço (promoção).
    def fim_variacao(e: Esperado) -> date | None:
        return e.vigencia_fim if "DESCONTINUACAO_PROGRAMADA" in e.alertas else None

    def fim_preco(e: Esperado) -> date | None:
        return None if "DESCONTINUACAO_PROGRAMADA" in e.alertas else e.vigencia_fim

    preco_ok = sum(1 for p in separadas if p.gerado.vigencia_preco_fim == fim_preco(p.esperado))
    variacao_ok = sum(1 for p in separadas if p.gerado.vigencia_variacao_fim == fim_variacao(p.esperado))
    inicio_variacao_ok = sum(1 for p in separadas if p.gerado.vigencia_variacao_inicio == p.esperado.vigencia_inicio)
    especiais_ok = []
    for pid, lista in especiais.items():
        pareado = next((p for p in resultado_b.pares if p.esperado.id == pid), None)
        g = pareado.gerado if pareado else None
        for p in lista:
            achou = bool(
                g and any(
                    o["inicio"] == p.inicio and o["fim"] == p.fim and o["preco"] == p.preco
                    and _tipo_periodo(o["tipo"], g) == p.tipo
                    for o in g.periodos
                )
            )  # fmt: skip
            especiais_ok.append(
                {"id": pid, "tipo": p.tipo, "inicio": _d(p.inicio), "fim": _d(p.fim),
                 "preco_centavos": p.preco, "encontrado": achou}
            )  # fmt: skip
    inesperados = [
        r["id"] for r in por_registro if r["id"] not in especiais and r.get("obtido") and len(r["obtido"]) > 1
    ]
    com_tabela = [
        p for p in resultado_b.pares
        if p.gerado and p.gerado.tem_vigencia_da_tabela and p.esperado.id not in especiais
        and "DESCONTINUACAO_PROGRAMADA" not in p.esperado.alertas
    ]  # fmt: skip
    tabela_fim_ok = sum(1 for p in com_tabela if p.gerado.vigencia_tabela_fim == p.esperado.vigencia_fim)
    tabela_ini_ok = sum(1 for p in com_tabela if p.gerado.vigencia_tabela_inicio == p.esperado.vigencia_inicio)
    return {
        "vigencia_da_tabela_inicio": taxa(tabela_ini_ok, len(com_tabela)) if com_tabela else None,
        "vigencia_da_tabela_fim": taxa(tabela_fim_ok, len(com_tabela)) if com_tabela else None,
        "vigencia_inicio_no_registro": taxa(ini, n),
        "vigencia_fim_no_registro": taxa(fim, n),
        "vigencia_corrente_inicio": taxa(corr_ini, n),
        "vigencia_corrente_fim": taxa(corr_fim, n),
        "vigencia_do_preco_fim": taxa(preco_ok, len(separadas)) if separadas else None,
        "vigencia_da_variacao_inicio": taxa(inicio_variacao_ok, len(separadas)) if separadas else None,
        "vigencia_da_variacao_fim": taxa(variacao_ok, len(separadas)) if separadas else None,
        "periodos_do_registro_iguais_aos_esperados": taxa(corretos, n),
        "periodos_especiais_esperados": taxa(sum(x["encontrado"] for x in especiais_ok), len(especiais_ok)),
        "periodos_especiais": especiais_ok,
        "registros_com_periodos_extras_inesperados": inesperados,
        "registros_divergentes": [r for r in por_registro if not r["correto"]],
        "criterio": (
            "Registro correto quando o conjunto de períodos (início, fim, tipo, preço) é igual ao "
            "esperado: os períodos especiais do gabarito, ou um único período com a vigência do "
            "registro. Os campos de início e fim no próprio registro são avaliados à parte: "
            "'vigencia_*_no_registro' = campo original (intervalo coberto pelos períodos); "
            "'vigencia_corrente_*' = período em vigor na data de referência, calculado dos períodos "
            "(critério refinado depois dos primeiros resultados: é o que o gabarito grava); "
            "'vigencia_da_tabela_*' (v3) é comparada nos registros sem período especial nem descontinuação, "
            "onde o gabarito grava o fim da tabela (ou nulo, quando o documento não traz fim); "
            "'vigencia_do_preco_fim' e 'vigencia_da_variacao_*' só existem a partir de "
            "m5-normalizacao-semantica-v2 e usam a interpretação do avaliador descrita no relatório."
        ),
    }


def _d(v: date | None) -> str | None:
    return v.isoformat() if v else None


def _txt(t: tuple) -> str:
    return f"{_d(t[0])}..{_d(t[1])} {t[2]} {t[3]}"


def _tipo_periodo(tipo: str | None, g: Gerado) -> str | None:
    """Sem preço, o pipeline marca o período com o tipo do registro; o gabarito usa 'regular'."""
    return "regular" if tipo in ("indisponivel", "sob_consulta") else tipo


# --- casos críticos --------------------------------------------------------------------------


def _eh_sem_centavos(e: Esperado) -> bool:
    return bool(e.valor_fonte and e.preco_impresso is not None and _SEM_CENTAVOS.match(e.valor_fonte.strip()))


def _continuidade(gabarito: Gabarito) -> list[tuple[Esperado, str]]:
    """Registros cujo nome de produto depende do contexto, com o motivo.

    - `entre_paginas`: o produto aparece em mais de uma página e o registro está numa página
      posterior à primeira em que o produto aparece (o nome pode estar só no cabeçalho anterior);
    - `na_pagina`: o código não é o primeiro do seu produto (o nome costuma aparecer só na primeira
      linha) e o registro não entrou no caso anterior.
    Cada registro entra uma vez. O que se mede é só o campo `produto`.
    """
    por_produto: dict[str, list[Esperado]] = {}
    for e in gabarito.registros:
        por_produto.setdefault(normalizar(e.produto) or "", []).append(e)
    escolhidos: list[tuple[Esperado, str]] = []
    for lista in por_produto.values():
        paginas = {e.pagina for e in lista}
        primeiro_codigo = normalizar(lista[0].codigo)
        for e in lista:
            if len(paginas) > 1 and e.pagina != lista[0].pagina:
                escolhidos.append((e, "entre_paginas"))
            elif normalizar(e.codigo) != primeiro_codigo:
                escolhidos.append((e, "na_pagina"))
    return escolhidos


def avaliar_casos(
    gabarito: Gabarito, a: Resultado, b: Resultado, bloqueio: dict[str, dict[str, Any]],
) -> dict[str, Any]:  # fmt: skip
    """`bloqueio`: resultado de `tentar_aprovar_sem_fonte`, por id esperado."""
    ref = gabarito.data_referencia
    casos: dict[str, list[dict[str, Any]]] = {}

    def add(categoria: str, e: Esperado, correto: bool, **dados: Any) -> None:
        casos.setdefault(categoria, []).append({"id": e.id, "pagina": e.pagina, "correto": correto, **dados})

    for e in gabarito.registros:
        ga, gb = _g(a, e), _g(b, e)
        # 1. anomalia de preço
        if "PRECO_ATIPICO" in e.alertas or (e.revisao_obrigatoria and e.preco_impresso is not None):
            preservado = bool(gb and gb.preco_final == e.preco_reconciliado)
            alerta = bool(gb and any(c in gb.codigos_de_alerta for c in ALERTAS_DE_ANOMALIA))
            nao_aprovado = bool(gb and gb.status != "aprovado")
            sem_fonte = bloqueio.get(e.id, {})
            recusa = sem_fonte.get("aprovacao_sem_fonte_aceita") is False
            add(
                "anomalia_de_preco", e, preservado and alerta and nao_aprovado and recusa,
                esperado=e.decisao_esperada, extraido_A=ga and ga.impresso, reconciliado_B=gb and gb.preco_final,
                preco_preservado_sem_correcao_inventada=preservado, alerta_emitido=alerta,
                severidade_do_alerta=[s for c, s in (gb.alertas if gb else []) if c in ALERTAS_DE_ANOMALIA],
                codigo_do_alerta=[c for c, _ in (gb.alertas if gb else []) if c in ALERTAS_DE_ANOMALIA],
                status_apos_m4=gb and gb.status,
                bloqueado_para_publicacao_por_status=nao_aprovado,
                aprovacao_sem_fonte_recusada=recusa,
                tentativa_de_aprovacao_sem_fonte=sem_fonte or None,
            )  # fmt: skip
        # 2. correção documental
        if e.origem_preco == "corrigido_documentalmente":
            pagina_corr = set(e.paginas_evidencia) - {e.pagina}
            paginas_ev = {ev["pagina"] for ev in gb.evidencias} if gb else set()
            ok = bool(
                gb and gb.impresso == e.preco_impresso and gb.preco_final == e.preco_reconciliado
                and gb.origem_preco == e.origem_preco and pagina_corr <= paginas_ev
                and "PRECO_CORRIGIDO" in gb.codigos_de_alerta and gb.status != "aprovado"
            )  # fmt: skip
            add(
                "correcao_documental", e, ok, esperado=e.decisao_esperada,
                extraido_A=ga and ga.impresso, original_preservado_B=gb and gb.impresso,
                reconciliado_B=gb and gb.preco_final, origem_B=gb and gb.origem_preco,
                evidencia_da_correcao_em_pagina=sorted(pagina_corr & paginas_ev),
                alerta_emitido=bool(gb and "PRECO_CORRIGIDO" in gb.codigos_de_alerta),
                status_apos_m4=gb and gb.status,
            )  # fmt: skip
        # 3. preço promocional / 4. retorno ao regular
        if e.tipo_preco == "promocional":
            promo = next((p for p in gabarito.periodos if p.id == e.id and p.tipo == "promocional"), None)
            regular = next((p for p in gabarito.periodos if p.id == e.id and p.tipo == "regular"), None)
            per = gb.periodos if gb else []
            promo_ok = bool(
                gb and gb.tipo_preco == "promocional" and gb.preco_final == e.preco_reconciliado
                and promo and any(p["inicio"] == promo.inicio and p["fim"] == promo.fim
                                  and p["preco"] == promo.preco for p in per)
            )  # fmt: skip
            add("preco_promocional", e, promo_ok, esperado=e.decisao_esperada,
                extraido_A_valor_nao_riscado=ga and ga.impresso, reconciliado_B=gb and gb.preco_final,
                tipo_B=gb and gb.tipo_preco, periodos_B=[_per(p) for p in per])  # fmt: skip
            if regular:
                antes = periodo_vigente(per, regular.inicio - timedelta(days=1)) if per else None
                depois = periodo_vigente(per, regular.inicio) if per else None
                ok = bool(
                    depois and depois["preco"] == regular.preco and depois["tipo"] == "regular"
                    and antes and antes["preco"] == e.preco_reconciliado
                )  # fmt: skip
                add("retorno_ao_preco_regular", e, ok,
                    esperado=f"{regular.preco} a partir de {_d(regular.inicio)}",
                    preco_no_ultimo_dia_da_promocao=antes and antes["preco"],
                    preco_no_primeiro_dia_regular=depois and depois["preco"])  # fmt: skip
        # 5. descontinuação programada
        if "DESCONTINUACAO_PROGRAMADA" in e.alertas:
            fim = e.vigencia_fim
            no_fim = periodo_vigente(gb.periodos, fim) if gb and fim else None
            depois = periodo_vigente(gb.periodos, fim + timedelta(days=1)) if gb and fim else None
            ok = bool(
                gb and gb.vigencia_fim == fim and no_fim and not depois
                and "DESCONTINUACAO_PROGRAMADA" in gb.codigos_de_alerta
                and gb.preco_final == e.preco_reconciliado
            )  # fmt: skip
            add("descontinuacao", e, ok, esperado=e.decisao_esperada,
                vigencia_fim_B=gb and _d(gb.vigencia_fim),
                aplicavel_no_ultimo_dia=bool(no_fim), aplicavel_no_dia_seguinte=bool(depois),
                alerta_emitido=bool(gb and "DESCONTINUACAO_PROGRAMADA" in gb.codigos_de_alerta))  # fmt: skip
        # 6/7. preços ausentes
        if e.tipo_preco in ("sob_consulta", "indisponivel"):
            cat = "precos_sob_consulta" if e.tipo_preco == "sob_consulta" else "variacoes_indisponiveis"
            ok = bool(
                gb and gb.tipo_preco == e.tipo_preco and gb.preco_final is None
                and ga and ga.classe == e.classe and ga.impresso is None
            )  # fmt: skip
            add(cat, e, ok, esperado=e.decisao_esperada, classe_A=ga and ga.classe,
                tipo_B=gb and gb.tipo_preco, preco_B=gb and gb.preco_final,
                alertas_B=_alertas(gb), status_apos_m4=gb and gb.status)  # fmt: skip
        # 10. preço sem centavos
        if _eh_sem_centavos(e):
            ok = bool(
                ga and gb and ga.impresso == e.preco_impresso and gb.impresso == e.preco_impresso
                and gb.preco_final == e.preco_reconciliado
            )  # fmt: skip
            add("preco_sem_centavos", e, ok, valor_impresso=e.valor_fonte, extraido_A=ga and ga.impresso,
                reconciliado_B=gb and gb.preco_final, alertas_B=_alertas(gb))  # fmt: skip
        # 9. página digitalizada
        if e.pagina in gabarito.paginas_digitalizadas:
            ok = bool(
                ga and gb and ga.impresso == e.preco_impresso and gb.preco_final == e.preco_reconciliado
                and gb.tipo_preco == e.tipo_preco
            )  # fmt: skip
            estados = sorted({ev["verificacao"] for ev in (gb.evidencias if gb else [])})
            add("pagina_digitalizada", e, ok, extraido_A=ga and ga.impresso,
                reconciliado_B=gb and gb.preco_final, estados_da_evidencia_B=estados,
                status_apos_m4=gb and gb.status)  # fmt: skip
    # 8. continuidade entre páginas / produto herdado
    for e, motivo in _continuidade(gabarito):
        ga, gb = _g(a, e), _g(b, e)
        ok = bool(ga and gb and normalizar(ga.produto) == normalizar(e.produto)
                  and normalizar(gb.produto) == normalizar(e.produto))  # fmt: skip
        for categoria in ("continuidade_de_produto", f"continuidade_{motivo}"):
            add(categoria, e, ok, produto_esperado=e.produto,
                produto_A=ga and ga.produto, produto_B=gb and gb.produto,
                herdado_do_contexto_segundo_o_modelo=ga and ga.produto_herdado)  # fmt: skip

    resumo = {
        cat: taxa(sum(c["correto"] for c in lista), len(lista)) for cat, lista in casos.items()
    }
    return {"resumo": resumo, "casos": casos, "data_de_referencia": _d(ref)}


def _per(p: dict[str, Any]) -> str:
    return f"{_d(p['inicio'])}..{_d(p['fim'])} {p['tipo']} {p['preco']}"


# --- matriz de exceções esperadas x detectadas -----------------------------------------------


def matriz_de_excecoes(gabarito: Gabarito, b: Resultado, casos: dict[str, Any]) -> dict[str, Any]:
    """Uma linha por exceção esperada, com o que o pipeline emitiu, e a lista dos alertas
    de atenção ou críticos emitidos fora das exceções esperadas."""
    linhas: list[dict[str, Any]] = []
    cobertos: set[tuple[str, str]] = set()
    veredito_por_categoria = {
        (cat, c["id"]): c["correto"] for cat, lista in casos["casos"].items() for c in lista
    }
    for e in gabarito.registros:
        g = _g(b, e)
        categorias = [cat for (cat, i) in veredito_por_categoria if i == e.id and not cat.startswith("continuidade_") and cat != "pagina_digitalizada"]
        if not categorias:
            continue
        emitidos_todos = [(c, sev) for c, sev in (g.alertas if g else [])]
        for cat in categorias:
            esperado_gab = ALERTA_POR_CATEGORIA.get(cat)
            equivalente = _equivalentes(esperado_gab)
            emitidos = [f"{c} ({sev})" for c, sev in emitidos_todos if sev != "informativo" or c in equivalente]
            linhas.append(
                {
                    "id": e.id, "pagina": e.pagina, "excecao": cat,
                    "alerta_esperado_no_gabarito": [esperado_gab] if esperado_gab else None,
                    "alerta_equivalente_do_pipeline": list(equivalente) or None,
                    "alertas_emitidos": emitidos,
                    "detectada": any(x in (g.codigos_de_alerta if g else set()) for x in equivalente) if equivalente else None,
                    # sinalizada: o pipeline pediu atenção (alerta de atenção ou crítico) no registro,
                    # mesmo sem aplicar a regra esperada; 'detectada' exige o alerta equivalente.
                    "sinalizada_para_revisao": any(
                        sev != "informativo" and c not in ALERTAS_GERAIS_DO_REGISTRO for c, sev in emitidos_todos
                    ),
                    "tratamento_correto": veredito_por_categoria[(cat, e.id)],
                    "status_final": g.status if g else None,
                    "decisao_esperada": e.decisao_esperada,
                }
            )  # fmt: skip
            cobertos.add((e.id, cat))
    ids_com_excecao = {e.id for e in gabarito.registros if any(i == e.id for (_, i) in veredito_por_categoria)}
    adicionais = []
    for p in b.pares:
        g = p.gerado
        if not g:
            continue
        esperados = {y for x in p.esperado.alertas for y in (_equivalentes(x) or (x,))}
        for c, s in g.alertas:
            if s != "informativo" and c not in esperados and c not in ALERTAS_GERAIS_DO_REGISTRO:
                adicionais.append(
                    {"id": p.esperado.id, "alerta": c, "severidade": s,
                     "registro_pertence_a_excecao_esperada": p.esperado.id in ids_com_excecao}
                )  # fmt: skip
    pendentes_sem_excecao = [
        p.esperado.id for p in b.pares
        if p.gerado and p.gerado.status == "pendente"
        and not any(i == p.esperado.id for (_, i) in veredito_por_categoria)
    ]  # fmt: skip
    return {
        "linhas": linhas,
        "excecoes_esperadas": len(linhas),
        "excecoes_com_alerta_esperado": sum(x["detectada"] is not None for x in linhas),
        "detectadas": taxa(
            sum(x["detectada"] is True for x in linhas), sum(x["detectada"] is not None for x in linhas)
        ),
        "sinalizadas_para_revisao": taxa(sum(x["sinalizada_para_revisao"] for x in linhas), len(linhas)),
        # falha silenciosa: tratamento incorreto sem nenhum alerta de atenção ou crítico no registro
        "falhas_silenciosas": [
            x["id"] for x in linhas if not x["tratamento_correto"] and not x["sinalizada_para_revisao"]
        ],
        "tratadas_corretamente": taxa(sum(x["tratamento_correto"] for x in linhas), len(linhas)),
        "alertas_de_atencao_ou_critico_alem_do_esperado": adicionais,
        "alertas_adicionais_em_registro_sem_excecao_esperada": [
            x for x in adicionais if not x["registro_pertence_a_excecao_esperada"]
        ],
        "pendentes_fora_de_qualquer_excecao_esperada": pendentes_sem_excecao,
        "nota": (
            "A classificação do que é exceção esperada vem do gabarito (alertas, tipo e origem do "
            "preço, valor sem centavos, página digitalizada). Alertas adicionais não são contados "
            "como erro de dado: são sinais a conferir."
        ),
    }
