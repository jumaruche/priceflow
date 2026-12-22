"""Normalização determinística de textos impressos: valores em reais e datas.

Rigorosa de propósito: o que não casa com um formato conhecido NÃO é adivinhado e volta
como não reconhecido, para virar alerta. Em especial, "2.35" não é 2,35 nem 2.350.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from priceflow.schemas import TipoPreco

_TRACOS = {"-", "–", "—", "−", "--", "––", "——"}
_SOB_CONSULTA = re.compile(r"^(sob\s+consulta|a\s+consultar|consulte|consultar)\.?$", re.I)
_VALOR_BRL = re.compile(r"(?:R\$\s*)?(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?")
_MARCAS_DE_NOTA = "*†‡¹²³"
_MARCAS_FINAIS = _MARCAS_DE_NOTA + " "

_MESES = {
    "janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5,
    "junho": 6, "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10,
    "novembro": 11, "dezembro": 12,
}  # fmt: skip
_DATA_NUMERICA = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_DATA_EXTENSO = re.compile(r"\b(\d{1,2})\s+de\s+([A-Za-zçÇ]+)\s+de\s+(\d{4})\b", re.I)


def interpretar_preco(texto: str) -> tuple[TipoPreco, Decimal | None, bool]:
    """Devolve (tipo, valor, reconhecido). Texto vazio é ausência, não zero."""
    limpo = texto.strip().rstrip(_MARCAS_FINAIS).strip()
    if not limpo:
        return TipoPreco.SEM_VALOR_INFORMADO, None, True
    if limpo in _TRACOS:
        return TipoPreco.INDISPONIVEL, None, True
    if _SOB_CONSULTA.match(limpo):
        return TipoPreco.SOB_CONSULTA, None, True
    casou = _VALOR_BRL.fullmatch(limpo)
    if casou:
        inteiro = casou.group(1).replace(".", "")
        centavos = (casou.group(2) or "00").ljust(2, "0")
        return TipoPreco.REGULAR, Decimal(f"{inteiro}.{centavos}"), True
    return TipoPreco.SEM_VALOR_INFORMADO, None, False


def separar_marcas_de_nota(texto: str) -> tuple[str, tuple[str, ...]]:
    """Separa marcas de nota (*, †, ‡, ¹ ² ³) coladas ao fim de um atributo impresso.

    Devolve (texto sem a marca, marcas na ordem em que aparecem). A marca remete a uma nota
    comercial; não faz parte do nome da variação. O texto impresso é guardado por quem chama.
    Atributo formado só por marcas não é alterado.
    """
    limpo = texto.rstrip(_MARCAS_FINAIS)
    if not limpo.strip():
        return texto, ()
    marcas = tuple(c for c in texto[len(limpo):] if c in _MARCAS_DE_NOTA)
    return limpo.rstrip(), marcas


def extrair_datas(texto: str) -> list[date]:
    """Datas dd/mm/aaaa e 'd de mês de aaaa', na ordem em que aparecem."""
    achadas: list[tuple[int, date]] = []
    for m in _DATA_NUMERICA.finditer(texto):
        achadas.append((m.start(), _data(int(m[3]), int(m[2]), int(m[1]))))
    for m in _DATA_EXTENSO.finditer(texto):
        mes = _MESES.get(m[2].casefold())
        if mes:
            achadas.append((m.start(), _data(int(m[3]), mes, int(m[1]))))
    return [d for _, d in sorted(achadas, key=lambda x: x[0]) if d is not None]


def _data(ano: int, mes: int, dia: int) -> date | None:
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


@dataclass(frozen=True)
class PeriodoDeVigenciaTexto:
    """Início e fim lidos de um texto de vigência. `ambiguo`: há data que não foi classificada."""

    inicio: date | None
    fim: date | None
    ambiguo: bool = False


_CUE_FIM = re.compile(r"(?:\bate(?:\s+(?:o\s+dia|a\s+data))?|\bvalida\s+ate|\bvigente\s+ate)\s*$")
_CUE_INTERVALO = re.compile(r"(?:\ba|\bao|\bate|-|–|—)\s*$")
_ANTES_DA_DATA = 40


def _sem_acentos(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto.casefold()).encode("ascii", "ignore").decode()


def extrair_periodo_de_vigencia(texto: str) -> PeriodoDeVigenciaTexto:
    """Início e fim de vigência de um texto como 'válida de 10/03 a 30/09' ou 'até 30/09'.

    Regras (sem adivinhar):
    - a primeira data é o início, salvo se vier logo depois de 'até' (então é fim);
    - uma data depois de 'a', 'ao', 'até' ou traço, com data de início antes, é o fim;
    - qualquer outra data fica sem papel e marca o resultado como ambíguo (o fim não é inferido);
    - fim anterior ao início é descartado e marcado como ambíguo.
    """
    achadas: list[tuple[int, int, date]] = []
    for m in _DATA_NUMERICA.finditer(texto):
        if (d := _data(int(m[3]), int(m[2]), int(m[1]))) is not None:
            achadas.append((m.start(), m.end(), d))
    for m in _DATA_EXTENSO.finditer(texto):
        mes = _MESES.get(m[2].casefold())
        if mes and (d := _data(int(m[3]), mes, int(m[1]))) is not None:
            achadas.append((m.start(), m.end(), d))
    achadas.sort()
    inicio = fim = None
    ambiguo = False
    anterior_fim = 0
    for pos, fim_pos, dia in achadas:
        antes = _sem_acentos(texto[max(anterior_fim, pos - _ANTES_DA_DATA):pos]).rstrip()
        if _CUE_FIM.search(antes) and fim is None:
            fim = dia
        elif inicio is None and fim is None:
            inicio = dia
        elif inicio is not None and fim is None and _CUE_INTERVALO.search(antes):
            fim = dia
        else:
            ambiguo = True
        anterior_fim = fim_pos
    if inicio is not None and fim is not None and fim < inicio:
        fim, ambiguo = None, True
    return PeriodoDeVigenciaTexto(inicio, fim, ambiguo)
