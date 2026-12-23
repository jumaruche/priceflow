"""Jornada simplificada (M8): resumo, fila, aprovação em lote dos consistentes e linguagem simples.

Sem navegador e sem API. Dados: os documentos SINTÉTICOS de `demo/`, numa cópia temporária. A pessoa
que decide é fictícia. Itens "consistentes" são montados a partir de registros da demonstração
(a demonstração não tem nenhum): o que se testa é a regra da interface, não a extração.
"""

import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from priceflow.config import Configuracao
from priceflow.schemas import Alerta, Evidencia, PapelEvidencia, Severidade, StatusValidacao, VerificacaoEvidencia
from priceflow.ui import linguagem
from priceflow.ui import servico as sv

RAIZ = Path(__file__).resolve().parents[2]
DEMO = RAIZ / "demo"
PESSOA = "Pessoa Fictícia de Teste"
S1, S2, S3 = "13137b7c94bb", "da10d695a07f", "c6be0404a048"


@pytest.fixture
def copia(tmp_path):
    return Configuracao(outputs_dir=sv.preparar_demonstracao(DEMO, tmp_path / "copia"))


def abrir(config: Configuracao, hash12: str) -> sv.Sessao:
    (e,) = [e for e in sv.listar_execucoes(config) if e.hash12 == hash12]
    return sv.abrir_execucao(e.pdf, config, sv.Origem.DEMONSTRACAO)


def _evidencia(registro, verificacao=VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE):
    return Evidencia(pagina=registro.pagina_origem[0], papel=PapelEvidencia.VALOR, trecho="trecho conferido", verificacao=verificacao)


def com_consistentes(sessao: sv.Sessao, quantos: int = 3, **extra) -> sv.Sessao:
    """Torna consistentes (sem alertas, evidência verificada) os primeiros registros do lote."""
    registros = []
    for i, r in enumerate(sessao.lote.registros):
        if i < quantos:
            r = r.com_alteracoes(
                status_validacao=StatusValidacao.CONSISTENTE, motivo_alerta=(),
                evidencias=(_evidencia(r),), **extra,
            )
        registros.append(r)
    return sessao.com_lote(sessao.lote.com_alteracoes(registros=tuple(registros)))


def ids_consistentes(sessao: sv.Sessao, quantos: int) -> tuple[str, ...]:
    return tuple(r.id_registro for r in sessao.lote.registros[:quantos])


# ----------------------------------------------------------------------------- resumo


def test_resumo_conta_encontrados_atencao_e_sem_inconsistencias(copia):
    s1 = abrir(copia, S1)
    r = sv.resumo_da_conferencia(s1.lote)
    assert (r.encontrados, r.atencao, r.sem_inconsistencias, r.confirmados, r.rejeitados) == (15, 15, 0, 0, 0)
    assert r.aguardando_decisao == 15 and not r.lote_aprovado and r.lote_completo


def test_resumo_acompanha_as_decisoes(copia):
    s1 = abrir(copia, S1)
    primeiro, segundo = s1.lote.registros[1].id_registro, s1.lote.registros[2].id_registro
    s1 = sv.decidir(s1, "rejeitar", primeiro, PESSOA, "fora do escopo (teste)")
    r = sv.resumo_da_conferencia(s1.lote)
    assert (r.atencao, r.rejeitados, r.confirmados) == (14, 1, 0)
    s1 = sv.decidir(s1, "aprovar", segundo, PESSOA, "conferido (teste)", conferiu_evidencia=True)
    r = sv.resumo_da_conferencia(s1.lote)
    assert (r.atencao, r.rejeitados, r.confirmados, r.sem_inconsistencias) == (13, 1, 1, 1)


def test_consistente_nao_e_aprovado_no_resumo(copia):
    s1 = com_consistentes(abrir(copia, S1), 3)
    r = sv.resumo_da_conferencia(s1.lote)
    assert r.consistentes_a_confirmar == 3 and r.confirmados == 0
    assert r.sem_inconsistencias == 3 and r.atencao == 12
    assert r.aguardando_decisao == 15 and not r.lote_aprovado


# ------------------------------------------------------------------------------- fila


def test_fila_deixa_para_depois_no_fim_sem_perder_nenhum(copia):
    s1 = abrir(copia, S1)
    base = [f["id"] for f in sv.fila_com_adiados(s1.lote)]
    assert len(base) == 15
    adiada = base[0]
    depois = [f["id"] for f in sv.fila_com_adiados(s1.lote, (adiada,))]
    assert depois[-1] == adiada and depois[:-1] == base[1:] and sorted(depois) == sorted(base)


def test_fila_ignora_adiados_desconhecidos_e_repetidos(copia):
    s1 = abrir(copia, S1)
    base = [f["id"] for f in sv.fila_com_adiados(s1.lote)]
    assert [f["id"] for f in sv.fila_com_adiados(s1.lote, ("nao-existe",))] == base
    assert [f["id"] for f in sv.fila_com_adiados(s1.lote, (base[0], base[0]))] == [*base[1:], base[0]]


def test_fila_nao_traz_os_consistentes_que_entram_em_lote(copia):
    s1 = com_consistentes(abrir(copia, S1), 3)
    fila = {f["id"] for f in sv.fila_com_adiados(s1.lote)}
    assert len(fila) == 12 and not fila & set(ids_consistentes(s1, 3))


def test_fila_adiado_decidido_deixa_de_aparecer(copia):
    s1 = abrir(copia, S1)
    alvo = sv.fila_com_adiados(s1.lote)[0]["id"]
    s1 = sv.decidir(s1, "rejeitar", alvo, PESSOA, "teste")
    assert alvo not in [f["id"] for f in sv.fila_com_adiados(s1.lote, (alvo,))]


# ------------------------------------------------------------- aprovação em lote


def test_aprovar_consistentes_e_explicito_individual_e_identificado(copia):  # R11
    s1 = com_consistentes(abrir(copia, S1), 3)
    ids = sv.consistentes_para_aprovar(s1.lote)
    assert set(ids) == set(ids_consistentes(s1, 3))
    s1, aprovados = sv.aprovar_consistentes(s1, ids, PESSOA, "", conferiu_todos=True)
    assert sorted(aprovados) == sorted(ids)
    diario = [json.loads(l) for l in (s1.pasta / "decisoes.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(diario) == 3 and {d["tipo"] for d in diario} == {"aprovar"} and {d["responsavel"] for d in diario} == {PESSOA}
    assert all("aprovação explícita em lote de 3 itens consistentes" in d["motivo"] for d in diario)
    r = sv.resumo_da_conferencia(s1.lote)
    assert r.confirmados == 3 and r.consistentes_a_confirmar == 0
    assert not r.lote_aprovado  # aprovar itens não aprova o lote


def test_aprovar_consistentes_exige_pessoa_confirmacao_e_o_conjunto_exato(copia):
    s1 = com_consistentes(abrir(copia, S1), 3)
    ids = sv.consistentes_para_aprovar(s1.lote)
    with pytest.raises(sv.ErroInterface, match="identifique quem está decidindo"):
        sv.aprovar_consistentes(s1, ids, " ", conferiu_todos=True)
    with pytest.raises(sv.ErroInterface, match="confirme que conferiu"):
        sv.aprovar_consistentes(s1, ids, PESSOA, conferiu_todos=False)
    with pytest.raises(sv.ErroInterface, match="não são os do lote atual"):
        sv.aprovar_consistentes(s1, ids[:2], PESSOA, conferiu_todos=True)
    with pytest.raises(sv.ErroInterface, match="não são os do lote atual"):
        sv.aprovar_consistentes(s1, (*ids, s1.lote.registros[5].id_registro), PESSOA, conferiu_todos=True)
    assert not (s1.pasta / "decisoes.jsonl").exists()  # nada foi gravado


def test_sem_consistentes_nao_ha_o_que_aprovar_em_lote(copia):
    s1 = abrir(copia, S1)
    assert sv.consistentes_para_aprovar(s1.lote) == ()
    with pytest.raises(sv.ErroInterface, match="não há itens consistentes"):
        sv.aprovar_consistentes(s1, (), PESSOA, conferiu_todos=True)


def test_o_contrato_nao_admite_consistente_sem_evidencia_verificada_nem_com_alerta_critico(copia):  # R11
    """A interface se apoia numa invariante do contrato: consistente = valor verificado e sem alerta crítico."""
    s1 = abrir(copia, S1)
    r0 = s1.lote.registros[0]
    with pytest.raises(ValidationError, match="evidência de valor verificada"):
        r0.com_alteracoes(
            status_validacao=StatusValidacao.CONSISTENTE, motivo_alerta=(),
            evidencias=(_evidencia(r0, VerificacaoEvidencia.INDICADA_PELA_IA),),
        )
    with pytest.raises(ValidationError, match="alerta crítico"):
        r0.com_alteracoes(
            status_validacao=StatusValidacao.CONSISTENTE,
            motivo_alerta=(Alerta(codigo="PRECO_ATIPICO", explicacao="teste", severidade=Severidade.CRITICA),),
            evidencias=(_evidencia(r0),),
        )


def test_consistente_com_alerta_de_atencao_nunca_entra_em_lote_e_vai_para_a_fila(copia):  # R11
    s1 = abrir(copia, S1)
    r0 = s1.lote.registros[0]
    com_alerta = r0.com_alteracoes(
        status_validacao=StatusValidacao.CONSISTENTE,
        motivo_alerta=(Alerta(codigo="PRECO_ATIPICO_POUCA_REFERENCIA", explicacao="teste", severidade=Severidade.ATENCAO),),
        evidencias=(_evidencia(r0),),
    )
    lote = s1.lote.com_alteracoes(registros=(com_alerta, *s1.lote.registros[1:]))
    assert r0.id_registro not in sv.consistentes_para_aprovar(lote)
    assert r0.id_registro in {f["id"] for f in sv.fila_com_adiados(lote)}
    assert sv.resumo_da_conferencia(lote).atencao == 15


def test_aprovar_consistentes_revalida_contra_o_lote_atual(copia):
    s1 = com_consistentes(abrir(copia, S1), 3)
    ids = sv.consistentes_para_aprovar(s1.lote)
    s1 = sv.decidir(s1, "rejeitar", ids[0], PESSOA, "rejeitado antes (teste)")
    with pytest.raises(sv.ErroInterface, match="não são os do lote atual"):
        sv.aprovar_consistentes(s1, ids, PESSOA, conferiu_todos=True)


# ------------------------------------------------------------------- tabela simples


def test_tabela_de_produtos_traz_o_essencial_e_nunca_zera_ausencia(copia):  # R12, R13
    s2 = abrir(copia, S2)
    linhas = sv.produtos_da_tabela(s2.lote)
    assert len(linhas) == 13 and set(linhas[0]) == {"id", "Produto", "Variação", "Preço", "Página", "situacao_valor"}
    assert any(l["Preço"] in {"Sob consulta", "Indisponível", "Sem valor informado"} for l in linhas)
    assert not any(l["Preço"] in {"R$ 0,00", "0", "0,00"} for l in linhas)


def test_exemplos_da_demonstracao_tem_titulo_curto(copia):
    execs = {e.hash12: e for e in sv.listar_execucoes(copia)}
    assert all(e.titulo and len(e.titulo) < 90 for e in execs.values()) and len(execs) == 3


# -------------------------------------------------------------------------- linguagem


def test_exemplos_pedidos_de_traducao_dos_alertas():
    assert linguagem.mensagem_do_alerta("CLASSIFICACAO_DE_VARIACAO_AMBIGUA").titulo == "Confirme o tipo desta variação"
    assert linguagem.mensagem_do_alerta("PRECO_ATIPICO_POUCA_REFERENCIA").titulo == "Este preço é muito diferente de outro semelhante"
    assert linguagem.mensagem_do_alerta("CONFERENCIA_VISUAL_NECESSARIA").titulo == "Confira esta informação no PDF"


def test_codigo_desconhecido_cai_numa_mensagem_geral_sem_expor_o_codigo():
    m = linguagem.mensagem_do_alerta("CODIGO_QUE_AINDA_NAO_EXISTE")
    assert m.titulo == linguagem.CONFERIR_NO_PDF and "CODIGO_QUE" not in m.titulo + m.detalhe


def test_mensagens_nao_exibem_codigos_tecnicos():
    padrao = re.compile(r"\b[A-Z]{3,}_[A-Z_]{3,}\b")
    for codigo, m in linguagem._MENSAGENS.items():
        assert not padrao.search(m.titulo + " " + m.detalhe), codigo


def test_todo_alerta_dos_exemplos_tem_traducao_propria(copia):
    vistos = set()
    for h in (S1, S2, S3):
        sessao = abrir(copia, h)
        vistos |= {a.codigo for r in sessao.lote.registros for a in r.motivo_alerta}
    assert vistos and not [c for c in vistos if c not in linguagem._MENSAGENS]


def test_motivos_simples_ordenam_por_gravidade_nao_repetem_e_limitam(copia):
    s1 = abrir(copia, S1)
    det = sv.detalhe(s1, sv.fila_com_adiados(s1.lote)[0]["id"])
    motivos, extras = linguagem.motivos_simples(det["alertas"], set(det["alertas_que_exigem_fonte"]), limite=2)
    assert len(motivos) <= 2 and len({m.titulo for m in motivos}) == len(motivos)
    assert extras >= 0
    so_informativos = [{"codigo": "PRODUTO_HERDADO", "severidade": "informativo", "motivo": "x"}]
    assert linguagem.motivos_simples(so_informativos) == ([], 0)


def test_codigo_tecnico_em_mensagem_de_erro_vira_texto_simples():
    erro = "alerta não resolvido (PROMOCAO_DIVERGE_DO_IMPRESSO, CLASSIFICACAO_DE_VARIACAO_AMBIGUA): informe a fonte"
    texto = linguagem.sem_codigos_tecnicos(erro)
    assert "PROMOCAO_DIVERGE_DO_IMPRESSO" not in texto and "CLASSIFICACAO_DE_VARIACAO_AMBIGUA" not in texto
    assert "Confirme o tipo desta variação" in texto
    assert linguagem.sem_codigos_tecnicos("Sem códigos aqui, só PDF e R$ 10,00.") == "Sem códigos aqui, só PDF e R$ 10,00."
