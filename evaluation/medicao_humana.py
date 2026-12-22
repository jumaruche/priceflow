"""Medição do trabalho humano: experimento controlado, executado por uma pessoa.

Este módulo só **registra e resume tempos informados por uma pessoa**. Ele não executa a tarefa,
não simula tempo, não decide nada e não chama a API. Nenhum tempo é gerado pelo código: sem
registro, o resultado é "não medido".

As quatro etapas medidas (as mesmas do roteiro em ``docs/roteiro_medicao_trabalho_humano.md``):

1. ``transcricao_manual``: a pessoa digita os registros do PDF numa planilha, sem a ferramenta;
2. ``conferencia_com_ferramenta``: a pessoa confere os registros que a ferramenta extraiu;
3. ``resolucao_de_excecoes``: a pessoa resolve os alertas (fonte, confirmação, edição);
4. ``aprovacao``: a pessoa aprova/rejeita os registros e fecha o lote.

Os resultados são de um **experimento controlado**. Não são indicadores reais da empresa.
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ETAPAS = (
    "transcricao_manual",
    "conferencia_com_ferramenta",
    "resolucao_de_excecoes",
    "aprovacao",
)

ROTULO_DO_EXPERIMENTO = (
    "Experimento controlado, executado por uma pessoa em condição de teste. "
    "Não representa indicadores reais da empresa."
)


@dataclass(frozen=True)
class Medicao:
    participante: str          # código da pessoa (não usar nome completo); informado pela pessoa
    etapa: str                 # uma de ETAPAS
    documento: str             # id do documento usado (ex.: CASE, S1)
    registros_tratados: int    # quantos registros a pessoa tratou nesta medição (informado)
    segundos: float            # tempo decorrido
    origem_do_tempo: str       # "cronometro_do_programa" | "informado_pela_pessoa"
    inicio_utc: str
    observacao: str = ""
    rotulo: str = ROTULO_DO_EXPERIMENTO


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validar(m: Medicao) -> None:
    """Recusa medições que não permitem a análise (nunca completa nem estima valores)."""
    if m.etapa not in ETAPAS:
        raise ValueError(f"etapa desconhecida: {m.etapa!r}; use uma de {ETAPAS}")
    if not m.participante.strip():
        raise ValueError("participante é obrigatório (código da pessoa que executou a tarefa)")
    if not m.documento.strip():
        raise ValueError("documento é obrigatório")
    if m.registros_tratados <= 0:
        raise ValueError("registros_tratados deve ser maior que zero")
    if m.segundos <= 0:
        raise ValueError("segundos deve ser maior que zero")
    if m.origem_do_tempo not in ("cronometro_do_programa", "informado_pela_pessoa"):
        raise ValueError("origem_do_tempo inválida")


def gravar(m: Medicao, arquivo: Path) -> None:
    validar(m)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(m), ensure_ascii=False) + "\n")


def ler(arquivo: Path) -> list[Medicao]:
    if not arquivo.exists():
        return []
    medicoes = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        if linha.strip():
            m = Medicao(**json.loads(linha))
            validar(m)
            medicoes.append(m)
    return medicoes


def resumir(medicoes: list[Medicao]) -> dict[str, Any]:
    """Resumo por etapa. Sem medição na etapa: ``"não medido"``. Nada é extrapolado."""
    etapas: dict[str, Any] = {}
    for etapa in ETAPAS:
        ms = [m for m in medicoes if m.etapa == etapa]
        if not ms:
            etapas[etapa] = "não medido"
            continue
        total_s = sum(m.segundos for m in ms)
        total_reg = sum(m.registros_tratados for m in ms)
        por_registro = [m.segundos / m.registros_tratados for m in ms]
        etapas[etapa] = {
            "medicoes": len(ms),
            "participantes": sorted({m.participante for m in ms}),
            "documentos": sorted({m.documento for m in ms}),
            "segundos_total": round(total_s, 1),
            "registros_tratados_total": total_reg,
            "segundos_por_registro_agregado": round(total_s / total_reg, 2),
            "segundos_por_registro_mediana_das_medicoes": round(statistics.median(por_registro), 2),
            "segundos_por_registro_minimo": round(min(por_registro), 2),
            "segundos_por_registro_maximo": round(max(por_registro), 2),
        }
    return {
        "rotulo": ROTULO_DO_EXPERIMENTO,
        "limitacoes": [
            "amostra de pessoas e documentos definida pelo experimento; sem intervalo de confiança",
            "a ordem das etapas e o aprendizado entre elas podem afetar o tempo (ver o roteiro: ordem alternada)",
            "tempo de transcrição manual e de conferência medem tarefas parecidas, não idênticas",
        ],
        "etapas": etapas,
    }


def comparacao_transcricao_x_ferramenta(resumo: dict[str, Any]) -> str:
    """Compara só se as duas etapas foram medidas com o mesmo documento; senão, declara não medido."""
    t, c = resumo["etapas"]["transcricao_manual"], resumo["etapas"]["conferencia_com_ferramenta"]
    if t == "não medido" or c == "não medido":
        return "não medido"
    comuns = set(t["documentos"]) & set(c["documentos"])
    if not comuns:
        return "não medido (as duas etapas não usaram o mesmo documento)"
    return (
        f"transcrição manual {t['segundos_por_registro_agregado']} s/registro × conferência com a ferramenta "
        f"{c['segundos_por_registro_agregado']} s/registro (documentos em comum: {sorted(comuns)}). "
        "A conferência com a ferramenta não inclui o tempo de extração da API, medido à parte. "
        + ROTULO_DO_EXPERIMENTO
    )


# --- uso interativo (a pessoa executa; o programa só marca o tempo) -----------------------------


def cronometrar(
    participante: str,
    etapa: str,
    documento: str,
    arquivo: Path,
    entrada: Callable[[str], str] = input,
    relogio: Callable[[], float] = time.monotonic,
) -> Medicao:
    """Marca o tempo entre dois Enter dados pela pessoa. ``entrada`` e ``relogio`` são injetáveis nos testes."""
    entrada(f"[{etapa}] Quando estiver pronta(o) para começar a tarefa, pressione Enter. ")
    inicio_utc = _agora()
    t0 = relogio()
    entrada("Tarefa em andamento. Ao terminar, pressione Enter. ")
    segundos = relogio() - t0
    n = int(entrada("Quantos registros você tratou nesta medição? "))
    obs = entrada("Observação (opcional): ")
    m = Medicao(participante, etapa, documento, n, round(segundos, 2), "cronometro_do_programa", inicio_utc, obs)
    gravar(m, arquivo)
    return m


def registrar_tempo_informado(
    participante: str, etapa: str, documento: str, registros_tratados: int, segundos: float, arquivo: Path,
    observacao: str = "",
) -> Medicao:
    """Para tempo marcado pela pessoa em cronômetro externo (ex.: gravação de tela)."""
    m = Medicao(participante, etapa, documento, registros_tratados, float(segundos), "informado_pela_pessoa", _agora(), observacao)
    gravar(m, arquivo)
    return m
