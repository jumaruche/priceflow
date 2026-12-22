"""Definição dos três documentos sintéticos: dados, layout e gabarito por construção.

Layouts: S1 tabela textual com colunas; S2 cartões em dois blocos por página; S3 documento
digitalizado (só imagem, com ruído). Fornecedores, códigos, produtos e valores são inventados e
diferentes dos do PDF do case. O código de extração nunca vê estes arquivos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

SUBSTITUTO_NULO = None


@dataclass
class Linha:
    codigo: str
    produto: str
    configuracao: str | None
    medidas_cm: str | None
    opcao: dict[str, str]  # coluna -> texto impresso (valor, "—" ou "consulte")
    pagina: int
    produto_impresso: bool = True  # False: o nome do produto não se repete na linha


@dataclass
class Documento:
    id: str
    arquivo: str
    layout: str
    fornecedor: str
    tabela: str
    vigencia_inicio: date
    vigencia_fim_tabela: date | None
    colunas_tipo: str  # "acabamento" ou "grade_tecido"
    linhas: list[Linha]
    paginas: int
    digitalizadas: tuple[int, ...] = ()
    excecoes: dict[str, dict[str, Any]] = field(default_factory=dict)  # por id esperado
    periodos: list[dict[str, Any]] = field(default_factory=list)
    condicoes: dict[str, Any] = field(default_factory=dict)
    notas: list[tuple[int, str]] = field(default_factory=list)
    descricao_layout: str = ""


def centavos(texto: str) -> int | None:
    limpo = texto.replace("R$", "").strip()
    if limpo in ("—", "–", "-") or limpo.lower() in ("consulte", "a consultar", "sob consulta"):
        return None
    inteiro, _, cent = limpo.replace(".", "").partition(",")
    return int(inteiro) * 100 + int((cent or "00").ljust(2, "0"))


def tipo_do_valor(texto: str) -> str:
    limpo = texto.replace("R$", "").strip().lower()
    if limpo in ("—", "–", "-"):
        return "indisponivel"
    if limpo in ("consulte", "a consultar", "sob consulta"):
        return "sob_consulta"
    return "regular"


def _s1() -> Documento:
    cols = ("Carvalho", "Nogueira", "Laca branca")
    L = [
        Linha("TLX-10", "Estante Tulipa", None, "180 × 40 × 200", dict(zip(cols, ("4.890,00", "5.250,00", "4.320,00"))), 1),
        Linha("TLX-11", "Estante Tulipa", None, "120 × 40 × 200", dict(zip(cols, ("3.980,00", "4.310,00", "3.540,00"))), 1, False),
        Linha("TLX-20", "Rack Tulipa", None, "160 × 45 × 55", dict(zip(cols, ("2.760,00", "2.990,00", "—"))), 1),
        Linha("TLX-21", "Rack Tulipa", None, "200 × 45 × 55", dict(zip(cols, ("3.310,00", "3.600,00", "2.950,00"))), 2, False),
        Linha("BRM-05", "Cômoda Brumário", "5 gavetas", "110 × 50 × 105", dict(zip(cols, ("R$ 6.120", "consulte", "548,90"))), 2),
    ]
    return Documento(
        id="S1", arquivo="sintetico_1_tabela_textual.pdf", layout="tabela textual com colunas de preço",
        fornecedor="Marcenaria Aurora", tabela="12", vigencia_inicio=date(2030, 2, 15), vigencia_fim_tabela=None,
        colunas_tipo="acabamento", linhas=L, paginas=3,
        excecoes={
            "BRM-05|Laca branca": {"alertas": ["PRECO_ATIPICO"], "revisao_obrigatoria": True,
                                   "decisao": "Manter 54890 centavos; bloquear aprovação até confirmação do fornecedor."},
            "BRM-05|Carvalho": {"alertas": ["CORRECAO_DOCUMENTAL"], "reconciliado": 621000,
                                "origem": "corrigido_documentalmente", "evidencia": [2, 3]},
            "TLX-11|Laca branca": {"alertas": ["PROMOCAO_COM_VIGENCIA"], "tipo": "promocional", "reconciliado": 329900,
                                   "fim": date(2030, 3, 31)},
            "TLX-20|Nogueira": {"alertas": ["DESCONTINUACAO_PROGRAMADA"], "fim": date(2030, 4, 30)},
        },
        periodos=[
            {"id": "TLX-11|Laca branca", "preco": 329900, "inicio": date(2030, 2, 15), "fim": date(2030, 3, 31), "tipo": "promocional", "pagina": 3},
            {"id": "TLX-11|Laca branca", "preco": 354000, "inicio": date(2030, 4, 1), "fim": None, "tipo": "regular", "pagina": 3},
            {"id": "TLX-20|Nogueira", "preco": 299000, "inicio": date(2030, 2, 15), "fim": date(2030, 4, 30), "tipo": "regular", "pagina": 3},
        ],
        condicoes={
            "pagina": 1, "ipi_percentual": None, "preco_inclui_ipi": True, "producao_dias_uteis": None,
            "sinal_percentual": 50, "desconto_a_vista_percentual": 5, "entrega": "30 dias corridos",
            "frete": "por conta do cliente",
        },
        notas=[
            (3, "Correção: BRM-05 Carvalho, onde se lê R$ 6.120 leia R$ 6.210,00."),
            (3, "Promoção: TLX-11 Laca branca por R$ 3.299,00 para pedidos até 31/03/2030; depois volta a R$ 3.540,00."),
            (3, "TLX-20 Nogueira sai de linha: pedidos aceitos até 30/04/2030."),
        ],
        descricao_layout="Tabela com cabeçalho de colunas; nome do produto omitido em linhas seguintes; "
        "continuação na página 2; notas de correção, promoção e descontinuação na página 3; valores "
        "com e sem centavos; 'consulte' e traço; anomalia de preço sem correção expressa.",
    )


def _s2() -> Documento:
    cols = ("Freixo", "Jacarandá", "Pátina cinza")
    L = [
        Linha("ORV-30", "Banco Orvalho", None, "120 × 35 × 45", dict(zip(cols, ("1.890,00", "2.140,00", "1.760,00"))), 1),
        Linha("CER-90", "Console Cerrado", None, "90 × 30 × 80", {"Freixo": "3.470,00", "Jacarandá": "3.920,00"}, 1),
        Linha("CER-200", "Mesa de jantar Cerrado", None, "200 × 90 × 75", dict(zip(cols, ("7.850,00", "8.690,00", "7.390,00"))), 1),
        Linha("CER-220", "Mesa de jantar Cerrado", None, "220 × 100 × 75", dict(zip(cols, ("9.120,00", "—", "8.560,00"))), 2, False),
        Linha("PET-01", "Luminária Pétala", None, "ø 40", {"Latão": "R$ 980", "Cobre": "a consultar"}, 2),
    ]
    return Documento(
        id="S2", arquivo="sintetico_2_blocos.pdf", layout="cartões em blocos de duas colunas",
        fornecedor="Atelier Pedra & Madeira", tabela="7", vigencia_inicio=date(2030, 3, 10),
        vigencia_fim_tabela=date(2030, 9, 30), colunas_tipo="acabamento", linhas=L, paginas=2,
        excecoes={
            "ORV-30|Pátina cinza": {"alertas": ["PROMOCAO_COM_VIGENCIA"], "tipo": "promocional", "reconciliado": 176000,
                                    "fim": date(2030, 4, 30), "marca_de_nota": "*"},
            "CER-90|Jacarandá": {"alertas": ["CORRECAO_DOCUMENTAL"], "reconciliado": 399000,
                                 "origem": "corrigido_documentalmente", "evidencia": [1, 2]},
        },
        periodos=[
            {"id": "ORV-30|Pátina cinza", "preco": 176000, "inicio": date(2030, 3, 10), "fim": date(2030, 4, 30), "tipo": "promocional", "pagina": 2},
            {"id": "ORV-30|Pátina cinza", "preco": 196000, "inicio": date(2030, 5, 1), "fim": date(2030, 9, 30), "tipo": "regular", "pagina": 2},
        ],
        condicoes={"pagina": 1, "preco_inclui_ipi": True, "frete": "CIF", "producao_dias_uteis": 30,
                   "vigencia": "10/03/2030 a 30/09/2030"},
        notas=[
            (2, "* Banco Orvalho em Pátina cinza: preço de lançamento válido até 30/04/2030; a partir de 01/05/2030 R$ 1.960,00."),
            (2, "Atenção: Console Cerrado em Jacarandá custa R$ 3.990,00 (e não o valor impresso na página 1)."),
        ],
        descricao_layout="Cartões por produto em duas colunas; código e medidas dentro do cartão; opção e valor "
        "com pontilhado; marca de nota (*) colada ao nome da opção; vigência com início e fim; "
        "produto que continua na página 2 com cabeçalho; correção sem o valor antigo.",
    )


def _s3() -> Documento:
    cols = ("Fosco", "Brilhante", "Dourado")
    L = [
        Linha("LMN-100", "Pendente Lume", None, "diam. 30", dict(zip(cols, ("520,00", "560,00", "690,00"))), 1),
        Linha("LMN-110", "Pendente Lume", None, "diam. 45", dict(zip(cols, ("710,00", "760,00", "940,00"))), 1, False),
        Linha("LMN-200", "Arandela Lume", None, "15 x 10", dict(zip(cols, ("340,00", "365,00", "—"))), 1),
        Linha("LMN-210", "Arandela Lume", None, "20 x 12", dict(zip(cols, ("410,00", "440,00", "560,00"))), 2, False),
        Linha("LMN-300", "Plafon Lume", None, "40 x 40", dict(zip(cols, ("1.080,00", "1.150,00", "consulte"))), 2),
    ]
    return Documento(
        id="S3", arquivo="sintetico_3_digitalizado.pdf", layout="documento digitalizado (somente imagem, com ruído)",
        fornecedor="Distribuidora Lume", tabela="3", vigencia_inicio=date(2030, 4, 1),
        vigencia_fim_tabela=date(2030, 10, 31), colunas_tipo="acabamento", linhas=L, paginas=2,
        digitalizadas=(1, 2),
        condicoes={"pagina": 1, "preco_inclui_ipi": False, "frete": "FOB", "pagamento_dias": 28},
        notas=[(2, "Precos em R$ por unidade, validos de 01/04/2030 a 31/10/2030. IPI nao incluso. Frete FOB. Pagamento em 28 dias.")],
        descricao_layout="Todas as páginas são imagem (rotação leve, ruído, desfoque); tabela simples com "
        "traço e 'consulte'; produto que continua na página 2.",
    )


def documentos() -> list[Documento]:
    return [_s1(), _s2(), _s3()]


def id_esperado(l: Linha, coluna: str) -> str:
    return f"{l.codigo}|{coluna}"


def registros_esperados(d: Documento) -> list[dict[str, Any]]:
    """Registros no mesmo formato do gabarito do case."""
    saida = []
    for l in d.linhas:
        for coluna, impresso in l.opcao.items():
            rid = id_esperado(l, coluna)
            ex = d.excecoes.get(rid, {})
            imp = centavos(impresso)
            rec = ex.get("reconciliado", imp)
            tipo = ex.get("tipo") or tipo_do_valor(impresso)
            periodo = [p for p in d.periodos if p["id"] == rid]
            fim = ex.get("fim")
            saida.append(
                {
                    "id": rid, "codigo": l.codigo, "produto": l.produto, "configuracao": l.configuracao,
                    "medidas_cm": l.medidas_cm, "variacao": coluna,
                    "acabamento": coluna if d.colunas_tipo == "acabamento" else None,
                    "grade_tecido": coluna if d.colunas_tipo == "grade_tecido" else None,
                    "preco_impresso_centavos": imp, "preco_reconciliado_centavos": rec,
                    "valor_fonte": impresso, "tipo_preco": tipo,
                    "origem_preco": ex.get("origem", "explicito"),
                    "vigencia_inicio": d.vigencia_inicio.isoformat(),
                    "vigencia_fim": (fim or d.vigencia_fim_tabela).isoformat() if (fim or d.vigencia_fim_tabela) else None,
                    "pagina_origem": l.pagina, "paginas_evidencia": ex.get("evidencia") or [l.pagina],
                    "alertas_esperados": ex.get("alertas", []),
                    **({"revisao_obrigatoria": True} if ex.get("revisao_obrigatoria") else {}),
                    **({"decisao_esperada": ex["decisao"]} if ex.get("decisao") else {}),
                    **({"preco_regular_centavos": next((p["preco"] for p in periodo if p["tipo"] == "regular"), None)} if periodo else {}),
                }
            )
    return saida
