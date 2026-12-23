"""Ponto de entrada da DEMONSTRAÇÃO PÚBLICA: `streamlit run app_publico.py`.

Só demonstração: sem chave de API, sem envio de PDF e sem extração ao vivo (travas no servidor,
não só na tela). Cada visitante trabalha numa pasta temporária exclusiva. A versão local completa,
com extração ao vivo e chave própria, continua sendo `app.py`.
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
if str(RAIZ / "src") not in sys.path:  # permite rodar sem `pip install -e .`
    sys.path.insert(0, str(RAIZ / "src"))

from priceflow.ui.telas import executar  # noqa: E402

executar(RAIZ, publico=True)
