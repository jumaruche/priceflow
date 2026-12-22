"""Condições comerciais: confere cada item do gabarito contra as condições extraídas.

É uma checagem textual (proxy): procura, nos textos das condições extraídas, os números e as
palavras-chave que sustentam cada item. Não prova interpretação correta; os resultados que
dependem de leitura precisam de conferência humana. A página também é conferida.
"""

from __future__ import annotations

import re
from typing import Any

from evaluation.comparacao import taxa
from evaluation.gabarito import Gabarito, normalizar, sem_acentos

# Palavras que o gabarito escreve por extenso e o PDF costuma abreviar, e vice-versa.
_SINONIMOS = {"cm": ("cm", "centimetro"), "unidade": ("unidade", "unitario")}
_PALAVRAS_VAZIAS = {"de", "da", "do", "na", "no", "em", "e", "a", "o", "para", "por", "com", "sem", "ao", "as", "os"}


def _base(texto: str) -> str:
    return sem_acentos(normalizar(texto) or "") or ""


def _palavras(valor: str) -> list[str]:
    return [p for p in re.findall(r"[a-z0-9]+", _base(valor)) if p not in _PALAVRAS_VAZIAS]


def _tem(corpo: str, palavra: str) -> bool:
    return any(s in corpo for s in _SINONIMOS.get(palavra, (palavra,)))


def _numero_com_sinal(corpo: str, numero: object, sinal: str) -> bool:
    n = re.escape(str(numero).rstrip("0").rstrip(".") if isinstance(numero, float) else str(numero))
    return bool(re.search(rf"(?<![\d.,]){n}\s*{sinal}", corpo))


def _verificar(chave: str, valor: Any, corpo: str) -> tuple[bool, str]:
    """Devolve (ok, critério usado) para um item do gabarito."""
    if isinstance(valor, bool):
        if "ipi" in chave:
            termos = ("sem ipi", "ipi nao incluso", "nao inclui ipi") if not valor else (
                "com ipi", "ipi incluso", "inclui ipi", "ipi incluido")
            return any(t in corpo for t in termos), f"texto contém um de {list(termos)}"
        if "alteracao" in chave:
            return (("alteracao" in corpo and "sem aviso" in corpo) == valor), "texto contém 'alteração sem aviso'"
        return False, "sem regra de verificação para este item"
    if isinstance(valor, (int, float)):
        topico = chave.replace("_percentual", "").replace("_dias_uteis", "").replace("_cm", "")
        if chave.endswith("_percentual") or "percentual" in chave:
            palavras_topico = [p for p in re.findall(r"[a-z]+", topico) if p not in {"com", "a", "vista", "tecido", "adicional", "acrescimo"}]
            tem_n = _numero_com_sinal(corpo, valor, "%")
            tem_t = all(_tem(corpo, p) for p in palavras_topico) if palavras_topico else True
            return tem_n and tem_t, f"'{valor}%' e tópico {palavras_topico or 'COM/tecido'}"
        if chave.endswith("dias_uteis"):
            return bool(re.search(rf"\b{valor}\s*dias\s*uteis", corpo)), f"'{valor} dias úteis'"
        if chave.endswith("_cm"):
            return bool(re.search(rf"\b{valor}\s*cm\b", corpo)), f"'{valor} cm'"
        return str(valor) in corpo, f"número {valor}"
    if isinstance(valor, str):
        palavras = _palavras(valor)
        faltando = [p for p in palavras if not _tem(corpo, p)]
        return not faltando, f"palavras {palavras}" + (f"; faltam {faltando}" if faltando else "")
    return False, "tipo de valor sem regra"


def avaliar_condicoes(gabarito: Gabarito, lote: dict[str, Any]) -> dict[str, Any]:
    condicoes = lote.get("condicoes", [])
    corpo = " ".join(_base(c["texto_original"]) for c in condicoes)
    esperado = gabarito.condicoes
    pagina_esperada = esperado.get("pagina")
    itens: list[dict[str, Any]] = []

    def registrar(grupo: str, chave: str, valor: Any, ok: bool, criterio: str, pagina_ok: bool | None) -> None:
        itens.append({"grupo": grupo, "item": chave, "esperado": valor, "encontrado": ok,
                      "criterio": criterio, "pagina_ok": pagina_ok})  # fmt: skip

    paginas_com_texto = [(set(c["paginas"]), _base(c["texto_original"])) for c in condicoes]
    for chave, valor in esperado.items():
        if chave in ("pagina", "grades", "outras_observacoes") or valor is None:
            continue
        ok, criterio = _verificar(chave, valor, corpo)
        pag_ok = None
        if ok and pagina_esperada is not None:
            palavras = _palavras(str(valor)) if isinstance(valor, str) else []
            alvo = [pg for pg, txt in paginas_com_texto if all(_tem(txt, p) for p in palavras)] if palavras else None
            pag_ok = None if alvo is None else any(pagina_esperada in pg for pg in alvo)
        registrar("condicao", chave, valor, ok, criterio, pag_ok)

    for nome, descricao in (esperado.get("grades") or {}).items():
        achou = any(
            _tem(txt, _base(nome)) and all(_tem(txt, p) for p in _palavras(descricao))
            for _, txt in paginas_com_texto
        )
        registrar("legenda", nome, descricao, achou, "nome da grade e descrição no mesmo texto", None)

    for obs in esperado.get("outras_observacoes") or []:
        palavras = _palavras(obs["texto"])
        alvo = [pg for pg, txt in paginas_com_texto if all(_tem(txt, p) for p in palavras)]
        registrar("observacao", f"p{obs['pagina']}", obs["texto"], bool(alvo), f"palavras {palavras}",
                  any(obs["pagina"] in pg for pg in alvo) if alvo else None)  # fmt: skip

    por_grupo = {}
    for grupo in sorted({i["grupo"] for i in itens}):
        sel = [i for i in itens if i["grupo"] == grupo]
        por_grupo[grupo] = taxa(sum(i["encontrado"] for i in sel), len(sel))
    com_pagina = [i for i in itens if i["pagina_ok"] is not None]
    return {
        "itens_encontrados": taxa(sum(i["encontrado"] for i in itens), len(itens)),
        "por_grupo": por_grupo,
        "pagina_correta_entre_os_verificaveis": taxa(sum(i["pagina_ok"] for i in com_pagina), len(com_pagina)),
        "itens": itens,
        "condicoes_extraidas": len(condicoes),
        "situacao_das_condicoes": _contar(condicoes),
        "criterio": (
            "Checagem textual: cada item esperado é encontrado quando seus números e palavras-chave "
            "aparecem nos textos das condições extraídas. É um proxy e não prova que o pipeline "
            "interpretou a condição; confira os itens com um revisor."
        ),
    }


def _contar(condicoes: list[dict[str, Any]]) -> dict[str, int]:
    contagem: dict[str, int] = {}
    for c in condicoes:
        chave = f"{c['tipo']}:{c['situacao']}"
        contagem[chave] = contagem.get(chave, 0) + 1
    return contagem
