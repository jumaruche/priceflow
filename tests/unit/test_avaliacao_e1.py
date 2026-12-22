"""Testes dos recursos da avaliação criados no E1 e da medição do trabalho humano (dados inventados)."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from evaluation import casos, medicao_humana as MH
from evaluation import comparacao as C
from evaluation import saidas as S
from tests.unit.test_avaliacao import avaliar_etapas, casos_de, preparar


# ------------------------------------------------------------ pareamento estrito × tolerante × diagnóstico


def _mover_opcao_para_grade(resposta, lote, indice):
    """Simula o erro de classificação: a opção sai de `acabamento` e vai para `grade_tecido`."""
    item = resposta["blocos"][0]["extracao"]["itens"][indice]
    reg = lote["registros"][indice]
    item["grade_tecido"], item["acabamento"] = item["acabamento"], ""
    reg["grade_tecido"], reg["acabamento"] = reg["acabamento"], None


def test_opcao_em_campo_errado_nao_pareia_nos_criterios_principais_mas_aparece_no_diagnostico(tmp_path):  # R09
    g, _, resposta, lote = preparar(tmp_path)
    indice = next(i for i, r in enumerate(g.registros) if r.acabamento)
    _mover_opcao_para_grade(resposta, lote, indice)
    id_alterado = g.registros[indice].id
    gerados = S.do_lote_m4(lote)
    principal = C.avaliar(C.parear(g.registros, gerados), g)
    assert principal["cobertura"]["numerador"] == len(g.registros) - 1
    assert principal["nao_pareados_em_ambos_os_criterios"] == [id_alterado]
    diag = C.avaliar(C.parear(g.registros, gerados, diagnostico=True), g)
    assert diag["pareados_so_com_opcao_em_outro_campo"] == [id_alterado]
    assert diag["nao_pareados_em_ambos_os_criterios"] == []
    # o principal não muda por causa do diagnóstico
    assert principal["pareados_so_com_opcao_em_outro_campo"] == []


def test_marca_de_nota_fica_sem_par_no_estrito_e_com_par_no_tolerante_e_registro_ausente_fica_sem_par_nos_dois(tmp_path):
    g, _, resposta, lote = preparar(tmp_path, 1)
    i_marca = next(i for i, r in enumerate(g.registros) if r.id == "ORV-30|Pátina cinza")
    lote["registros"][i_marca]["acabamento"] = "Pátina cinza*"
    ausente = next(i for i in range(len(g.registros)) if i != i_marca)
    id_ausente = g.registros[ausente].id
    del lote["registros"][ausente]
    m = C.avaliar(C.parear(g.registros, S.do_lote_m4(lote)), g)
    assert set(m["nao_pareados_criterio_estrito"]["esperados"]) == {"ORV-30|Pátina cinza", id_ausente}
    assert m["nao_pareados_criterio_tolerante"]["esperados"] == [id_ausente]
    assert m["nao_pareados_em_ambos_os_criterios"] == [id_ausente]
    assert m["pareados_so_com_tolerancia"] == ["ORV-30|Pátina cinza"]


# ------------------------------------------------------------ continuidade


def test_continuidade_conta_cada_registro_uma_vez_entre_paginas_ou_na_pagina(tmp_path):  # R09 R10
    _, _, c = casos_de(tmp_path)
    todos = {x["id"] for x in c["casos"]["continuidade_de_produto"]}
    entre = {x["id"] for x in c["casos"]["continuidade_entre_paginas"]}
    na = {x["id"] for x in c["casos"]["continuidade_na_pagina"]}
    assert todos == entre | na and not (entre & na)
    assert entre  # o documento sintético 0 tem produto que continua em outra página


def test_continuidade_com_registro_ausente_conta_como_erro(tmp_path):  # R09
    g, _, resposta, lote = preparar(tmp_path)
    _, _, c = casos_de(tmp_path)
    alvo = c["casos"]["continuidade_de_produto"][0]["id"]
    codigo, _, opcao = alvo.partition("|")
    lote["registros"] = [
        r for r in lote["registros"] if not (r["codigo"] == codigo and (r.get("acabamento") or r.get("grade_tecido")) == opcao)
    ]
    resposta2 = copy.deepcopy(resposta)
    ra = C.parear(g.registros, S.da_resposta_bruta(resposta2))
    rb = C.parear(g.registros, S.do_lote_m4(lote))
    bloqueio = {r.id: {"aprovacao_sem_fonte_aceita": False} for r in g.registros if r.revisao_obrigatoria}
    c2 = casos.avaliar_casos(g, ra, rb, bloqueio)
    erro = next(x for x in c2["casos"]["continuidade_de_produto"] if x["id"] == alvo)
    assert erro["correto"] is False


# ------------------------------------------------------------ vigência do preço × variação


def test_vigencia_corrente_vem_dos_periodos_na_data_de_referencia(tmp_path):  # R17 R18
    g, _, _, lote = preparar(tmp_path)
    rb = C.parear(g.registros, S.do_lote_m4(lote))
    v = casos.avaliar_vigencias(g, rb)
    assert {"vigencia_corrente_inicio", "vigencia_corrente_fim"} <= set(v)
    assert v["vigencia_corrente_fim"]["denominador"] == len(g.registros)


def test_registro_completo_refinado_so_muda_o_criterio_de_vigencia(tmp_path):
    g, _, resposta, lote = preparar(tmp_path)
    _, _, ma, mb = avaliar_etapas(g, resposta, lote)
    for chave in ("acuracia_registro_completo", "acuracia_registro_completo_criterio_refinado"):
        assert chave in mb
    assert mb["ids_com_divergencia_criterio_refinado"] is not None


# ------------------------------------------------------------ medição do trabalho humano


def _entradas(respostas):
    it = iter(respostas)
    return lambda _prompt="": next(it)


def test_medicao_usa_o_intervalo_entre_dois_enter_e_registra_a_origem_e_o_rotulo(tmp_path):
    relogio = iter([100.0, 160.5])
    arquivo = tmp_path / "m.jsonl"
    m = MH.cronometrar(
        "P01", "transcricao_manual", "S1", arquivo,
        entrada=_entradas(["", "", "15", "sem pausa"]), relogio=lambda: next(relogio),
    )
    assert m.segundos == 60.5 and m.registros_tratados == 15 and m.origem_do_tempo == "cronometro_do_programa"
    lida = MH.ler(arquivo)
    assert lida == [m]
    assert "Não representa indicadores reais da empresa" in lida[0].rotulo


@pytest.mark.parametrize(
    "campo, valor",
    [("etapa", "outra_etapa"), ("participante", " "), ("documento", ""), ("registros_tratados", 0), ("segundos", 0)],
)
def test_medicao_invalida_e_recusada_e_nada_e_completado(tmp_path, campo, valor):
    args = dict(participante="P01", etapa="aprovacao", documento="S1", registros_tratados=3, segundos=10.0)
    args[campo] = valor
    with pytest.raises(ValueError):
        MH.registrar_tempo_informado(arquivo=tmp_path / "m.jsonl", **args)
    assert not (tmp_path / "m.jsonl").exists()


def test_resumo_sem_medicao_diz_nao_medido_e_nunca_inventa_tempo(tmp_path):
    resumo = MH.resumir([])
    assert all(v == "não medido" for v in resumo["etapas"].values())
    assert MH.comparacao_transcricao_x_ferramenta(resumo) == "não medido"
    assert "empresa" in resumo["rotulo"]


def test_resumo_calcula_so_do_que_foi_registrado_e_compara_no_mesmo_documento(tmp_path):
    arq = tmp_path / "m.jsonl"
    MH.registrar_tempo_informado("P01", "transcricao_manual", "S1", 10, 300, arq)
    MH.registrar_tempo_informado("P02", "conferencia_com_ferramenta", "S1", 10, 100, arq)
    resumo = MH.resumir(MH.ler(arq))
    assert resumo["etapas"]["transcricao_manual"]["segundos_por_registro_agregado"] == 30.0
    assert resumo["etapas"]["conferencia_com_ferramenta"]["segundos_por_registro_agregado"] == 10.0
    assert resumo["etapas"]["aprovacao"] == "não medido"
    assert "30.0 s/registro" in MH.comparacao_transcricao_x_ferramenta(resumo)

    MH.registrar_tempo_informado("P03", "aprovacao", "S2", 5, 50, arq)
    outro = tmp_path / "n.jsonl"
    MH.registrar_tempo_informado("P01", "transcricao_manual", "S1", 10, 300, outro)
    MH.registrar_tempo_informado("P02", "conferencia_com_ferramenta", "S2", 10, 100, outro)
    assert MH.comparacao_transcricao_x_ferramenta(MH.resumir(MH.ler(outro))).startswith("não medido")


def test_modulo_de_medicao_nao_simula_tempo_nem_chama_api():
    texto = Path(MH.__file__).read_text(encoding="utf-8")
    for proibido in ("import random", "anthropic", "priceflow", "sleep("):
        assert proibido not in texto


# ------------------------------------------------------------ v3: avaliação dos recursos novos


def _lote_v3(lote):
    """Marca o lote de teste como se viesse da v3 (campos novos, sem ambiguidade)."""
    novo = copy.deepcopy(lote)
    for r in novo["registros"]:
        r["vigencia_da_tabela_inicio"], r["vigencia_da_tabela_fim"] = r["vigencia_inicio"], r["vigencia_fim"]
        r["classificacao_da_variacao"] = []
    return novo


def test_vigencia_da_tabela_e_comparada_so_nos_registros_sem_periodo_especial(tmp_path):  # R17
    g, _, _, lote = preparar(tmp_path)
    lote = _lote_v3(lote)
    v = casos.avaliar_vigencias(g, C.parear(g.registros, S.do_lote_m4(lote)))
    assert v["vigencia_da_tabela_fim"]["taxa"] == 1.0
    lote["registros"][0]["vigencia_da_tabela_fim"] = "2031-12-31"  # fim inventado
    v = casos.avaliar_vigencias(g, C.parear(g.registros, S.do_lote_m4(lote)))
    assert v["vigencia_da_tabela_fim"]["taxa"] < 1.0
    anterior = casos.avaliar_vigencias(g, C.parear(g.registros, S.do_lote_m4(preparar(tmp_path)[3])))
    assert anterior["vigencia_da_tabela_fim"] is None  # lote de versão anterior: campo não existe


def test_anomalia_com_pouca_referencia_conta_como_deteccao_equivalente(tmp_path):  # R11
    assert "PRECO_ATIPICO_POUCA_REFERENCIA" in casos._equivalentes("PRECO_ATIPICO")
    assert casos._equivalentes("DESCONTINUACAO_PROGRAMADA") == ("DESCONTINUACAO_PROGRAMADA",)
    assert casos._equivalentes(None) == ()


def test_alerta_geral_do_registro_nao_conta_como_sinalizacao_da_excecao(tmp_path):
    def com_ambiguidade(lote):
        novo = copy.deepcopy(lote)
        for r in novo["registros"]:
            r["motivo_alerta"].append({"codigo": "CLASSIFICACAO_DE_VARIACAO_AMBIGUA", "severidade": "atencao", "explicacao": "t"})
        return novo

    g, rb, c = casos_de(tmp_path)
    base = casos.matriz_de_excecoes(g, rb, c)
    g2, rb2, c2 = casos_de(tmp_path, com_ambiguidade)
    depois = casos.matriz_de_excecoes(g2, rb2, c2)
    assert depois["sinalizadas_para_revisao"] == base["sinalizadas_para_revisao"]
    assert depois["falhas_silenciosas"] == base["falhas_silenciosas"]
    assert depois["alertas_de_atencao_ou_critico_alem_do_esperado"] == base["alertas_de_atencao_ou_critico_alem_do_esperado"]


def test_classificacao_da_variacao_separa_sinalizada_de_nao_sinalizada(tmp_path):
    from evaluation import executar

    g, _, resposta, lote = preparar(tmp_path)
    lote = _lote_v3(lote)
    alvo = next(i for i, r in enumerate(g.registros) if r.acabamento)
    reg = lote["registros"][alvo]
    reg["grade_tecido"], reg["acabamento"] = reg["acabamento"], None  # opção em outro campo
    outro = next(i for i in range(len(g.registros)) if i != alvo)
    lote["registros"][outro]["classificacao_da_variacao"] = [{"campo": "acabamento", "valor": "x", "ambigua": True}]
    rb = C.parear(g.registros, S.do_lote_m4(lote), True)
    r = executar._classificacao(rb)
    assert r["disponivel"] and r["campo_diferente_do_gabarito_e_sinalizado"]["numerador"] == 0
    assert r["campo_diferente_do_gabarito_sem_sinalizacao"] == [g.registros[alvo].id]  # divergência sem sinalização
    assert r["registros_sinalizados_ambiguos"]["numerador"] == 1
    reg["classificacao_da_variacao"] = [{"campo": "grade_tecido", "valor": "x", "ambigua": True}]
    r = executar._classificacao(C.parear(g.registros, S.do_lote_m4(lote), True))
    assert r["campo_diferente_do_gabarito_e_sinalizado"]["numerador"] == 1 and not r["campo_diferente_do_gabarito_sem_sinalizacao"]


def test_classificacao_indisponivel_em_lote_de_versao_anterior(tmp_path):
    from evaluation import executar

    g, _, _, lote = preparar(tmp_path)
    assert executar._classificacao(C.parear(g.registros, S.do_lote_m4(lote), True)) == {"disponivel": False}
