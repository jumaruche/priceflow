"""Adaptadores: transformam as saídas armazenadas em registros comparáveis.

- Etapa A (M3, bruta): lê a resposta original do modelo e converte o valor impresso com o
  mesmo normalizador do pipeline. Não há preço reconciliado nem vigência nesta etapa.
- Etapa B (M4, reconciliada): lê `lote_m4.json` como dado, sem reconstruir modelos.

Nada aqui chama API nem escreve nas saídas avaliadas.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from evaluation.gabarito import chave, chave_opcao, chave_tolerante
from priceflow.normalization import interpretar_preco


@dataclass
class Gerado:
    etapa: str
    ref: str
    codigo: str | None
    produto: str | None
    configuracao: str | None
    medidas_cm: str | None
    acabamento: str | None
    grade_tecido: str | None
    pagina: int | None
    paginas: tuple[int, ...]
    classe: str  # numerico | indisponivel | sob_consulta | sem_valor | nao_reconhecido
    impresso: int | None
    valor_texto: str
    tipo_preco: str | None = None
    preco_final: int | None = None
    origem_preco: str | None = None
    vigencia_inicio: date | None = None
    vigencia_fim: date | None = None
    periodos: list[dict[str, Any]] = field(default_factory=list)
    alertas: list[tuple[str, str]] = field(default_factory=list)
    status: str | None = None
    evidencias: list[dict[str, Any]] = field(default_factory=list)
    produto_herdado: bool | None = None
    ambiguo: bool = False
    # Só existem nos lotes da versão m5-normalizacao-semantica-v2 (None/vazio nos anteriores).
    vigencia_preco_inicio: date | None = None
    vigencia_preco_fim: date | None = None
    vigencia_variacao_inicio: date | None = None
    vigencia_variacao_fim: date | None = None
    tem_vigencias_separadas: bool = False
    marcas_de_nota: list[dict[str, Any]] = field(default_factory=list)
    # Período em vigor na data de referência, calculado dos `periodos` (vale para qualquer versão).
    vigencia_corrente_inicio: date | None = None
    vigencia_corrente_fim: date | None = None
    # Só existem nos lotes da versão m5-reconciliacao-semantica-v3 (None/False nos anteriores).
    tem_vigencia_da_tabela: bool = False
    vigencia_tabela_inicio: date | None = None
    vigencia_tabela_fim: date | None = None
    vigencia_promocao_inicio: date | None = None
    vigencia_promocao_fim: date | None = None
    data_de_descontinuacao: date | None = None
    tem_classificacao_da_variacao: bool = False
    classificacao_ambigua: bool = False

    @property
    def opcao(self) -> str | None:
        return self.grade_tecido or self.acabamento

    @property
    def chave(self) -> tuple[str, str, str]:
        return chave(self.codigo, self.acabamento, self.grade_tecido)

    @property
    def chave_tolerante(self) -> tuple[str, str, str]:
        return chave_tolerante(self.codigo, self.acabamento, self.grade_tecido)

    @property
    def chave_opcao(self) -> tuple[str, str]:
        return chave_opcao(self.codigo, self.acabamento, self.grade_tecido)

    @property
    def codigos_de_alerta(self) -> set[str]:
        return {c for c, _ in self.alertas}


def centavos(valor: object) -> int | None:
    if valor is None or valor == "":
        return None
    return int((Decimal(str(valor)) * 100).to_integral_value())


def _vazio_para_none(v: object) -> str | None:
    texto = str(v).strip() if v is not None else ""
    return texto or None


def _data(v: object) -> date | None:
    return date.fromisoformat(v) if isinstance(v, str) and v else None


def carregar_json(caminho: Path) -> dict[str, Any]:
    return json.loads(caminho.read_text(encoding="utf-8"))


def da_resposta_bruta(resposta: dict[str, Any]) -> list[Gerado]:
    """Um `Gerado` por item extraído, na ordem da resposta.

    Valor impresso: o único valor não riscado do item. Se houver mais de um valor não riscado
    e eles forem diferentes, o item é marcado como ambíguo e usa o último (o mais à direita).
    """
    gerados: list[Gerado] = []
    for bloco in resposta.get("blocos", []):
        for i, item in enumerate(bloco["extracao"]["itens"]):
            precos = item.get("precos") or []
            vigentes = [p for p in precos if not p.get("riscado")] or precos
            ambiguo = len({p["texto"].strip() for p in vigentes}) > 1
            escolhido = vigentes[-1]["texto"] if vigentes else ""
            tipo, valor, reconhecido = interpretar_preco(escolhido)
            if not reconhecido:
                classe = "nao_reconhecido"
            elif valor is not None:
                classe = "numerico"
            else:
                classe = {"indisponivel": "indisponivel", "sob_consulta": "sob_consulta"}.get(
                    tipo.value, "sem_valor"
                )
            pagina = item.get("pagina")
            gerados.append(
                Gerado(
                    etapa="A", ref=f"bruto#{len(gerados) + 1}",
                    codigo=_vazio_para_none(item.get("codigo")),
                    produto=_vazio_para_none(item.get("produto")),
                    configuracao=_vazio_para_none(item.get("configuracao")),
                    medidas_cm=_vazio_para_none(item.get("medidas_cm")),
                    acabamento=_vazio_para_none(item.get("acabamento")),
                    grade_tecido=_vazio_para_none(item.get("grade_tecido")),
                    pagina=pagina, paginas=(pagina,) if pagina else (),
                    classe=classe,
                    impresso=centavos(valor),
                    valor_texto=" / ".join(
                        (p["texto"] + (" (riscado)" if p.get("riscado") else "")) for p in precos
                    ),
                    evidencias=[
                        {"pagina": e.get("pagina"), "papel": e.get("papel"), "verificacao": None}
                        for e in item.get("evidencias") or []
                    ],
                    produto_herdado=bool(item.get("produto_inferido_do_contexto")),
                    ambiguo=ambiguo,
                )
            )  # fmt: skip
    return gerados


_CLASSE_POR_TIPO = {"indisponivel": "indisponivel", "sob_consulta": "sob_consulta"}


def _periodo_na_data(periodos: list[dict[str, Any]], data: date | None) -> dict[str, Any] | None:
    if data is None:
        return None
    for p in periodos:
        if (p["inicio"] is None or p["inicio"] <= data) and (p["fim"] is None or data <= p["fim"]):
            return p
    return None


def do_lote_m4(lote: dict[str, Any]) -> list[Gerado]:
    gerados: list[Gerado] = []
    referencia = _data(lote.get("data_referencia"))
    for r in lote["registros"]:
        impresso_riscado = [v["texto"] + (" (riscado)" if v.get("riscado") else "")
                            for v in r.get("valores_impressos", [])]  # fmt: skip
        tipo = r["tipo_preco"]
        paginas = tuple(r.get("pagina_origem") or ())
        periodos = [
            {"inicio": _data(p.get("inicio")), "fim": _data(p.get("fim")),
             "tipo": p.get("tipo_preco"), "preco": centavos(p.get("preco")),
             "regra": p.get("regra")}
            for p in r.get("periodos", [])
        ]  # fmt: skip
        corrente = _periodo_na_data(periodos, referencia) or (periodos[0] if periodos else None)
        gerados.append(
            Gerado(
                etapa="B", ref=r["id_registro"], codigo=r.get("codigo"), produto=r.get("produto"),
                configuracao=r.get("configuracao"), medidas_cm=r.get("medidas_cm"),
                acabamento=r.get("acabamento"), grade_tecido=r.get("grade_tecido"),
                pagina=paginas[0] if paginas else None, paginas=paginas,
                classe=_CLASSE_POR_TIPO.get(tipo, "numerico" if r.get("preco_original") or r.get("preco") else "sem_valor"),
                impresso=centavos(r.get("preco_original")),
                valor_texto=" / ".join(impresso_riscado),
                tipo_preco=tipo, preco_final=centavos(r.get("preco")),
                origem_preco=r.get("origem_preco"),
                vigencia_inicio=_data(r.get("vigencia_inicio")), vigencia_fim=_data(r.get("vigencia_fim")),
                periodos=periodos,
                vigencia_corrente_inicio=corrente["inicio"] if corrente else None,
                vigencia_corrente_fim=corrente["fim"] if corrente else None,
                tem_vigencias_separadas="vigencia_do_preco_inicio" in r,
                vigencia_preco_inicio=_data(r.get("vigencia_do_preco_inicio")),
                vigencia_preco_fim=_data(r.get("vigencia_do_preco_fim")),
                vigencia_variacao_inicio=_data(r.get("vigencia_da_variacao_inicio")),
                vigencia_variacao_fim=_data(r.get("vigencia_da_variacao_fim")),
                marcas_de_nota=list(r.get("marcas_de_nota") or []),
                tem_vigencia_da_tabela="vigencia_da_tabela_fim" in r,
                vigencia_tabela_inicio=_data(r.get("vigencia_da_tabela_inicio")),
                vigencia_tabela_fim=_data(r.get("vigencia_da_tabela_fim")),
                vigencia_promocao_inicio=_data(r.get("vigencia_da_promocao_inicio")),
                vigencia_promocao_fim=_data(r.get("vigencia_da_promocao_fim")),
                data_de_descontinuacao=_data(r.get("data_de_descontinuacao")),
                tem_classificacao_da_variacao="classificacao_da_variacao" in r,
                classificacao_ambigua=any(c.get("ambigua") for c in r.get("classificacao_da_variacao") or []),
                alertas=[(a["codigo"], a["severidade"]) for a in r.get("motivo_alerta", [])],
                status=r.get("status_validacao"),
                evidencias=[
                    {"pagina": e.get("pagina"), "papel": e.get("papel"), "verificacao": e.get("verificacao")}
                    for e in r.get("evidencias", [])
                ],
            )
        )  # fmt: skip
    return gerados
