"""Documentos sintéticos de generalização: determinismo, layouts e gabarito por construção."""

import hashlib
import json

from evaluation import gabarito as G
from evaluation.sinteticos import gerar
from evaluation.sinteticos.definicoes import centavos, documentos, tipo_do_valor


def test_geracao_e_deterministica_e_cobre_tres_layouts(tmp_path):
    m1 = gerar.gerar_tudo(tmp_path / "a")
    m2 = gerar.gerar_tudo(tmp_path / "b")
    assert [d["sha256"] for d in m1["documentos"]] == [d["sha256"] for d in m2["documentos"]]
    layouts = " | ".join(d["layout"] for d in m1["documentos"])
    assert "tabela textual" in layouts and "blocos" in layouts and "digitalizado" in layouts
    assert len(m1["documentos"]) == 3


def test_paginas_do_documento_digitalizado_nao_tem_camada_de_texto(tmp_path):
    m = gerar.gerar_tudo(tmp_path)
    s1, s2, s3 = m["documentos"]
    assert set(s1["tipos_de_pagina_na_ingestao_local"].values()) == {"textual"}
    assert set(s2["tipos_de_pagina_na_ingestao_local"].values()) == {"textual"}
    assert set(s3["tipos_de_pagina_na_ingestao_local"].values()) == {"imagem"}
    assert sum(s3["caracteres_de_texto_por_pagina"].values()) == 0


def test_gabarito_por_construcao_confere_com_o_pdf_gerado_e_com_as_contagens(tmp_path):
    m = gerar.gerar_tudo(tmp_path)
    for d, doc in zip(m["documentos"], documentos(), strict=True):
        arquivo = tmp_path / "esperado" / f"{d['id']}.json"
        g = G.carregar(arquivo)
        assert g.problemas == []
        assert g.sha256 != d["sha256"]  # o hash do PDF vem nos metadados, não é o hash do JSON
        assert g.metadados["sha256"] == hashlib.sha256((tmp_path / "pdf" / d["arquivo"]).read_bytes()).hexdigest()
        assert len(g.registros) == d["combinacoes_esperadas"] == sum(len(l.opcao) for l in doc.linhas)
        assert g.paginas_digitalizadas == doc.digitalizadas
        assert "POR CONSTRUÇÃO" in g.metadados["descricao"]


def test_textos_do_pdf_textual_contem_os_valores_do_gabarito_nas_linhas_certas(tmp_path):
    gerar.gerar_tudo(tmp_path)
    from priceflow.config import Configuracao
    from priceflow.ingestion import ingerir_pdf

    for i, doc in enumerate(documentos()[:2]):
        ing = ingerir_pdf(tmp_path / "pdf" / doc.arquivo, Configuracao(_env_file=None))
        texto = "\n".join(p.texto for p in ing.paginas)
        for l in doc.linhas:
            assert l.codigo in texto
            for valor in l.opcao.values():
                assert valor.replace("R$ ", "") in texto, (doc.id, l.codigo, valor)


def test_valores_ausentes_e_formatos_variados_estao_presentes_nos_dados():
    valores = [v for d in documentos() for l in d.linhas for v in l.opcao.values()]
    assert {tipo_do_valor(v) for v in valores} == {"regular", "indisponivel", "sob_consulta"}
    assert any("," not in v for v in valores if tipo_do_valor(v) == "regular")  # preço sem centavos
    assert centavos("R$ 6.120") == 612000 and centavos("1.249,90") == 124990 and centavos("—") is None


def test_gabaritos_sinteticos_versionados_estao_em_dia_com_as_definicoes(tmp_path):
    """O JSON versionado em evaluation/sinteticos/esperado não pode ficar defasado."""
    from pathlib import Path

    gerar.gerar_tudo(tmp_path)
    versionados = Path(gerar.PASTA) / "esperado"
    for i in ("S1", "S2", "S3"):
        novo = json.loads((tmp_path / "esperado" / f"{i}.json").read_text(encoding="utf-8"))["registros"]
        existente = json.loads((versionados / f"{i}.json").read_text(encoding="utf-8"))["registros"]
        assert novo == existente
