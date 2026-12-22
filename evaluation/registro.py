"""Preservação do experimento: instantâneo imutável das saídas da M3/M4 e versões utilizadas.

Nada aqui lê o conteúdo do gabarito: só o hash do arquivo é registrado.
"""

from __future__ import annotations

import hashlib
import importlib.metadata as metadados
import json
import os
import platform
import shutil
import stat
from datetime import UTC, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ARQUIVOS_M3 = ("lote.json", "metricas.json", "priceflow_conferencia.xlsx")
PACOTES = ("pydantic", "pydantic-settings", "pypdf", "openpyxl", "anthropic", "pytest")
CAMPOS_PUBLICOS_DA_CONFIG = (
    "ai_provider", "ai_model", "ai_effort", "ai_max_tokens", "max_custo_usd", "max_paginas",
    "ai_timeout_s", "ai_max_retries", "ai_tentativas_validacao", "estrategia_extracao",
    "paginas_por_bloco", "max_pdf_mb",
)  # fmt: skip


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for parte in iter(lambda: f.read(1 << 20), b""):
            h.update(parte)
    return h.hexdigest()


def _sha_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def hashes_do_codigo(raiz: Path = RAIZ) -> dict[str, str]:
    """Hash de cada arquivo de `src/priceflow`, mais `requirements.txt` e o hash combinado."""
    arquivos = sorted((raiz / "src" / "priceflow").glob("*.py")) + [raiz / "requirements.txt"]
    por_arquivo = {a.relative_to(raiz).as_posix(): sha256_arquivo(a) for a in arquivos}
    combinado = _sha_texto("\n".join(f"{k}:{v}" for k, v in sorted(por_arquivo.items())))
    return {**por_arquivo, "_combinado": combinado}


def versao_do_prompt() -> dict[str, str]:
    """Hash das instruções enviadas ao modelo e do contrato de saída (esquema JSON)."""
    from priceflow.extraction import INSTRUCOES
    from priceflow.schemas import ExtracaoBloco

    esquema = json.dumps(ExtracaoBloco.model_json_schema(), sort_keys=True, ensure_ascii=False)
    return {"instrucoes_sha256": _sha_texto(INSTRUCOES), "contrato_sha256": _sha_texto(esquema)}


def configuracao_publica() -> dict[str, object]:
    """Parâmetros não secretos. Chave de API e workspace nunca entram."""
    from priceflow.config import Configuracao

    c = Configuracao()
    return {campo: getattr(c, campo) for campo in CAMPOS_PUBLICOS_DA_CONFIG}


def versoes_de_pacotes() -> dict[str, str]:
    achados = {}
    for nome in PACOTES:
        try:
            achados[nome] = metadados.version(nome)
        except metadados.PackageNotFoundError:
            achados[nome] = "não instalado"
    return {"python": platform.python_version(), **achados}


def _somente_leitura(caminho: Path) -> None:
    os.chmod(caminho, stat.S_IREAD)


def congelar_saidas(pasta_do_documento: Path, destino: Path) -> dict[str, dict[str, object]]:
    """Copia as saídas da M3 e da M4 para `destino`, com hash, e as marca como somente leitura.

    Não sobrescreve: se o instantâneo já existe, confere que os arquivos de origem continuam
    idênticos e devolve o manifesto existente.
    """
    manifesto_existente = destino / "manifesto.json"
    if manifesto_existente.exists():
        antigo = json.loads(manifesto_existente.read_text(encoding="utf-8"))
        divergentes = [
            nome
            for nome, dados in antigo["arquivos"].items()
            if (pasta_do_documento / nome).exists()
            and sha256_arquivo(pasta_do_documento / nome) != dados["sha256"]
        ]
        antigo["origem_divergente"] = divergentes
        return antigo

    origens = [p for p in sorted(pasta_do_documento.glob("extracao_bruta_*.json"))]
    origens += [pasta_do_documento / n for n in ARQUIVOS_M3]
    origens += sorted((pasta_do_documento / "m4").glob("*"))
    destino.mkdir(parents=True, exist_ok=True)
    arquivos: dict[str, dict[str, object]] = {}
    for origem in origens:
        if not origem.is_file():
            continue
        relativo = origem.relative_to(pasta_do_documento).as_posix()
        copia = destino / relativo
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origem, copia)
        _somente_leitura(copia)
        arquivos[relativo] = {"sha256": sha256_arquivo(copia), "bytes": copia.stat().st_size}
    manifesto = {
        "congelado_em": datetime.now(UTC).isoformat(),
        "origem": str(pasta_do_documento),
        "arquivos": arquivos,
    }
    manifesto_existente.write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _somente_leitura(manifesto_existente)
    return manifesto


def registrar_experimento(
    pdf: Path,
    pasta_do_documento: Path,
    destino: Path,
    *,
    rotulo: str,
    descricao: str,
    gabarito: Path | None = None,
) -> dict[str, object]:
    """Grava `experimento_<rotulo>.json` com versões de código, prompt, modelo e configuração.

    Cada rótulo é gravado uma única vez; uma mudança de estratégia depois do gabarito exige um
    rótulo novo (nova versão experimental).
    """
    destino.mkdir(parents=True, exist_ok=True)
    arquivo = destino / f"experimento_{rotulo}.json"
    if arquivo.exists():
        raise FileExistsError(
            f"Experimento '{rotulo}' já registrado. Use outro rótulo para uma nova versão."
        )
    respostas = sorted(pasta_do_documento.glob("extracao_bruta_*.json"))
    resposta = json.loads(respostas[0].read_text(encoding="utf-8")) if respostas else {}
    registro: dict[str, object] = {
        "rotulo": rotulo,
        "descricao": descricao,
        "registrado_em": datetime.now(UTC).isoformat(),
        "pdf_sha256": sha256_arquivo(pdf),
        "resposta_bruta": {
            "arquivo": respostas[0].name if respostas else None,
            "sha256": sha256_arquivo(respostas[0]) if respostas else None,
            "gerada_em": resposta.get("gerado_em"),
            "provedor": resposta.get("provedor", "não registrado na resposta"),
            "modelo": resposta.get("modelo")
            or next(
                (c.get("modelo_que_respondeu") for c in resposta.get("chamadas", [])), None
            ),
            "chamadas": resposta.get("chamadas", []),
        },
        "prompt": versao_do_prompt(),
        "configuracao": configuracao_publica(),
        "codigo": hashes_do_codigo(),
        "pacotes": versoes_de_pacotes(),
        "gabarito": {
            "sha256": sha256_arquivo(gabarito) if gabarito and gabarito.exists() else None,
            "uso": "somente pelo pacote evaluation; src/ não o referencia (teste de guardrail)",
        },
    }
    arquivo.write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    _somente_leitura(arquivo)
    return registro
