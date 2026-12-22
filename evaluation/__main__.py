"""Linha de comando da avaliação (M5). Local, sem API e sem custo.

    python -m evaluation avaliar [--pdf inputs/arquivo.pdf] [--gabarito tests/golden/...json]
    python -m evaluation sinteticos          gera os documentos sintéticos e seus gabaritos
    python -m evaluation e1                  avalia o case e os sintéticos (v1 e v2) e grava o relatório consolidado
    python -m evaluation reprocessar --versao v3   reprocessa as respostas salvas (sem API) com o código atual
    python -m evaluation medir --participante P01 --etapa <etapa> --documento S1   (uma PESSOA marca o tempo; ver o roteiro)
    python -m evaluation medir-resumo        resume as medições registradas (sem medição: "não medido")
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from evaluation import executar, relatorio
from evaluation.registro import RAIZ, sha256_arquivo

PDF_PADRAO = RAIZ / "inputs" / "pdf_do_case.pdf"
GABARITO_PADRAO = RAIZ / "tests" / "golden" / "PriceFlow_Golden_Dataset.json"
MANIFESTO_SINTETICOS = Path(__file__).parent / "sinteticos" / "manifesto.json"


def avaliar(pdf: Path, gabarito: Path) -> None:
    pasta = RAIZ / "outputs" / sha256_arquivo(pdf)[:12] / "m5"
    if not (pasta / "baseline" / "manifesto.json").exists():
        raise SystemExit("instantâneo da M3/M4 não encontrado: congele as saídas antes (evaluation.registro).")
    resultados = executar.avaliar_documento(pasta, gabarito, RAIZ / "outputs" / "custos.jsonl")
    sinteticos = json.loads(MANIFESTO_SINTETICOS.read_text(encoding="utf-8")) if MANIFESTO_SINTETICOS.exists() else None
    # Os arquivos da primeira avaliação (resultados_m5.json, divergencias_m5.xlsx, relatorio_avaliacao_m5.md)
    # são preservados: esta reavaliação, com o avaliador atual, grava arquivos com outro nome.
    executar.gravar_json(resultados, pasta / "resultados_case_reavaliado.json")
    relatorio.gravar_xlsx(resultados, pasta / "divergencias_case_reavaliado.xlsx")
    texto = relatorio.gerar_markdown(resultados, sinteticos)
    (pasta / "relatorio_case_reavaliado.md").write_text(texto, encoding="utf-8")
    print(f"gravado em {pasta}: resultados_case_reavaliado.json, divergencias_case_reavaliado.xlsx, relatorio_case_reavaliado.md")


def e1_consolidado() -> None:
    from evaluation import consolidado, e1

    dados = e1.executar_tudo()
    etapa = json.loads((e1.SAIDA / "etapa.json").read_text(encoding="utf-8"))
    texto = consolidado.gerar(dados, etapa)
    (e1.SAIDA / "relatorio_avaliacao_m5_consolidado.md").write_text(texto, encoding="utf-8")
    (RAIZ / "docs" / "relatorio_avaliacao_m5.md").write_text(texto, encoding="utf-8")
    print(f"gravado em {e1.SAIDA} e em docs/relatorio_avaliacao_m5.md")


ARQUIVO_MEDICOES = RAIZ / "outputs" / "medicao_humana" / "medicoes.jsonl"


def medir(participante: str, etapa: str, documento: str) -> None:
    from evaluation import medicao_humana as mh

    print(mh.ROTULO_DO_EXPERIMENTO)
    if input("Confirmo que sou uma pessoa e executarei a tarefa eu mesma(o) (s/n): ").strip().lower() != "s":
        raise SystemExit("medição cancelada: só uma pessoa pode executar a tarefa medida.")
    m = mh.cronometrar(participante, etapa, documento, ARQUIVO_MEDICOES)
    print(f"registrado: {m.segundos} s para {m.registros_tratados} registros em {ARQUIVO_MEDICOES}")


def medir_resumo() -> None:
    from evaluation import medicao_humana as mh

    resumo = mh.resumir(mh.ler(ARQUIVO_MEDICOES))
    resumo["comparacao"] = mh.comparacao_transcricao_x_ferramenta(resumo)
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(prog="evaluation")
    sub = ap.add_subparsers(dest="comando", required=True)
    a = sub.add_parser("avaliar")
    a.add_argument("--pdf", type=Path, default=PDF_PADRAO)
    a.add_argument("--gabarito", type=Path, default=GABARITO_PADRAO)
    sub.add_parser("sinteticos")
    sub.add_parser("e1")
    rp = sub.add_parser("reprocessar")
    rp.add_argument("--versao", required=True, choices=["v2", "v3"])
    m = sub.add_parser("medir")
    m.add_argument("--participante", required=True)
    m.add_argument("--etapa", required=True)
    m.add_argument("--documento", required=True)
    sub.add_parser("medir-resumo")
    args = ap.parse_args()
    if args.comando == "avaliar":
        avaliar(args.pdf, args.gabarito)
    elif args.comando == "e1":
        e1_consolidado()
    elif args.comando == "reprocessar":
        from evaluation import e1

        for pasta in e1.reprocessar_todos(args.versao):
            print("reprocessado:", pasta)
    elif args.comando == "medir":
        medir(args.participante, args.etapa, args.documento)
    elif args.comando == "medir-resumo":
        medir_resumo()
    else:
        from evaluation.sinteticos.gerar import gerar_tudo

        print(json.dumps(gerar_tudo(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
