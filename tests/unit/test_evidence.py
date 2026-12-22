"""Verificação local de evidências. Dados inventados.

Princípio testado: achar o trecho no texto não basta. Para ser `verificada_automaticamente` a
evidência precisa ligar código, valor e variação (coluna ou atributos) na própria página.
"""

from priceflow.evidence import verificar_evidencias
from priceflow.schemas import (
    PapelEvidencia,
    Severidade,
    StatusValidacao,
    TipoNota,
    TipoPagina,
    TrechoExtraido,
    VerificacaoEvidencia as V,
)
from tests.fixtures.extracoes import documento, item, nota, preco
from tests.fixtures.m4 import AGORA, TABELA, construir, it, tres


def estado(lote, i=1):
    return lote.registros[i].evidencias[0]


def codigos(lote, i=1):
    return {a.codigo: a.severidade for a in lote.registros[i].motivo_alerta}


def test_valor_codigo_e_coluna_conferem_e_a_evidencia_e_verificada():  # R14
    lote = construir(tres())
    e = estado(lote)
    assert e.verificacao is V.VERIFICADA_AUTOMATICAMENTE
    assert "coluna 2 de 3" in e.detalhe_verificacao
    assert lote.registros[1].status_validacao is StatusValidacao.CONSISTENTE


def test_valor_certo_na_coluna_errada_nao_e_verificado_e_e_critico():  # R14
    """O mesmo trecho existe na página, mas a associação produto-variação-preço está errada."""
    lote = construir(tres(valor="1.200,00"))  # 1.200,00 existe na linha, mas é a coluna 3
    assert estado(lote).verificacao is not V.VERIFICADA_AUTOMATICAMENTE
    assert codigos(lote)["VALOR_EM_COLUNA_DIFERENTE"] is Severidade.CRITICA
    assert lote.registros[1].status_validacao is StatusValidacao.PENDENTE


def test_valor_de_outra_linha_nao_serve_para_este_codigo():
    lote = construir(tres(valor="2.100,00"))  # valor da linha BB-2
    assert estado(lote).verificacao is V.CONFERENCIA_VISUAL_NECESSARIA
    assert lote.registros[1].status_validacao is StatusValidacao.PENDENTE


def test_valor_inexistente_na_pagina_e_critico():
    lote = construir(tres(valor="9.999,00", trecho="1.100,00"))
    assert codigos(lote)["VALOR_AUSENTE_NA_PAGINA"] is Severidade.CRITICA
    assert estado(lote).verificacao is V.CONFERENCIA_VISUAL_NECESSARIA


def test_trecho_que_nao_esta_no_texto_vai_para_conferencia_visual_com_atencao():
    lote = construir(tres(trecho="texto que não existe na página"))
    assert estado(lote).verificacao is V.CONFERENCIA_VISUAL_NECESSARIA
    assert codigos(lote)["EVIDENCIA_NAO_LOCALIZADA"] is Severidade.ATENCAO


def test_trecho_reconstruido_de_linhas_vizinhas_e_declarado_como_tal():
    lote = construir(tres())
    reconstruido = lote.registros[0].evidencias[0].com_alteracoes(trecho="AA-1 Sofá 2 lugares 1.000,00")
    lote = verificar_evidencias(
        lote.com_alteracoes(registros=(lote.registros[0].com_alteracoes(evidencias=(reconstruido,)), *lote.registros[1:])),
        documento(1, {1: TABELA}), AGORA,
    )
    e = estado(lote, 0)
    assert e.verificacao is V.VERIFICADA_AUTOMATICAMENTE and "reconstruído" in e.detalhe_verificacao


def test_pagina_sem_camada_de_texto_exige_conferencia_visual():  # R19
    lote = construir(tres(), textos={}, tipos={1: TipoPagina.IMAGEM})
    assert estado(lote).verificacao is V.CONFERENCIA_VISUAL_NECESSARIA
    assert "camada de texto" in estado(lote).detalhe_verificacao
    assert codigos(lote)["CONFERENCIA_VISUAL_NECESSARIA"] is Severidade.INFORMATIVO
    assert lote.registros[1].status_validacao is StatusValidacao.PENDENTE
    assert not lote.registros[1].tem_alerta_critico  # limite do método, não erro do registro


def test_linha_com_numero_de_valores_diferente_do_cabecalho_nao_e_adivinhada():
    texto = TABELA.replace("1.000,00 1.100,00 1.200,00", "1.100,00 1.200,00")
    lote = construir(tres(), textos={1: texto})
    assert estado(lote).verificacao is V.CONFERENCIA_VISUAL_NECESSARIA
    assert "colunas" in estado(lote).detalhe_verificacao


def test_varios_valores_sem_cabecalho_de_colunas_vai_para_conferencia_visual():
    texto = "AA-1 Sofá\n2 lugares 180 x 90 1.000,00 1.100,00 1.200,00\n"
    lote = construir(tres(), textos={1: texto})
    assert estado(lote).verificacao is V.CONFERENCIA_VISUAL_NECESSARIA


def test_item_sem_codigo_nao_tem_linha_localizavel():
    lote = construir(tres(codigo=""))
    assert estado(lote).verificacao is V.CONFERENCIA_VISUAL_NECESSARIA


# ----------------------------------------------- tabela de uma célula por linha (R14)

LISTA = (
    "Mesa Gama\n"
    "GG-10 180 x 90\n"
    "Freijó . . . . . . R$ 6.850,00\n"
    "Nogueira . . . . . R$ 7.320,00\n"
    "GG-20 220 x 100\n"
    "Freijó . . . . . . R$ 8.190,00\n"
)


def gama(acabamento="Nogueira", valor="R$ 7.320,00", trecho="Nogueira R$ 7.320,00"):
    return item(
        codigo="GG-10", produto="Mesa Gama", configuracao="", medidas_cm="180 x 90",
        acabamento=acabamento, grade_tecido="", precos=[preco(valor)],
        evidencias=(TrechoExtraido(pagina=1, trecho=trecho, papel=PapelEvidencia.VALOR),),
    )  # fmt: skip


def irma():
    return item(
        codigo="GG-10", produto="Mesa Gama", configuracao="", medidas_cm="180 x 90",
        acabamento="Freijó", grade_tecido="",
        precos=[preco("R$ 6.850,00")],
        evidencias=(TrechoExtraido(pagina=1, trecho="Freijó R$ 6.850,00", papel=PapelEvidencia.VALOR),),
    )  # fmt: skip


def test_linha_unica_com_atributo_que_distingue_a_variacao_e_verificada():
    lote = construir([irma(), gama()], textos={1: LISTA})
    assert [r.evidencias[0].verificacao for r in lote.registros] == [V.VERIFICADA_AUTOMATICAMENTE] * 2


def test_atributo_trocado_entre_variacoes_nao_e_verificado():
    # o registro diz Nogueira, mas o valor impresso é o da linha de Freijó
    errado = gama(acabamento="Nogueira", valor="R$ 6.850,00", trecho="Freijó R$ 6.850,00")
    lote = construir([irma(), gama(), errado], textos={1: LISTA})
    assert lote.registros[0].evidencias[0].verificacao is V.VERIFICADA_AUTOMATICAMENTE
    assert lote.registros[2].evidencias[0].verificacao is V.CONFERENCIA_VISUAL_NECESSARIA
    assert "distingue a variação" in lote.registros[2].evidencias[0].detalhe_verificacao


def test_linha_de_produto_nao_extraido_nao_empresta_valor_ao_codigo_anterior():
    """BB-2 não tem registro, mas sua linha encerra o bloco de AA-1."""
    lote = construir(tres(valor="2.100,00"))
    assert estado(lote).verificacao is V.CONFERENCIA_VISUAL_NECESSARIA


# ----------------------------------------------------------- evidência de nota


def test_evidencia_de_correcao_exige_o_trecho_e_o_valor_novo():
    texto_nota = "Onde se lê 1.000,00 leia R$ 1.200,00"
    correcao = nota(TipoNota.CORRECAO, texto_nota, codigos=["AA-1"], anterior="1.000,00", novo="R$ 1.200,00")
    textos = {1: TABELA + texto_nota + "\n"}
    lote = construir(tres(), [correcao], textos=textos)
    por_papel = {e.papel: e for e in lote.registros[0].evidencias}
    assert por_papel[PapelEvidencia.CORRECAO].verificacao is V.VERIFICADA_AUTOMATICAMENTE
    assert por_papel[PapelEvidencia.VALOR].verificacao is V.VERIFICADA_AUTOMATICAMENTE

    sem_nota_na_pagina = construir(tres(), [correcao])
    evid = {e.papel: e for e in sem_nota_na_pagina.registros[0].evidencias}
    assert evid[PapelEvidencia.CORRECAO].verificacao is V.CONFERENCIA_VISUAL_NECESSARIA


# ------------------------------------------------------- idempotência e decisões


def test_verificar_de_novo_nao_muda_o_resultado_nem_repete_eventos():
    lote = construir(tres())
    doc = documento(1, {1: TABELA})
    de_novo = verificar_evidencias(lote, doc, AGORA)
    assert de_novo.registros == lote.registros and len(de_novo.auditoria) == len(lote.auditoria)


def test_auditoria_registra_estado_anterior_e_novo_da_evidencia():
    lote = construir(tres())
    eventos = [e for e in lote.auditoria if e.regra == "EVIDENCIA_VERIFICADA_AUTOMATICAMENTE" and e.evidencia == "1.100,00"]
    (ev,) = eventos
    assert (ev.valor_anterior, ev.valor_novo, ev.pagina) == ("indicada_pela_ia", "verificada_automaticamente", 1)
    assert ev.responsavel == "sistema" and ev.id_registro == lote.registros[1].id_registro


def test_conversao_sem_verificacao_deixa_a_evidencia_indicada_pela_ia():
    lote = construir(tres(), evidencias=False, validacao=False)
    assert estado(lote).verificacao is V.INDICADA_PELA_IA


def test_valor_sem_simbolo_de_moeda_e_comparado_pela_celula():
    lote = construir(tres(valor="R$ 1.100,00", trecho="1.100,00"))
    assert estado(lote).verificacao is V.VERIFICADA_AUTOMATICAMENTE
