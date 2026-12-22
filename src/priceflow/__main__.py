"""Linha de comando do PriceFlow.

    python -m priceflow arquivo.pdf [--estimar] [--forcar]   extração (usa a API, com teto de custo)
    python -m priceflow m4 arquivo.pdf                       reprocessa a resposta salva (sem API)
    python -m priceflow revisar arquivo.pdf <ação> ...       conferência humana (sem API)
    python -m priceflow publicar arquivo.pdf --data AAAA-MM-DD   planilha de publicação (sem API)

Os comandos `m4`, `revisar` e `publicar` nunca chamam a API e nunca alteram a resposta original.
"""
import argparse
import json
import logging
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from priceflow.config import Configuracao
from priceflow.ingestion import ErroIngestao, ingerir_pdf
from priceflow.export import ErroPublicacao, exportar_publicacao
from priceflow.pipeline import ErroPipeline, OrcamentoExcedido, estimar_custo, processar_m4, processar_pdf
from priceflow.provider import ErroProvedor, criar_provedor
from priceflow.review import (
    DecisaoPersistida,
    DiarioDeDecisoes,
    ErroRevisao,
    detalhar,
    listar_pendencias,
    resumo,
)


_COMANDOS_LOCAIS = {"m4", "revisar", "publicar"}


def _configurar(config: Configuracao) -> None:
    config.outputs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(config.outputs_dir / "priceflow.log", encoding="utf-8"),
        ],
    )


def _relatar(resultado) -> None:
    for nome, caminho in resultado.arquivos.items():
        print(f"{nome}: {caminho}")
    m = resultado.metricas
    print("registros:", m["registros"], "| por status:", m["por_status"])
    print("alertas por severidade:", m["alertas_por_severidade"])
    print("chamadas à API nesta execução:", m["chamadas_api_nesta_execucao"], "| custo adicional de IA (US$):", m["custo_ia_adicional_usd"])


def _comando_local(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="priceflow")
    sub = ap.add_subparsers(dest="comando", required=True)
    m4 = sub.add_parser("m4", help="reprocessa a resposta salva, sem API")
    m4.add_argument("pdf", type=Path)
    m4.add_argument("--resposta", type=Path, help="resposta bruta a usar, se houver mais de uma")
    m4.add_argument("--data-referencia", type=date.fromisoformat, metavar="AAAA-MM-DD")
    rev = sub.add_parser("revisar", help="conferência humana")
    rev.add_argument("pdf", type=Path)
    rev.add_argument("acao", choices=["listar", "ver", "aprovar", "rejeitar", "editar", "reabrir", "confirmar-evidencia", "aprovar-lote"])
    rev.add_argument("id_registro", nargs="?")
    rev.add_argument("--responsavel", help="nome da pessoa que decide")
    rev.add_argument("--motivo", default="")
    rev.add_argument("--fonte")
    rev.add_argument("--conferiu-evidencia", action="store_true")
    rev.add_argument("--campo", action="append", default=[], metavar="CAMPO=VALOR", help="para editar")
    rev.add_argument("--pagina", type=int)
    rev.add_argument("--trecho")
    pub = sub.add_parser("publicar", help="planilha de publicação")
    pub.add_argument("pdf", type=Path)
    pub.add_argument("--data", type=date.fromisoformat, required=True, metavar="AAAA-MM-DD")
    args = ap.parse_args(argv)

    config = Configuracao()
    _configurar(config)
    try:
        if args.comando == "m4":
            resultado = processar_m4(args.pdf, config, args.data_referencia, args.resposta)
            _relatar(resultado)
            return 0
        resultado = processar_m4(args.pdf, config)
        lote, diario = resultado.lote, DiarioDeDecisoes(resultado.pasta / "decisoes.jsonl")
        if args.comando == "publicar":
            pub_res = exportar_publicacao(lote, resultado.pasta, args.data)
            print(f"publicação {'INTEGRAL' if pub_res.integral else 'PARCIAL'}: {pub_res.arquivo}")
            print(f"incluídos: {pub_res.incluidos} | excluídos: {len(pub_res.excluidos)}")
            return 0
        if args.acao == "listar":
            for r in listar_pendencias(lote):
                criticos = sum(a.severidade.value == "critica" for a in r.motivo_alerta)
                print(f"{r.id_registro}\t{r.status_validacao.value}\t{r.codigo}\t{r.variacao}\t{r.preco}\tcríticos={criticos}")
            print(resumo(lote))
            return 0
        if args.acao == "ver":
            documento = ingerir_pdf(args.pdf, config)
            print(json.dumps(detalhar(lote, args.id_registro, documento), ensure_ascii=False, indent=2))
            return 0
        if not args.responsavel:
            raise ErroRevisao("informe --responsavel (pessoa que decide)")
        alteracoes = dict(c.split("=", 1) for c in args.campo)
        decisao = DecisaoPersistida(
            tipo=args.acao.replace("-", "_") if args.acao != "confirmar-evidencia" else "confirmar_evidencia",
            id_registro=args.id_registro, responsavel=args.responsavel,
            data=datetime.now(UTC), motivo=args.motivo, fonte=args.fonte,
            conferiu_evidencia=args.conferiu_evidencia, alteracoes=alteracoes or None,
            pagina=args.pagina, trecho=args.trecho,
        )  # fmt: skip
        diario.registrar(lote, decisao)
        _relatar(processar_m4(args.pdf, config))
        return 0
    except (ErroIngestao, ErroPipeline, ErroRevisao, ErroPublicacao, KeyError, ValueError) as erro:
        print(f"ERRO ({type(erro).__name__}): {erro}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in _COMANDOS_LOCAIS:
        return _comando_local(argv)
    ap = argparse.ArgumentParser(prog="priceflow")
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--estimar", action="store_true", help="só conta tokens e estima o custo")
    ap.add_argument("--forcar", action="store_true", help="chama a API mesmo com resposta salva")
    ap.add_argument("--data-referencia", type=date.fromisoformat, metavar="AAAA-MM-DD")
    args = ap.parse_args(argv)

    config = Configuracao()
    _configurar(config)
    try:
        provedor = criar_provedor(config)
        if args.estimar:
            estimativa = estimar_custo(args.pdf, provedor, config)
            for inicio, fim, entrada in estimativa.blocos:
                print(f"páginas {inicio}-{fim}: {entrada} tokens de entrada")
            print(f"pior caso (saída no teto de {config.ai_max_tokens}): US$ {estimativa.pior_caso_usd}")
            print(f"gasto acumulado registrado: US$ {estimativa.acumulado_usd}")
            return 0
        resultado = processar_pdf(args.pdf, provedor, config, args.data_referencia, args.forcar)
    except (ErroIngestao, ErroProvedor, OrcamentoExcedido) as erro:
        print(f"ERRO ({type(erro).__name__}): {erro}", file=sys.stderr)
        return 1

    _relatar(resultado)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
