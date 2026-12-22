"""Orquestra a avaliação das saídas armazenadas (M3 bruta e M4 reconciliada) contra o gabarito.

Lê somente o instantâneo congelado em `outputs/<hash>/m5/baseline/`; não chama API e não
reprocessa o documento.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evaluation import casos, condicoes, divergencias, indicadores, saidas
from evaluation import comparacao as cmp
from evaluation import gabarito as gab
from evaluation.bloqueio import tentar_aprovar_sem_fonte
from evaluation.registro import congelar_saidas, hashes_do_codigo


def _ler(caminho: Path) -> dict[str, Any] | None:
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else None


def avaliar_documento(
    pasta_m5: Path, caminho_gabarito: Path, caminho_custos: Path | None = None,
    tentar_bloqueio: bool = True, pasta_do_lote: Path | None = None, versao: str = "m5-politica-bloqueio-v1",
) -> dict[str, Any]:  # fmt: skip
    """Avalia a resposta bruta congelada e o lote da M4 de uma versão.

    `pasta_do_lote`: pasta `m4/` de uma versão reprocessada (por padrão, a do instantâneo congelado).
    A resposta bruta é sempre a do instantâneo: a versão reprocessada não chama o modelo.
    """
    base = pasta_m5 / "baseline"
    manifesto = congelar_saidas(pasta_m5.parent, base)
    resposta = saidas.carregar_json(next(base.glob("extracao_bruta_*.json")))
    pasta_m4 = pasta_do_lote or (base / "m4")
    lote = saidas.carregar_json(pasta_m4 / "lote_m4.json")
    metricas_m4 = saidas.carregar_json(pasta_m4 / "metricas_m4.json")
    g = gab.carregar(caminho_gabarito)

    gerados_a, gerados_b = saidas.da_resposta_bruta(resposta), saidas.do_lote_m4(lote)
    ra, rb = cmp.parear(g.registros, gerados_a), cmp.parear(g.registros, gerados_b)
    # Diagnóstico (nunca substitui os critérios principais): pareia sem exigir o mesmo campo da opção.
    ra_d, rb_d = cmp.parear(g.registros, gerados_a, True), cmp.parear(g.registros, gerados_b, True)
    ma, mb = cmp.avaliar(ra, g), cmp.avaliar(rb, g)
    ma["evidencias"], mb["evidencias"] = cmp.avaliar_evidencias(ra), cmp.avaliar_evidencias(rb)
    ma["alertas"], mb["alertas"] = cmp.contagem_de_alertas(gerados_a), cmp.contagem_de_alertas(gerados_b)

    # Tentativa de aprovar sem fonte, em memória, com o código atual (nada é gravado).
    bloqueio_depois: dict[str, Any] | None = None
    if tentar_bloqueio:
        suspeitos = [p for p in rb_d.pares if p.gerado and p.esperado.revisao_obrigatoria]
        bloqueio_depois = {
            "codigo_avaliado": f"código atual ({versao})",
            "codigo_combinado_sha256": hashes_do_codigo()["_combinado"],
            "tentativas_sem_fonte": [tentar_aprovar_sem_fonte(lote, p.gerado.ref) for p in suspeitos],
        }
    bloqueio_antes = _ler(pasta_m5 / "bloqueio_m4-aprovada.json")
    por_id = {
        p.esperado.id: next((t for t in (bloqueio_depois or {}).get("tentativas_sem_fonte", []) if t["id"] == p.gerado.ref), {})
        for p in rb.pares if p.gerado
    }  # fmt: skip
    por_id = {k: v for k, v in por_id.items() if v}

    por_id_d = {
        p.esperado.id: next((t for t in (bloqueio_depois or {}).get("tentativas_sem_fonte", []) if t["id"] == p.gerado.ref), {})
        for p in rb_d.pares if p.gerado
    }  # fmt: skip
    por_id_d = {k: v for k, v in por_id_d.items() if v}

    c = casos.avaliar_casos(g, ra, rb, por_id)
    vig = casos.avaliar_vigencias(g, rb)
    matriz = casos.matriz_de_excecoes(g, rb, c)
    cond = condicoes.avaliar_condicoes(g, lote)
    custos = indicadores.ler_custos(caminho_custos) if caminho_custos else []
    ind = indicadores.indicadores_operacionais(resposta, lote, metricas_m4, custos, len(gerados_b))
    divs = divergencias.construir(
        g, ra, rb, ma["veredito_por_campo"], mb["veredito_por_campo"], c, vig, cond, bloqueio_antes, bloqueio_depois,
        mb["convencao_origem_sem_preco"],
    )  # fmt: skip

    # A isolada contra o preço reconciliado: o que seria publicado sem a M4 (só informativo).
    a_contra_reconciliado = cmp.taxa(
        sum(1 for p in ra.pares if p.esperado.preco_reconciliado is not None and p.gerado
            and p.gerado.impresso == p.esperado.preco_reconciliado),
        sum(1 for p in ra.pares if p.esperado.preco_reconciliado is not None),
    )  # fmt: skip
    transicoes = _transicoes(ma, mb)
    diagnostico = _diagnostico(g, ra_d, rb_d, por_id_d)
    classificacao = _classificacao(rb_d)

    resultados = {
        "gerado_em": datetime.now(UTC).isoformat(),
        "versao_do_pipeline": versao,
        "estado_do_gabarito": {
            "sha256": g.sha256,
            "declaracao": gab.ESTADO_DA_CONFERENCIA,
            "metadados": {k: g.metadados.get(k) for k in ("schema_version", "descricao", "criterio_contagem", "premissas")},
            "autoverificacao": {"problemas": g.problemas, "contagens_calculadas": gab.contagens_calculadas(g),
                                "contagens_declaradas": g.contagens},
        },
        "instantaneo": manifesto,
        "criterios": {
            "pareamento": "chave exata (código, acabamento, grade/tecido), normalizada (caixa, espaços, '×'='x'); "
            "segunda passagem tolerante a marca de nota ao fim do texto (*, †, ¹); extras e ausentes são o que sobra",
            "preco_esperado_etapa_A": "preco_impresso_centavos (valor impresso não riscado)",
            "preco_esperado_etapa_B": f"preco_reconciliado_centavos na data de referência {c['data_de_referencia']}",
            "data_de_referencia_do_lote": lote.get("data_referencia"),
            "origem_do_preco": "só avaliada quando há preço esperado (ver divergências: convenção)",
            "definicoes_ajustadas_depois_dos_primeiros_resultados": [
                "chave de pareamento inclui acabamento e grade (a primeira versão usava só a opção e colidia em registros com os dois)",
                "pareamento tolerante a marca de nota e métricas estritas e tolerantes reportadas lado a lado",
                "origem do preço fora do cálculo nos registros sem preço (convenção null x 'explicito')",
            ],
        },
        "etapa_A_m3_bruta": {k: v for k, v in ma.items() if k != "veredito_por_campo"},
        "etapa_B_m4_reconciliada": {k: v for k, v in mb.items() if k != "veredito_por_campo"},
        "comparacao_m3_m4": {
            "observacao": "A é avaliada contra o preço impresso e B contra o preço reconciliado; ver critérios.",
            "etapa_A_contra_preco_reconciliado": a_contra_reconciliado,
            "transicoes_por_registro": transicoes,
        },
        "diagnostico_atribuicao_da_opcao": diagnostico,
        "classificacao_da_variacao": classificacao,
        "casos_criticos": c,
        "matriz_de_excecoes": matriz,
        "vigencias": vig,
        "condicoes_comerciais": cond,
        "bloqueio_de_aprovacao": {"antes_m4_aprovada": bloqueio_antes, "depois_politica_m5": bloqueio_depois},
        "indicadores_operacionais": ind,
        "divergencias": divs,
        "_veredito": {"A": ma["veredito_por_campo"], "B": mb["veredito_por_campo"]},
        "_registros": _tabela_de_registros(ra, rb),
    }
    return resultados


def _diagnostico(
    g: gab.Gabarito, ra: cmp.Resultado, rb: cmp.Resultado, bloqueio: dict[str, dict[str, Any]]
) -> dict[str, Any]:  # fmt: skip
    """Pareamento diagnóstico: a combinação foi lida, mas a opção está no campo errado?

    Só informa quando há registro pareado pela terceira passagem; aí mostra o que muda quando a
    atribuição da opção a acabamento/grade é deixada de lado. Não é um critério de aceitação.
    """
    ma, mb = cmp.avaliar(ra, g), cmp.avaliar(rb, g)
    casos_d = casos.avaliar_casos(g, ra, rb, bloqueio)
    matriz_d = casos.matriz_de_excecoes(g, rb, casos_d)
    so_diag = {"A": ma["pareados_so_com_opcao_em_outro_campo"], "B": mb["pareados_so_com_opcao_em_outro_campo"]}
    aplicavel = bool(so_diag["A"] or so_diag["B"])

    def resumo(m: dict[str, Any], r: cmp.Resultado) -> dict[str, Any]:
        achados = sum(p.gerado is not None for p in r.pares)
        return {
            "cobertura_diagnostica": cmp.taxa(achados, m["esperados"]),
            "precisao_diagnostica": cmp.taxa(achados, m["gerados"]),
            "acuracia_precos_numericos": m["acuracia_precos_numericos"],
            "acuracia_registro_completo_criterio_original": m["acuracia_registro_completo"],
            "acuracia_registro_completo_exceto_acabamento_e_grade": _completo_sem(r, m, ("acabamento", "grade_tecido")),
            "campos_com_divergencia_entre_os_pareados": {
                k: v["entre_encontrados"] for k, v in m["acuracia_por_campo"].items()
                if v["entre_encontrados"]["numerador"] != v["entre_encontrados"]["denominador"]
            },
            "ausentes": [x["id"] for x in m["ausentes"]], "extras": [x["ref"] for x in m["extras"]],
        }

    return {
        "aplicavel": aplicavel,
        "registros_pareados_so_na_passagem_diagnostica": so_diag,
        "A": resumo(ma, ra), "B": resumo(mb, rb),
        "casos_criticos": casos_d["resumo"] if aplicavel else None,
        "matriz_de_excecoes": (
            {k: matriz_d[k] for k in ("excecoes_esperadas", "excecoes_com_alerta_esperado", "detectadas",
                                      "sinalizadas_para_revisao", "tratadas_corretamente", "falhas_silenciosas", "linhas")}
            if aplicavel else None
        ),
        "aviso": (
            "Diagnóstico pós-resultado: separa 'a combinação (código + texto da opção) foi lida' de 'a opção foi "
            "classificada no campo certo'. Não substitui a cobertura e a precisão do critério principal, que "
            "exige o mesmo campo, e não é usado para declarar sucesso."
        ),
    }


def _classificacao(rb_d: cmp.Resultado) -> dict[str, Any]:
    """Ambiguidade de tipo do atributo (v3): o pipeline sinalizou a opção que está em campo diferente do gabarito?

    Usa o pareamento diagnóstico (código + texto da opção). 'Campo diferente' = a opção foi lida, mas
    está em `acabamento` ou `grade_tecido` de modo diferente do gabarito. A sinalização é a verificação
    correta quando o documento não rotula o atributo: o sistema não deve acertar por palpite.
    """
    pares = [p for p in rb_d.pares if p.gerado is not None]
    if not any(p.gerado.tem_classificacao_da_variacao for p in pares):
        return {"disponivel": False}
    diferentes = [p for p in pares if p.tipo == "opcao_em_outro_campo"]
    iguais = [p for p in pares if p.tipo != "opcao_em_outro_campo"]
    sinalizado = lambda p: p.gerado.classificacao_ambigua  # noqa: E731
    return {
        "disponivel": True,
        "campo_diferente_do_gabarito_e_sinalizado": cmp.taxa(sum(sinalizado(p) for p in diferentes), len(diferentes)),
        "campo_diferente_do_gabarito_sem_sinalizacao": [p.esperado.id for p in diferentes if not sinalizado(p)],
        "campo_igual_ao_gabarito_mas_sinalizado_ambiguo": cmp.taxa(sum(sinalizado(p) for p in iguais), len(iguais)),
        "registros_sinalizados_ambiguos": cmp.taxa(sum(sinalizado(p) for p in pares), len(pares)),
        "ids_sinalizados_com_campo_igual_ao_gabarito": [p.esperado.id for p in iguais if sinalizado(p)],
        "nota": "Campo igual ao gabarito e sinalizado = o documento não rotula o atributo e a pessoa precisa "
        "confirmar; é custo de revisão, não erro de extração. Não é medida de acurácia.",
    }


def _completo_sem(r: cmp.Resultado, m: dict[str, Any], ignorar: tuple[str, ...]) -> dict[str, Any]:
    veredito = cmp.comparar_campos(r)
    nomes = [n for n in m["registro_completo_criterio"] if n not in ignorar]
    certos = sum(
        p.gerado is not None and all(v["ok"] for v in veredito[p.esperado.id] if v["campo"] in nomes)
        for p in r.pares
    )
    return cmp.taxa(certos, m["esperados"])


def _transicoes(ma: dict[str, Any], mb: dict[str, Any]) -> dict[str, Any]:
    a_ruim, b_ruim = set(ma["ids_com_divergencia"]) | {x["id"] for x in ma["ausentes"]}, set(mb["ids_com_divergencia"]) | {x["id"] for x in mb["ausentes"]}
    return {
        "corretos_em_A_e_B": ma["esperados"] - len(a_ruim | b_ruim),
        "melhorou_de_A_para_B": sorted(a_ruim - b_ruim),
        "piorou_de_A_para_B": sorted(b_ruim - a_ruim),
        "divergentes_nas_duas": sorted(a_ruim & b_ruim),
        "nota": "Registro 'correto' = todos os campos do critério de registro completo da etapa; "
        "os critérios de A e B diferem (B inclui preço reconciliado, tipo, origem e vigência).",
    }


def _tabela_de_registros(ra: cmp.Resultado, rb: cmp.Resultado) -> list[dict[str, Any]]:
    linhas = []
    por_b = {p.esperado.id: p for p in rb.pares}
    for p in ra.pares:
        e, ga, gb = p.esperado, p.gerado, por_b[p.esperado.id].gerado
        linhas.append(
            {
                "id": e.id, "pagina": e.pagina, "produto": e.produto, "tipo_esperado": e.tipo_preco,
                "impresso_esperado": e.preco_impresso, "reconciliado_esperado": e.preco_reconciliado,
                "impresso_M3": ga and ga.impresso, "classe_M3": ga and ga.classe,
                "preco_M4": gb and gb.preco_final, "tipo_M4": gb and gb.tipo_preco,
                "status_M4": gb and gb.status,
                "alertas_M4": ", ".join(f"{c}({s})" for c, s in (gb.alertas if gb else []) if s != "informativo"),
                "pareamento_M3": p.tipo, "pareamento_M4": por_b[p.esperado.id].tipo,
            }
        )  # fmt: skip
    return linhas


def gravar_json(resultados: dict[str, Any], destino: Path) -> None:
    publico = {k: v for k, v in resultados.items() if not k.startswith("_")}
    destino.write_text(json.dumps(publico, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
