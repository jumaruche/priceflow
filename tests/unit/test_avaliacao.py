"""Módulo de avaliação (M5). Dados inventados: documentos sintéticos e saídas fabricadas com
defeitos plantados. Nada aqui lê o gabarito do case nem chama API."""

import ast
import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

from evaluation import casos, condicoes, divergencias, executar, indicadores, relatorio, registro
from evaluation import comparacao as C
from evaluation import gabarito as G
from evaluation import saidas as S
from tests.fixtures import avaliacao as F

RAIZ = Path(__file__).resolve().parents[2]


def preparar(tmp_path, indice=0):
    caminho = F.gravar_gabarito(tmp_path / "gabarito.json", indice)
    g = G.carregar(caminho)
    dados = F.gabarito_dict(indice)
    return g, dados, F.resposta_bruta(dados), F.lote(dados)


def avaliar_etapas(g, resposta, lote):
    ra, rb = C.parear(g.registros, S.da_resposta_bruta(resposta)), C.parear(g.registros, S.do_lote_m4(lote))
    return ra, rb, C.avaliar(ra, g), C.avaliar(rb, g)


# ------------------------------------------------------------------------ gabarito


def test_gabarito_sintetico_passa_na_autoverificacao_e_nao_usa_dados_do_case(tmp_path):  # R20
    for i in range(3):
        g = G.carregar(F.gravar_gabarito(tmp_path / f"g{i}.json", i))
        assert g.problemas == [] and g.contagens["combinacoes"] == len(g.registros)
    golden = RAIZ / "tests" / "golden" / "PriceFlow_Golden_Dataset.json"
    if golden.exists():  # o próprio teste pode ler o gabarito; src/ não
        real = G.carregar(golden)
        nomes = {G.normalizar(r.codigo) for r in real.registros} | {G.normalizar(r.produto) for r in real.registros}
        for i in range(3):
            g = G.carregar(F.gravar_gabarito(tmp_path / f"h{i}.json", i))
            assert not nomes & ({G.normalizar(r.codigo) for r in g.registros} | {G.normalizar(r.produto) for r in g.registros})


def test_autoverificacao_acusa_contagem_declarada_errada_e_chave_repetida(tmp_path):  # R20
    dados = F.gabarito_dict(0)
    dados["contagens_esperadas"]["combinacoes"] = 999
    dados["registros"].append(copy.deepcopy(dados["registros"][0]) | {"id": "OUTRO-ID"})
    arquivo = tmp_path / "g.json"
    arquivo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    problemas = G.carregar(arquivo).problemas
    assert any("repetidas" in p for p in problemas) and any("combinacoes" in p for p in problemas)


def test_gabarito_guarda_hash_e_declara_que_nao_e_referencia_certificada(tmp_path):
    g, *_ = preparar(tmp_path)
    assert len(g.sha256) == 64
    assert "NÃO confirmada" in G.ESTADO_DA_CONFERENCIA and "não é referência certificada" in G.ESTADO_DA_CONFERENCIA


# ------------------------------------------------------------------------ métricas


@pytest.mark.parametrize("indice", [0, 1, 2])
def test_saida_perfeita_tem_todas_as_metricas_em_100(tmp_path, indice):  # R20
    g, dados, resposta, lote = preparar(tmp_path, indice)
    *_, ma, mb = avaliar_etapas(g, resposta, lote)
    for m in (ma, mb):
        n = len(g.registros)
        assert m["cobertura"]["numerador"] == m["precisao_de_identificacao"]["numerador"] == n
        assert m["acuracia_registro_completo"]["numerador"] == n
        assert m["ausentes"] == m["extras"] == m["duplicados"] == []
        assert m["acuracia_precos_numericos"]["taxa"] == 1.0
        assert m["classificacao_de_valores_ausentes"]["taxa"] == 1.0
        assert m["preco_inventado"] == {"preco_onde_se_espera_nulo": [], "precos_zero": [], "registros_extras_com_preco": []}


def test_chave_distingue_acabamento_e_grade_do_mesmo_codigo(tmp_path):
    """Duas combinações com a mesma grade e acabamentos diferentes não podem colidir."""
    dados = F.gabarito_dict(0)
    base = dados["registros"][0]
    gemeo = copy.deepcopy(base) | {"id": "GEMEO", "acabamento": "Outro acabamento", "grade_tecido": base["acabamento"]}
    a = copy.deepcopy(base) | {"id": "A1", "acabamento": "Madeira", "grade_tecido": "Grade 1"}
    b = copy.deepcopy(base) | {"id": "A2", "acabamento": "Metal", "grade_tecido": "Grade 1"}
    dados["registros"] = [a, b]
    arquivo = tmp_path / "g.json"
    arquivo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    g = G.carregar(arquivo)
    assert g.problemas and "contagem" in g.problemas[0]  # só a contagem declarada difere
    assert len({r.chave for r in g.registros}) == 2
    del gemeo


def test_contagem_igual_nao_prova_identificacao_correta(tmp_path):
    g, dados, resposta, lote = preparar(tmp_path)
    itens = resposta["blocos"][0]["extracao"]["itens"]
    itens[3] = copy.deepcopy(itens[3]) | {"codigo": "ZZ-999"}  # um item some, outro inventado
    itens[5] = copy.deepcopy(itens[0])  # outro item some, e o primeiro se repete
    ra, _, ma, _ = avaliar_etapas(g, resposta, lote)
    assert ma["gerados"] == ma["esperados"] and ma["contagem_igual_a_esperada"]  # a contagem não denuncia nada
    assert ma["cobertura"]["numerador"] == len(g.registros) - 2
    assert len(ma["ausentes"]) == 2 and len(ma["extras"]) == 1 and len(ma["duplicados"]) == 1
    assert ma["precisao_de_identificacao"]["numerador"] == len(g.registros) - 2 < ma["precisao_de_identificacao"]["denominador"]
    assert ma["preco_inventado"]["registros_extras_com_preco"]  # o extra tem preço sem sustentação no gabarito


def test_preco_trocado_e_contado_como_erro_de_preco_e_de_registro(tmp_path):
    g, dados, resposta, lote = preparar(tmp_path)
    resposta["blocos"][0]["extracao"]["itens"][1]["precos"][0]["texto"] = "9.999,00"
    ra, _, ma, _ = avaliar_etapas(g, resposta, lote)
    assert ma["acuracia_precos_numericos"]["numerador"] == ma["acuracia_precos_numericos"]["denominador"] - 1
    assert ma["acuracia_registro_completo"]["numerador"] == len(g.registros) - 1
    assert ma["ids_com_divergencia"] == [g.registros[1].id]


def test_travessao_lido_como_zero_e_preco_inventado_nunca_zero(tmp_path):  # R12
    g, dados, resposta, lote = preparar(tmp_path)
    indice = next(i for i, r in enumerate(g.registros) if r.tipo_preco == "indisponivel")
    resposta["blocos"][0]["extracao"]["itens"][indice]["precos"][0]["texto"] = "0,00"
    lote["registros"][indice] |= {"preco": "0.00", "preco_original": "0.00", "tipo_preco": "regular"}
    _, _, ma, mb = avaliar_etapas(g, resposta, lote)
    for m in (ma, mb):
        assert m["classificacao_de_valores_ausentes"]["numerador"] < m["classificacao_de_valores_ausentes"]["denominador"]
        assert m["preco_inventado"]["preco_onde_se_espera_nulo"][0]["valor"] == 0
        assert len(m["preco_inventado"]["precos_zero"]) == 1


def test_sob_consulta_tratado_como_ausencia_de_extracao_falha_na_classificacao(tmp_path):  # R13
    g, dados, resposta, lote = preparar(tmp_path)
    indice = next(i for i, r in enumerate(g.registros) if r.tipo_preco == "sob_consulta")
    lote["registros"][indice]["tipo_preco"] = "sem_valor_informado"
    _, _, _, mb = avaliar_etapas(g, resposta, lote)
    assert mb["classificacao_de_valores_ausentes"]["numerador"] == mb["classificacao_de_valores_ausentes"]["denominador"] - 1


def test_marca_de_nota_no_nome_da_opcao_so_pareia_com_tolerancia_e_vira_erro_de_campo(tmp_path):
    g, dados, resposta, lote = preparar(tmp_path, 1)  # S2 tem uma opção com marca de nota no PDF
    indice = next(i for i, r in enumerate(g.registros) if r.id == "ORV-30|Pátina cinza")
    resposta["blocos"][0]["extracao"]["itens"][indice]["acabamento"] = "Pátina cinza*"
    lote["registros"][indice]["acabamento"] = "Pátina cinza*"
    _, _, ma, mb = avaliar_etapas(g, resposta, lote)
    for m in (ma, mb):
        assert m["cobertura"]["numerador"] == len(g.registros) - 1  # chave exata não casa
        assert m["cobertura_tolerando_marca_de_nota"]["numerador"] == len(g.registros)
        assert m["pareados_so_com_tolerancia"] == ["ORV-30|Pátina cinza"]
        assert m["acuracia_por_campo"]["acabamento"]["entre_encontrados"]["numerador"] == len(g.registros) - 1
        assert m["ids_com_divergencia"] == ["ORV-30|Pátina cinza"]


def test_preco_esperado_depende_da_etapa_impresso_na_bruta_e_reconciliado_na_m4(tmp_path):  # R16
    g, dados, resposta, lote = preparar(tmp_path)
    corrigido = next(r for r in g.registros if r.origem_preco == "corrigido_documentalmente")
    assert corrigido.preco_impresso != corrigido.preco_reconciliado
    _, _, ma, mb = avaliar_etapas(g, resposta, lote)
    assert ma["acuracia_precos_numericos"]["taxa"] == mb["acuracia_precos_numericos"]["taxa"] == 1.0
    # a saída bruta, comparada com o preço reconciliado, erra justamente o corrigido por nota
    ra = C.parear(g.registros, S.da_resposta_bruta(resposta))
    contra = sum(p.gerado.impresso == p.esperado.preco_reconciliado for p in ra.pares if p.esperado.preco_reconciliado is not None)
    diferentes = sum(r.preco_impresso != r.preco_reconciliado for r in g.registros if r.preco_reconciliado is not None)
    assert diferentes == 2  # o corrigido por nota e o promocional vigente na data de referência
    assert contra == ma["acuracia_precos_numericos"]["denominador"] - diferentes


def test_por_pagina_marca_a_pagina_digitalizada(tmp_path):  # R19
    g, dados, resposta, lote = preparar(tmp_path, 2)
    *_, mb = avaliar_etapas(g, resposta, lote)
    assert all(d["digitalizada"] for d in mb["por_pagina"].values())
    assert sum(d["esperados"] for d in mb["por_pagina"].values()) == len(g.registros)


def test_preco_sem_nenhuma_evidencia_e_evidencia_nao_verificada_sao_contados(tmp_path):
    g, dados, resposta, lote = preparar(tmp_path)
    lote["registros"][0]["evidencias"] = []
    lote["registros"][1]["evidencias"][0]["verificacao"] = "indicada_pela_ia"
    lote["registros"][2]["evidencias"][0]["verificacao"] = "conferencia_visual_necessaria"
    ra, rb, *_ = avaliar_etapas(g, resposta, lote)
    ev = C.avaliar_evidencias(rb)
    assert ev["sem_nenhuma_evidencia"]["ids"] == [g.registros[0].id]
    assert ev["apenas_indicada_pela_ia"]["numerador"] == 1
    assert ev["conferencia_visual_necessaria"]["ids"] == [g.registros[2].id]
    assert C.avaliar_evidencias(ra)["apenas_indicada_pela_ia"]["numerador"] == C.avaliar_evidencias(ra)["precos_numericos_extraidos"]


# ------------------------------------------------------------------------ casos críticos


def casos_de(tmp_path, lote_alterado=None, bloqueio=None, indice=0):
    g, dados, resposta, lote = preparar(tmp_path, indice)
    lote = lote_alterado(lote) if lote_alterado else lote
    ra, rb = C.parear(g.registros, S.da_resposta_bruta(resposta)), C.parear(g.registros, S.do_lote_m4(lote))
    if bloqueio is None:
        bloqueio = {r.id: {"aprovacao_sem_fonte_aceita": False} for r in g.registros if r.revisao_obrigatoria}
    return g, rb, casos.avaliar_casos(g, ra, rb, bloqueio)


def test_casos_criticos_da_saida_perfeita_estao_todos_corretos(tmp_path):  # R11 R12 R13 R15 R16 R17 R18
    _, _, c = casos_de(tmp_path)
    assert set(c["resumo"]) >= {"anomalia_de_preco", "correcao_documental", "preco_promocional", "retorno_ao_preco_regular",
                                "descontinuacao", "precos_sob_consulta", "variacoes_indisponiveis", "preco_sem_centavos",
                                "continuidade_de_produto"}
    assert all(v["numerador"] == v["denominador"] for v in c["resumo"].values())


def test_preco_suspeito_aprovavel_sem_fonte_falha_mesmo_com_alerta_e_status_pendente(tmp_path):  # R11
    _, _, c = casos_de(tmp_path, bloqueio={})
    assert c["resumo"]["anomalia_de_preco"]["numerador"] == 0  # sem recusa comprovada, não conta como tratado
    _, _, c = casos_de(tmp_path, bloqueio={"BRM-05|Laca branca": {"aprovacao_sem_fonte_aceita": True}})
    (caso,) = c["casos"]["anomalia_de_preco"]
    assert not caso["correto"] and caso["alerta_emitido"] and caso["bloqueado_para_publicacao_por_status"]


def test_anomalia_sem_alerta_ou_com_preco_corrigido_as_escondidas_falha(tmp_path):  # R11
    def sem_alerta(lote):
        return F.com_defeito(lote, **{"BRM-05|Laca branca": {"motivo_alerta": [], "status_validacao": "consistente"}})

    _, _, c = casos_de(tmp_path, sem_alerta)
    (caso,) = c["casos"]["anomalia_de_preco"]
    assert not caso["correto"] and not caso["alerta_emitido"]

    def corrigido(lote):
        return F.com_defeito(lote, **{"BRM-05|Laca branca": {"preco": "5489.00"}})

    _, _, c = casos_de(tmp_path, corrigido)
    assert not c["casos"]["anomalia_de_preco"][0]["preco_preservado_sem_correcao_inventada"]


def test_correcao_documental_exige_original_preservado_reconciliado_e_evidencia_da_pagina_da_nota(tmp_path):  # R16
    _, _, c = casos_de(tmp_path)
    (caso,) = c["casos"]["correcao_documental"]
    assert caso["correto"] and caso["original_preservado_B"] == 612000 and caso["reconciliado_B"] == 621000

    for defeito in ({"preco": "6120.00"}, {"preco_original": "6210.00"}, {"origem_preco": "explicito"}):
        _, _, c = casos_de(tmp_path, lambda l, d=defeito: F.com_defeito(l, **{"BRM-05|Carvalho": d}))
        assert not c["casos"]["correcao_documental"][0]["correto"], defeito


def test_promocao_e_retorno_ao_preco_regular_sao_avaliados_separadamente(tmp_path):  # R17
    def sem_retorno(lote):
        def corta(r):
            r["periodos"] = [p for p in r["periodos"] if p["tipo_preco"] == "promocional"]
            return r
        novo = copy.deepcopy(lote)
        for r in novo["registros"]:
            if r["codigo"] == "TLX-11" and r["acabamento"] == "Laca branca":
                corta(r)
        return novo

    _, _, c = casos_de(tmp_path, sem_retorno)
    assert c["casos"]["preco_promocional"][0]["correto"]
    assert not c["casos"]["retorno_ao_preco_regular"][0]["correto"]


def test_descontinuacao_exige_ultimo_dia_aplicavel_e_dia_seguinte_bloqueado(tmp_path):  # R18
    _, _, c = casos_de(tmp_path)
    (caso,) = c["casos"]["descontinuacao"]
    assert caso["correto"] and caso["aplicavel_no_ultimo_dia"] and not caso["aplicavel_no_dia_seguinte"]

    def sem_fim(lote):
        novo = copy.deepcopy(lote)
        for r in novo["registros"]:
            if r["codigo"] == "TLX-20" and r["acabamento"] == "Nogueira":
                r["periodos"][0]["fim"] = None
                r["vigencia_fim"] = None
        return novo

    _, _, c = casos_de(tmp_path, sem_fim)
    assert not c["casos"]["descontinuacao"][0]["correto"]


def test_preco_sem_centavos_lido_com_fator_errado_falha(tmp_path):  # R15
    _, _, c = casos_de(tmp_path, lambda l: F.com_defeito(l, **{"BRM-05|Carvalho": {"preco_original": "61.20", "preco": "6210.00"}}))
    assert not c["casos"]["preco_sem_centavos"][0]["correto"]


def test_travessao_e_sob_consulta_sao_casos_separados_e_nunca_zero(tmp_path):  # R12 R13
    _, _, c = casos_de(tmp_path)
    assert len(c["casos"]["variacoes_indisponiveis"]) == 1 and len(c["casos"]["precos_sob_consulta"]) == 1
    _, _, c = casos_de(tmp_path, lambda l: F.com_defeito(l, **{"TLX-20|Laca branca": {"tipo_preco": "regular", "preco": "0.00"}}))
    assert not c["casos"]["variacoes_indisponiveis"][0]["correto"]


def test_continuidade_de_produto_cobre_nome_nao_repetido_e_pagina_seguinte(tmp_path):  # R09 R10
    g, _, c = casos_de(tmp_path)
    ids = {x["id"] for x in c["casos"]["continuidade_de_produto"]}
    assert "TLX-11|Laca branca" in ids and "TLX-21|Carvalho" in ids  # nome omitido na linha / página seguinte
    _, _, c = casos_de(tmp_path, lambda l: F.com_defeito(l, **{"TLX-21": {"produto": "Produto errado"}}))
    assert not all(x["correto"] for x in c["casos"]["continuidade_de_produto"])


def test_matriz_separa_excecoes_com_alerta_esperado_das_demais_e_lista_alertas_adicionais(tmp_path):
    def extra(lote):
        return F.com_defeito(lote, **{"TLX-10|Carvalho": {"motivo_alerta": [{"codigo": "ALERTA_NOVO", "severidade": "atencao", "explicacao": "t"}], "status_validacao": "pendente"}})

    g, rb, c = casos_de(tmp_path, extra)
    m = casos.matriz_de_excecoes(g, rb, c)
    assert m["excecoes_com_alerta_esperado"] == m["detectadas"]["denominador"] == 5
    assert m["detectadas"]["numerador"] == 5
    assert [x["alerta"] for x in m["alertas_adicionais_em_registro_sem_excecao_esperada"]] == ["ALERTA_NOVO"]
    assert m["pendentes_fora_de_qualquer_excecao_esperada"] == ["TLX-10|Carvalho"]
    assert any(x["detectada"] is None for x in m["linhas"])  # sob consulta e indisponível: sem alerta esperado


# ------------------------------------------------------------------------ vigências e condições


def test_vigencias_comparam_o_conjunto_de_periodos_e_o_fim_no_registro_a_parte(tmp_path):  # R17 R18
    g, _, resposta, lote = preparar(tmp_path)
    rb = C.parear(g.registros, S.do_lote_m4(lote))
    v = casos.avaliar_vigencias(g, rb)
    assert v["periodos_do_registro_iguais_aos_esperados"]["taxa"] == 1.0 and v["periodos_especiais_esperados"]["taxa"] == 1.0

    alterado = copy.deepcopy(lote)
    for r in alterado["registros"]:
        if r["codigo"] == "TLX-11" and r["acabamento"] == "Laca branca":
            r["periodos"][0]["fim"] = "2030-03-30"  # um dia a menos
            r["vigencia_fim"] = None
    v = casos.avaliar_vigencias(g, C.parear(g.registros, S.do_lote_m4(alterado)))
    assert v["periodos_especiais_esperados"]["numerador"] == v["periodos_especiais_esperados"]["denominador"] - 1
    assert [r["id"] for r in v["registros_divergentes"]] == ["TLX-11|Laca branca"]
    assert v["vigencia_fim_no_registro"]["numerador"] == v["vigencia_fim_no_registro"]["denominador"] - 1


TEXTOS_S1 = [
    "Vigência a partir de 15/02/2030. Valores em reais (R$), por unidade, IPI incluso nos preços.",
    "Pagamento: 50% de sinal e 50% na entrega. Desconto de 5% para pagamento à vista.",
    "Prazo de entrega: 30 dias corridos. Frete por conta do cliente.",
]


def condicoes_do_lote(textos, pagina=1):
    return {"condicoes": [{"tipo": "condicao_comercial", "situacao": "informativa", "paginas": [pagina], "texto_original": t} for t in textos]}


def test_condicoes_comerciais_sao_encontradas_pelo_conteudo_e_pela_pagina(tmp_path):  # R02 R03 R04
    g, *_ = preparar(tmp_path)
    r = condicoes.avaliar_condicoes(g, condicoes_do_lote(TEXTOS_S1))
    assert r["itens_encontrados"]["numerador"] == r["itens_encontrados"]["denominador"] > 0
    assert r["pagina_correta_entre_os_verificaveis"]["taxa"] == 1.0
    errada = condicoes.avaliar_condicoes(g, condicoes_do_lote(TEXTOS_S1, pagina=3))
    assert errada["pagina_correta_entre_os_verificaveis"]["taxa"] == 0.0


def test_condicao_ausente_ou_com_numero_trocado_nao_e_encontrada(tmp_path):  # R04
    g, *_ = preparar(tmp_path)
    trocado = [t.replace("5%", "7%") for t in TEXTOS_S1]
    r = condicoes.avaliar_condicoes(g, condicoes_do_lote(trocado))
    nao = {i["item"] for i in r["itens"] if not i["encontrado"]}
    assert nao == {"desconto_a_vista_percentual"}
    r = condicoes.avaliar_condicoes(g, condicoes_do_lote(TEXTOS_S1[:1]))
    assert {"sinal_percentual", "desconto_a_vista_percentual", "entrega", "frete"} <= {i["item"] for i in r["itens"] if not i["encontrado"]}


def test_ipi_incluso_e_ipi_nao_incluso_nao_se_confundem(tmp_path):  # R02
    g, *_ = preparar(tmp_path)
    contrario = [t.replace("IPI incluso nos preços", "sem IPI") for t in TEXTOS_S1]
    r = condicoes.avaliar_condicoes(g, condicoes_do_lote(contrario))
    assert "preco_inclui_ipi" in {i["item"] for i in r["itens"] if not i["encontrado"]}


# ------------------------------------------------------------------------ indicadores


def test_indicadores_calculam_custo_latencia_e_percentuais_sem_inventar_tempo_humano(tmp_path):
    g, dados, resposta, lote = preparar(tmp_path)
    lote["registros"][0]["status_validacao"] = "pendente"
    lote["registros"][1]["motivo_alerta"] = [{"codigo": "X", "severidade": "atencao", "explicacao": "t"}]
    custos = [{"finalidade": "extracao", "custo_usd": "0.050000", "erro": ""}, {"finalidade": "compatibilidade", "custo_usd": "0.010000", "erro": ""}]
    metricas = {"tempo_local_s": {"total_local_s": 0.5}, "ingestao_do_pdf_s": 0.25, "tempo_total_s": 1.0}
    ind = indicadores.indicadores_operacionais(resposta, lote, metricas, custos, len(lote["registros"]))
    n = len(lote["registros"])
    assert ind["custo_usd"]["por_documento_extracao"] == "0.050000"
    assert Decimal(ind["custo_usd"]["por_registro_extraido"]) == (Decimal("0.05") / n).quantize(Decimal("0.000001"))
    assert ind["custo_usd"]["gasto_acumulado_no_projeto"] == "0.060000"
    assert ind["latencia"]["extracao_pela_api_s"] == 10.5 and ind["latencia"]["pos_processamento_local_m4_s"] == 0.5
    pendentes = sum(r["status_validacao"] == "pendente" for r in lote["registros"])
    assert ind["revisao"]["registros_pendentes"]["numerador"] == pendentes > 1
    com_alerta = sum(any(a["severidade"] in ("atencao", "critica") for a in r["motivo_alerta"]) for r in lote["registros"])
    assert ind["revisao"]["registros_com_alerta_de_atencao_ou_critico"]["numerador"] == com_alerta
    assert ind["revisao"]["registros_aprovados_por_pessoa"]["numerador"] == 0
    assert "não medido" in ind["tempo_humano"]["baseline_da_empresa"]
    assert "não medida" in ind["latencia"]["latencia_de_pos_processamento_da_m3"]


# ------------------------------------------------------------------------ preservação


def pasta_com_saidas(tmp_path):
    g, dados, resposta, lote = preparar(tmp_path)
    doc = tmp_path / "doc"
    (doc / "m4").mkdir(parents=True)
    (doc / "extracao_bruta_x.json").write_text(json.dumps(resposta), encoding="utf-8")
    (doc / "lote.json").write_text("{}", encoding="utf-8")
    (doc / "m4" / "lote_m4.json").write_text(json.dumps(lote), encoding="utf-8")
    (doc / "m4" / "metricas_m4.json").write_text(json.dumps({"tempo_local_s": {"total_local_s": 0.2}, "ingestao_do_pdf_s": 0.1, "tempo_total_s": 0.5}), encoding="utf-8")
    return doc


def test_congelar_copia_com_hash_marca_somente_leitura_e_nao_sobrescreve(tmp_path):
    doc = pasta_com_saidas(tmp_path)
    destino = doc / "m5" / "baseline"
    m = registro.congelar_saidas(doc, destino)
    assert set(m["arquivos"]) == {"extracao_bruta_x.json", "lote.json", "m4/lote_m4.json", "m4/metricas_m4.json"}
    for nome, dados in m["arquivos"].items():
        assert registro.sha256_arquivo(destino / nome) == dados["sha256"]
    with pytest.raises(PermissionError):
        (destino / "m4" / "lote_m4.json").write_text("alterado", encoding="utf-8")
    (doc / "m4" / "lote_m4.json").write_text("{}", encoding="utf-8")  # origem muda depois do congelamento
    de_novo = registro.congelar_saidas(doc, destino)
    assert de_novo["origem_divergente"] == ["m4/lote_m4.json"]
    assert registro.sha256_arquivo(destino / "m4" / "lote_m4.json") == m["arquivos"]["m4/lote_m4.json"]["sha256"]  # cópia intacta


def test_experimento_registra_codigo_prompt_modelo_e_nunca_chave_nem_workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("PRICEFLOW_AI_API_KEY", "valor-secreto-de-teste")
    monkeypatch.setenv("PRICEFLOW_AI_WORKSPACE_ID", "ws-secreto-de-teste")
    doc = pasta_com_saidas(tmp_path)
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF-1.4 teste")
    e = registro.registrar_experimento(pdf, doc, doc / "m5", rotulo="v1", descricao="teste")
    texto = json.dumps(e)
    assert "valor-secreto-de-teste" not in texto and "ws-secreto-de-teste" not in texto
    assert e["codigo"]["_combinado"] and e["prompt"]["instrucoes_sha256"] and e["prompt"]["contrato_sha256"]
    assert e["resposta_bruta"]["modelo"] == "modelo-de-teste" and e["pdf_sha256"] == registro.sha256_arquivo(pdf)
    with pytest.raises(FileExistsError):  # nova estratégia exige novo rótulo
        registro.registrar_experimento(pdf, doc, doc / "m5", rotulo="v1", descricao="outra")
    registro.registrar_experimento(pdf, doc, doc / "m5", rotulo="v2", descricao="nova versão")


def test_avaliacao_ponta_a_ponta_gera_json_markdown_e_planilha(tmp_path):
    doc = pasta_com_saidas(tmp_path)
    registro.congelar_saidas(doc, doc / "m5" / "baseline")
    gab = F.gravar_gabarito(tmp_path / "gab.json")
    r = executar.avaliar_documento(doc / "m5", gab, None, tentar_bloqueio=False)
    executar.gravar_json(r, tmp_path / "r.json")
    carregado = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert carregado["etapa_A_m3_bruta"]["cobertura"]["taxa"] == 1.0 and not any(k.startswith("_") for k in carregado)
    texto = relatorio.gerar_markdown(r, {"documentos": []})
    assert "NÃO confirmada" in texto and "não é referência certificada" in texto
    assert "não medido" in texto.lower()
    relatorio.gravar_xlsx(r, tmp_path / "d.xlsx")
    abas = load_workbook(tmp_path / "d.xlsx").sheetnames
    assert {"Divergencias", "Comparacao_M3_M4", "Matriz_Excecoes", "Casos_Criticos", "Leia_Primeiro"} <= set(abas)


def test_planilha_de_divergencias_nunca_grava_formula_vinda_do_pdf(tmp_path):
    doc = pasta_com_saidas(tmp_path)
    registro.congelar_saidas(doc, doc / "m5" / "baseline")
    resposta = json.loads((doc / "m5" / "baseline" / "extracao_bruta_x.json").read_text(encoding="utf-8"))
    r = executar.avaliar_documento(doc / "m5", F.gravar_gabarito(tmp_path / "g.json"), None, tentar_bloqueio=False)
    r["divergencias"].append({c: "=HYPERLINK(\"http://x\")" for c in divergencias.COLUNAS})
    relatorio.gravar_xlsx(r, tmp_path / "d.xlsx")
    ws = load_workbook(tmp_path / "d.xlsx")["Divergencias"]
    valores = [c.value for linha in ws.iter_rows(min_row=2) for c in linha if c.value]
    assert valores and all(not str(v).startswith("=") for v in valores)
    del resposta


def test_divergencia_categoriza_marca_de_nota_e_lista_convencao_sem_preco(tmp_path):
    g, dados, resposta, lote = preparar(tmp_path, 1)
    indice = next(i for i, r in enumerate(g.registros) if r.id == "ORV-30|Pátina cinza")
    resposta["blocos"][0]["extracao"]["itens"][indice]["acabamento"] = "Pátina cinza*"
    lote["registros"][indice]["acabamento"] = "Pátina cinza*"
    lote["registros"][indice]["vigencia_fim"] = None
    ra, rb, ma, mb = avaliar_etapas(g, resposta, lote)
    c = casos.avaliar_casos(g, ra, rb, {})
    v = casos.avaliar_vigencias(g, rb)
    cond = condicoes.avaliar_condicoes(g, {"condicoes": []})
    linhas = divergencias.construir(g, ra, rb, ma["veredito_por_campo"], mb["veredito_por_campo"], c, v, cond, None, None,
                                    mb["convencao_origem_sem_preco"])
    categorias = {(l["campo_avaliado"], l["categoria_do_erro"]) for l in linhas}
    assert ("acabamento", "marca_de_nota_no_texto") in categorias
    assert ("vigencia_fim", "vigencia_divergente_no_registro") in categorias
    assert any(l["categoria_do_erro"] == "convencao_origem_sem_preco" and l["conta_como_erro_de_dado"].startswith("não") for l in linhas)
    for l in linhas:
        assert set(l) == set(divergencias.COLUNAS)
        if l["categoria_do_erro"] in ("marca_de_nota_no_texto", "vigencia_divergente_no_registro"):
            assert l["causa_provavel"] and l["impacto_comercial"] and l["estrategia_de_mitigacao"] and l["pagina"]


# ------------------------------------------------------------------------ guardrails


def test_pacote_de_avaliacao_nao_faz_chamada_de_rede_nem_usa_o_provedor():
    proibidos = {"anthropic", "requests", "httpx", "urllib", "socket", "aiohttp", "http"}
    proibidos_internos = {"priceflow.provider", "priceflow.provider_anthropic", "priceflow.extraction", "priceflow.pipeline"}
    for arquivo in (RAIZ / "evaluation").rglob("*.py"):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            modulos = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module] if isinstance(no, ast.ImportFrom) and no.module else []
            for m in modulos:
                assert m.split(".")[0] not in proibidos, (arquivo.name, m)
                excecoes = (
                    (arquivo.name == "registro.py" and m == "priceflow.extraction")  # só constantes do prompt
                    or (arquivo.name == "versoes.py" and m == "priceflow.pipeline")  # só `processar_m4`, ver teste abaixo
                )
                assert m not in proibidos_internos or excecoes, (arquivo.name, m)


def test_avaliador_so_importa_do_pipeline_o_que_nao_chama_api():
    permitidos = {"priceflow.normalization", "priceflow.review", "priceflow.schemas", "priceflow.config", "priceflow.extraction",
                  "priceflow.ingestion"}
    for arquivo in (RAIZ / "evaluation").rglob("*.py"):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.ImportFrom) and no.module and no.module.startswith("priceflow"):
                if arquivo.name == "versoes.py" and no.module == "priceflow.pipeline":
                    assert [a.name for a in no.names] == ["processar_m4"], "versoes.py só pode importar processar_m4"
                    continue
                assert no.module in permitidos, (arquivo.name, no.module)


def test_processar_m4_nunca_chama_a_api():
    """`versoes.py` importa `processar_m4` do pipeline: ele só pode reprocessar a resposta salva."""
    import inspect

    from priceflow.pipeline import processar_m4

    fonte = inspect.getsource(processar_m4)
    for proibido in ("criar_provedor", "extrair_bloco", "_chamar_api", "provedor.", "RegistroCustos"):
        assert proibido not in fonte, proibido
    assert "NUNCA chama a API" in (processar_m4.__doc__ or "")
