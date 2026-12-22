"""Reprocessamento local de uma nova versão experimental sobre a resposta bruta já salva.

Não chama a API e não toca em `outputs/<hash>/m4/` nem no instantâneo `m5/baseline/`: as saídas
da versão ficam em `outputs/<hash>/m5/versoes/<rotulo>/`. A resposta bruta é a do instantâneo
(somente leitura), e a data de referência é a do lote da primeira versão, para que a única
diferença seja o código local.
"""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

from evaluation.registro import registrar_experimento, sha256_arquivo


def reprocessar(pdf: Path, pasta_documento: Path, rotulo: str, descricao: str, gabarito: Path | None = None) -> Path:
    """Registra a versão (uma vez por rótulo), reprocessa a resposta congelada e devolve a pasta `m4/`."""
    from priceflow.config import Configuracao
    from priceflow.pipeline import processar_m4

    pasta_m5 = pasta_documento / "m5"
    base = pasta_m5 / "baseline"
    resposta = next(base.glob("extracao_bruta_*.json"))
    if not (pasta_m5 / f"experimento_{rotulo}.json").exists():  # um registro por rótulo, nunca reescrito
        registrar_experimento(pdf, base, pasta_m5, rotulo=rotulo, descricao=descricao, gabarito=gabarito)

    lote_original = json.loads((base / "m4" / "lote_m4.json").read_text(encoding="utf-8"))
    referencia = date.fromisoformat(lote_original["data_referencia"])
    destino = pasta_m5 / "versoes" / rotulo / "saidas" / pasta_documento.name
    destino.mkdir(parents=True, exist_ok=True)
    copia = destino / resposta.name  # o reprocessamento grava ao lado da resposta: usa-se uma cópia idêntica
    shutil.copy2(resposta, copia)
    if sha256_arquivo(copia) != sha256_arquivo(resposta):
        raise RuntimeError("a cópia da resposta bruta difere do instantâneo")
    config = Configuracao(outputs_dir=destino.parent)
    resultado = processar_m4(pdf, config, data_referencia=referencia, resposta=copia)
    return resultado.pasta
