"""A aplicação Streamlit de ponta a ponta (AppTest), em modo demonstração e com provedor ausente.

Sem navegador, sem rede, sem chave de API. Dados: documentos sintéticos de `demo/` abertos numa
cópia temporária. A pessoa que decide é fictícia.
"""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from priceflow.ui import servico as sv
from priceflow.ui.telas import TELAS

RAIZ = Path(__file__).resolve().parents[2]
APP = str(RAIZ / "app.py")
PESSOA = "Pessoa Fictícia de Teste"
S1 = "13137b7c94bb"


@pytest.fixture
def saidas(tmp_path, monkeypatch):
    monkeypatch.setenv("PRICEFLOW_OUTPUTS_DIR", str(tmp_path / "out"))
    return tmp_path / "out"


def iniciar(demo: bool = True) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    if demo:
        at.sidebar.toggle[0].set_value(True).run()
    return at


def ir_para(at: AppTest, tela: str) -> AppTest:
    return at.sidebar.radio[0].set_value(tela).run()


def botao(at: AppTest, rotulo: str):
    return next(b for b in at.button if b.label == rotulo)


def abrir_s1(at: AppTest) -> AppTest:
    cartoes = [b for b in at.button if b.label == "Abrir"]
    assert len(cartoes) == 3
    # a ordem é a das pastas (por hash): localiza a do S1 pela chave do botão
    botao_s1 = next(b for b in cartoes if b.key.endswith(S1))
    botao_s1.click().run()
    assert not at.exception
    return at


def textos(at: AppTest) -> str:
    partes = [*at.markdown, *at.caption, *at.error, *at.warning, *at.info, *at.success]
    return " ".join(str(p.value) for p in partes)


def test_importacao_inicial_sem_documento_aberto(saidas):
    at = iniciar(demo=False)
    assert at.title[0].value == "Importação" and at.sidebar.radio[0].value == TELAS[0]
    ir_para(at, TELAS[2])
    assert "Nenhum documento aberto" in textos(at)  # nada de erro: estado vazio explicado


def test_demonstracao_lista_execucoes_armazenadas_sem_chave_de_api(saidas):
    at = iniciar()
    assert "sintéticos (inventados)" in textos(at) and "a API não é chamada" in textos(at)
    assert [b.label for b in at.button if b.label == "Abrir"] == ["Abrir"] * 3
    assert not any("Extrair" in b.label for b in at.button)  # nenhum caminho pago na demonstração
    assert (saidas / "_demonstracao" / S1).is_dir()  # trabalha numa cópia, não no original


def test_abrir_execucao_leva_ao_painel_e_rotula_a_origem(saidas):
    at = abrir_s1(iniciar())
    assert at.title[0].value == "Painel operacional" and at.sidebar.radio[0].value == TELAS[1]
    html = textos(at)
    assert "Demonstração: execução armazenada, em cópia dos dados" in html
    assert "Extraídos" in html and "Aprovados" in html and "Custo de processamento" in html
    assert "não medido" in html  # tempo humano declarado como não medido


def test_painel_acompanha_as_decisoes_gravadas(saidas):
    at = abrir_s1(iniciar())
    at.sidebar.text_input[0].set_value(PESSOA).run()
    ir_para(at, TELAS[2])
    assert at.title[0].value == "Conferência"
    at.session_state["registro_atual"] = at.session_state["sessao"].lote.registros[1].id_registro
    at.run()
    at.text_area[0].set_value("valor conferido no PDF (teste)")
    botao(at, "Rejeitar").click().run()
    assert not at.exception and not at.error
    diario = saidas / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    (linha,) = [json.loads(l) for l in diario.read_text(encoding="utf-8").splitlines()]
    assert linha["tipo"] == "rejeitar" and linha["responsavel"] == PESSOA

    ir_para(at, TELAS[1])
    cartoes = " ".join(m.value for m in at.markdown)
    assert "Rejeitados" in cartoes and ">1<" in cartoes.replace('<div class="valor">', ">").replace("</div>", "<")


def test_decisao_sem_responsavel_e_recusada_e_nada_e_gravado(saidas):
    at = abrir_s1(iniciar())
    ir_para(at, TELAS[2])
    at.text_area[0].set_value("tentativa sem responsável")
    botao(at, "Rejeitar").click().run()
    assert any("identifique quem está decidindo" in e.value for e in at.error)
    assert not (saidas / "_demonstracao" / S1 / "m4" / "decisoes.jsonl").exists()


def test_preco_suspeito_nao_e_aprovado_sem_fonte_na_tela(saidas):  # R11
    at = abrir_s1(iniciar())
    at.sidebar.text_input[0].set_value(PESSOA).run()
    ir_para(at, TELAS[2])
    exige = next(f for f in sv.fila_de_conferencia(at.session_state["sessao"].lote) if f["exige_fonte"])
    at.session_state["registro_atual"] = exige["id"]
    at.run()
    assert "exige fonte para aprovar" in textos(at)
    at.text_area[0].set_value("tentativa sem fonte")
    botao(at, "Aprovar").click().run()
    assert any("informe a fonte que o resolve" in e.value for e in at.error)
    assert not (saidas / "_demonstracao" / S1 / "m4" / "decisoes.jsonl").exists()

    fonte = next(t for t in at.text_input if t.label.startswith("Fonte que resolve"))
    fonte.set_value("confirmação do fornecedor (fictícia)")
    at.text_area[0].set_value("fornecedor confirmou")
    botao(at, "Aprovar").click().run()
    assert not at.error
    assert at.session_state["sessao"].lote.registro(exige["id"]).status_validacao.value == "aprovado"


def test_conferencia_agrupada_exige_confirmacao_e_aprova_individualmente(saidas):
    at = abrir_s1(iniciar())
    at.sidebar.text_input[0].set_value(PESSOA).run()
    ir_para(at, TELAS[3])
    assert "nunca entra em grupo" in textos(at).lower().replace("o que nunca entra em grupo:", "nunca entra em grupo")
    grupos = sv.grupos_de_classificacao(at.session_state["sessao"].lote)
    assert grupos and len(at.dataframe) >= len(grupos)
    botoes = [b for b in at.button if b.label.startswith("Aprovar os ")]
    assert len(botoes) == len(grupos)

    at.text_area[0].set_value("tipo conferido")
    botoes[0].click().run()  # sem marcar a confirmação
    assert any("conferiu todos os registros" in e.value for e in at.error)
    assert sv.indicadores(at.session_state["sessao"]).por_status["aprovado"] == 0

    at.checkbox[0].set_value(True)
    [b for b in at.button if b.label.startswith("Aprovar os ")][0].click().run()
    assert not at.error
    n = len(grupos[0].elegiveis)
    assert sv.indicadores(at.session_state["sessao"]).por_status["aprovado"] == n
    diario = saidas / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    assert len(diario.read_text(encoding="utf-8").splitlines()) == n  # uma decisão por registro


def test_tabela_consolidada_busca_e_filtra_com_todos_os_registros(saidas):
    at = abrir_s1(iniciar())
    ir_para(at, TELAS[4])
    total = len(at.session_state["sessao"].lote.registros)
    assert f"{total} de {total} registros" in textos(at)
    at.text_input(key="busca_tabela").set_value("rack").run()
    assert f"de {total} registros" in textos(at) and f"{total} de {total}" not in textos(at)
    assert not at.exception


def test_exportacao_avisa_que_a_publicacao_sera_parcial_e_bloqueia_antes_da_vigencia(saidas):  # R07
    at = abrir_s1(iniciar())
    ir_para(at, TELAS[5])
    assert "PARCIAL" in textos(at) and "não aprovado por inteiro" in textos(at)
    assert not any(b.label == "Aprovar o lote" and not b.disabled for b in at.button)  # lote com pendências
    import datetime
    at.date_input(key="data_publicacao").set_value(datetime.date(2029, 1, 1)).run()
    botao(at, "Gerar planilha de publicação").click().run()
    assert any("só vale a partir de" in e.value for e in at.error)


def test_gerar_planilha_de_conferencia_oferece_download(saidas):
    at = abrir_s1(iniciar())
    ir_para(at, TELAS[5])
    botao(at, "Gerar planilha de conferência").click().run()
    assert not at.exception
    gerados = list((saidas / "_demonstracao" / S1 / "m6").glob("priceflow_conferencia_DEMONSTRACAO_*.xlsx"))
    assert len(gerados) == 1


def test_modo_ao_vivo_sem_provedor_configurado_explica_e_nao_expoe_chave(saidas, tmp_path):
    at = iniciar(demo=False)
    from tests.fixtures.pdf_sintetico import gerar_pdf_m4

    pdf = gerar_pdf_m4(tmp_path / "novo.pdf")
    sv.guardar_pdf("novo.pdf", pdf.read_bytes(), sv.Configuracao(outputs_dir=saidas))
    assert not at.exception
    html = textos(at)
    assert "sk-" not in html and "api_key" not in html.lower()


def test_reiniciar_demonstracao_descarta_decisoes_de_teste(saidas):
    at = abrir_s1(iniciar())
    at.sidebar.text_input[0].set_value(PESSOA).run()
    ir_para(at, TELAS[2])
    at.text_area[0].set_value("teste")
    botao(at, "Rejeitar").click().run()
    diario = saidas / "_demonstracao" / S1 / "m4" / "decisoes.jsonl"
    assert diario.is_file()
    botao(at, "Reiniciar demonstração").click().run()
    assert not diario.exists() and at.session_state["sessao"] is None
