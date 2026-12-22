"""Leitura e autoverificação do gabarito (e de gabaritos sintéticos no mesmo formato).

Só este pacote lê o gabarito. O arquivo é lido como dado: nenhum valor dele é copiado para
código ou para prompts.

Esclarecimento sobre a origem: o gabarito do case foi anotado com assistência de IA a partir do
PDF. Seus metadados dizem "anotado manualmente" e "confirmação humana independente ainda
recomendada". Este módulo não tem como verificar essa conferência: `ESTADO_DA_CONFERENCIA` e o
relatório declaram o estado como NÃO CONFIRMADO de forma independente.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

ESTADO_DA_CONFERENCIA = (
    "Anotado com assistência de IA a partir do PDF. Conferência humana independente NÃO "
    "confirmada: não é referência certificada. Divergências entre pipeline e gabarito podem "
    "ser erro do pipeline ou erro do gabarito e exigem conferência contra o PDF."
)


def normalizar(texto: object) -> str | None:
    """Texto comparável: sem espaços sobrando, sem diferença de caixa, '×' igual a 'x'."""
    if texto is None:
        return None
    s = unicodedata.normalize("NFKC", str(texto)).casefold().replace("×", "x")
    s = re.sub(r"\s*\|\s*", " | ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def sem_acentos(texto: str | None) -> str | None:
    if texto is None:
        return None
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


@dataclass(frozen=True)
class Esperado:
    id: str
    codigo: str
    produto: str
    configuracao: str | None
    medidas_cm: str | None
    variacao: str
    acabamento: str | None
    grade_tecido: str | None
    preco_impresso: int | None
    preco_reconciliado: int | None
    preco_regular: int | None
    tipo_preco: str
    origem_preco: str
    valor_fonte: str | None
    vigencia_inicio: date | None
    vigencia_fim: date | None
    pagina: int
    paginas_evidencia: tuple[int, ...]
    alertas: tuple[str, ...]
    revisao_obrigatoria: bool
    decisao_esperada: str | None

    @property
    def opcao(self) -> str:
        return self.grade_tecido or self.acabamento or self.variacao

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
    def classe(self) -> str:
        """Classe do valor impresso: numérico, indisponível ou sob consulta."""
        return {"indisponivel": "indisponivel", "sob_consulta": "sob_consulta"}.get(
            self.tipo_preco, "numerico"
        )


@dataclass(frozen=True)
class PeriodoEsperado:
    id: str
    preco: int | None
    inicio: date | None
    fim: date | None
    tipo: str
    pagina: int | None


@dataclass
class Gabarito:
    caminho: Path
    sha256: str
    metadados: dict[str, Any]
    contagens: dict[str, Any]
    condicoes: dict[str, Any]
    registros: list[Esperado]
    periodos: list[PeriodoEsperado]
    problemas: list[str] = field(default_factory=list)

    @property
    def paginas_digitalizadas(self) -> tuple[int, ...]:
        return tuple(self.metadados.get("pagina_digitalizada") or ())

    @property
    def data_referencia(self) -> date | None:
        return _data(self.metadados.get("referencia_preco"))


def chave(
    codigo: str | None, acabamento: str | None, grade_tecido: str | None
) -> tuple[str, str, str]:
    """Identifica uma combinação: código, acabamento e grade/tecido (todos normalizados)."""
    return (normalizar(codigo) or "", normalizar(acabamento) or "", normalizar(grade_tecido) or "")


_MARCAS_DE_NOTA = "*†‡¹²³ "


def chave_tolerante(
    codigo: str | None, acabamento: str | None, grade_tecido: str | None
) -> tuple[str, str, str]:
    """Como `chave`, mas ignora marcas de nota de rodapé coladas ao fim do texto ('Freijó*')."""

    def limpo(v: str | None) -> str | None:
        return v.rstrip(_MARCAS_DE_NOTA) if v else v

    return chave(limpo(codigo), limpo(acabamento), limpo(grade_tecido))


def chave_opcao(
    codigo: str | None, acabamento: str | None, grade_tecido: str | None
) -> tuple[str, str]:
    """Diagnóstico: código e texto da opção, sem dizer em qual campo (acabamento ou grade) ela está.

    Não é o critério principal de pareamento: serve para separar "a combinação foi lida" de
    "a opção foi classificada no campo certo".
    """
    c, a, g = chave_tolerante(codigo, acabamento, grade_tecido)
    return (c, " | ".join(sorted(x for x in (a, g) if x)))


def _data(valor: object) -> date | None:
    return date.fromisoformat(valor) if isinstance(valor, str) and valor else None


def _tupla_de_paginas(valor: object, padrao: int) -> tuple[int, ...]:
    if isinstance(valor, list) and valor:
        return tuple(int(v) for v in valor)
    return (padrao,)


def carregar(caminho: Path) -> Gabarito:
    bruto = caminho.read_bytes()
    dados = json.loads(bruto.decode("utf-8"))
    registros = [
        Esperado(
            id=r["id"], codigo=r["codigo"], produto=r["produto"],
            configuracao=r.get("configuracao"), medidas_cm=r.get("medidas_cm"),
            variacao=r["variacao"], acabamento=r.get("acabamento"),
            grade_tecido=r.get("grade_tecido"),
            preco_impresso=r.get("preco_impresso_centavos"),
            preco_reconciliado=r.get("preco_reconciliado_centavos"),
            preco_regular=r.get("preco_regular_centavos"),
            tipo_preco=r["tipo_preco"], origem_preco=r.get("origem_preco", "explicito"),
            valor_fonte=r.get("valor_fonte"),
            vigencia_inicio=_data(r.get("vigencia_inicio")),
            vigencia_fim=_data(r.get("vigencia_fim")),
            pagina=int(r["pagina_origem"]),
            paginas_evidencia=_tupla_de_paginas(r.get("paginas_evidencia"), int(r["pagina_origem"])),
            alertas=tuple(r.get("alertas_esperados") or ()),
            revisao_obrigatoria=bool(r.get("revisao_obrigatoria", False)),
            decisao_esperada=r.get("decisao_esperada"),
        )
        for r in dados["registros"]
    ]  # fmt: skip
    periodos = [
        PeriodoEsperado(
            id=p["id"], preco=p.get("preco_centavos"), inicio=_data(p.get("inicio")),
            fim=_data(p.get("fim")), tipo=p["tipo"], pagina=p.get("pagina"),
        )
        for p in dados.get("vigencias_especiais", [])
    ]  # fmt: skip
    g = Gabarito(
        caminho=caminho,
        sha256=hashlib.sha256(bruto).hexdigest(),
        metadados=dados.get("metadados", {}),
        contagens=dados.get("contagens_esperadas", {}),
        condicoes=dados.get("condicoes_comerciais", {}),
        registros=registros,
        periodos=periodos,
    )
    g.problemas = autoverificar(g)
    return g


def autoverificar(g: Gabarito) -> list[str]:
    """Consistência interna do gabarito: ids únicos, chaves únicas e contagens declaradas."""
    achados: list[str] = []
    ids = [r.id for r in g.registros]
    if len(ids) != len(set(ids)):
        achados.append("ids repetidos no gabarito")
    chaves = [r.chave for r in g.registros]
    if len(chaves) != len(set(chaves)):
        achados.append("combinações (código, acabamento, grade) repetidas no gabarito")
    c = g.contagens
    calculado = {
        "combinacoes": len(g.registros),
        "codigos": len({normalizar(r.codigo) for r in g.registros}),
        "familias": len({normalizar(r.produto) for r in g.registros}),
        "precos_numericos": sum(r.preco_impresso is not None for r in g.registros),
        "sob_consulta": sum(r.tipo_preco == "sob_consulta" for r in g.registros),
        "indisponiveis": sum(r.tipo_preco == "indisponivel" for r in g.registros),
    }
    for nome, valor in calculado.items():
        if nome in c and c[nome] != valor:
            achados.append(f"contagem declarada '{nome}'={c[nome]} difere da calculada ({valor})")
    por_pagina: dict[str, int] = {}
    for r in g.registros:
        por_pagina[str(r.pagina)] = por_pagina.get(str(r.pagina), 0) + 1
    if "combinacoes_por_pagina" in c and c["combinacoes_por_pagina"] != por_pagina:
        achados.append("combinações por página declaradas diferem das calculadas")
    return achados


def contagens_calculadas(g: Gabarito) -> dict[str, int]:
    return {
        "combinacoes": len(g.registros),
        "codigos": len({normalizar(r.codigo) for r in g.registros}),
        "familias_por_nome_de_produto": len({normalizar(r.produto) for r in g.registros}),
        "precos_numericos_impressos": sum(r.preco_impresso is not None for r in g.registros),
        "precos_numericos_reconciliados": sum(
            r.preco_reconciliado is not None for r in g.registros
        ),
        "sob_consulta": sum(r.tipo_preco == "sob_consulta" for r in g.registros),
        "indisponiveis": sum(r.tipo_preco == "indisponivel" for r in g.registros),
    }
