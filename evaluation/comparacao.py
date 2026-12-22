"""Pareamento e métricas, com numerador e denominador em toda taxa.

Critério de pareamento: chave exata (código normalizado, opção normalizada), onde a opção é a
grade/tecido ou o acabamento. Não há pareamento aproximado: o que não casa é "ausente" ou
"extra". Contar 104 itens não prova que as 104 combinações certas foram identificadas; por isso
cobertura e precisão vêm do pareamento por chave, e a igualdade das contagens é só informada.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable

from evaluation.gabarito import Esperado, Gabarito, normalizar
from evaluation.saidas import Gerado

Comparador = Callable[[Esperado, Gerado], tuple[bool, object, object]]


def taxa(numerador: int, denominador: int) -> dict[str, Any]:
    return {
        "numerador": numerador,
        "denominador": denominador,
        "taxa": round(numerador / denominador, 4) if denominador else None,
    }


@dataclass
class Pareamento:
    esperado: Esperado
    gerado: Gerado | None = None
    duplicados: list[Gerado] = field(default_factory=list)
    # "exato" | "tolerante" (ignora marca de nota) | "opcao_em_outro_campo" (só no diagnóstico) | None (ausente)
    tipo: str | None = None


@dataclass
class Resultado:
    etapa: str
    pares: list[Pareamento]
    extras: list[Gerado]
    total_gerado: int


def parear(
    esperados: list[Esperado], gerados: list[Gerado], diagnostico: bool = False
) -> Resultado:
    """Pareamento em duas passagens: chave exata e, para o que sobrou, chave tolerante.

    Com `diagnostico=True` há uma terceira passagem, só para entender uma falha: pareia pelo código
    e pelo texto da opção, sem exigir que ela esteja no mesmo campo (acabamento ou grade). Esse
    resultado nunca substitui a cobertura e a precisão dos critérios principais.
    """
    por_chave: dict[tuple[str, str, str], list[Gerado]] = defaultdict(list)
    for g in gerados:
        por_chave[g.chave].append(g)
    pares = []
    usados_ids: set[int] = set()
    for e in esperados:
        achados = por_chave.get(e.chave, [])
        if achados:
            pares.append(Pareamento(e, achados[0], achados[1:], "exato"))
            usados_ids.update(id(a) for a in achados)
        else:
            pares.append(Pareamento(e))
    sobras = [g for g in gerados if id(g) not in usados_ids]
    por_tolerante: dict[tuple[str, str, str], list[Gerado]] = defaultdict(list)
    for g in sobras:
        por_tolerante[g.chave_tolerante].append(g)
    for p in pares:
        if p.gerado is None:
            achados = por_tolerante.get(p.esperado.chave_tolerante, [])
            if achados:
                p.gerado, p.duplicados, p.tipo = achados[0], achados[1:], "tolerante"
                usados_ids.update(id(a) for a in achados)
    if diagnostico:
        restantes = [g for g in gerados if id(g) not in usados_ids]
        por_opcao: dict[tuple[str, str], list[Gerado]] = defaultdict(list)
        for g in restantes:
            por_opcao[g.chave_opcao].append(g)
        for p in pares:
            if p.gerado is None:
                achados = por_opcao.get(p.esperado.chave_opcao, [])
                if achados:
                    p.gerado, p.duplicados, p.tipo = achados[0], achados[1:], "opcao_em_outro_campo"
                    usados_ids.update(id(a) for a in achados)
    extras = [g for g in gerados if id(g) not in usados_ids]
    return Resultado(gerados[0].etapa if gerados else "?", pares, extras, len(gerados))


# --- comparadores de campo -------------------------------------------------------------------


def _texto(campo: str) -> Comparador:
    def comparar(e: Esperado, g: Gerado) -> tuple[bool, object, object]:
        ev, gv = getattr(e, campo), getattr(g, campo)
        return normalizar(ev) == normalizar(gv), ev, gv

    return comparar


def _pagina(e: Esperado, g: Gerado) -> tuple[bool, object, object]:
    return e.pagina in g.paginas, e.pagina, list(g.paginas)


def _impresso(e: Esperado, g: Gerado) -> tuple[bool, object, object]:
    return e.preco_impresso == g.impresso, e.preco_impresso, g.impresso


def _classe(e: Esperado, g: Gerado) -> tuple[bool, object, object]:
    return e.classe == g.classe, e.classe, g.classe


def _reconciliado(e: Esperado, g: Gerado) -> tuple[bool, object, object]:
    return e.preco_reconciliado == g.preco_final, e.preco_reconciliado, g.preco_final


def _tipo(e: Esperado, g: Gerado) -> tuple[bool, object, object]:
    return e.tipo_preco == g.tipo_preco, e.tipo_preco, g.tipo_preco


def _origem(e: Esperado, g: Gerado) -> tuple[bool, object, object]:
    """Origem do preço só é avaliada quando há preço esperado.

    Sem preço, o pipeline grava null por desenho (ausência é null) e o gabarito grava
    'explicito' (o status foi impresso). Essa diferença de convenção é listada em
    `convencao_origem_sem_preco` e não entra na acurácia do campo.
    """
    if e.preco_reconciliado is None and g.origem_preco is None:
        return True, e.origem_preco, g.origem_preco
    return e.origem_preco == g.origem_preco, e.origem_preco, g.origem_preco


def _vig(campo: str) -> Comparador:
    campo_esperado = campo.replace("_corrente", "")

    def comparar(e: Esperado, g: Gerado) -> tuple[bool, object, object]:
        ev, gv = getattr(e, campo_esperado), getattr(g, campo)
        return ev == gv, ev and ev.isoformat(), gv and gv.isoformat()

    return comparar


CAMPOS_TEXTO = ("produto", "configuracao", "medidas_cm", "acabamento", "grade_tecido")

CAMPOS_ETAPA_A: dict[str, Comparador] = {
    **{c: _texto(c) for c in CAMPOS_TEXTO},
    "pagina_origem": _pagina,
    "preco_impresso": _impresso,
    "classe_do_valor": _classe,
}
CAMPOS_ETAPA_B: dict[str, Comparador] = {
    **{c: _texto(c) for c in CAMPOS_TEXTO},
    "pagina_origem": _pagina,
    "preco_impresso": _impresso,
    "preco_reconciliado": _reconciliado,
    "tipo_preco": _tipo,
    "origem_preco": _origem,
    "vigencia_inicio": _vig("vigencia_inicio"),
    "vigencia_fim": _vig("vigencia_fim"),
    # Refinamento definido depois dos primeiros resultados: o gabarito grava, em cada registro, a
    # vigência do período em vigor na data de referência (não o intervalo de todos os períodos).
    "vigencia_corrente_inicio": _vig("vigencia_corrente_inicio"),
    "vigencia_corrente_fim": _vig("vigencia_corrente_fim"),
}
# Critério original (primeira avaliação) e critério refinado de "registro completo", na etapa B.
_REFINADOS = ("vigencia_corrente_inicio", "vigencia_corrente_fim")
_SUBSTITUIDOS = ("vigencia_inicio", "vigencia_fim")


def campos_do_criterio(etapa: str, refinado: bool) -> list[str]:
    nomes = list(campos_da_etapa(etapa))
    if etapa == "A":
        return nomes
    return [n for n in nomes if n not in (_SUBSTITUIDOS if refinado else _REFINADOS)]


def campos_da_etapa(etapa: str) -> dict[str, Comparador]:
    return CAMPOS_ETAPA_A if etapa == "A" else CAMPOS_ETAPA_B


def valor_final_esperado(etapa: str, e: Esperado) -> int | None:
    return e.preco_impresso if etapa == "A" else e.preco_reconciliado


def valor_final_gerado(etapa: str, g: Gerado) -> int | None:
    return g.impresso if etapa == "A" else g.preco_final


# --- avaliação -------------------------------------------------------------------------------


def comparar_campos(resultado: Resultado) -> dict[str, list[dict[str, Any]]]:
    """Para cada par encontrado, o veredito de cada campo. Chave: id do esperado."""
    campos = campos_da_etapa(resultado.etapa)
    veredito: dict[str, list[dict[str, Any]]] = {}
    for p in resultado.pares:
        if p.gerado is None:
            continue
        veredito[p.esperado.id] = [
            {"campo": nome, "ok": ok, "esperado": ev, "extraido": gv}
            for nome, f in campos.items()
            for ok, ev, gv in [f(p.esperado, p.gerado)]
        ]
    return veredito


def avaliar(resultado: Resultado, gabarito: Gabarito) -> dict[str, Any]:
    etapa = resultado.etapa
    esperados = [p.esperado for p in resultado.pares]
    encontrados = [p for p in resultado.pares if p.gerado is not None]
    exatos = [p for p in resultado.pares if p.tipo == "exato"]
    ausentes = [p.esperado for p in resultado.pares if p.gerado is None]
    veredito = comparar_campos(resultado)
    nomes = campos_do_criterio(etapa, refinado=False)
    nomes_refinados = campos_do_criterio(etapa, refinado=True)
    todos_os_campos = list(campos_da_etapa(etapa))

    campos = {}
    for nome in todos_os_campos:
        certos = sum(
            next(v["ok"] for v in veredito[p.esperado.id] if v["campo"] == nome) for p in encontrados
        )
        campos[nome] = {
            "entre_encontrados": taxa(certos, len(encontrados)),
            "sobre_esperados_ausente_conta_erro": taxa(certos, len(esperados)),
        }

    def completo(p: Pareamento) -> bool:
        return p.gerado is not None and all(
            v["ok"] for v in veredito[p.esperado.id] if v["campo"] in nomes
        )

    def completo_refinado(p: Pareamento) -> bool:
        return p.gerado is not None and all(
            v["ok"] for v in veredito[p.esperado.id] if v["campo"] in nomes_refinados
        )

    def completo_sem_fim_de_vigencia(p: Pareamento) -> bool:
        return p.gerado is not None and all(
            v["ok"] for v in veredito[p.esperado.id]
            if v["campo"] in nomes_refinados and not v["campo"].endswith("_fim")
        )  # fmt: skip

    completos = [p for p in resultado.pares if completo(p)]
    completos_sem_fim = [p for p in resultado.pares if completo_sem_fim_de_vigencia(p)]
    completos_refinados = [p for p in resultado.pares if completo_refinado(p)]

    # preços numéricos: o preço esperado nesta etapa é o impresso (A) ou o reconciliado (B)
    numericos = [p for p in resultado.pares if valor_final_esperado(etapa, p.esperado) is not None]
    precos_certos = [
        p for p in numericos
        if p.gerado is not None
        and valor_final_gerado(etapa, p.gerado) == valor_final_esperado(etapa, p.esperado)
    ]  # fmt: skip

    # valores ausentes (traço, sob consulta): classificação correta e preço nulo
    sem_preco = [p for p in resultado.pares if p.esperado.classe != "numerico"]
    sem_preco_certos = [
        p for p in sem_preco
        if p.gerado is not None
        and p.gerado.classe == p.esperado.classe
        and valor_final_gerado(etapa, p.gerado) is None
        and (etapa == "A" or p.gerado.tipo_preco == p.esperado.tipo_preco)
    ]  # fmt: skip

    # preço atribuído onde se espera nulo, preço zero e preço em registro extra
    inventados = [
        {"id": p.esperado.id, "esperado_nulo": p.esperado.classe,
         "valor": valor_final_gerado(etapa, p.gerado)}
        for p in sem_preco
        if p.gerado is not None and valor_final_gerado(etapa, p.gerado) is not None
    ]  # fmt: skip
    zeros = [g.ref for g in _todos_gerados(resultado) if valor_final_gerado(etapa, g) == 0]
    extras_com_preco = [g.ref for g in resultado.extras if valor_final_gerado(etapa, g) is not None]

    duplicados = [
        {"id": p.esperado.id, "copias_extras": len(p.duplicados),
         "refs": [d.ref for d in p.duplicados],
         "mesmo_valor": all(d.impresso == p.gerado.impresso for d in p.duplicados)}
        for p in resultado.pares
        if p.duplicados and p.gerado
    ]  # fmt: skip

    return {
        "etapa": etapa,
        "esperados": len(esperados),
        "gerados": resultado.total_gerado,
        "contagem_igual_a_esperada": resultado.total_gerado == len(esperados),
        "cobertura": taxa(len(exatos), len(esperados)),
        "precisao_de_identificacao": taxa(len(exatos), resultado.total_gerado),
        "cobertura_tolerando_marca_de_nota": taxa(len(encontrados), len(esperados)),
        "precisao_tolerando_marca_de_nota": taxa(
            len(encontrados), resultado.total_gerado
        ),
        "pareados_so_com_tolerancia": [
            p.esperado.id for p in encontrados if p.tipo == "tolerante"
        ],
        # Quem fica sem par em cada critério (não pareados em ambos = os ausentes do critério tolerante).
        "nao_pareados_criterio_estrito": {
            "esperados": [p.esperado.id for p in resultado.pares if p.tipo != "exato"],
            "gerados": [
                *(p.gerado.ref for p in resultado.pares if p.tipo in ("tolerante", "opcao_em_outro_campo")),
                *(g.ref for g in resultado.extras),
            ],
        },
        "nao_pareados_criterio_tolerante": {
            "esperados": [p.esperado.id for p in resultado.pares if p.gerado is None],
            "gerados": [g.ref for g in resultado.extras],
        },
        "nao_pareados_em_ambos_os_criterios": [p.esperado.id for p in resultado.pares if p.gerado is None],
        "ausentes": [{"id": e.id, "pagina": e.pagina} for e in ausentes],
        "extras": [
            {"ref": g.ref, "codigo": g.codigo, "opcao": g.opcao, "pagina": g.pagina}
            for g in resultado.extras
        ],
        "duplicados": duplicados,
        "convencao_origem_sem_preco": [
            p.esperado.id for p in encontrados
            if p.esperado.preco_reconciliado is None and p.gerado.origem_preco is None
            and etapa == "B"
        ],
        "acuracia_por_campo": campos,
        "acuracia_precos_numericos": taxa(len(precos_certos), len(numericos)),
        "acuracia_registro_completo": taxa(len(completos), len(esperados)),
        "registro_completo_criterio": nomes,
        "acuracia_registro_completo_criterio_refinado": taxa(len(completos_refinados), len(esperados)),
        "registro_completo_criterio_refinado": nomes_refinados,
        "diagnostico_registro_completo_refinado_sem_fim_de_vigencia": taxa(len(completos_sem_fim), len(esperados)),
        "classificacao_de_valores_ausentes": taxa(len(sem_preco_certos), len(sem_preco)),
        "preco_inventado": {
            "preco_onde_se_espera_nulo": inventados,
            "precos_zero": zeros,
            "registros_extras_com_preco": extras_com_preco,
        },
        "por_pagina": _por_pagina(resultado, completo, precos_certos, gabarito),
        "ids_com_divergencia": [
            p.esperado.id for p in encontrados if not completo(p)
        ],
        "ids_com_divergencia_criterio_refinado": [
            p.esperado.id for p in encontrados if not completo_refinado(p)
        ],
        "pareados_so_com_opcao_em_outro_campo": [
            p.esperado.id for p in encontrados if p.tipo == "opcao_em_outro_campo"
        ],
        "veredito_por_campo": veredito,
    }


def _todos_gerados(resultado: Resultado) -> list[Gerado]:
    todos = [p.gerado for p in resultado.pares if p.gerado]
    for p in resultado.pares:
        todos.extend(p.duplicados)
    return todos + resultado.extras


def _por_pagina(
    resultado: Resultado, completo: Callable[[Pareamento], bool],
    precos_certos: list[Pareamento], gabarito: Gabarito,
) -> dict[str, Any]:  # fmt: skip
    etapa = resultado.etapa
    certos_ids = {p.esperado.id for p in precos_certos}
    paginas = sorted({p.esperado.pagina for p in resultado.pares})
    saida: dict[str, Any] = {}
    for pg in paginas:
        pares = [p for p in resultado.pares if p.esperado.pagina == pg]
        numericos = [p for p in pares if valor_final_esperado(etapa, p.esperado) is not None]
        gerados_na_pagina = sum(
            1 for g in _todos_gerados(resultado) if g.pagina == pg
        )
        saida[str(pg)] = {
            "digitalizada": pg in gabarito.paginas_digitalizadas,
            "esperados": len(pares),
            "gerados_na_pagina": gerados_na_pagina,
            "cobertura": taxa(sum(p.gerado is not None for p in pares), len(pares)),
            "precos_numericos": taxa(
                sum(p.esperado.id in certos_ids for p in numericos), len(numericos)
            ),
            "registro_completo": taxa(sum(completo(p) for p in pares), len(pares)),
        }
    return saida


# --- evidência -------------------------------------------------------------------------------


def avaliar_evidencias(resultado: Resultado) -> dict[str, Any]:
    """Preços numéricos sem evidência, por nível de verificação, e página da evidência."""
    etapa = resultado.etapa
    com_preco = [
        p for p in resultado.pares
        if p.gerado is not None and valor_final_gerado(etapa, p.gerado) is not None
    ]  # fmt: skip
    sem_nenhuma, so_indicada, verificada, visual, confirmada = [], [], [], [], []
    pagina_ok = 0
    for p in com_preco:
        g = p.gerado
        valor = [e for e in g.evidencias if e.get("papel") in (None, "valor")] or g.evidencias
        estados = {e.get("verificacao") for e in valor}
        if not g.evidencias:
            sem_nenhuma.append(p.esperado.id)
        elif "confirmada_por_pessoa" in estados:
            confirmada.append(p.esperado.id)
        elif "verificada_automaticamente" in estados:
            verificada.append(p.esperado.id)
        elif "conferencia_visual_necessaria" in estados:
            visual.append(p.esperado.id)
        else:
            so_indicada.append(p.esperado.id)
        paginas_ev = {e.get("pagina") for e in g.evidencias}
        if p.esperado.pagina in paginas_ev:
            pagina_ok += 1
    n = len(com_preco)
    return {
        "precos_numericos_extraidos": n,
        "sem_nenhuma_evidencia": taxa(len(sem_nenhuma), n) | {"ids": sem_nenhuma},
        "apenas_indicada_pela_ia": taxa(len(so_indicada), n),
        "verificada_automaticamente": taxa(len(verificada), n),
        "conferencia_visual_necessaria": taxa(len(visual), n) | {"ids": visual},
        "confirmada_por_pessoa": taxa(len(confirmada), n),
        "evidencia_cita_a_pagina_esperada": taxa(pagina_ok, n),
        "observacao": (
            "Evidência verificada automaticamente prova que trecho, valor e coluna conferem no "
            "texto do PDF; não prova que o registro está correto. Na etapa A não há verificação."
        ),
    }


def contagem_de_alertas(gerados: list[Gerado]) -> dict[str, Any]:
    por_codigo: Counter[str] = Counter()
    por_severidade: Counter[str] = Counter()
    for g in gerados:
        for codigo, sev in g.alertas:
            por_codigo[f"{codigo}:{sev}"] += 1
            por_severidade[sev] += 1
    return {"por_codigo_e_severidade": dict(por_codigo), "por_severidade": dict(por_severidade)}
