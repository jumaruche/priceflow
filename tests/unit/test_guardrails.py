"""Regras de projeto verificadas por teste (ver CLAUDE.md)."""

import ast
import json
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
CODIGO_APLICACAO = [*sorted((RAIZ / "src").rglob("*.py")), RAIZ / "app.py"]
PASTA_GOLDEN = RAIZ / "tests" / "golden"
MARCA_DA_HOSPEDAGEM_PUBLICA = "CONFIGURACAO-DA-HOSPEDAGEM-PUBLICA"


def _importacoes(arvore: ast.AST) -> set[str]:
    nomes = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            nomes.update(a.name.split(".")[0] for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            nomes.add(no.module.split(".")[0])
    return nomes


def _textos_de_execucao(arvore: ast.AST) -> list[str]:
    """Constantes de texto, exceto docstrings."""
    docstrings = {
        id(no.value)
        for no in ast.walk(arvore)
        if isinstance(no, ast.Expr) and isinstance(no.value, ast.Constant)
    }
    return [
        no.value
        for no in ast.walk(arvore)
        if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) not in docstrings
    ]


@pytest.mark.parametrize("arquivo", CODIGO_APLICACAO, ids=lambda p: p.name)
def test_aplicacao_nao_acessa_testes_nem_gabarito(arquivo):
    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    assert not _importacoes(arvore) & {"tests", "evaluation"}
    assert not [t for t in _textos_de_execucao(arvore) if "golden" in t.lower()]


def test_nenhuma_chave_no_codigo():
    padrao = re.compile(r"sk-[A-Za-z0-9_\-]{20,}|AIza[0-9A-Za-z_\-]{30,}")
    arquivos = [
        *CODIGO_APLICACAO,
        *(RAIZ / "tests").rglob("*.py"),
        *(RAIZ / "scripts").rglob("*.py"),
        *RAIZ.glob("*.md"),
        *(RAIZ / "docs").glob("*.md"),
        RAIZ / ".env.example",
    ]
    assert not [a.name for a in arquivos if padrao.search(a.read_text(encoding="utf-8"))]


def test_gitignore_protege_dados_sensiveis():
    ignorados = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    regras = (
        ".env", "*.pdf", "*.xlsx", "outputs/*", "tests/golden/*", "docs/especificacao.md",
        ".streamlit/secrets.toml", "entrega/*.xlsx",
    )  # fmt: skip
    for regra in regras:
        assert regra in ignorados


def test_interface_sem_login_escuta_so_no_computador_local():
    """M7: a interface não tem autenticação; por padrão não pode ficar exposta à rede."""
    import tomllib

    texto = (RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    config = tomllib.loads(texto)
    assert config["browser"]["gatherUsageStats"] is False
    if MARCA_DA_HOSPEDAGEM_PUBLICA in texto:
        # branch de implantação pública: a hospedagem escolhe o endereço, mas as proteções do Streamlit ficam ligadas
        assert "address" not in config["server"]
        assert config["server"].get("enableXsrfProtection", True) is True
        assert config["server"].get("enableCORS", True) is True
    else:
        assert config["server"]["address"] == "localhost"


def test_codigo_nao_contem_dados_do_gabarito():
    """Códigos e nomes de produto do gabarito não podem aparecer no código nem em prompts."""
    referencias = sorted(PASTA_GOLDEN.glob("*.json"))
    if not referencias:
        pytest.skip("golden dataset ainda não criado (missão M2): verificação NÃO executada")

    termos = set()
    for referencia in referencias:
        for item in json.loads(referencia.read_text(encoding="utf-8"))["registros"]:
            termos.update(t for t in (item.get("codigo"), item.get("produto")) if t)
    assert termos, "gabarito sem registros"

    achados = [
        (arquivo.name, termo)
        for arquivo in CODIGO_APLICACAO
        for termo in termos
        if termo.casefold() in arquivo.read_text(encoding="utf-8").casefold()
    ]
    assert not achados


def test_codigo_de_avaliacao_e_de_teste_nao_reproduz_dados_do_case():
    """M7: o que irá para o repositório (avaliação e testes) não pode conter códigos nem produtos do case.

    O relatório de avaliação do case fica fora do Git; o código que o gera não pode ter os termos escritos.
    """
    referencias = sorted(PASTA_GOLDEN.glob("*.json"))
    if not referencias:
        pytest.skip("golden dataset ausente: verificação NÃO executada")
    termos = set()
    for referencia in referencias:
        for item in json.loads(referencia.read_text(encoding="utf-8"))["registros"]:
            termos.update(t for t in (item.get("codigo"), item.get("produto")) if t)
    arquivos = [
        *sorted((RAIZ / "evaluation").rglob("*.py")),
        *sorted((RAIZ / "tests").rglob("*.py")),
    ]
    achados = [
        (str(a.relative_to(RAIZ)), termo)
        for a in arquivos
        if a.resolve() != Path(__file__).resolve()
        for termo in termos
        if termo.casefold() in a.read_text(encoding="utf-8").casefold()
    ]
    assert not achados


def _quem_importa(modulo: str) -> set[str]:
    return {
        str(a.relative_to(RAIZ)).replace("\\", "/")
        for a in CODIGO_APLICACAO
        if modulo in _importacoes(ast.parse(a.read_text(encoding="utf-8")))
    }


def test_dependencias_da_interface_ficam_isoladas():
    """Streamlit só nas telas e no tema; pypdfium2 só em render; pypdf só na ingestão."""
    assert _quem_importa("streamlit") == {"src/priceflow/ui/telas.py", "src/priceflow/ui/tema.py"}
    assert _quem_importa("pypdfium2") == {"src/priceflow/ui/render.py"}
    assert _quem_importa("pypdf") == {"src/priceflow/ingestion.py"}
    assert _quem_importa("anthropic") <= {"src/priceflow/provider_anthropic.py"}


def test_servico_da_interface_nao_depende_da_camada_visual():
    for nome in ("servico", "formatos"):
        arvore = ast.parse((RAIZ / "src" / "priceflow" / "ui" / f"{nome}.py").read_text(encoding="utf-8"))
        assert not _importacoes(arvore) & {"streamlit", "pypdfium2", "PIL"}


def test_gitignore_nao_esconde_a_demonstracao_sintetica():
    regras = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "!demo/**/*.pdf" in regras and "!demo/**" in regras
