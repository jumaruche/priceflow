"""Invariantes dos contratos. Todos os dados são inventados para o teste."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError

from priceflow.schemas import (
    AcaoRevisao,
    Alerta,
    AprovacaoLote,
    Dinheiro,
    DocumentoMeta,
    EventoRevisao,
    Evidencia,
    ExtracaoBloco,
    Lote,
    OrigemPreco,
    PapelEvidencia,
    RegistroPreco,
    ResultadoPagina,
    Severidade,
    StatusPagina,
    StatusValidacao,
    TipoPagina,
    TipoPreco,
    VerificacaoEvidencia,
)

ARQUIVO = "a" * 64
AGORA = datetime(2030, 1, 1, tzinfo=UTC)
EVIDENCIA = Evidencia(pagina=1, papel=PapelEvidencia.VALOR, trecho="linha de teste")
VERIFICADA = EVIDENCIA.com_alteracoes(verificacao=VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE)
CRITICO = Alerta(codigo="TESTE", explicacao="alerta de teste", severidade=Severidade.CRITICA)


def registro(**alteracoes) -> RegistroPreco:
    base = dict(
        id_registro="r0001",
        arquivo_id=ARQUIVO,
        codigo="ZZ-1",
        produto="Produto de teste",
        variacao="Modelo A",
        preco="10.00",
        preco_original="10.00",
        tipo_preco=TipoPreco.REGULAR,
        origem_preco=OrigemPreco.EXPLICITO,
        pagina_origem=(1,),
        evidencias=(EVIDENCIA,),
    )
    return RegistroPreco(**(base | alteracoes))


def lote(**alteracoes) -> Lote:
    base = dict(
        documento=DocumentoMeta(arquivo_id=ARQUIVO, nome_arquivo="t.pdf", total_paginas=1),
        data_referencia=date(2030, 1, 1),
        paginas=(
            ResultadoPagina(pagina=1, tipo=TipoPagina.TEXTUAL, status=StatusPagina.PROCESSADA),
        ),
    )
    return Lote(**(base | alteracoes))


def evento(acao=AcaoRevisao.APROVAR, **alteracoes) -> EventoRevisao:
    base = dict(acao=acao, responsavel="Pessoa Teste", data=AGORA, motivo="conferido")
    return EventoRevisao(**(base | alteracoes))


# ------------------------------------------------------------------------ dinheiro


@pytest.mark.parametrize("entrada", ["1234", "1234.5", "1234.50", 1234, Decimal("1234.5")])
def test_dinheiro_aceita_formatos_exatos(entrada):
    valor = TypeAdapter(Dinheiro).validate_python(entrada)
    assert valor.as_tuple().exponent == -2


@pytest.mark.parametrize(
    "entrada", [10.5, True, "1.234", "1.234,50", "R$ 10", "", Decimal("0.001"), Decimal("NaN")]
)
def test_dinheiro_recusa_entrada_ambigua(entrada):
    with pytest.raises(ValidationError):
        TypeAdapter(Dinheiro).validate_python(entrada)


# ------------------------------------------------------------------------ registro


@pytest.mark.parametrize(
    "tipo",
    [TipoPreco.SOB_CONSULTA, TipoPreco.INDISPONIVEL, TipoPreco.SEM_VALOR_INFORMADO],
)
def test_ausencia_de_preco_nunca_vira_zero(tipo):
    assert registro(tipo_preco=tipo, preco=None, origem_preco=None).preco is None
    with pytest.raises(ValidationError):
        registro(tipo_preco=tipo, preco="0", origem_preco=None)


def test_preco_regular_exige_valor():
    with pytest.raises(ValidationError):
        registro(preco=None)


def test_correcao_preserva_original_e_cita_evidencia():
    correcao = Evidencia(pagina=2, papel=PapelEvidencia.CORRECAO, trecho="onde se lê")
    corrigido = registro(
        preco="12.00",
        origem_preco=OrigemPreco.CORRIGIDO_DOCUMENTALMENTE,
        pagina_origem=(1, 2),
        evidencias=(EVIDENCIA, correcao),
    )
    assert (corrigido.preco_original, corrigido.preco) == (Decimal("10.00"), Decimal("12.00"))
    with pytest.raises(ValidationError):
        corrigido.com_alteracoes(evidencias=(EVIDENCIA,))


def test_evidencia_deve_estar_nas_paginas_de_origem():
    with pytest.raises(ValidationError):
        registro(pagina_origem=(2,))


def test_consistente_exige_evidencia_verificada_automaticamente_e_nenhum_alerta_critico():
    status = StatusValidacao.CONSISTENTE
    assert registro(status_validacao=status, evidencias=(VERIFICADA,))
    for evidencias in ((), (EVIDENCIA,)):  # sem evidência, ou só indicada pela IA
        with pytest.raises(ValidationError):
            registro(status_validacao=status, evidencias=evidencias)
    with pytest.raises(ValidationError):
        registro(status_validacao=status, evidencias=(VERIFICADA,), motivo_alerta=(CRITICO,))


def test_evidencia_indicada_pela_ia_nao_conta_como_verificada():
    assert EVIDENCIA.verificacao is VerificacaoEvidencia.INDICADA_PELA_IA and not EVIDENCIA.comprovada
    visual = EVIDENCIA.com_alteracoes(verificacao=VerificacaoEvidencia.CONFERENCIA_VISUAL_NECESSARIA)
    assert not visual.comprovada
    for estado in (VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE, VerificacaoEvidencia.CONFIRMADA_POR_PESSOA):
        assert EVIDENCIA.com_alteracoes(verificacao=estado).comprovada


def test_aprovacao_exige_evento_humano_e_evidencia_comprovada():
    with pytest.raises(ValidationError):
        registro(status_validacao=StatusValidacao.APROVADO, evidencias=(VERIFICADA,))
    assert registro(status_validacao=StatusValidacao.APROVADO, evidencias=(VERIFICADA,), revisao=(evento(),))
    with pytest.raises(ValidationError):  # evidência só indicada pela IA
        registro(status_validacao=StatusValidacao.APROVADO, revisao=(evento(),))
    confirmada = EVIDENCIA.com_alteracoes(verificacao=VerificacaoEvidencia.CONFIRMADA_POR_PESSOA)
    assert registro(status_validacao=StatusValidacao.APROVADO, evidencias=(confirmada,), revisao=(evento(),))


def test_aprovar_alerta_critico_exige_fonte():
    base = registro(motivo_alerta=(CRITICO,), evidencias=(VERIFICADA,))
    with pytest.raises(ValidationError):
        base.com_alteracoes(status_validacao=StatusValidacao.APROVADO, revisao=(evento(),))
    aprovado = base.com_alteracoes(
        status_validacao=StatusValidacao.APROVADO,
        revisao=(evento(fonte="confirmação por escrito"),),
    )
    assert aprovado.motivo_alerta == (CRITICO,)  # o alerta permanece na trilha
    assert base.status_validacao is StatusValidacao.PENDENTE  # original intacto


def test_preco_editado_por_pessoa_exige_evento_de_edicao():
    with pytest.raises(ValidationError):
        registro(origem_preco=OrigemPreco.EDITADO_POR_PESSOA)
    editado = registro(
        origem_preco=OrigemPreco.EDITADO_POR_PESSOA,
        revisao=(evento(AcaoRevisao.EDITAR, antes={"preco": "10.00"}, depois={"preco": "11.00"}, fonte="e-mail"),),
    )
    assert editado.origem_preco is OrigemPreco.EDITADO_POR_PESSOA


def test_severidades_sao_informativo_atencao_critica():
    assert [s.value for s in Severidade] == ["informativo", "atencao", "critica"]


def test_edicao_exige_antes_depois_e_fonte():
    with pytest.raises(ValidationError):
        evento(AcaoRevisao.EDITAR)


def test_chave_logica_distingue_variacoes_e_ignora_caixa():
    assert registro().chave_logica != registro(variacao="Modelo B").chave_logica
    assert registro().chave_logica == registro(codigo="zz-1", variacao="modelo  a").chave_logica


def test_campo_desconhecido_e_recusado():
    with pytest.raises(ValidationError):
        registro(campo_inventado="x")


# ---------------------------------------------------------------------------- lote


def test_json_preserva_valores_exatos():
    original = lote(registros=(registro(preco="1234.50", preco_original="1234.50"),))
    recarregado = Lote.model_validate_json(original.model_dump_json())
    assert recarregado == original
    assert recarregado.registros[0].preco == Decimal("1234.50")


def test_lote_incompleto_nao_pode_ser_aprovado():
    falha = ResultadoPagina(
        pagina=1, tipo=TipoPagina.IMAGEM, status=StatusPagina.FALHA, erro="timeout"
    )
    incompleto = lote(paginas=(falha,))
    assert not incompleto.completo
    with pytest.raises(ValidationError):
        incompleto.com_alteracoes(aprovacao=AprovacaoLote(responsavel="T", data=AGORA))


def test_lote_so_e_aprovado_com_todos_os_registros_decididos():
    consistente = registro(status_validacao=StatusValidacao.CONSISTENTE, evidencias=(VERIFICADA,))
    with pytest.raises(ValidationError):
        lote(registros=(consistente,)).com_alteracoes(aprovacao=AprovacaoLote(responsavel="T", data=AGORA))
    aprovado = registro(status_validacao=StatusValidacao.APROVADO, evidencias=(VERIFICADA,), revisao=(evento(),))
    assert lote(registros=(aprovado,)).com_alteracoes(aprovacao=AprovacaoLote(responsavel="T", data=AGORA))


def test_id_de_registro_nao_pode_repetir():
    with pytest.raises(ValidationError):
        lote(registros=(registro(), registro(variacao="Modelo B")))


def test_pendencia_critica_bloqueia_aprovacao_do_lote():
    pendente = lote(registros=(registro(motivo_alerta=(CRITICO,)),))
    assert len(pendente.pendencias_criticas) == 1
    with pytest.raises(ValidationError):
        pendente.com_alteracoes(aprovacao=AprovacaoLote(responsavel="T", data=AGORA))


def test_registro_de_outro_arquivo_e_recusado():
    with pytest.raises(ValidationError):
        lote(registros=(registro(arquivo_id="b" * 64),))


# ----------------------------------------------------------- contrato do modelo


def test_schema_do_modelo_exige_todos_os_campos_e_recusa_extras():
    schema = ExtracaoBloco.model_json_schema()
    for objeto in [schema, *schema["$defs"].values()]:
        if "properties" not in objeto:
            continue  # enumerações
        assert set(objeto["required"]) == set(objeto["properties"])
        assert objeto["additionalProperties"] is False


def test_schema_do_modelo_cabe_na_saida_estruturada():
    """Sem tipos união nem restrições numéricas, limitados pelos provedores."""
    texto = json.dumps(ExtracaoBloco.model_json_schema())
    for palavra in ('"anyOf"', '"oneOf"', '"minimum"', '"maximum"', '"maxItems"', '"default"'):
        assert palavra not in texto


def test_modelo_nao_decide_status_nem_converte_preco():
    campos = str(ExtracaoBloco.model_json_schema())
    for proibido in ("status_validacao", "origem_preco", "preco_original"):
        assert proibido not in campos


@pytest.mark.parametrize("quem", ["vigencia_do_preco", "vigencia_da_variacao"])
def test_vigencia_do_preco_e_da_variacao_recusam_fim_antes_do_inicio(quem):  # R17 R18
    with pytest.raises(ValidationError, match="anterior ao início"):
        registro(**{f"{quem}_inicio": date(2030, 2, 1), f"{quem}_fim": date(2030, 1, 1)})
    registro(**{f"{quem}_inicio": date(2030, 1, 1), f"{quem}_fim": None})  # fim aberto é válido
