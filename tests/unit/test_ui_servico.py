"""Camada de serviço da interface (M6), sem navegador.

Dados: os documentos SINTÉTICOS (inventados) de `demo/`, abertos numa cópia temporária, e um PDF
sintético com provedor falso para o caminho "ao vivo". Nenhuma chamada real à API. As decisões
usam pessoa fictícia explícita; nenhuma aprovação é feita sobre o PDF do case.
"""

import dataclasses
import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

from priceflow.config import Configuracao
from priceflow.export import ErroPublicacao
from priceflow.ingestion import ErroIngestao
from priceflow.review import AprovacaoBloqueada, ErroRevisao
from priceflow.schemas import StatusValidacao
from priceflow.ui import servico as sv
from priceflow.ui.formatos import categoria_do_alerta
from priceflow.validation import CODIGOS_DOCUMENTO, CODIGOS_VALIDACAO
from tests.fixtures.pdf_sintetico import gerar_pdf_m4
from tests.integration.test_m4_ponta_a_ponta import Provedor, resposta_do_modelo

RAIZ = Path(__file__).resolve().parents[2]
DEMO = RAIZ / "demo"
PESSOA = "Pessoa Fictícia de Teste"
S1, S2, S3 = "13137b7c94bb", "da10d695a07f", "c6be0404a048"


def _hashes(pasta: Path) -> dict[str, str]:
    return {
        str(a.relative_to(pasta)): hashlib.sha256(a.read_bytes()).hexdigest()
        for a in sorted(pasta.rglob("*")) if a.is_file()
    }  # fmt: skip


@pytest.fixture
def copia(tmp_path):
    destino = sv.preparar_demonstracao(DEMO, tmp_path / "copia")
    return Configuracao(outputs_dir=destino)


def abrir(config: Configuracao, hash12: str) -> sv.Sessao:
    (e,) = [e for e in sv.listar_execucoes(config) if e.hash12 == hash12]
    return sv.abrir_execucao(e.pdf, config, sv.Origem.DEMONSTRACAO)


@pytest.fixture
def s1(copia):
    return abrir(copia, S1)


@pytest.fixture
def vivo(tmp_path):
    config = Configuracao(outputs_dir=tmp_path / "out", ai_max_tokens=2000)
    return config, gerar_pdf_m4(tmp_path / "tabela.pdf"), Provedor([resposta_do_modelo()])


# ------------------------------------------------------------------ demonstração e cópia


def test_demonstracao_acompanha_o_projeto_e_nao_inclui_o_documento_do_case():
    pastas = sorted(p.name for p in DEMO.iterdir() if p.is_dir())
    assert pastas == sorted([S1, S2, S3])
    for pasta in DEMO.iterdir():
        assert list(pasta.glob("*.pdf")) and list(pasta.glob("extracao_bruta_*.json"))
        assert "INVENTADO" in json.loads((pasta / "demonstracao.json").read_text(encoding="utf-8"))["aviso"]


def test_demonstracao_trabalha_numa_copia_e_preserva_os_originais(tmp_path):
    antes = _hashes(DEMO)
    config = Configuracao(outputs_dir=sv.preparar_demonstracao(DEMO, tmp_path / "copia"))
    sessao = abrir(config, S1)
    pendente = sv.fila_de_conferencia(sessao.lote)[-1]["id"]
    sv.decidir(sessao, "rejeitar", pendente, PESSOA, "teste de decisão na cópia")

    assert _hashes(DEMO) == antes  # nada do original mudou (nem arquivos novos)
    assert (config.outputs_dir / S1 / "m4" / "decisoes.jsonl").is_file()
    assert not list(DEMO.rglob("decisoes.jsonl"))  # decisão de teste só existe na cópia


def test_reiniciar_demonstracao_descarta_as_decisoes_de_teste(tmp_path):
    destino = tmp_path / "copia"
    config = Configuracao(outputs_dir=sv.preparar_demonstracao(DEMO, destino))
    sessao = abrir(config, S1)
    sv.decidir(sessao, "rejeitar", sv.fila_de_conferencia(sessao.lote)[0]["id"], PESSOA, "teste")
    assert abrir(config, S1).lote.registros != sessao.lote.registros
    sv.preparar_demonstracao(DEMO, destino, reiniciar=True)
    assert not (destino / S1 / "m4" / "decisoes.jsonl").exists()
    assert sv.indicadores(abrir(config, S1)).por_status["rejeitado"] == 0


def test_a_copia_nao_pode_ficar_dentro_da_pasta_de_demonstracao():
    with pytest.raises(sv.ErroInterface):
        sv.preparar_demonstracao(DEMO, DEMO / "copia")


def test_listar_execucoes_mostra_pdf_decisoes_e_custo_da_execucao_original(copia):
    execs = {e.hash12: e for e in sv.listar_execucoes(copia)}
    assert set(execs) == {S1, S2, S3}
    assert all(e.pdf is not None and e.custo_usd is not None and e.decisoes == 0 for e in execs.values())
    assert execs[S1].descricao


# ---------------------------------------------------------------- upload e processamento


def test_guardar_pdf_copia_na_pasta_do_hash_e_nao_altera_o_original(tmp_path):
    config = Configuracao(outputs_dir=tmp_path / "out")
    origem = gerar_pdf_m4(tmp_path / "meu arquivo (1).pdf")
    antes = origem.read_bytes()
    guardado = sv.guardar_pdf(origem.name, antes, config)
    assert guardado.parent.name == hashlib.sha256(antes).hexdigest()[:12]
    assert guardado.read_bytes() == antes == origem.read_bytes()
    assert sv.guardar_pdf(origem.name, antes, config) == guardado  # idempotente


def test_guardar_pdf_invalido_e_recusado_e_nao_deixa_rastro(tmp_path):
    config = Configuracao(outputs_dir=tmp_path / "out")
    with pytest.raises(ErroIngestao):
        sv.guardar_pdf("../../fora.pdf", b"isto nao e um pdf", config)
    assert not any(config.outputs_dir.rglob("*")) if config.outputs_dir.exists() else True


def test_nome_de_arquivo_enviado_nao_escapa_da_pasta(tmp_path):
    config = Configuracao(outputs_dir=tmp_path / "out")
    pdf = gerar_pdf_m4(tmp_path / "a.pdf")
    destino = sv.guardar_pdf("..\\..\\x/../evil name.pdf", pdf.read_bytes(), config)
    assert destino.parent.parent == config.outputs_dir and destino.name == "evil_name.pdf"


def test_extracao_ao_vivo_exige_a_confirmacao_do_gasto(vivo):
    config, pdf, provedor = vivo
    with pytest.raises(sv.ErroInterface, match="confirme o gasto"):
        sv.processar_ao_vivo(pdf, provedor, config, custo_confirmado=False)
    assert provedor.chamadas == 0


def test_estimativa_precede_a_extracao_e_mostra_pior_caso_e_teto(vivo):
    config, pdf, provedor = vivo
    est = sv.estimar(pdf, provedor, config)
    assert est.blocos == ((1, 3, 1000),) and est.pior_caso_usd > 0
    assert est.teto_usd == Decimal(str(config.max_custo_usd)) and est.cabe_no_teto
    assert est.resposta_salva is False and provedor.chamadas == 0  # só contou tokens


def test_progresso_traz_eventos_reais_e_reabrir_nao_chama_a_api(vivo):
    config, pdf, provedor = vivo
    eventos: list[dict] = []
    sessao = sv.processar_ao_vivo(pdf, provedor, config, custo_confirmado=True, progresso=eventos.append)
    assert sessao.origem is sv.Origem.AO_VIVO and provedor.chamadas == 1
    assert [(e["etapa"], e.get("estado")) for e in eventos] == [
        ("ingestao", "concluida"), ("chamada", "iniciada"), ("chamada", "concluida"),
        ("local", "iniciada"), ("local", "concluida"),
    ]  # fmt: skip
    assert eventos[2]["duracao_s"] >= 0 and eventos[4]["registros"] == len(sessao.lote.registros)

    de_novo = sv.abrir_execucao(pdf, config)
    assert provedor.chamadas == 1 and de_novo.origem is sv.Origem.ARMAZENADA  # recuperado, não ao vivo
    reuso = sv.processar_ao_vivo(pdf, provedor, config, custo_confirmado=True)
    assert provedor.chamadas == 1 and reuso.origem is sv.Origem.ARMAZENADA
    assert reuso.metricas["custo_ia_adicional_usd"] == "0"


def test_execucao_ao_vivo_nao_nasce_de_abrir_execucao(vivo):
    config, pdf, _ = vivo
    with pytest.raises(sv.ErroInterface):
        sv.abrir_execucao(pdf, config, sv.Origem.AO_VIVO)


# ------------------------------------------------------------------------- indicadores


def test_indicadores_vem_do_lote_e_somam(s1):
    i = sv.indicadores(s1)
    assert i.registros == len(s1.lote.registros) == 15
    assert sum(i.por_status.values()) == i.registros
    assert i.aguardando_decisao == i.por_status["pendente"] + i.por_status["consistente"]
    assert sum(i.alertas_por_severidade.values()) == sum(n for *_, n in i.alertas_por_codigo)
    assert sum(sum(c.values()) for c in i.alertas_por_categoria.values()) == sum(i.alertas_por_severidade.values())
    assert i.custo_usd == s1.lote.execucao.custo_usd and i.latencia_ia_s == s1.lote.execucao.duracao_s
    assert i.registros_com_valor_verificado == sum(
        any(e.comprovada and e.papel.value == "valor" for e in r.evidencias) for r in s1.lote.registros
    )  # fmt: skip
    assert i.custo_adicional_nesta_sessao == "0"  # abrir resposta salva não gasta


def test_indicadores_nao_inventam_medidas_ausentes(s1):
    sem_medida = s1.com_lote(s1.lote.com_alteracoes(execucao=None))
    i = sv.indicadores(sem_medida)
    assert (i.custo_usd, i.latencia_ia_s, i.chamadas, i.tokens_entrada, i.modelo) == (None, None, None, None, None)


def test_indicadores_mudam_a_cada_decisao_e_voltam_iguais_apos_recarregar(copia):
    sessao = abrir(copia, S1)
    antes = sv.indicadores(sessao)
    ids = [f["id"] for f in sv.fila_de_conferencia(sessao.lote)]
    sessao = sv.decidir(sessao, "rejeitar", ids[0], PESSOA, "teste")
    meio = sv.indicadores(sessao)
    assert meio.por_status["rejeitado"] == 1 and meio.aguardando_decisao == antes.aguardando_decisao - 1
    sessao = sv.decidir(sessao, "reabrir", ids[0], PESSOA, "desfazer")
    assert sv.indicadores(sessao).por_status == antes.por_status
    sessao = sv.decidir(sessao, "rejeitar", ids[1], PESSOA, "teste")

    recarregada = abrir(copia, S1)  # reconstrói do disco: decisões reaplicadas
    sem_tempo = lambda i: dataclasses.replace(i, tempo_local_s=None)  # noqa: E731 - tempo local varia a cada execução
    assert sem_tempo(sv.indicadores(recarregada)) == sem_tempo(sv.indicadores(sessao))
    assert recarregada.orfas == ()


# --------------------------------------------------------------------- decisão humana


def test_decisao_exige_pessoa_identificada(s1):
    id_ = sv.fila_de_conferencia(s1.lote)[0]["id"]
    with pytest.raises(sv.ErroInterface, match="identifique"):
        sv.decidir(s1, "rejeitar", id_, "  ", "sem nome")
    for nome in ("sistema", "IA", "Claude"):
        with pytest.raises(ErroRevisao):
            sv.decidir(s1, "rejeitar", id_, nome, "não é pessoa")
    assert not s1.diario.caminho.exists()  # nada bloqueado é gravado


def test_decisao_exige_justificativa(s1):
    with pytest.raises(ErroRevisao, match="justificativa"):
        sv.decidir(s1, "rejeitar", sv.fila_de_conferencia(s1.lote)[0]["id"], PESSOA, "   ")


def test_alerta_critico_so_e_aprovado_com_a_fonte_pela_interface(s1):  # R11
    critico = next(f for f in sv.fila_de_conferencia(s1.lote) if f["exige_fonte"])
    det = sv.detalhe(s1, critico["id"])
    assert det["exige_fonte_para_aprovar"] and det["alertas_que_exigem_fonte"]
    with pytest.raises(AprovacaoBloqueada, match="informe a fonte"):
        sv.decidir(s1, "aprovar", critico["id"], PESSOA, "tentativa sem fonte", conferiu_evidencia=True)
    assert not s1.diario.caminho.exists()
    aprovada = sv.decidir(s1, "aprovar", critico["id"], PESSOA, "fornecedor confirmou", fonte="e-mail do fornecedor (fictício)", conferiu_evidencia=True)
    assert aprovada.lote.registro(critico["id"]).status_validacao is StatusValidacao.APROVADO
    assert len(s1.diario.ler()) == 1


def test_decisao_persiste_e_resiste_a_reabrir_o_documento(copia):
    sessao = abrir(copia, S2)
    id_ = sv.fila_de_conferencia(sessao.lote)[0]["id"]
    sv.decidir(sessao, "rejeitar", id_, PESSOA, "valor não confere")
    de_novo = abrir(copia, S2)
    r = de_novo.lote.registro(id_)
    assert r.status_validacao is StatusValidacao.REJEITADO
    assert r.revisao[-1].responsavel == PESSOA and r.revisao[-1].motivo == "valor não confere"
    (e,) = [e for e in sv.listar_execucoes(copia) if e.hash12 == S2]
    assert e.decisoes == 1


def test_aprovar_o_lote_exige_todos_decididos(s1):
    with pytest.raises(AprovacaoBloqueada, match="sem decisão humana|crítico"):
        sv.aprovar_o_lote(s1, PESSOA)
    with pytest.raises(sv.ErroInterface):
        sv.aprovar_o_lote(s1, "")


# -------------------------------------------------------------------- tabela consolidada


def test_tabela_consolidada_mostra_todos_os_registros_e_nunca_zera_ausencias(s1):  # R12, R13
    linhas = sv.linhas_consolidadas(s1.lote)
    assert len(linhas) == len(s1.lote.registros)
    sem_valor = [l for l, r in zip(linhas, s1.lote.registros) if r.preco is None]
    assert sem_valor, "o documento sintético tem 'consulte' e traço"
    for l in sem_valor:
        assert "0,00" not in l["preço reconciliado"] and l["preço reconciliado"] in {"Sob consulta", "Indisponível", "Sem valor informado"}


def test_tabela_consolidada_mostra_promocao_e_vigencias(vivo):  # R17, R18
    config, pdf, provedor = vivo
    sessao = sv.processar_ao_vivo(pdf, provedor, config, custo_confirmado=True, data_referencia=date(2030, 1, 10))
    linhas = {l["id"]: l for l in sv.linhas_consolidadas(sessao.lote, date(2030, 1, 10))}
    (promo,) = [r for r in sessao.lote.registros if r.codigo == "CC-3"]
    assert promo.vigencia_da_promocao_fim == date(2030, 1, 31)
    l = linhas[promo.id_registro]
    assert l["preço reconciliado"] == "R$ 1.390,00" and l["tipo de preço"] == "Promocional"
    assert l["vigência da promoção"].endswith("31/01/2030") and l["vigente em"] == "Sim"
    (descontinuado,) = [r for r in sessao.lote.registros if r.codigo == "BB-2" and r.grade_tecido == "Grade 1"]
    assert linhas[descontinuado.id_registro]["vigência da variação"].endswith("31/03/2030")
    depois = {l["id"]: l for l in sv.linhas_consolidadas(sessao.lote, date(2030, 4, 2))}
    assert depois[descontinuado.id_registro]["vigente em"].startswith("Não: variação descontinuada")


def test_busca_ignora_acento_e_caixa_e_filtros_se_combinam(s1):
    linhas = sv.linhas_consolidadas(s1.lote)
    assert len(sv.filtrar(linhas, busca="ESTANTE tulipa")) == len([l for l in linhas if "Estante Tulipa" in l["produto"]])
    assert sv.filtrar(linhas, busca="  ") == linhas
    criticos = sv.filtrar(linhas, severidades=("critica",))
    assert criticos and all(l["severidade"] == "critica" for l in criticos)
    assert sv.filtrar(linhas, severidades=("critica",), status=("aprovado",)) == []
    assert sv.filtrar(linhas, busca="nao existe isto") == []
    so_pag3 = sv.filtrar(linhas, paginas=(3,))
    assert so_pag3 and all("3" in l["página"].split(", ") for l in so_pag3)


def test_filtro_de_vigencia_na_data(s1):
    antes = sv.linhas_consolidadas(s1.lote, date(2029, 1, 1))  # antes do início da tabela
    depois = sv.linhas_consolidadas(s1.lote, date(2030, 3, 1))
    assert not sv.filtrar(antes, vigentes="sim")
    assert sv.filtrar(depois, vigentes="sim") and len(sv.filtrar(depois, vigentes="nao")) < len(depois)


def test_detalhe_traz_original_reconciliado_evidencia_e_pagina(s1):
    id_ = s1.lote.registros[0].id_registro
    det = sv.detalhe(s1, id_)
    assert {"Preço impresso", "Preço original", "Preço reconciliado"} <= det["campos"].keys()
    assert det["paginas"] and det["paginas_de_origem"] and det["evidencias"]
    assert all(e["verificacao"] in {"indicada_pela_ia", "verificada_automaticamente", "confirmada_por_pessoa", "conferencia_visual_necessaria"} for e in det["evidencias"])
    assert any(k.startswith("Vigente em") for k in det["vigencias"])


# ------------------------------------------------------------------ conferência agrupada


def test_grupos_so_reunem_a_ambiguidade_de_tipo_do_mesmo_contexto(copia):
    for h in (S1, S2):
        sessao = abrir(copia, h)
        grupos = sv.grupos_de_classificacao(sessao.lote)
        assert grupos
        for g in grupos:
            assert len(g.elegiveis) >= 2
            for id_ in g.elegiveis:
                r = sessao.lote.registro(id_)
                assert tuple(r.pagina_origem) == g.paginas
                assert sv._chave_de_contexto(r)[2] == g.atributos
                assert not r.exige_fonte_para_aprovar and not r.tem_alerta_critico
                assert {a.codigo for a in r.motivo_alerta if a.severidade.value != "informativo"} == {sv.CODIGO_AMBIGUIDADE}
                assert any(e.comprovada for e in r.evidencias)
            assert not set(g.elegiveis) & {i for i, _ in g.excluidos}


def test_grupo_nunca_inclui_anomalia_de_preco_nem_divergencia_comercial(copia):  # R11
    for h in (S1, S2, S3):
        sessao = abrir(copia, h)
        em_grupo = {i for g in sv.grupos_de_classificacao(sessao.lote) for i in g.elegiveis}
        for r in sessao.lote.registros:
            outros = {a.codigo for a in r.motivo_alerta if a.codigo != sv.CODIGO_AMBIGUIDADE and a.severidade.value != "informativo"}
            if outros or r.exige_fonte_para_aprovar:
                assert r.id_registro not in em_grupo, (h, r.codigo, outros)


def test_decisao_em_grupo_e_individual_identificada_e_marcada(copia):
    sessao = abrir(copia, S1)
    g = sv.grupos_de_classificacao(sessao.lote)[0]
    antes = {i: sessao.lote.registro(i).status_validacao for i in g.excluidos and [x for x, _ in g.excluidos]}
    nova, aprovados = sv.decidir_em_grupo(sessao, g.id_grupo, g.elegiveis, PESSOA, "tipo do atributo confirmado no PDF", conferiu_todos=True)

    assert tuple(aprovados) == g.elegiveis
    for id_ in g.elegiveis:
        r = nova.lote.registro(id_)
        assert r.status_validacao is StatusValidacao.APROVADO
        assert r.revisao[-1].responsavel == PESSOA and f"decisão em grupo {g.id_grupo}" in r.revisao[-1].motivo
    linhas = nova.diario.ler()
    assert [d.id_registro for d in linhas] == list(g.elegiveis) and all(d.tipo == "aprovar" for d in linhas)  # uma por registro
    for id_, status in antes.items():
        assert nova.lote.registro(id_).status_validacao is status  # quem ficou de fora não foi tocado
    assert all(x.id_grupo != g.id_grupo for x in sv.grupos_de_classificacao(nova.lote))
    assert abrir(copia, S1).lote.registro(g.elegiveis[0]).status_validacao is StatusValidacao.APROVADO


def test_decisao_em_grupo_exige_confirmacao_justificativa_pessoa_e_o_conjunto_inteiro(copia):
    sessao = abrir(copia, S1)
    g = sv.grupos_de_classificacao(sessao.lote)[0]
    chamada = lambda **kw: sv.decidir_em_grupo(sessao, g.id_grupo, kw.pop("ids", g.elegiveis), kw.pop("quem", PESSOA), kw.pop("just", "ok"), **kw)  # noqa: E731
    with pytest.raises(sv.ErroInterface, match="conferiu todos"):
        chamada(conferiu_todos=False)
    with pytest.raises(sv.ErroInterface, match="justificativa"):
        chamada(just=" ", conferiu_todos=True)
    with pytest.raises(sv.ErroInterface, match="identifique"):
        chamada(quem="", conferiu_todos=True)
    with pytest.raises(sv.ErroInterface, match="não são os do grupo"):
        chamada(ids=g.elegiveis[:-1], conferiu_todos=True)  # um registro escondido
    with pytest.raises(sv.ErroInterface, match="mudou ou não existe"):
        sv.decidir_em_grupo(sessao, "inexistente", g.elegiveis, PESSOA, "ok", conferiu_todos=True)
    assert not sessao.diario.caminho.exists()


def test_membros_do_grupo_mostram_todos_os_afetados_e_os_excluidos_com_motivo(copia):
    sessao = abrir(copia, S1)
    g = next(x for x in sv.grupos_de_classificacao(sessao.lote) if x.excluidos)
    assert [m["id"] for m in sv.membros_do_grupo(sessao.lote, g)] == list(g.elegiveis)
    fora = sv.membros_do_grupo(sessao.lote, g, excluidos=True)
    assert len(fora) == len(g.excluidos) and all(m["por que fica na revisão individual"] for m in fora)


# ----------------------------------------------------------------------------- exportação


def test_conferencia_inclui_todos_os_registros_e_se_identifica_como_demonstracao(s1):
    arquivo = sv.gerar_conferencia(s1)
    assert "DEMONSTRACAO" in arquivo.name and arquivo.parent == s1.pasta_de_exportacao
    livro = load_workbook(arquivo)
    precos = livro[next(n for n in livro.sheetnames if n.lower().startswith("preco"))]
    assert precos.max_row - 1 == len(s1.lote.registros)  # indisponíveis, sob consulta e pendentes inclusos
    resumo = {str(l[0].value): l[1].value for l in livro["Resumo"].iter_rows(min_row=2)}
    assert "Demonstração" in str(resumo["Origem da execução"])


def test_publicacao_antes_do_inicio_da_tabela_e_bloqueada(s1):  # R07
    with pytest.raises(ErroPublicacao, match="só vale a partir de"):
        sv.gerar_publicacao(s1, date(2029, 1, 1))
    with pytest.raises(ErroPublicacao, match="só vale a partir de"):
        sv.previa_de_publicacao(s1, date(2029, 1, 1))


def test_publicacao_sem_aprovados_nao_gera_planilha(s1):
    with pytest.raises(ErroPublicacao, match="nada a publicar"):
        sv.gerar_publicacao(s1, date(2030, 3, 1))
    assert not s1.pasta_de_exportacao.exists() or not list(s1.pasta_de_exportacao.glob("*PUBLICACAO*"))


def test_publicacao_parcial_nunca_se_apresenta_como_integral(s1):
    g = sv.grupos_de_classificacao(s1.lote)[0]
    sessao, aprovados = sv.decidir_em_grupo(s1, g.id_grupo, g.elegiveis, PESSOA, "tipo conferido", conferiu_todos=True)
    previa = sv.previa_de_publicacao(sessao, date(2030, 3, 1))
    assert previa.integral is False and previa.incluidos <= len(aprovados)
    assert not (sessao.pasta_de_exportacao).exists()  # a prévia não deixa arquivo
    resultado = sv.gerar_publicacao(sessao, date(2030, 3, 1))
    assert resultado.integral is False and "PARCIAL" in resultado.arquivo.name and "DEMONSTRACAO" in resultado.arquivo.name
    assert resultado.excluidos and all(motivo for _, motivo in resultado.excluidos)
    conferencia = load_workbook(resultado.arquivo)["Conferência"]
    assert str(conferencia["A1"].value).startswith("PUBLICAÇÃO PARCIAL")


def test_data_sugerida_respeita_a_vigencia_da_tabela(s1):
    assert sv.data_sugerida_de_publicacao(s1.lote, date(2026, 12, 21)) == s1.lote.documento.vigencia_inicio
    assert sv.data_sugerida_de_publicacao(s1.lote, date(2031, 1, 1)) == date(2031, 1, 1)


# -------------------------------------------------------------------------- apresentação


def test_todo_codigo_de_alerta_do_sistema_tem_categoria(copia):
    codigos = set(CODIGOS_VALIDACAO) | set(CODIGOS_DOCUMENTO)
    for h in (S1, S2, S3):
        i = sv.indicadores(abrir(copia, h))
        codigos |= {c for c, *_ in i.alertas_por_codigo}
    assert [c for c in sorted(codigos) if categoria_do_alerta(c) == "Outros"] == []
    assert categoria_do_alerta("CODIGO_NOVO_QUALQUER") == "Outros"


def test_identificacao_do_documento(s1):
    ident = sv.identificacao(s1)
    assert ident["Fornecedor"] != "não identificado" and ident["Vigência da tabela"] != "não identificada"
    assert ident["SHA-256"] == s1.lote.documento.arquivo_id
