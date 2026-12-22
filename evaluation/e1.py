"""E1 — generalização: avalia o PDF do case e os três sintéticos, nas duas versões do pipeline.

Versões (rótulos de `registrar_experimento`):
- v1 `m5-politica-bloqueio-v1`: saídas congeladas da primeira execução (instantâneo `baseline/`);
- v2 `m5-normalizacao-semantica-v2`: mesma resposta bruta, reprocessada localmente pelo código novo.

Local e sem custo. Os resultados da v1 nunca são sobrescritos pela v2: cada versão grava o seu arquivo.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evaluation import executar, relatorio
from evaluation.comparacao import taxa
from evaluation.registro import RAIZ, sha256_arquivo

VERSOES = {
    "v1": "m5-politica-bloqueio-v1",
    "v2": "m5-normalizacao-semantica-v2",
    "v3": "m5-reconciliacao-semantica-v3",
}
DESCRICAO_DAS_VERSOES = {
    "v2": "Separa marcas de nota dos atributos e diferencia vigência do preço e da variação.",
    "v3": "Vigência da tabela (início e fim) preservada e separada das de preço, promoção, variação e "
          "descontinuação, com precedência e publicável só se todas valem; tipo semântico dos atributos "
          "de variação (ambiguidade vai à revisão); verificação complementar de preço com pouca ou nenhuma "
          "referência; promoção só aplicada quando a nota identifica uma única variação.",
}
PDF_CASE = RAIZ / "inputs" / "pdf_do_case.pdf"
GABARITO_CASE = RAIZ / "tests" / "golden" / "PriceFlow_Golden_Dataset.json"
SINTETICOS = Path(__file__).parent / "sinteticos"
SAIDA = RAIZ / "outputs" / "e1_generalizacao"
CUSTOS = RAIZ / "outputs" / "custos.jsonl"

CHAVES_DE_TAXA = (
    "cobertura", "precisao_de_identificacao", "cobertura_tolerando_marca_de_nota",
    "precisao_tolerando_marca_de_nota", "acuracia_precos_numericos", "acuracia_registro_completo",
    "acuracia_registro_completo_criterio_refinado",
    "diagnostico_registro_completo_refinado_sem_fim_de_vigencia", "classificacao_de_valores_ausentes",
)  # fmt: skip


def documentos() -> list[dict[str, Any]]:
    """O case e os sintéticos do manifesto. Os dados do manifesto são só metadados dos PDFs."""
    docs = [{
        "id": "CASE", "formato": "PDF original do case (tabela em páginas, uma digitalizada)",
        "pdf": PDF_CASE, "gabarito": GABARITO_CASE, "hash": sha256_arquivo(PDF_CASE)[:12], "sintetico": False,
    }]  # fmt: skip
    manifesto = json.loads((SINTETICOS / "manifesto.json").read_text(encoding="utf-8"))
    for d in manifesto["documentos"]:
        docs.append({
            "id": d["id"], "formato": d["layout"], "pdf": SINTETICOS / "pdf" / d["arquivo"],
            "gabarito": SINTETICOS / "esperado" / f"{d['id']}.json", "hash": d["sha256"][:12], "sintetico": True,
            "excecoes_planejadas": d["excecoes_planejadas"], "descricao": d["descricao_do_layout"],
            "tipos_de_pagina": d["tipos_de_pagina_na_ingestao_local"],
        })  # fmt: skip
    return docs


def reprocessar_todos(versao: str) -> list[Path]:
    """Reprocessa localmente (sem API) a resposta bruta salva de cada documento com o código atual."""
    from evaluation import versoes

    pastas = []
    for doc in documentos():
        pasta = RAIZ / "outputs" / doc["hash"]
        pastas.append(versoes.reprocessar(
            doc["pdf"], pasta, VERSOES[versao], DESCRICAO_DAS_VERSOES[versao], doc["gabarito"]
        ))
    return pastas


def avaliar_versao(doc: dict[str, Any], versao: str) -> dict[str, Any]:
    pasta = RAIZ / "outputs" / doc["hash"] / "m5"
    rotulo = VERSOES[versao]
    lote = None if versao == "v1" else pasta / "versoes" / rotulo / "saidas" / doc["hash"] / "m4"
    r = executar.avaliar_documento(pasta, doc["gabarito"], CUSTOS, pasta_do_lote=lote, versao=rotulo)
    executar.gravar_json(r, pasta / f"resultados_{versao}_{rotulo}.json")
    relatorio.gravar_xlsx(r, pasta / f"divergencias_{versao}_{rotulo}.xlsx")
    return r


def resumir(r: dict[str, Any]) -> dict[str, Any]:
    a, b = r["etapa_A_m3_bruta"], r["etapa_B_m4_reconciliada"]
    ind, mat = r["indicadores_operacionais"], r["matriz_de_excecoes"]

    def etapa(m: dict[str, Any]) -> dict[str, Any]:
        base = {k: m[k] for k in CHAVES_DE_TAXA}
        base.update(
            esperados=m["esperados"], gerados=m["gerados"], ausentes=len(m["ausentes"]), extras=len(m["extras"]),
            duplicados=len(m["duplicados"]),
            nao_pareados_estrito=len(m["nao_pareados_criterio_estrito"]["esperados"]),
            nao_pareados_tolerante=len(m["nao_pareados_criterio_tolerante"]["esperados"]),
            ids_nao_pareados_estrito=m["nao_pareados_criterio_estrito"]["esperados"],
            ids_nao_pareados_em_ambos=m["nao_pareados_em_ambos_os_criterios"],
            preco_onde_se_espera_nulo=len(m["preco_inventado"]["preco_onde_se_espera_nulo"]),
            precos_zero=len(m["preco_inventado"]["precos_zero"]),
            evidencias={k: m["evidencias"][k] for k in (
                "sem_nenhuma_evidencia", "apenas_indicada_pela_ia", "verificada_automaticamente",
                "conferencia_visual_necessaria", "evidencia_cita_a_pagina_esperada")},
        )  # fmt: skip
        return base

    return {
        "A": etapa(a), "B": etapa(b),
        "diagnostico": r["diagnostico_atribuicao_da_opcao"],
        "casos_criticos": r["casos_criticos"]["resumo"],
        "excecoes": {k: mat[k] for k in ("excecoes_esperadas", "excecoes_com_alerta_esperado", "detectadas",
                                        "sinalizadas_para_revisao", "tratadas_corretamente", "falhas_silenciosas")},
        "alertas_alem_do_esperado": mat["alertas_de_atencao_ou_critico_alem_do_esperado"],
        "pendentes_fora_de_excecao": mat["pendentes_fora_de_qualquer_excecao_esperada"],
        "classificacao_da_variacao": r.get("classificacao_da_variacao", {"disponivel": False}),
        "vigencias": {k: r["vigencias"].get(k) for k in (
            "vigencia_da_tabela_inicio", "vigencia_da_tabela_fim", "vigencia_inicio_no_registro", "vigencia_fim_no_registro", "vigencia_corrente_inicio",
            "vigencia_corrente_fim", "vigencia_do_preco_fim", "vigencia_da_variacao_inicio",
            "vigencia_da_variacao_fim", "periodos_do_registro_iguais_aos_esperados",
            "periodos_especiais_esperados")},
        "condicoes": {"itens_encontrados": r["condicoes_comerciais"]["itens_encontrados"],
                      "pagina_correta": r["condicoes_comerciais"]["pagina_correta_entre_os_verificaveis"]},
        "operacional": {
            "chamadas": ind["execucao_avaliada"]["chamadas_pagas"],
            "api_s": ind["latencia"]["extracao_pela_api_s"], "local_s": ind["latencia"]["pos_processamento_local_m4_s"],
            "por_pagina_s": ind["latencia"]["por_pagina_s"],
            "tokens_entrada": ind["tokens"]["entrada"], "tokens_saida": ind["tokens"]["saida"],
            "custo_usd": ind["custo_usd"]["por_documento_extracao"],
            "custo_conferido_usd": ind["custo_usd"]["conferido_com_custos_jsonl"],
            "custo_por_registro_usd": ind["custo_usd"]["por_registro_extraido"],
            "pendentes": ind["revisao"]["registros_pendentes"],
            "com_alerta_relevante": ind["revisao"]["registros_com_alerta_de_atencao_ou_critico"],
            "evidencias_verificadas": ind["revisao"]["evidencias_verificadas"],
            "valor_verificado": ind["revisao"]["registros_com_evidencia_de_valor_verificada"],
        },
        "divergencias_de_dado": [
            {k: d[k] for k in ("id", "pagina", "campo_avaliado", "valor_esperado", "valor_extraido_M3",
                               "valor_reconciliado_M4", "categoria_do_erro")}
            for d in r["divergencias"] if str(d["conta_como_erro_de_dado"]).startswith("sim")
        ],
    }  # fmt: skip


def somar(resumos: list[dict[str, Any]], etapa: str) -> dict[str, Any]:
    """Soma numeradores e denominadores (não é média de taxas)."""
    total: dict[str, Any] = {}
    for chave in CHAVES_DE_TAXA:
        n = sum(r[etapa][chave]["numerador"] for r in resumos)
        d = sum(r[etapa][chave]["denominador"] for r in resumos)
        total[chave] = taxa(n, d)
    for chave in ("esperados", "gerados", "ausentes", "extras", "duplicados", "nao_pareados_estrito",
                  "nao_pareados_tolerante", "preco_onde_se_espera_nulo", "precos_zero"):
        total[chave] = sum(r[etapa][chave] for r in resumos)
    return total


def executar_tudo() -> dict[str, Any]:
    docs = documentos()
    dados: dict[str, Any] = {"documentos": {}, "totais": {}}
    for doc in docs:
        entrada = {k: (str(v) if isinstance(v, Path) else v) for k, v in doc.items() if k not in ("pdf", "gabarito")}
        entrada["resultados"] = {}
        for versao in VERSOES:
            entrada["resultados"][versao] = resumir(avaliar_versao(doc, versao))
        dados["documentos"][doc["id"]] = entrada
    for versao in VERSOES:
        sint = [d["resultados"][versao] for i, d in dados["documentos"].items() if i != "CASE"]
        todos = [d["resultados"][versao] for d in dados["documentos"].values()]
        dados["totais"][versao] = {
            "sinteticos": {"A": somar(sint, "A"), "B": somar(sint, "B")},
            "todos": {"A": somar(todos, "A"), "B": somar(todos, "B")},
        }
    SAIDA.mkdir(parents=True, exist_ok=True)
    (SAIDA / "resultados_e1_consolidados.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    return dados
