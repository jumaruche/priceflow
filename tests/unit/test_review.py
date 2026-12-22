"""Conferência humana (lógica, sem interface). As pessoas abaixo são fictícias, só de teste:
nenhuma decisão real é simulada, e o módulo recusa responsável que não seja pessoa.
"""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from priceflow.review import (
    AprovacaoBloqueada,
    DecisaoPersistida,
    DiarioDeDecisoes,
    ErroRevisao,
    aprovar,
    aprovar_em_massa,
    aprovar_lote,
    confirmar_evidencia,
    detalhar,
    editar,
    listar_pendencias,
    reabrir,
    rejeitar,
    resumo,
)
from priceflow.schemas import (
    AcaoRevisao,
    Alerta,
    EtapaAuditoria,
    OrigemPreco,
    Severidade,
    StatusValidacao,
    VerificacaoEvidencia,
)
from tests.fixtures.extracoes import documento, item
from tests.fixtures.m4 import AGORA, TABELA, construir, tres

PESSOA = "Revisora de Teste (fictícia)"
QUANDO = datetime(2030, 3, 1, 9, 30, tzinfo=UTC)
D = Decimal


@pytest.fixture
def lote():
    return construir(tres())  # três registros consistentes


def critico(lote, indice=0):
    r = lote.registros[indice]
    alerta = Alerta(codigo="PRECO_DUVIDOSO", explicacao="alerta crítico de teste", severidade=Severidade.CRITICA)
    novo = r.com_alteracoes(motivo_alerta=(*r.motivo_alerta, alerta), status_validacao=StatusValidacao.PENDENTE)
    return lote.com_alteracoes(registros=tuple(novo if x is r else x for x in lote.registros))


def suspeito(lote, indice=0, codigo="PRECO_ATIPICO", severidade=Severidade.ATENCAO):
    r = lote.registros[indice]
    alerta = Alerta(codigo=codigo, explicacao="preço suspeito de teste", severidade=severidade)
    novo = r.com_alteracoes(motivo_alerta=(*r.motivo_alerta, alerta), status_validacao=StatusValidacao.PENDENTE)
    return lote.com_alteracoes(registros=tuple(novo if x is r else x for x in lote.registros))


# ----------------------------------------------------------------------- aprovação


def test_aprovar_registra_evento_humano_e_auditoria_sem_alterar_o_original(lote):
    novo = aprovar(lote, "r0001", PESSOA, "valor conferido no PDF", quando=QUANDO)
    r = novo.registro("r0001")
    assert r.status_validacao is StatusValidacao.APROVADO
    (evento,) = r.revisao
    assert (evento.acao, evento.responsavel, evento.data, evento.motivo) == (AcaoRevisao.APROVAR, PESSOA, QUANDO, "valor conferido no PDF")
    assert lote.registro("r0001").status_validacao is StatusValidacao.CONSISTENTE  # imutável

    (aud,) = [e for e in novo.auditoria if e.etapa is EtapaAuditoria.REVISAO]
    assert (aud.regra, aud.responsavel, aud.estado_anterior, aud.estado_posterior) == (
        "APROVACAO_HUMANA", PESSOA, "consistente", "aprovado")  # fmt: skip
    assert aud.quando == QUANDO and aud.id_registro == "r0001" and aud.justificativa == "valor conferido no PDF"


@pytest.mark.parametrize("nome", ["", "   ", "sistema", "IA", "Modelo", "claude", "automático"])
def test_decisao_exige_pessoa_identificada(lote, nome):
    with pytest.raises(ErroRevisao, match="humano"):
        aprovar(lote, "r0001", nome, "ok")
    with pytest.raises(ErroRevisao, match="humano"):
        rejeitar(lote, "r0001", nome, "ok")


def test_decisao_exige_justificativa(lote):
    with pytest.raises(ErroRevisao, match="justificativa"):
        aprovar(lote, "r0001", PESSOA, "  ")


def test_nada_e_aprovado_sem_decisao_humana(lote):
    assert all(r.status_validacao is not StatusValidacao.APROVADO for r in lote.registros)
    assert all(not r.revisao for r in lote.registros)


def test_registro_decidido_nao_e_decidido_de_novo(lote):
    lote = aprovar(lote, "r0001", PESSOA, "ok")
    with pytest.raises(ErroRevisao, match="reabra"):
        aprovar(lote, "r0001", PESSOA, "ok de novo")
    with pytest.raises(ErroRevisao, match="reabra"):
        rejeitar(lote, "r0001", PESSOA, "mudei de ideia")


def test_alerta_critico_impede_a_aprovacao_ate_haver_fonte(lote):
    bloqueado = critico(lote)
    with pytest.raises(AprovacaoBloqueada, match="PRECO_DUVIDOSO"):
        aprovar(bloqueado, "r0001", PESSOA, "parece certo")
    resolvido = aprovar(bloqueado, "r0001", PESSOA, "fornecedor confirmou", fonte="e-mail do fornecedor de 02/02/2030", quando=QUANDO)
    r = resolvido.registro("r0001")
    assert r.status_validacao is StatusValidacao.APROVADO
    assert r.revisao[-1].fonte == "e-mail do fornecedor de 02/02/2030"
    assert any(a.codigo == "PRECO_DUVIDOSO" for a in r.motivo_alerta)  # o alerta fica na trilha


@pytest.mark.parametrize("codigo", ["PRECO_ATIPICO", "PROMOCAO_NAO_MENOR"])
@pytest.mark.parametrize("severidade", list(Severidade))
def test_preco_suspeito_nao_e_aprovado_sem_a_fonte_seja_qual_for_a_severidade(lote, codigo, severidade):  # R11
    """Preço suspeito sem confirmação do fornecedor continua bloqueado, mesmo com alerta 'atenção'
    ou 'informativo'. A severidade do alerta não decide o bloqueio."""
    bloqueado = suspeito(lote, codigo=codigo, severidade=severidade)
    with pytest.raises(AprovacaoBloqueada, match=codigo):
        aprovar(bloqueado, "r0001", PESSOA, "parece certo", conferiu_evidencia=True)
    with pytest.raises(AprovacaoBloqueada):
        aprovar(bloqueado, "r0001", PESSOA, "parece certo", fonte="   ", conferiu_evidencia=True)
    assert bloqueado.registro("r0001").status_validacao is StatusValidacao.PENDENTE
    liberado = aprovar(
        bloqueado, "r0001", PESSOA, "fornecedor confirmou o valor", fonte="e-mail do fornecedor de 02/02/2030",
        quando=QUANDO,
    )  # fmt: skip
    r = liberado.registro("r0001")
    assert r.status_validacao is StatusValidacao.APROVADO and r.revisao[-1].fonte
    assert any(a.codigo == codigo for a in r.motivo_alerta)  # o alerta fica na trilha


def test_aprovacao_em_massa_nao_alcanca_preco_suspeito(lote):  # R11
    bloqueado = suspeito(lote)
    novo, recusados = aprovar_em_massa(bloqueado, ["r0001", "r0002"], PESSOA, "lote conferido", quando=QUANDO)
    assert [i for i, _ in recusados] == ["r0001"]
    assert novo.registro("r0001").status_validacao is StatusValidacao.PENDENTE
    assert novo.registro("r0002").status_validacao is StatusValidacao.APROVADO


def test_invariante_do_registro_recusa_aprovado_sem_fonte_com_preco_suspeito(lote):  # R11
    """Mesmo contornando `aprovar`, o contrato recusa um registro aprovado sem fonte."""
    from pydantic import ValidationError

    from priceflow.schemas import EventoRevisao

    r = suspeito(lote).registro("r0001")
    evento = EventoRevisao(acao=AcaoRevisao.APROVAR, responsavel=PESSOA, data=QUANDO, motivo="contornando")
    with pytest.raises(ValidationError, match="fonte"):
        r.com_alteracoes(status_validacao=StatusValidacao.APROVADO, revisao=(evento,))


def test_evidencia_nao_verificada_exige_conferencia_declarada_pela_pessoa():
    lote = construir(tres(), textos={})  # página sem texto: evidência vai para conferência visual
    assert lote.registros[0].evidencias[0].verificacao is VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA
    with pytest.raises(AprovacaoBloqueada, match="conferiu_evidencia"):
        aprovar(lote, "r0001", PESSOA, "ok")
    novo = aprovar(lote, "r0001", PESSOA, "conferi a página no PDF", conferiu_evidencia=True, quando=QUANDO)
    e = novo.registro("r0001").evidencias[0]
    assert e.verificacao is VerificacaoEvidencia.CONFIRMADA_POR_PESSOA
    assert PESSOA in e.detalhe_verificacao and "conferi a página" in e.detalhe_verificacao
    assert any(a.regra == "EVIDENCIA_CONFIRMADA_POR_PESSOA" and a.responsavel == PESSOA for a in novo.auditoria)
    assert lote.registros[0].evidencias[0].verificacao is VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA


def test_tres_estados_de_evidencia_ficam_distintos_no_mesmo_lote():
    lote = construir(tres())
    lote = aprovar(lote, "r0001", PESSOA, "ok")
    assert lote.registros[0].evidencias[0].verificacao is VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE
    sem_texto = construir(tres(), textos={})
    assert sem_texto.registros[0].evidencias[0].verificacao is VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA
    assert construir(tres(), evidencias=False).registros[0].evidencias[0].verificacao is VerificacaoEvidencia.INDICADA_PELA_IA
    confirmada = aprovar(sem_texto, "r0001", PESSOA, "ok", conferiu_evidencia=True)
    assert confirmada.registros[0].evidencias[0].verificacao is VerificacaoEvidencia.CONFIRMADA_POR_PESSOA


def test_registro_sem_evidencia_de_valor_so_e_aprovado_depois_que_a_pessoa_acrescenta_uma():
    lote = construir([item(codigo="AA-1", evidencias=())])
    with pytest.raises(AprovacaoBloqueada, match="sem evidência"):
        aprovar(lote, "r0001", PESSOA, "ok", fonte="documento")
    lote = confirmar_evidencia(lote, "r0001", PESSOA, "linha vista no PDF", pagina=1, trecho="AA-1 1.000,00", quando=QUANDO)
    e = lote.registros[0].evidencias[0]
    assert e.verificacao is VerificacaoEvidencia.CONFIRMADA_POR_PESSOA and e.trecho == "AA-1 1.000,00"
    lote = aprovar(lote, "r0001", PESSOA, "ok", fonte="documento")  # SEM_EVIDENCIA ainda consta como crítico
    assert lote.registros[0].status_validacao is StatusValidacao.APROVADO


# --------------------------------------------------------------- rejeitar e reabrir


def test_rejeitar_registra_decisao_e_motivo(lote):
    novo = rejeitar(lote, "r0002", PESSOA, "linha duplicada por engano", quando=QUANDO)
    r = novo.registro("r0002")
    assert r.status_validacao is StatusValidacao.REJEITADO and r.revisao[-1].acao is AcaoRevisao.REJEITAR
    assert any(e.regra == "REJEICAO_HUMANA" for e in novo.auditoria)


def test_reabrir_preserva_o_historico_inteiro(lote):
    novo = aprovar(lote, "r0001", PESSOA, "ok", quando=QUANDO)
    novo = reabrir(novo, "r0001", PESSOA, "achei uma dúvida", quando=QUANDO)
    r = novo.registro("r0001")
    assert [e.acao for e in r.revisao] == [AcaoRevisao.APROVAR, AcaoRevisao.REABRIR]
    assert r.status_validacao is StatusValidacao.CONSISTENTE  # revalidado: volta a depender de nova decisão
    novo = rejeitar(novo, "r0001", PESSOA, "era mesmo duvidoso")
    assert [e.acao for e in novo.registro("r0001").revisao][-1] is AcaoRevisao.REJEITAR
    with pytest.raises(ErroRevisao, match="decididos"):
        reabrir(lote, "r0001", PESSOA, "x")


# ------------------------------------------------------------------------ edição


def test_editar_preserva_original_exige_fonte_e_volta_a_pendente(lote):
    antes = lote.registro("r0002")
    novo = editar(lote, "r0002", PESSOA, "fornecedor corrigiu por telefone", "ligação de 03/02/2030",
                  {"preco": "1150.00"}, quando=QUANDO)  # fmt: skip
    r = novo.registro("r0002")
    assert (r.preco, r.preco_original) == (D("1150.00"), D("1100.00"))
    assert r.origem_preco is OrigemPreco.EDITADO_POR_PESSOA and r.status_validacao is StatusValidacao.PENDENTE
    assert [v.texto for v in r.valores_impressos] == ["1.100,00"]  # o impresso nunca muda
    (evento,) = r.revisao
    assert evento.acao is AcaoRevisao.EDITAR and evento.fonte == "ligação de 03/02/2030"
    assert (evento.antes, evento.depois) == ({"preco": "1100.00"}, {"preco": "1150.00"})
    (aud,) = [e for e in novo.auditoria if e.regra == "EDICAO_HUMANA"]
    assert (aud.campo, aud.valor_anterior, aud.valor_novo, aud.responsavel) == ("preco", "1100.00", "1150.00", PESSOA)
    assert aud.estado_anterior == "consistente" and aud.estado_posterior == "pendente"
    assert antes == lote.registro("r0002")  # nada mutado

    aprovado = aprovar(novo, "r0002", PESSOA, "valor confirmado", fonte="ligação de 03/02/2030")
    assert aprovado.registro("r0002").status_validacao is StatusValidacao.APROVADO
    assert aprovado.registro("r0002").periodos[0].preco == D("1150.00")


def test_editar_recusa_campo_proibido_edicao_sem_fonte_e_sem_efeito(lote):
    with pytest.raises(ErroRevisao, match="editáveis"):
        editar(lote, "r0001", PESSOA, "x", "fonte", {"status_validacao": "aprovado"})
    with pytest.raises(ErroRevisao, match="fonte"):
        editar(lote, "r0001", PESSOA, "x", " ", {"produto": "Outro"})
    with pytest.raises(ErroRevisao, match="não altera"):
        editar(lote, "r0001", PESSOA, "x", "fonte", {"produto": lote.registro("r0001").produto})


def test_editar_para_sob_consulta_remove_o_preco_e_nunca_grava_zero(lote):
    novo = editar(lote, "r0001", PESSOA, "fornecedor retirou o preço", "e-mail", {"tipo_preco": "sob_consulta"})
    r = novo.registro("r0001")
    assert r.preco is None and r.origem_preco is None


# ---------------------------------------------------------- lote e aprovação em massa


def test_aprovar_em_massa_so_aprova_consistentes_e_exige_pessoa(lote):
    lote = construir(tres(), evidencias=False)  # todos pendentes
    novo, recusados = aprovar_em_massa(lote, ["r0001", "r0002"], PESSOA, "lote conferido")
    assert [i for i, _ in recusados] == ["r0001", "r0002"] and novo == lote

    consistentes = construir(tres())
    novo, recusados = aprovar_em_massa(consistentes, ["r0001", "r0003"], PESSOA, "linhas conferidas", quando=QUANDO)
    assert not recusados and [r.status_validacao.value for r in novo.registros] == ["aprovado", "consistente", "aprovado"]
    with pytest.raises(ErroRevisao, match="humano"):
        aprovar_em_massa(consistentes, ["r0001"], "sistema", "x")


def test_lote_so_e_aprovado_depois_de_decidir_todos_e_sem_pendencia_critica(lote):
    with pytest.raises(AprovacaoBloqueada, match="sem decisão"):
        aprovar_lote(lote, PESSOA)
    comcritico = critico(lote)
    with pytest.raises(AprovacaoBloqueada, match="crítico"):
        aprovar_lote(comcritico, PESSOA)

    decidido = aprovar(lote, "r0001", PESSOA, "ok")
    decidido = aprovar(decidido, "r0002", PESSOA, "ok")
    decidido = rejeitar(decidido, "r0003", PESSOA, "fora do escopo")
    assert resumo(decidido).abertos == 0
    final = aprovar_lote(decidido, PESSOA, "lote conferido por inteiro", quando=QUANDO)
    assert final.aprovacao.responsavel == PESSOA and final.aprovacao.data == QUANDO
    assert final.auditoria[-1].regra == "APROVACAO_DO_LOTE"
    with pytest.raises(ErroRevisao, match="já está aprovado"):
        aprovar_lote(final, PESSOA)
    with pytest.raises(ErroRevisao, match="lote já foi aprovado"):
        reabrir(final, "r0001", PESSOA, "x")


def test_lote_incompleto_nao_pode_ser_aprovado():
    lote = construir(tres(), paginas=(1, 2), declaradas=(1,))
    for i in ("r0001", "r0002", "r0003"):
        lote = aprovar(lote, i, PESSOA, "ok")
    with pytest.raises(AprovacaoBloqueada, match="incompleto"):
        aprovar_lote(lote, PESSOA)


# ----------------------------------------------------------------------- consulta


def test_detalhar_mostra_original_alertas_evidencias_e_pagina(lote):
    lote = editar(lote, "r0002", PESSOA, "ajuste", "e-mail", {"preco": "1150.00"})
    d = detalhar(lote, "r0002", documento(1, {1: TABELA}))
    assert d["valor_original_impresso"][0]["texto"] == "1.100,00"
    assert (d["valor_original_normalizado"], d["valor_atual"]) == ("1100.00", "1150.00")
    assert d["evidencias"][0]["verificacao"] == "verificada_automaticamente"
    assert "Código Produto" in d["paginas_de_origem"][1]
    assert d["historico_de_revisao"][0]["acao"] == "editar"
    assert any(e["regra"] == "EDICAO_HUMANA" for e in d["auditoria"])
    severidades = [a["severidade"] for a in d["alertas"]]
    assert severidades == sorted(severidades, key={"critica": 0, "atencao": 1, "informativo": 2}.get)


def test_pendencias_listam_os_piores_primeiro(lote):
    ordem = [r.id_registro for r in listar_pendencias(critico(lote, 2))]
    assert ordem[0] == "r0003" and len(ordem) == 3


def test_validar_nao_altera_registro_decidido(lote):
    from priceflow.validation import validar

    decidido = aprovar(lote, "r0001", PESSOA, "ok")
    assert validar(decidido, quando=AGORA).registro("r0001") == decidido.registro("r0001")


# ------------------------------------------------------------------------- diário


def test_diario_so_grava_decisao_que_foi_aceita(tmp_path, lote):
    diario = DiarioDeDecisoes(tmp_path / "decisoes.jsonl")
    bloqueada = critico(lote)
    with pytest.raises(AprovacaoBloqueada):
        diario.registrar(bloqueada, DecisaoPersistida(tipo="aprovar", id_registro="r0001", responsavel=PESSOA, data=QUANDO, motivo="ok"))
    assert diario.ler() == []

    diario.registrar(lote, DecisaoPersistida(tipo="aprovar", id_registro="r0001", responsavel=PESSOA, data=QUANDO, motivo="ok"))
    assert [d.tipo for d in diario.ler()] == ["aprovar"]


def test_diario_so_cresce_e_reconstroi_o_estado_apos_reprocessar(tmp_path, lote):
    diario = DiarioDeDecisoes(tmp_path / "decisoes.jsonl")
    lote = diario.registrar(lote, DecisaoPersistida(tipo="editar", id_registro="r0002", responsavel=PESSOA, data=QUANDO,
                                                    motivo="ajuste", fonte="e-mail", alteracoes={"preco": "1150.00"}))  # fmt: skip
    primeira_linha = (tmp_path / "decisoes.jsonl").read_text(encoding="utf-8").splitlines()[0]
    lote = diario.registrar(lote, DecisaoPersistida(tipo="aprovar", id_registro="r0002", responsavel=PESSOA, data=QUANDO,
                                                    motivo="conferido", fonte="e-mail"))  # fmt: skip
    lote = diario.registrar(lote, DecisaoPersistida(tipo="rejeitar", id_registro="r0003", responsavel=PESSOA, data=QUANDO, motivo="duplicado"))
    linhas = (tmp_path / "decisoes.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 3 and linhas[0] == primeira_linha

    reconstruido, orfas = diario.reaplicar(construir(tres()))
    assert not orfas
    assert [r.status_validacao.value for r in reconstruido.registros] == ["consistente", "aprovado", "rejeitado"]
    assert reconstruido.registro("r0002").preco == D("1150.00")
    assert reconstruido.registro("r0002").revisao == lote.registro("r0002").revisao


def test_decisao_cujo_registro_mudou_vira_orfa_e_nao_e_aplicada(tmp_path, lote):
    diario = DiarioDeDecisoes(tmp_path / "decisoes.jsonl")
    diario.registrar(lote, DecisaoPersistida(tipo="aprovar", id_registro="r0001", responsavel=PESSOA, data=QUANDO, motivo="ok"))
    outro = construir([item(codigo="ZZ-9"), *tres()[1:]])  # r0001 agora é outro produto
    reconstruido, orfas = diario.reaplicar(outro)
    assert len(orfas) == 1 and "mudou" in orfas[0][1]
    assert reconstruido.registro("r0001").status_validacao is not StatusValidacao.APROVADO
