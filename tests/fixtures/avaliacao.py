"""Saídas "perfeitas" montadas a partir de um gabarito sintético, para testar o avaliador.

Dados inventados (documentos sintéticos de evaluation/sinteticos). O avaliador é testado com
saídas fabricadas aqui, com defeitos plantados: nada disso é resultado de modelo.
"""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from evaluation.sinteticos.definicoes import documentos, registros_esperados


def _reais(centavos: int | None) -> str | None:
    return None if centavos is None else str((Decimal(centavos) / 100).quantize(Decimal("0.01")))


def _texto_brl(centavos: int | None) -> str:
    inteiro, cent = divmod(centavos or 0, 100)
    return f"{inteiro:,}".replace(",", ".") + f",{cent:02d}"


def gabarito_dict(indice: int = 0) -> dict[str, Any]:
    from evaluation.sinteticos.gerar import gabarito_de

    return gabarito_de(documentos()[indice], "0" * 64)


def gravar_gabarito(destino: Path, indice: int = 0, **substituicoes: Any) -> Path:
    dados = gabarito_dict(indice)
    dados.update(substituicoes)
    destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return destino


def resposta_bruta(dados: dict[str, Any]) -> dict[str, Any]:
    """Resposta do modelo que acerta tudo: valor impresso como no documento."""
    itens = []
    for r in dados["registros"]:
        itens.append(
            {
                "pagina": r["pagina_origem"], "codigo": r["codigo"], "produto": r["produto"],
                "produto_inferido_do_contexto": False, "configuracao": r["configuracao"] or "",
                "medidas_cm": r["medidas_cm"] or "", "acabamento": r["acabamento"] or "",
                "grade_tecido": r["grade_tecido"] or "",
                "precos": [{"texto": r["valor_fonte"], "riscado": False, "rotulo": ""}],
                "evidencias": [{"pagina": r["pagina_origem"], "trecho": r["valor_fonte"], "papel": "valor"}],
            }
        )
    chamada = {"paginas": [1, 1], "modelo_que_respondeu": "modelo-de-teste", "tokens_entrada": 1000,
               "tokens_saida": 2000, "tentativas_de_validacao": 1, "duracao_s": 10.5, "custo_usd": "0.050000"}
    return {"arquivo_sha256": "0" * 64, "blocos": [{"pagina_inicial": 1, "pagina_final": 1, "extracao": {"itens": itens, "notas": []}}],
            "chamadas": [chamada]}


def lote(dados: dict[str, Any]) -> dict[str, Any]:
    """Lote da M4 que acerta tudo, incluindo períodos, alertas e evidência verificada."""
    registros = []
    for n, r in enumerate(dados["registros"], 1):
        ini, fim = r["vigencia_inicio"], r["vigencia_fim"]
        periodos = [p for p in dados["vigencias_especiais"] if p["id"] == r["id"]]
        if periodos:
            per = [{"inicio": p["inicio"], "fim": p["fim"], "tipo_preco": p["tipo"], "preco": _reais(p["preco_centavos"]), "regra": "TESTE"} for p in periodos]
        else:
            tipo = "regular" if r["tipo_preco"] in ("indisponivel", "sob_consulta") else r["tipo_preco"]
            per = [{"inicio": ini, "fim": fim, "tipo_preco": tipo, "preco": _reais(r["preco_reconciliado_centavos"]), "regra": "VIGENCIA_DO_DOCUMENTO"}]
        alertas = [{"codigo": c, "severidade": "atencao", "explicacao": "teste"} for c in _alertas_do_pipeline(r)]
        registros.append(
            {
                "id_registro": f"r{n:04d}", "codigo": r["codigo"], "produto": r["produto"],
                "configuracao": r["configuracao"], "medidas_cm": r["medidas_cm"], "acabamento": r["acabamento"],
                "grade_tecido": r["grade_tecido"],
                "valores_impressos": [{"texto": r["valor_fonte"], "riscado": False, "rotulo": None}],
                "preco_original": _reais(r["preco_impresso_centavos"]), "preco": _reais(r["preco_reconciliado_centavos"]),
                "tipo_preco": r["tipo_preco"],
                "origem_preco": None if r["preco_reconciliado_centavos"] is None else r["origem_preco"],
                "vigencia_inicio": ini, "vigencia_fim": fim, "periodos": per, "motivo_alerta": alertas,
                "status_validacao": "pendente" if alertas else "consistente",
                "pagina_origem": sorted({r["pagina_origem"], *r["paginas_evidencia"]}),
                "evidencias": [
                    {"pagina": r["pagina_origem"], "papel": "valor", "trecho": r["valor_fonte"],
                     "verificacao": "verificada_automaticamente"},
                    *[{"pagina": p, "papel": "correcao", "trecho": "nota", "verificacao": "verificada_automaticamente"}
                      for p in r["paginas_evidencia"] if p != r["pagina_origem"]],
                ],
            }
        )
    return {"data_referencia": dados["metadados"]["referencia_preco"], "registros": registros,
            "condicoes": [], "paginas": [{"pagina": 1, "tipo": "textual", "status": "processada", "erro": None}]}


_EQUIV = {"PRECO_ATIPICO": "PRECO_ATIPICO", "CORRECAO_DOCUMENTAL": "PRECO_CORRIGIDO",
          "DESCONTINUACAO_PROGRAMADA": "DESCONTINUACAO_PROGRAMADA", "PROMOCAO_COM_VIGENCIA": "PROMOCAO_APLICADA"}


def _alertas_do_pipeline(r: dict[str, Any]) -> list[str]:
    return [_EQUIV[a] for a in r.get("alertas_esperados", [])]


def com_defeito(lote_json: dict[str, Any], **por_codigo: dict[str, Any]) -> dict[str, Any]:
    """Cópia do lote com campos alterados nos registros dos códigos informados."""
    novo = copy.deepcopy(lote_json)
    for r in novo["registros"]:
        for chave, alteracoes in por_codigo.items():
            codigo, _, opcao = chave.partition("|")
            if r["codigo"] == codigo and (not opcao or opcao in (r["acabamento"], r["grade_tecido"])):
                r.update(alteracoes)
    return novo
