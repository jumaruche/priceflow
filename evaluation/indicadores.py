"""Indicadores operacionais, só com o que foi medido nas execuções armazenadas.

Tempo humano anterior da empresa NÃO é conhecido e não é estimado aqui: ver
`docs/plano_experimentos_m5.md` para a metodologia de medição.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from evaluation.comparacao import taxa


def _dec(v: object) -> Decimal:
    return Decimal(str(v))


def ler_custos(caminho: Path) -> list[dict[str, Any]]:
    if not caminho.exists():
        return []
    return [json.loads(linha) for linha in caminho.read_text(encoding="utf-8").splitlines() if linha.strip()]


def indicadores_operacionais(
    resposta_bruta: dict[str, Any], lote: dict[str, Any], metricas_m4: dict[str, Any],
    custos: list[dict[str, Any]], total_registros_extraidos: int,
) -> dict[str, Any]:  # fmt: skip
    chamadas = resposta_bruta.get("chamadas", [])
    api_s = sum(_dec(c["duracao_s"]) for c in chamadas)
    tokens_in = sum(c["tokens_entrada"] for c in chamadas)
    tokens_out = sum(c["tokens_saida"] for c in chamadas)
    tentativas = sum(c.get("tentativas_de_validacao", 1) for c in chamadas)
    custo_extracao = sum((_dec(c["custo_usd"]) for c in chamadas), Decimal(0))
    # Entradas de custos.jsonl que correspondem às chamadas deste documento (não há id de documento
    # no registro: o par de contagens de tokens identifica a chamada).
    assinaturas = {(c["tokens_entrada"], c["tokens_saida"]) for c in chamadas}
    custo_registrado = sum(
        (
            _dec(c["custo_usd"])
            for c in custos
            if c.get("finalidade") == "extracao" and not c.get("erro")
            and (c.get("tokens_entrada"), c.get("tokens_saida")) in assinaturas
        ),
        Decimal(0),
    )
    gasto_total = sum((_dec(c["custo_usd"]) for c in custos if c.get("custo_usd") is not None), Decimal(0))
    custo_desenvolvimento = sum(
        (_dec(c["custo_usd"]) for c in custos if c.get("finalidade") != "extracao"), Decimal(0)
    )
    n = total_registros_extraidos
    registros = lote["registros"]
    paginas = len(lote.get("paginas", [])) or None
    pendentes = [r for r in registros if r["status_validacao"] == "pendente"]
    com_alerta_relevante = [
        r for r in registros if any(a["severidade"] in ("atencao", "critica") for a in r["motivo_alerta"])
    ]
    evidencias = [e for r in registros for e in r["evidencias"]]
    verificadas = [e for e in evidencias if e["verificacao"] in ("verificada_automaticamente", "confirmada_por_pessoa")]
    com_valor_verificado = [
        r for r in registros
        if any(e["papel"] == "valor" and e["verificacao"] in ("verificada_automaticamente", "confirmada_por_pessoa") for e in r["evidencias"])
    ]  # fmt: skip
    tempos = metricas_m4.get("tempo_local_s", {})
    local = _dec(tempos.get("total_local_s", 0))
    return {
        "execucao_avaliada": {
            "chamadas_pagas": len(chamadas),
            "tentativas_de_validacao": tentativas,
            "observacao": "Uma execução única da estratégia 'documento'; sem repetições, sem variância medida.",
        },
        "latencia": {
            "extracao_pela_api_s": float(api_s),
            "pos_processamento_local_m4_s": float(local),
            "etapas_locais_m4_s": tempos,
            "leitura_do_pdf_s": metricas_m4.get("ingestao_do_pdf_s"),
            "comando_m4_completo_s": metricas_m4.get("tempo_total_s"),
            "total_estimado_de_ponta_a_ponta_s": float(api_s + local + _dec(metricas_m4.get("ingestao_do_pdf_s") or 0)),
            "fracao_da_latencia_na_api": float(api_s / (api_s + local)) if (api_s + local) else None,
            "por_pagina_s": float(api_s / paginas) if paginas else None,
            "latencia_de_pos_processamento_da_m3": "não medida na execução original (a resposta foi "
            "reutilizada do disco; o valor registrado em metricas.json é de uma releitura)",
        },
        "tokens": {"entrada": tokens_in, "saida": tokens_out},
        "custo_usd": {
            "por_documento_extracao": str(custo_extracao),
            "conferido_com_custos_jsonl": str(custo_registrado),
            "por_registro_extraido": str((custo_extracao / n).quantize(Decimal("0.000001"))) if n else None,
            "chamadas_adicionais_da_m4": 0,
            "gasto_de_desenvolvimento_fora_do_documento": str(custo_desenvolvimento),
            "gasto_acumulado_no_projeto": str(gasto_total),
            "observacao": "Custo calculado pelo pipeline a partir dos tokens informados pelo provedor e da "
            "tabela de preços do projeto; não foi conferido na fatura do provedor.",
        },
        "revisao": {
            "registros_pendentes": taxa(len(pendentes), len(registros)),
            "registros_com_alerta_de_atencao_ou_critico": taxa(len(com_alerta_relevante), len(registros)),
            "evidencias_verificadas": taxa(len(verificadas), len(evidencias)),
            "registros_com_evidencia_de_valor_verificada": taxa(len(com_valor_verificado), len(registros)),
            "registros_aprovados_por_pessoa": taxa(
                sum(r["status_validacao"] == "aprovado" for r in registros), len(registros)
            ),
            "definicao_taxa_de_excecoes": (
                "registros com alerta de atenção ou crítico / registros extraídos; os registros "
                "pendentes são contados à parte porque incluem a página digitalizada."
            ),
        },
        "tempo_humano": {
            "baseline_da_empresa": "não medido; não estimado",
            "tempo_de_revisao_humana_com_o_pipeline": "não medido; nenhuma revisão humana foi feita",
            "metodologia": "docs/plano_experimentos_m5.md, seção 'Redução do trabalho humano'",
        },
    }
