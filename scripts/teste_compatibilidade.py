"""Teste mínimo com a API real: PDF nativo + saída estruturada + página digitalizada.

Faz UMA chamada paga sobre um PDF sintético de duas páginas (dados inventados) usando o mesmo
contrato e as mesmas instruções da extração. Uso: python scripts/teste_compatibilidade.py
"""

import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from priceflow.config import Configuracao  # noqa: E402
from priceflow.costs import RegistroCustos, calcular_usd  # noqa: E402
from priceflow.extraction import montar_solicitacao  # noqa: E402
from priceflow.ingestion import dividir_em_blocos, ingerir_pdf  # noqa: E402
from priceflow.provider import ErroProvedor, criar_provedor  # noqa: E402
from priceflow.schemas import ExtracaoBloco  # noqa: E402
from tests.fixtures.pdf_sintetico import gerar_pdf_tabela  # noqa: E402


def main() -> int:
    config = Configuracao(estrategia_extracao="documento")
    provedor = criar_provedor(config)
    custos = RegistroCustos(config.outputs_dir / "custos.jsonl")

    with tempfile.TemporaryDirectory() as pasta:
        documento = ingerir_pdf(gerar_pdf_tabela(Path(pasta) / "sintetico.pdf"), config)
    print("páginas:", [(p.numero, p.tipo.value, len(p.texto)) for p in documento.paginas])

    bloco = dividir_em_blocos(documento, config)[0]
    solicitacao = montar_solicitacao(bloco, max_tokens_saida=8_000)
    entrada = provedor.estimar_tokens_entrada(solicitacao, ExtracaoBloco)
    print(f"tokens de entrada (contagem prévia): {entrada}; teto de saída: 8000")

    try:
        resposta = provedor.gerar_estruturado(solicitacao, ExtracaoBloco)
    except ErroProvedor as erro:
        custos.registrar(
            finalidade="compatibilidade", modelo=config.ai_model, uso=erro.uso, erro=str(erro)
        )
        print("FALHA:", type(erro).__name__, erro)
        return 1

    custos.registrar(finalidade="compatibilidade", modelo=resposta.modelo, uso=resposta.uso)
    print("OK: resposta validada localmente contra o schema")
    print("modelo:", resposta.modelo, "| duração: %.1f s" % resposta.duracao_s)
    print("uso:", resposta.uso)
    print("custo estimado US$:", calcular_usd(resposta.modelo, resposta.uso))
    print("páginas declaradas:", [(p.pagina, p.situacao.value) for p in resposta.dados.paginas])
    for item in resposta.dados.itens:
        precos = [(p.texto, "riscado" if p.riscado else "", p.rotulo) for p in item.precos]
        print(f"  p{item.pagina} {item.codigo} | {item.produto} | {precos}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
