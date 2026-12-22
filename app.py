"""Ponto de entrada da interface: `streamlit run app.py` (M6).

A interface só orquestra: toda regra de negócio fica em `src/priceflow`.
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
if str(RAIZ / "src") not in sys.path:  # permite rodar sem `pip install -e .`
    sys.path.insert(0, str(RAIZ / "src"))

from priceflow.ui.telas import executar  # noqa: E402

executar(RAIZ)
