"""Motor de validação: regras, severidades e idempotência. Dados inventados."""

from datetime import date
from decimal import Decimal

from priceflow.schemas import (
    OrigemPreco,
    PeriodoVigencia,
    Severidade,
    StatusValidacao,
    TipoNota,
    TipoPreco,
)
from priceflow.validation import RegrasValidacao, validar
from tests.fixtures.extracoes import item, nota, preco
from tests.fixtures.m4 import AGORA, construir, tres

D = Decimal


def alertas(registro):
    return {a.codigo: a.severidade for a in registro.motivo_alerta}


# --------------------------------------------------------------- campos obrigatórios


def test_registro_sem_evidencia_de_valor_e_critico_e_fica_pendente():
    lote = construir([item(evidencias=())])
    (r,) = lote.registros
    assert alertas(r)["SEM_EVIDENCIA"] is Severidade.CRITICA
    assert r.status_validacao is StatusValidacao.PENDENTE


def test_produto_nao_identificado_e_critico():
    (r,) = construir([item(produto="")]).registros
    assert alertas(r)["PRODUTO_NAO_IDENTIFICADO"] is Severidade.CRITICA


def test_sem_codigo_e_atencao_e_sem_codigo_nem_variacao_e_critico():
    (r,) = construir([item(codigo="")]).registros
    assert alertas(r)["SEM_CODIGO"] is Severidade.ATENCAO and "CAMPO_OBRIGATORIO_AUSENTE" not in alertas(r)
    (r,) = construir([item(codigo="", grade_tecido="")]).registros
    assert alertas(r)["CAMPO_OBRIGATORIO_AUSENTE"] is Severidade.CRITICA


def test_sem_moeda_e_sem_vigencia_geram_atencao():
    (r,) = construir([item()], vigencia="").registros
    assert alertas(r)["SEM_VIGENCIA"] is Severidade.ATENCAO
    (r,) = construir([item()]).registros
    assert "MOEDA_NAO_DOCUMENTADA" not in alertas(r)
    lote = construir([item()], comercial=False, validacao=False)
    sem_moeda = lote.com_alteracoes(registros=(lote.registros[0].com_alteracoes(moeda=None),))
    assert "MOEDA_NAO_DOCUMENTADA" in alertas(validar(sem_moeda, quando=AGORA).registros[0])
    em_dolar = lote.com_alteracoes(registros=(lote.registros[0].com_alteracoes(moeda="USD"),))
    assert alertas(validar(em_dolar, quando=AGORA).registros[0])["MOEDA_DIFERENTE"] is Severidade.ATENCAO


# ----------------------------------------------------------------- nulos e valores


def test_ausencia_de_preco_tem_severidade_propria_e_nunca_vira_zero():  # R12, R13
    lote = construir([
        item(codigo="AA-1", precos=[preco("Sob consulta")]),
        item(codigo="AA-2", precos=[preco("—")]),
        item(codigo="AA-3", precos=[]),
    ])  # fmt: skip
    consulta, traco, vazio = lote.registros
    assert alertas(consulta)["PRECO_SOB_CONSULTA"] is Severidade.INFORMATIVO
    assert alertas(traco)["TRACO_COMO_INDISPONIVEL"] is Severidade.ATENCAO
    assert alertas(vazio)["SEM_VALOR_INFORMADO"] is Severidade.ATENCAO
    assert [r.preco for r in lote.registros] == [None, None, None]
    assert [r.tipo_preco for r in lote.registros] == [
        TipoPreco.SOB_CONSULTA, TipoPreco.INDISPONIVEL, TipoPreco.SEM_VALOR_INFORMADO]  # fmt: skip


def test_preco_zero_e_invalido():
    (r,) = construir([item(precos=[preco("0,00")])]).registros
    assert r.preco == D("0.00") and alertas(r)["PRECO_INVALIDO"] is Severidade.CRITICA


def test_valor_sem_centavos_entre_valores_com_centavos_e_ambiguo_mas_nao_e_convertido_errado():  # R15
    itens = [item(codigo=f"AA-{n}", precos=[preco(f"{n}.000,00")]) for n in range(1, 6)]
    itens.append(item(codigo="AA-9", precos=[preco("R$ 2.350")]))
    lote = construir(itens)
    ambiguo = lote.registros[-1]
    assert ambiguo.preco == D("2350.00")  # nunca 2,35
    assert alertas(ambiguo)["FORMATO_DE_VALOR_ATIPICO"] is Severidade.ATENCAO
    assert all("FORMATO_DE_VALOR_ATIPICO" not in alertas(r) for r in lote.registros[:-1])


# ---------------------------------------------------------------------- duplicidade


def duplicados(preco_b="1.000,00", **alteracoes_b):
    lote = construir([item(codigo="AA-1"), item(codigo="AA-1", precos=[preco(preco_b)])])
    if alteracoes_b:
        a, b = lote.registros
        lote = lote.com_alteracoes(registros=(a, b.com_alteracoes(**alteracoes_b)))
    return validar(lote, quando=AGORA)


def test_chave_duplicada_com_o_mesmo_preco_e_atencao():
    assert all(alertas(r)["CHAVE_DUPLICADA_IDENTICA"] is Severidade.ATENCAO for r in duplicados().registros)


def test_chave_duplicada_com_precos_diferentes_e_vigencias_sobrepostas_e_critica():
    lote = duplicados("1.500,00")
    assert all(alertas(r)["CHAVE_DUPLICADA_CONFLITANTE"] is Severidade.CRITICA for r in lote.registros)
    assert all(r.tem_alerta_critico for r in lote.registros)


def test_chave_duplicada_em_vigencias_que_nao_se_sobrepoem_e_so_informativa():
    lote = construir([item(codigo="AA-1"), item(codigo="AA-1", precos=[preco("1.500,00")])])
    a, b = lote.registros
    a = a.com_alteracoes(vigencia_fim=date(2030, 1, 31))
    b = b.com_alteracoes(vigencia_inicio=date(2030, 2, 1))
    lote = validar(lote.com_alteracoes(registros=(a, b)), quando=AGORA)
    assert all(alertas(r)["CHAVE_DUPLICADA_EM_VIGENCIAS_DISTINTAS"] is Severidade.INFORMATIVO for r in lote.registros)
    assert not any("CHAVE_DUPLICADA_CONFLITANTE" in alertas(r) for r in lote.registros)


def test_registro_rejeitado_nao_conta_como_duplicata():
    from priceflow.review import rejeitar

    lote = construir([item(codigo="AA-1"), item(codigo="AA-1")])
    lote = rejeitar(lote, "r0002", "Pessoa Teste", "linha repetida no documento", quando=AGORA)
    assert "CHAVE_DUPLICADA_IDENTICA" not in alertas(validar(lote, quando=AGORA).registros[0])


# ------------------------------------------------------------------ preço atípico


def grupo(precos_texto):
    return [item(codigo="AA-1", grade_tecido=f"Grade {n}", precos=[preco(p)]) for n, p in enumerate(precos_texto, 1)]


def test_preco_muito_fora_das_variacoes_comparaveis_e_atencao_nao_correcao():  # R11
    lote = construir(grupo(["9.870,00", "1.389,00", "11.620,00", "12.380,00"]))
    suspeito = lote.registros[1]
    assert alertas(suspeito)["PRECO_ATIPICO"] is Severidade.ATENCAO
    assert suspeito.preco == D("1389.00") and suspeito.origem_preco is OrigemPreco.EXPLICITO  # nada corrigido
    (a,) = [a for a in suspeito.motivo_alerta if a.codigo == "PRECO_ATIPICO"]
    assert "não afirma que há erro" in a.explicacao
    assert all("PRECO_ATIPICO" not in alertas(r) for i, r in enumerate(lote.registros) if i != 1)
    assert suspeito.status_validacao is StatusValidacao.PENDENTE


def test_variacao_de_grade_normal_nao_e_anomalia():
    lote = construir(grupo(["9.870,00", "10.540,00", "11.620,00", "15.900,00"]))
    assert all("PRECO_ATIPICO" not in alertas(r) for r in lote.registros)


def test_precos_de_produtos_diferentes_nao_sao_comparados():
    lote = construir([
        item(codigo="AA-1", precos=[preco("100,00")]),
        item(codigo="BB-1", precos=[preco("9.000,00")]),
        item(codigo="CC-1", precos=[preco("120,00")]),
        item(codigo="DD-1", precos=[preco("110,00")]),
    ])  # fmt: skip
    assert all("PRECO_ATIPICO" not in alertas(r) for r in lote.registros)


def test_grupo_pequeno_demais_nao_gera_anomalia_e_o_limiar_e_configuravel():
    pequeno = construir(grupo(["1.000,00", "9.000,00"]))
    assert all("PRECO_ATIPICO" not in alertas(r) for r in pequeno.registros)

    base = construir(grupo(["1.000,00", "1.000,00", "1.000,00", "2.000,00"]))
    assert "PRECO_ATIPICO" not in alertas(base.registros[3])
    rigoroso = validar(base, RegrasValidacao(razao_atipica=D("1.5")), AGORA)
    assert "PRECO_ATIPICO" in alertas(rigoroso.registros[3])
    exigente = validar(base, RegrasValidacao(razao_atipica=D("1.5"), minimo_comparaveis=4), AGORA)
    assert "PRECO_ATIPICO" not in alertas(exigente.registros[3])


# ------------------------------------------------- períodos, promoções e correções


def test_promocao_que_nao_e_menor_que_o_regular_e_atencao():
    promo = nota(
        TipoNota.PROMOCAO, "Promoção até 31/01/2030", codigos=["AA-1"],
        anterior="R$ 1.650,00", novo="R$ 1.700,00", datas=["31/01/2030"],
    )  # fmt: skip
    itens = [item(codigo="AA-1", precos=[preco("R$ 1.650,00", riscado=True), preco("R$ 1.700,00")])]
    (r,) = construir(itens, [promo]).registros
    assert alertas(r)["PROMOCAO_NAO_MENOR"] is Severidade.ATENCAO


def test_periodos_sobrepostos_do_mesmo_registro_sao_criticos():
    lote = construir([item()])
    (r,) = lote.registros
    sobrepostos = (
        PeriodoVigencia(inicio=date(2030, 1, 1), fim=date(2030, 3, 1), tipo_preco=TipoPreco.REGULAR, preco=D("10")),
        PeriodoVigencia(inicio=date(2030, 2, 1), fim=None, tipo_preco=TipoPreco.REGULAR, preco=D("12")),
    )  # fmt: skip
    ruim = lote.com_alteracoes(registros=(r.com_alteracoes(periodos=sobrepostos),))
    assert alertas(validar(ruim, quando=AGORA).registros[0])["PERIODOS_SOBREPOSTOS"] is Severidade.CRITICA


def test_registro_fora_de_vigencia_na_data_de_referencia_e_informativo():
    desc = nota(TipoNota.DESCONTINUACAO, "Sai de linha em 31/01/2030", codigos=["AA-1"], datas=["31/01/2030"])
    (r,) = construir([item(codigo="AA-1")], [desc], data_referencia=date(2030, 3, 1)).registros
    assert alertas(r)["FORA_DE_VIGENCIA_NA_DATA"] is Severidade.INFORMATIVO


def test_preco_que_diverge_de_correcao_documentada_e_do_impresso_e_critico():
    correcao = nota(
        TipoNota.CORRECAO, "Onde se lê 1.000,00 leia 1.200,00", codigos=["AA-1"], anterior="1.000,00", novo="1.200,00"
    )  # fmt: skip
    lote = construir([item(codigo="AA-1")], [correcao])
    adulterado = lote.registros[0].com_alteracoes(preco="1500.00", origem_preco=OrigemPreco.EXPLICITO)
    achados = alertas(validar(lote.com_alteracoes(registros=(adulterado,)), quando=AGORA).registros[0])
    assert achados["CORRECAO_INCONSISTENTE"] is Severidade.CRITICA
    assert achados["PRECO_DIVERGE_DO_IMPRESSO"] is Severidade.CRITICA


# ------------------------------------------------------------------ status e lote


def test_consistente_exige_evidencia_verificada_e_nenhum_alerta_de_atencao_ou_critico():
    lote = construir(tres())
    assert [r.status_validacao for r in lote.registros] == [StatusValidacao.CONSISTENTE] * 3

    sem_verificacao = construir(tres(), evidencias=False)  # evidência só indicada pela IA
    assert all(r.status_validacao is StatusValidacao.PENDENTE for r in sem_verificacao.registros)

    com_atencao = construir(tres(codigo="AA-1"), vigencia="")  # SEM_VIGENCIA: atenção
    assert all(r.status_validacao is StatusValidacao.PENDENTE for r in com_atencao.registros)


def test_alertas_informativos_nao_impedem_consistencia():
    lote = construir(tres(produto_inferido_do_contexto=True))
    assert alertas(lote.registros[1])["PRODUTO_HERDADO"] is Severidade.INFORMATIVO
    assert lote.registros[1].status_validacao is StatusValidacao.CONSISTENTE


def test_lote_incompleto_gera_alerta_critico_do_documento():
    lote = construir([item()], paginas=(1, 2), declaradas=(1,))  # o modelo não declarou a página 2
    assert [(a.codigo, a.severidade) for a in lote.alertas_documento] == [("LOTE_INCOMPLETO", Severidade.CRITICA)]
    assert not lote.completo


def test_lote_sem_registros_gera_alerta_critico():
    lote = construir([])
    assert [a.codigo for a in lote.alertas_documento] == ["SEM_REGISTROS"]


def test_validar_e_idempotente_e_so_audita_mudancas():
    lote = construir(grupo(["9.870,00", "1.389,00", "11.620,00", "12.380,00"]))
    de_novo = validar(lote, quando=AGORA)
    assert de_novo == lote
    antes = [e for e in lote.auditoria if e.etapa.value == "validacao"]
    assert antes and all(e.responsavel == "sistema" for e in antes)
    assert any(e.regra == "PRECO_ATIPICO" and e.id_registro == "r0002" for e in antes)
    consistentes = construir(tres())
    assert any(
        e.regra == "STATUS_DA_VALIDACAO" and (e.valor_anterior, e.valor_novo) == ("pendente", "consistente")
        for e in consistentes.auditoria
    )
