"""A jornada Importar → Conferir → Exportar de ponta a ponta (AppTest), na versão local.

Sem navegador, sem rede, sem chave de API, sem chamada paga. Dados: documentos sintéticos de `demo/`,
abertos numa cópia temporária. A pessoa que decide é fictícia.
"""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from priceflow.ui import servico as sv
from tests.integration.ui_apoio import (
    CODIGO_TECNICO,
    PESSOA,
    S1,
    S2,
    S3,
    aprovar_tudo_pelo_servico,
    botao,
    escolher_exemplo,
    informar_nome,
    item_atual,
    tem_botao,
    texto_visivel,
)

RAIZ = Path(__file__).resolve().parents[2]
APP = str(RAIZ / "app.py")


@pytest.fixture
def saidas(tmp_path, monkeypatch):
    monkeypatch.delenv(sv.MODO_PUBLICO_ENV, raising=False)
    monkeypatch.setenv("PRICEFLOW_OUTPUTS_DIR", str(tmp_path / "out"))
    return tmp_path / "out"


def iniciar(demo: bool = True) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    if demo:
        at.session_state["demonstracao"] = True
        at.run()
    return at


def em_conferencia(hash12: str = S1, nome: str | None = PESSOA) -> AppTest:
    at = escolher_exemplo(iniciar(), hash12)
    assert at.title[0].value == "Confira os itens"
    return informar_nome(at, nome) if nome else at


def diario(saidas: Path, hash12: str = S1) -> list[dict]:
    arquivo = saidas / "_demonstracao" / hash12 / "m4" / "decisoes.jsonl"
    return [json.loads(l) for l in arquivo.read_text(encoding="utf-8").splitlines()] if arquivo.exists() else []


def passo_atual(at: AppTest) -> str:
    topo = next(str(m.value) for m in at.markdown if "aria-label=\"Etapas\"" in str(m.value))
    atual = topo.split('class="pf-etapa atual"')[1]
    return atual.split("</span>")[1].split("</div>")[0]


# ------------------------------------------------------------------------ importar


def test_primeira_tela_e_simples_com_tres_etapas_e_uma_acao_principal(saidas):
    at = iniciar(demo=False)
    assert at.title[0].value == "Importe sua tabela de preços" and passo_atual(at) == "Importar"
    assert len(at.sidebar.children) == 0 or not any(at.sidebar.children.values())
    assert len(at.get("file_uploader")) == 1
    principal = botao(at, "Processar tabela")
    assert principal.disabled  # sem arquivo não há o que processar
    visivel = texto_visivel(at)
    assert not CODIGO_TECNICO.search(visivel) and "token" not in visivel.lower() and "JSON" not in visivel


def test_exemplos_de_demonstracao_pela_opcao_discreta_da_versao_local(saidas):
    at = iniciar()
    assert len(at.get("file_uploader")) == 0 and len(at.radio(key="exemplo").options) == 3
    assert "Nenhuma nova chamada à IA" in texto_visivel(at)
    assert all(o.startswith("Exemplo S") for o in at.radio(key="exemplo").options)


def test_sem_chave_a_versao_local_nao_expoe_segredo_e_orienta(saidas, monkeypatch):
    monkeypatch.delenv("PRICEFLOW_AI_API_KEY", raising=False)
    at = iniciar(demo=False)
    assert "sk-" not in texto_visivel(at, com_recolhidos=True) and "api_key" not in texto_visivel(at, com_recolhidos=True).lower()


def test_processar_exemplo_leva_para_conferir_sem_chamar_a_api(saidas):
    at = escolher_exemplo(iniciar(), S1)
    assert passo_atual(at) == "Conferir" and at.session_state["sessao"].origem is sv.Origem.DEMONSTRACAO
    assert not (saidas / "custos.jsonl").exists()


# ------------------------------------------------------------------------ conferir


def test_conferir_mostra_so_tres_indicadores_e_prioriza_a_pendencia(saidas):
    at = em_conferencia(nome=None)
    numeros = [str(m.value) for m in at.markdown if 'class="pf-numero' in str(m.value)]
    assert len(numeros) == 3
    assert "15" in numeros[0] and "Itens encontrados" in numeros[0]
    assert "Itens sem inconsistências" in numeros[1] and "Itens que precisam de atenção" in numeros[2]
    visivel = texto_visivel(at)
    assert "Pendência 1 de 15" in visivel and "Confirmar" in visivel and "Conferir depois" in visivel
    assert not CODIGO_TECNICO.search(visivel)
    for proibido in ("token", "JSON", "modelo", "reconcili", "hash"):
        assert proibido.lower() not in visivel.lower()
    assert at.progress[0].value == 0


def test_alertas_aparecem_em_linguagem_simples_e_os_codigos_ficam_nos_detalhes(saidas):
    at = em_conferencia()
    visivel = texto_visivel(at)
    assert "Confirme o tipo desta variação" in visivel or "Confira esta informação no PDF" in visivel
    assert not CODIGO_TECNICO.search(visivel)
    recolhido = texto_visivel(at, com_recolhidos=True)
    assert CODIGO_TECNICO.search(recolhido)  # o código continua disponível, só que recolhido


def test_rejeitar_avanca_para_a_proxima_pendencia_com_progresso(saidas):
    at = em_conferencia()
    antes = item_atual(at)
    botao(at, "Rejeitar").click().run()
    assert not at.exception and not at.error
    assert item_atual(at) != antes
    assert "Pendência 2 de 15" in texto_visivel(at) and at.progress[0].value == 6  # 1 de 15 resolvido (6%)
    (linha,) = diario(saidas)
    assert linha["tipo"] == "rejeitar" and linha["responsavel"] == PESSOA


def test_decisao_sem_nome_e_recusada_e_nada_e_gravado(saidas):
    at = em_conferencia(nome=None)
    assert "Informe o seu nome" in texto_visivel(at)
    botao(at, "Rejeitar").click().run()
    assert any("identifique quem está decidindo" in e.value for e in at.error)
    assert diario(saidas) == []


def test_preco_suspeito_nao_e_aprovado_sem_fonte_na_tela(saidas):  # R11
    at = em_conferencia()
    sessao = at.session_state["sessao"]
    exige = next(f for f in sv.fila_com_adiados(sessao.lote) if f["exige_fonte"])
    at.session_state["registro_atual"] = exige["id"]
    at.run()
    assert "Falta a fonte para confirmar" in texto_visivel(at)
    botao(at, "Confirmar").click().run()
    assert any("informe a fonte que o resolve" in e.value for e in at.error)
    assert diario(saidas) == []
    fonte = next(t for t in at.text_input if t.label.startswith("Fonte que resolve"))
    fonte.set_value("confirmação do fornecedor (fictícia)")
    for c in at.checkbox:
        if c.label.startswith("Conferi este valor"):
            c.set_value(True)
    botao(at, "Confirmar").click().run()
    assert not at.error, [e.value for e in at.error]
    assert at.session_state["sessao"].lote.registro(exige["id"]).status_validacao.value == "aprovado"
    assert diario(saidas)[0]["fonte"] == "confirmação do fornecedor (fictícia)"


def test_confirmar_item_com_evidencia_nao_verificada_exige_conferir_no_pdf(saidas):
    at = em_conferencia()
    sessao = at.session_state["sessao"]
    alvo = next(
        f["id"] for f in sv.fila_com_adiados(sessao.lote)
        if not f["exige_fonte"] and not any(e.comprovada for e in sessao.lote.registro(f["id"]).evidencias)
    )
    at.session_state["registro_atual"] = alvo
    at.run()
    assert any(c.label.startswith("Conferi este valor") for c in at.checkbox)
    botao(at, "Confirmar").click().run()
    assert at.error and diario(saidas) == []


def test_conferir_depois_manda_o_item_para_o_fim_da_fila_sem_decidir(saidas):
    at = em_conferencia()
    primeiro = sv.fila_com_adiados(at.session_state["sessao"].lote)[0]["id"]
    botao(at, "Conferir depois").click().run()
    assert not at.exception and diario(saidas) == []
    assert at.session_state["adiados"] == [primeiro]
    fila = sv.fila_com_adiados(at.session_state["sessao"].lote, tuple(at.session_state["adiados"]))
    assert fila[-1]["id"] == primeiro and fila[0]["id"] != primeiro
    assert "Pendência 1 de 15" in texto_visivel(at)  # nada foi resolvido


def test_corrigir_exige_justificativa_e_fonte_e_devolve_o_item_para_confirmacao(saidas):
    at = em_conferencia()
    alvo = sv.fila_com_adiados(at.session_state["sessao"].lote)[0]["id"]
    botao(at, "Corrigir").click().run()
    assert at.session_state["corrigindo"] == alvo
    preco = next(t for t in at.text_input if t.label == "Preço correto")
    preco.set_value("1.234,50")
    botao(at, "Salvar correção").click().run()
    assert at.error and diario(saidas) == []  # sem justificativa nem fonte
    next(t for t in at.text_input if t.label.startswith("Por que está corrigindo")).set_value("valor conferido no PDF (teste)")
    next(t for t in at.text_input if t.label.startswith("De onde vem")).set_value("página 1 do PDF (teste)")
    botao(at, "Salvar correção").click().run()
    assert not at.error, [e.value for e in at.error]
    (linha,) = diario(saidas)
    assert linha["tipo"] == "editar" and linha["alteracoes"]["preco"] == "1234.50"
    assert at.session_state["sessao"].lote.registro(alvo).status_validacao.value == "pendente"
    assert at.session_state["registro_atual"] == alvo and "R$ 1.234,50" in item_atual(at)


def test_preco_corrigido_invalido_e_explicado(saidas):
    at = em_conferencia()
    botao(at, "Corrigir").click().run()
    next(t for t in at.text_input if t.label == "Preço correto").set_value("abc")
    next(t for t in at.text_input if t.label.startswith("Por que está corrigindo")).set_value("teste")
    next(t for t in at.text_input if t.label.startswith("De onde vem")).set_value("teste")
    botao(at, "Salvar correção").click().run()
    assert any("Não entendemos esse preço" in e.value for e in at.error) and diario(saidas) == []


def test_corrigir_pode_ser_cancelado(saidas):
    at = em_conferencia()
    botao(at, "Corrigir").click().run()
    botao(at, "Cancelar").click().run()
    assert "corrigindo" not in at.session_state and tem_botao(at, "Confirmar")


def test_itens_com_a_mesma_duvida_de_tipo_sao_confirmados_juntos_e_um_a_um(saidas):  # R11
    at = em_conferencia()
    sessao = at.session_state["sessao"]
    grupo = next(g for g in sv.grupos_de_classificacao(sessao.lote))
    at.session_state["registro_atual"] = grupo.elegiveis[0]
    at.run()
    n = len(grupo.elegiveis)
    botao(at, f"Confirmar os {n} itens").click().run()  # sem marcar que conferiu
    assert any("confirme que conferiu" in e.value for e in at.error) and diario(saidas) == []
    next(c for c in at.checkbox if c.label.startswith(f"Conferi os {n} itens")).set_value(True)
    botao(at, f"Confirmar os {n} itens").click().run()
    assert not at.error, [e.value for e in at.error]
    linhas = diario(saidas)
    assert len(linhas) == n and {l["tipo"] for l in linhas} == {"aprovar"} and {l["responsavel"] for l in linhas} == {PESSOA}
    assert all("decisão em grupo" in l["motivo"] for l in linhas)


def test_todos_os_produtos_tem_busca_filtro_e_nao_decide_nada(saidas):
    at = em_conferencia()
    at.session_state["visao"] = "Todos os produtos"
    at.run()
    assert not at.exception and len(at.dataframe) == 1 and len(at.dataframe[0].value) == 15
    assert set(at.dataframe[0].value.columns) == {"Produto", "Variação", "Preço", "Página", "Situação"}
    at.text_input(key="busca_produto").set_value("carvalho").run()
    assert 0 < len(at.dataframe[0].value) < 15
    at.selectbox(key="filtro_situacao").set_value("Confirmado").run()
    assert len(at.dataframe[0].value) == 0 and diario(saidas) == []


def test_consistentes_so_contam_como_aprovados_depois_da_confirmacao_explicita(saidas):
    from tests.unit.test_ui_jornada import com_consistentes

    at = em_conferencia()
    sessao = com_consistentes(at.session_state["sessao"], 3)
    ids = sv.consistentes_para_aprovar(sessao.lote)
    for f in sv.fila_com_adiados(sessao.lote):  # resolve todas as pendências restantes
        sessao = sv.decidir(sessao, "rejeitar", f["id"], PESSOA, "teste")
    at.session_state["sessao"] = sessao
    at.run()
    visivel = texto_visivel(at)
    assert "3 itens estão sem inconsistências" in visivel and "só contam como aprovados depois da sua confirmação" in visivel
    # sem alerta pendente, mas ainda falta a pessoa confirmar: a tela não diz que "tudo foi resolvido"
    assert "Faltam confirmar 3 itens sem inconsistências" in visivel and "Todas as pendências foram resolvidas" not in visivel
    assert "falta decidir <b>3 itens</b>" in visivel and "aprovar o lote na tela Exportar" in visivel  # o caminho até a completa
    botao(at, "Confirmar os 3 itens").click().run()
    assert any("confirme que conferiu" in e.value for e in at.error)
    next(c for c in at.checkbox if c.label.startswith("Conferi os 3 itens")).set_value(True)
    botao(at, "Confirmar os 3 itens").click().run()
    assert not at.error, [e.value for e in at.error]
    final = at.session_state["sessao"]
    assert all(final.lote.registro(i).status_validacao.value == "aprovado" for i in ids)
    assert final.lote.aprovacao is None  # aprovar os itens não aprova o lote


# ------------------------------------------------------------------------ exportar


def test_exportar_com_pendencias_e_publicacao_parcial_declarada(saidas):  # R07
    at = em_conferencia()
    botao(at, "Confirmar").click().run()  # primeiro item exige fonte: nada é aprovado
    assert at.error
    botao(at, "Rejeitar").click().run()
    botao(at, "Exportar mesmo com pendências").click().run()
    assert passo_atual(at) == "Exportar" and at.title[0].value == "Planilha pronta para baixar"
    visivel = texto_visivel(at)
    assert "14 itens ainda não foram decididos" in visivel and "publicação parcial" in visivel
    assert "uma planilha aprovada" in visivel and "ainda não há planilha aprovada" in visivel.lower()
    rotulos = [b.label for b in at.get("download_button")]
    assert rotulos == ["Baixar planilha de conferência"]  # nunca "Baixar planilha Excel" sem item aprovado


def test_exportar_com_um_item_aprovado_gera_planilha_parcial_e_nao_integral(saidas):  # R07
    at = em_conferencia()
    sessao = at.session_state["sessao"]
    alvo = next(f["id"] for f in sv.fila_com_adiados(sessao.lote) if not f["exige_fonte"])
    sessao = sv.decidir(sessao, "aprovar", alvo, PESSOA, "conferido (teste)", conferiu_evidencia=True)
    at.session_state["sessao"] = sessao
    at.session_state["etapa"] = 2
    at.run()
    assert not at.exception
    visivel = texto_visivel(at)
    assert "PUBLICAÇÃO PARCIAL" in visivel and "PUBLICAÇÃO INTEGRAL" not in visivel
    assert [b.label for b in at.get("download_button")][0] == "Baixar planilha Excel"
    (planilha,) = (saidas / "_demonstracao" / S1 / "m6").glob("priceflow_publicacao_DEMONSTRACAO_PARCIAL_*.xlsx")
    assert planilha.is_file()
    assert "Itens aprovados" in visivel and "Itens rejeitados" in visivel


def test_lote_totalmente_decidido_pede_aprovacao_e_gera_planilha_integral(saidas):  # R07
    at = em_conferencia()
    at.session_state["sessao"] = aprovar_tudo_pelo_servico(at.session_state["sessao"])
    at.session_state["etapa"] = 2
    at.run()
    assert "Aprovar o lote" in texto_visivel(at)
    assert not at.session_state["sessao"].lote.aprovacao
    botao(at, "Aprovar o lote").click().run()
    assert not at.error and at.session_state["sessao"].lote.aprovacao is not None
    visivel = texto_visivel(at)
    assert "Lote aprovado por" in visivel and "PUBLICAÇÃO INTEGRAL" in visivel
    assert list((saidas / "_demonstracao" / S1 / "m6").glob("priceflow_publicacao_DEMONSTRACAO_INTEGRAL_*.xlsx"))


def test_aprovar_o_lote_sem_nome_e_recusado(saidas):
    at = em_conferencia()
    at.session_state["sessao"] = aprovar_tudo_pelo_servico(at.session_state["sessao"])
    at.session_state["etapa"] = 2
    at.run()
    informar_nome(at, "")
    botao(at, "Aprovar o lote").click().run()
    assert any("identifique quem está decidindo" in e.value for e in at.error)
    assert at.session_state["sessao"].lote.aprovacao is None


def test_detalhes_tecnicos_de_auditoria_ficam_recolhidos_na_exportacao(saidas):
    at = em_conferencia()
    at.session_state["etapa"] = 2
    at.run()
    visivel = texto_visivel(at)
    assert not CODIGO_TECNICO.search(visivel) and "Tokens" not in visivel and "Latência" not in visivel
    recolhido = texto_visivel(at, com_recolhidos=True)
    assert "Tokens" in recolhido and "Latência" in recolhido


def test_processar_outro_documento_volta_ao_inicio(saidas):
    at = em_conferencia()
    at.session_state["etapa"] = 2
    at.run()
    botao(at, "Processar outro documento").click().run()
    assert passo_atual(at) == "Importar" and at.session_state["sessao"] is None


def test_reiniciar_demonstracao_descarta_decisoes_de_teste(saidas):
    at = em_conferencia()
    botao(at, "Rejeitar").click().run()
    assert diario(saidas)
    botao(at, "Reiniciar demonstração").click().run()
    assert diario(saidas) == [] and at.session_state["sessao"] is None and passo_atual(at) == "Importar"


@pytest.mark.parametrize("hash12", [S2, S3])
def test_os_tres_documentos_sinteticos_abrem_e_tem_itens_para_conferir(saidas, hash12):
    at = em_conferencia(hash12)
    assert not at.exception and "Pendência 1 de" in texto_visivel(at)
    botao(at, "Rejeitar").click().run()
    assert not at.exception and len(diario(saidas, hash12)) == 1


# ------------------------------------------------- planilha final em dia com cada decisão


def _planilhas(saidas: Path) -> list[Path]:
    return list((saidas / "_demonstracao" / S1 / "m6").glob("priceflow_publicacao_DEMONSTRACAO_*.xlsx"))


def test_cada_decisao_regrava_a_planilha_final_e_avanca_para_a_proxima_pendencia(saidas):  # R07
    at = em_conferencia()
    assert _planilhas(saidas) == []  # nada aprovado ainda: nada a gravar
    assert "começa a ser gravada na primeira confirmação" in texto_visivel(at)
    sessao = at.session_state["sessao"]
    alvo = next(
        f["id"] for f in sv.fila_com_adiados(sessao.lote)
        if not f["exige_fonte"] and any(e.comprovada for e in sessao.lote.registro(f["id"]).evidencias)
    )
    at.session_state["registro_atual"] = alvo
    at.run()
    botao(at, "Confirmar").click().run()
    assert not at.exception and not at.error
    (parcial,) = _planilhas(saidas)  # primeira decisão aprovada: a planilha já existe, declarada parcial
    assert "PARCIAL" in parcial.name
    visivel = texto_visivel(at)
    assert "Planilha final atualizada" in visivel and "parcial" in visivel
    assert [b.label for b in at.get("download_button")] == ["Baixar Excel parcial"]  # nunca "completa" com itens em aberto
    assert "Para baixar a planilha <b>completa</b>, falta decidir" in visivel
    assert at.title[0].value == "Confira os itens" and item_atual(at) != alvo  # segue para a próxima pendência


def test_rejeitar_nao_inventa_planilha_e_a_ultima_decisao_leva_para_exportar(saidas):  # R07
    at = em_conferencia()
    sessao = at.session_state["sessao"]
    ids = [r.id_registro for r in sessao.lote.registros]
    for i in ids[:-1]:
        sessao = sv.decidir(sessao, "rejeitar", i, PESSOA, "rejeitado (teste)")
    at.session_state["sessao"] = sessao
    at.session_state["registro_atual"] = ids[-1]
    at.run()
    assert _planilhas(saidas) == []  # só rejeições: não há o que publicar
    botao(at, "Rejeitar").click().run()
    assert not at.exception and not at.error
    assert at.title[0].value == "Planilha pronta para baixar" and passo_atual(at) == "Exportar"
    assert "Todos os itens foram decididos" in texto_visivel(at)
    assert [b.label for b in at.get("download_button")] == ["Baixar planilha de conferência"]


def test_a_ultima_aprovacao_leva_para_exportar_com_a_planilha_atualizada(saidas):  # R07
    at = em_conferencia()
    sessao = at.session_state["sessao"]
    ids = [r.id_registro for r in sessao.lote.registros]
    for i in ids[:-1]:
        sessao = sv.decidir(sessao, "rejeitar", i, PESSOA, "rejeitado (teste)")
    at.session_state["sessao"] = sessao
    at.session_state["registro_atual"] = ids[-1]
    at.run()
    det = sv.detalhe(sessao, ids[-1])
    if det["exige_fonte_para_aprovar"]:
        next(t for t in at.text_input if t.label.startswith("Fonte")).set_value("confirmação fictícia do fornecedor")
    for c in at.checkbox:
        if c.label.startswith("Conferi este valor"):
            c.set_value(True)
    botao(at, "Confirmar").click().run()
    assert not at.exception and not at.error
    assert at.title[0].value == "Planilha pronta para baixar"
    assert len(_planilhas(saidas)) == 1 and [b.label for b in at.get("download_button")][0] == "Baixar planilha Excel"
