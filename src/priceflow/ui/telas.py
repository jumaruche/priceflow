"""Telas Streamlit. Só apresentação: toda decisão passa por `priceflow.ui.servico`.

Quem decide é uma pessoa identificada na barra lateral (sem login: o nome informado fica
registrado em cada decisão). O PDF original só é lido.
"""

import hashlib
import time
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import streamlit as st

from priceflow.config import Configuracao
from priceflow.export import ErroPublicacao
from priceflow.ingestion import ErroIngestao, ingerir_pdf
from priceflow.pipeline import ErroPipeline, OrcamentoExcedido
from priceflow.provider import ErroProvedor, criar_provedor
from priceflow.review import CAMPOS_EDITAVEIS, ErroRevisao
from priceflow.schemas import StatusValidacao, TipoPreco
from priceflow.ui import servico as sv
from priceflow.ui.formatos import (
    ROTULO_SEVERIDADE,
    ROTULO_STATUS,
    ROTULO_TIPO_PRECO,
    ROTULO_VERIFICACAO,
    formatar_data,
    formatar_data_hora,
    formatar_percentual,
    formatar_segundos,
    formatar_usd,
)
from priceflow.ui.render import ErroDeRenderizacao, renderizar_pagina
from priceflow.ui.tema import (
    TOM_ORIGEM,
    TOM_SEVERIDADE,
    TOM_STATUS,
    TOM_VERIFICACAO,
    aplicar_tema,
    bloco_de_alerta,
    cartao,
    chip,
    faixa,
    pares,
    trecho,
)

TELAS = (
    "1 · Importação",
    "2 · Painel operacional",
    "3 · Conferência",
    "4 · Conferência agrupada",
    "5 · Tabela consolidada",
    "6 · Exportação",
)
_ERROS_ESPERADOS = (
    sv.ErroInterface, ErroRevisao, ErroPublicacao, ErroIngestao, ErroPipeline, OrcamentoExcedido, ErroProvedor,
)  # fmt: skip


def html(conteudo: str) -> None:
    st.markdown(conteudo, unsafe_allow_html=True)


def _lead(texto: str) -> None:
    html(f'<div class="pf-lead">{texto}</div>')


# --------------------------------------------------------------------------- estado


def _publico() -> bool:
    """Hospedagem pública: só demonstração, sem chave, sem envio de PDF, pasta própria por visitante."""
    return bool(st.session_state.get("publico"))


def _pasta_da_sessao() -> Path:
    """Pasta temporária exclusiva deste visitante; apagada quando a sessão termina."""
    if "pasta_de_sessao" not in st.session_state:
        sv.limpar_pastas_antigas()
        st.session_state["pasta_de_sessao"] = sv.PastaDeSessao()
    return st.session_state["pasta_de_sessao"].caminho


def _config(raiz: Path) -> Configuracao:
    if _publico():
        return sv.configuracao_publica(_pasta_da_sessao() / "_demonstracao")
    base = Configuracao()
    if st.session_state.get("demonstracao"):
        return Configuracao(outputs_dir=base.outputs_dir / "_demonstracao")
    return base


def _aviso_publico() -> None:
    html(faixa(
        "<b>Demonstração pública.</b> As respostas de IA foram <b>geradas anteriormente</b> e estão armazenadas: "
        "nenhuma chave de API existe neste ambiente e nenhuma chamada paga é feita. Os três documentos são "
        "<b>sintéticos (inventados)</b>. Suas decisões e planilhas ficam numa pasta temporária exclusiva desta "
        "sessão e somem ao fechar a página; outros visitantes não as veem. Não envie dados reais: "
        "o envio de PDF e a extração ao vivo estão desativados no servidor.",
        "atencao", ja_seguro=True,
    ))


def _sessao() -> sv.Sessao | None:
    return st.session_state.get("sessao")


def _invalidar_exportacoes() -> None:
    """Planilhas e prévias descrevem um estado do lote; depois de uma decisão já não valem."""
    st.session_state.pop("exportacao", None)
    st.session_state.pop("previa_de_publicacao", None)


def _definir_sessao(sessao: sv.Sessao | None) -> None:
    st.session_state["sessao"] = sessao
    st.session_state.pop("registro_atual", None)
    _invalidar_exportacoes()


def _atualizar_sessao(sessao: sv.Sessao) -> None:
    st.session_state["sessao"] = sessao
    _invalidar_exportacoes()


def _ir_para(tela: str, id_registro: str | None = None) -> None:
    """Pede a troca de tela. A troca vale no início da próxima execução (o seletor já existe)."""
    st.session_state["destino"] = tela
    if id_registro:
        st.session_state["registro_atual"] = id_registro


def _faixa_da_origem(sessao: sv.Sessao) -> None:
    tom = {"ao_vivo": "oliva", "armazenada": "info", "demonstracao": "atencao"}[sessao.origem.value]
    texto = f"{chip(sv.ROTULO_ORIGEM[sessao.origem], TOM_ORIGEM[sessao.origem.value])} &nbsp; " + (
        "As decisões ficam numa cópia dos dados de demonstração; os arquivos originais não são alterados."
        if sessao.origem is sv.Origem.DEMONSTRACAO else
        "Custos, tempos e tokens são os medidos na execução original."
        if sessao.origem is sv.Origem.ARMAZENADA else
        "Custo e tempos desta execução foram medidos agora e registrados em outputs/custos.jsonl."
    )
    html(faixa(texto, "atencao" if sessao.origem is sv.Origem.DEMONSTRACAO else "oliva" if tom == "oliva" else "info", ja_seguro=True))


def _exigir_sessao() -> sv.Sessao | None:
    sessao = _sessao()
    if sessao is None:
        html(faixa("Nenhum documento aberto. Abra um processamento na tela <b>1 · Importação</b>.", "info", ja_seguro=True))
        st.button("Ir para a importação", on_click=_ir_para, args=(TELAS[0],))
    return sessao


def _executar(acao):
    """Roda uma ação do serviço e mostra a mensagem de erro esperada sem derrubar a tela."""
    try:
        return acao()
    except _ERROS_ESPERADOS as erro:
        st.error(str(erro))
    except KeyError as erro:
        st.error(f"registro não encontrado: {erro}")
    return None


# ------------------------------------------------------------------------ barra lateral


def _barra_lateral(raiz: Path) -> None:
    with st.sidebar:
        st.markdown("# PriceFlow")
        html('<div class="pf-marca">Tabelas de preços de fornecedores: extração, conferência e exportação</div>')
        st.write("")
        st.radio("Etapa", TELAS, key="tela", label_visibility="collapsed")
        st.divider()
        st.text_input(
            "Responsável pela conferência", key="responsavel",
            placeholder="Ex.: Pessoa Fictícia de Teste" if _publico() else "Nome de quem decide",
            help="Sem login. O nome informado é gravado em cada decisão. Nomes como 'sistema' ou 'ia' são recusados.",
        )
        if _publico():
            html(chip("Demonstração pública", "atencao"))
            st.caption("Respostas de IA geradas antes e armazenadas. Sem chave de API, sem envio de PDF, sem custo.")
        else:
            st.toggle(
                "Modo demonstração", key="demonstracao", on_change=lambda: _definir_sessao(None),
                help="Abre execuções armazenadas que acompanham o projeto, sem chave de API, numa cópia dos dados.",
            )
        if st.session_state.get("demonstracao"):
            if st.button("Reiniciar demonstração", help="Recria a cópia e descarta as decisões de teste."):
                sv.preparar_demonstracao(raiz / "demo", _config(raiz).outputs_dir, reiniciar=True)
                _definir_sessao(None)
                st.toast("Demonstração reiniciada: decisões de teste descartadas.")
        sessao = _sessao()
        if sessao is not None:
            st.divider()
            st.caption("Documento aberto")
            st.write(sessao.lote.documento.nome_arquivo)
            html(chip(sv.ROTULO_ORIGEM[sessao.origem].split(":")[0].split("(")[0].strip(), TOM_ORIGEM[sessao.origem.value]))


# ------------------------------------------------------------------------- 1 · Importação


def _cartao_de_execucao(e: sv.ExecucaoArmazenada, config: Configuracao, origem: sv.Origem, chave: str) -> None:
    with st.container(border=True):
        c1, c2 = st.columns([4, 1])
        with c1:
            st.markdown(f"**{e.nome}**")
            if e.descricao:
                st.caption(e.descricao)
            html(" ".join(filter(None, [
                chip(e.fornecedor, "neutro") if e.fornecedor else None,
                chip(f"versão {e.versao}", "neutro") if e.versao else None,
                chip(f"{e.registros} registros" if e.registros is not None else "ainda não aberto: fornecedor e versão aparecem ao abrir", "neutro"),
                chip(f"{e.decisoes} decisão(ões) gravada(s)", "oliva" if e.decisoes else "neutro"),
            ])))
            st.caption(
                f"Execução original: {formatar_data_hora(e.gerada_em)} · modelo {e.modelo or 'não registrado'} · "
                f"custo {formatar_usd(e.custo_usd)} · hash {e.hash12}"
            )
        with c2:
            if e.pdf is None:
                st.caption("PDF não localizado: envie o mesmo arquivo para abrir.")
            elif st.button("Abrir", key=f"abrir_{chave}_{e.hash12}", type="primary", width="stretch"):
                sessao = _executar(lambda: sv.abrir_execucao(e.pdf, config, origem, st.session_state.get("data_ref")))
                if sessao is not None:
                    _definir_sessao(sessao)
                    _ir_para(TELAS[1])
                    st.rerun()


def _progresso_real(status, barra):
    """Mostra só eventos reais do pipeline (nada simulado)."""
    inicio = time.perf_counter()

    def mostrar(e: dict) -> None:
        etapa, estado = e["etapa"], e.get("estado")
        if etapa == "ingestao":
            status.write(f"PDF validado: {e['paginas']} página(s) em {e['blocos']} chamada(s) previstas.")
        elif etapa == "chamada" and estado == "iniciada":
            status.update(label=f"Aguardando a resposta do modelo (chamada {e['indice']} de {e['total']})…")
            status.write(
                f"Chamada {e['indice']}/{e['total']} enviada (páginas {e['paginas'][0]}–{e['paginas'][1]}): "
                f"{e['tokens_entrada_estimados']} tokens de entrada estimados; pior caso US$ {e['pior_caso_usd']}. "
                "Uma chamada não tem progresso intermediário: pode levar vários minutos."
            )
        elif etapa == "chamada" and estado == "concluida":
            barra.progress(e["indice"] / e["total"], text=f"{e['indice']} de {e['total']} chamadas concluídas")
            status.write(
                f"Chamada {e['indice']}/{e['total']} concluída em {formatar_segundos(e['duracao_s'])}: "
                f"{e['tokens_entrada']} tokens de entrada, {e['tokens_saida']} de saída, US$ {e['custo_usd']}."
            )
        elif etapa == "resposta_reutilizada":
            status.write(f"Resposta salva reutilizada ({e['arquivo']}): a API não foi chamada.")
        elif etapa == "local" and estado == "iniciada":
            status.update(label="Processamento local: conversão, regras comerciais, evidências e validação…")
        elif etapa == "local":
            status.write(f"Processamento local concluído: {e['registros']} registros. Tempo total {formatar_segundos(time.perf_counter() - inicio)}.")

    return mostrar


def _importar_novo(config: Configuracao) -> None:
    if _publico():
        st.error("O envio de PDF está desativado na demonstração pública.")
        return
    st.subheader("Enviar um PDF")
    enviado = st.file_uploader("PDF da tabela de preços", type=["pdf"], key="upload")
    if enviado is None:
        return
    conteudo = enviado.getvalue()
    pdf = _executar(lambda: sv.guardar_pdf(enviado.name, conteudo, config))
    if pdf is None:
        return
    documento = ingerir_pdf(pdf, config)
    tipos = {t: sum(p.tipo.value == t for p in documento.paginas) for t in ("textual", "mista", "imagem")}
    html(pares({
        "Arquivo": enviado.name, "Tamanho": f"{len(conteudo) / 1024:.0f} KB",
        "SHA-256": documento.arquivo_id, "Páginas": str(len(documento.paginas)),
        "Tipos de página": ", ".join(f"{n} {t}" for t, n in tipos.items() if n),
    }))
    st.caption(
        "Fornecedor, versão e vigência são identificados pela extração (IA) e aparecem depois que o "
        "documento é processado: a interface não tenta adivinhá-los antes."
    )
    st.checkbox("Usar data de referência específica (padrão: hoje)", key="usar_data_ref")
    st.session_state["data_ref"] = (
        st.date_input("Data de referência", value=date.today(), key="data_ref_valor", format="DD/MM/YYYY")
        if st.session_state.get("usar_data_ref") else None
    )
    existente = next((e for e in sv.listar_execucoes(config) if e.hash12 == hashlib.sha256(conteudo).hexdigest()[:12]), None)
    if existente is not None:
        html(faixa("Já existe uma resposta salva para este PDF: abrir <b>não chama a API</b> e não tem custo.", "info", ja_seguro=True))
        if st.button("Abrir sem chamar a API", type="primary", key="abrir_existente"):
            sessao = _executar(lambda: sv.abrir_execucao(pdf, config, sv.Origem.ARMAZENADA, st.session_state.get("data_ref")))
            if sessao is not None:
                _definir_sessao(sessao)
                _ir_para(TELAS[1])
                st.rerun()
        return
    _extracao_com_api(pdf, config)


def _extracao_com_api(pdf: Path, config: Configuracao) -> None:
    if _publico():
        st.error("A extração com a API está desativada na demonstração pública.")
        return
    st.subheader("Extrair com a API (gera custo)")
    try:
        provedor = criar_provedor(config)
    except ErroProvedor as erro:
        st.warning(f"Extração indisponível neste ambiente: {erro}. Configure o arquivo .env (a chave nunca é exibida) ou use o modo demonstração.")
        return
    if st.button("Estimar custo (só conta tokens)", key="estimar"):
        estimativa = _executar(lambda: sv.estimar(pdf, provedor, config))
        if estimativa is not None:
            st.session_state["estimativa"] = (str(pdf), estimativa)
    guardada = st.session_state.get("estimativa")
    if not guardada or guardada[0] != str(pdf):
        st.caption("A extração só é liberada depois da estimativa e da sua confirmação do gasto.")
        return
    est = guardada[1]
    c = st.columns(4)
    c[0].metric("Tokens de entrada", sum(b[2] for b in est.blocos))
    c[1].metric("Pior caso desta extração", formatar_usd(est.pior_caso_usd))
    c[2].metric("Gasto acumulado registrado", formatar_usd(est.acumulado_usd))
    c[3].metric("Teto configurado", formatar_usd(est.teto_usd))
    if not est.cabe_no_teto:
        st.error("O pior caso somado ao gasto acumulado passa do teto configurado: a extração está bloqueada.")
        return
    confirmado = st.checkbox(
        f"Confirmo o gasto de até {formatar_usd(est.pior_caso_usd)} (pior caso) com chamadas pagas à API", key="confirma_gasto"
    )
    if st.button("Extrair (chama a API)", type="primary", disabled=not confirmado, key="extrair"):
        barra = st.progress(0.0, text="Preparando…")
        with st.status("Processando o documento…", expanded=True) as status:
            sessao = _executar(lambda: sv.processar_ao_vivo(
                pdf, provedor, config, custo_confirmado=confirmado,
                data_referencia=st.session_state.get("data_ref"), progresso=_progresso_real(status, barra),
            ))
            status.update(label="Concluído" if sessao else "Falhou: nada foi publicado nem marcado como completo", state="complete" if sessao else "error")
        if sessao is not None:
            _definir_sessao(sessao)
            _ir_para(TELAS[1])
            st.rerun()


def tela_importacao(raiz: Path) -> None:
    st.title("Importação")
    config = _config(raiz)
    demo = bool(st.session_state.get("demonstracao"))
    if demo:
        sv.preparar_demonstracao(raiz / "demo", config.outputs_dir)
        _lead("Modo demonstração: execuções armazenadas de documentos <b>sintéticos (inventados)</b>. Nenhuma chave de API é usada e a API não é chamada.")
        if _publico():
            html(faixa("As decisões feitas aqui ficam numa <b>cópia exclusiva desta sessão</b>; os originais da pasta <code>demo/</code> e as sessões de outros visitantes não são tocados.", "atencao", ja_seguro=True))
        else:
            html(faixa("As decisões feitas aqui ficam numa <b>cópia</b> dos dados (<code>outputs/_demonstracao</code>); os originais da pasta <code>demo/</code> e as decisões reais não são tocados.", "atencao", ja_seguro=True))
        execs = sv.listar_execucoes(config)
        if not execs:
            st.warning("Nenhuma execução de demonstração encontrada na pasta demo/.")
        for e in execs:
            _cartao_de_execucao(e, config, sv.Origem.DEMONSTRACAO, "demo")
        return
    _lead("Envie o PDF da tabela de preços ou abra um processamento anterior. Abrir uma resposta já salva é local, gratuito e nunca chama a API.")
    esquerda, direita = st.columns([1, 1], gap="large")
    with esquerda:
        _importar_novo(config)
    with direita:
        st.subheader("Processamentos armazenados")
        execs = sv.listar_execucoes(config, (raiz / "inputs",))
        if not execs:
            st.caption("Nenhum processamento anterior em outputs/.")
        for e in execs:
            _cartao_de_execucao(e, config, sv.Origem.ARMAZENADA, "arm")


# ----------------------------------------------------------------------- 2 · Painel


def tela_painel() -> None:
    st.title("Painel operacional")
    sessao = _exigir_sessao()
    if sessao is None:
        return
    _faixa_da_origem(sessao)
    i = sv.indicadores(sessao)
    with st.expander("Documento", expanded=False):
        html(pares(sv.identificacao(sessao)))
    if not i.lote_completo:
        html(faixa(f"<b>Lote incompleto:</b> {i.paginas_processadas} de {i.paginas_total} páginas processadas. Não pode ser aprovado nem publicado.", "critico", ja_seguro=True))
    if sessao.orfas:
        html(faixa(f"{len(sessao.orfas)} decisão(ões) gravada(s) não puderam ser reaplicadas (o registro mudou).", "atencao"))

    st.subheader("Registros")
    c = st.columns(5)
    c[0].markdown(cartao("Extraídos", str(i.registros), "no documento"), unsafe_allow_html=True)
    c[1].markdown(cartao("Consistentes", str(i.por_status["consistente"]), "sem decisão humana ainda"), unsafe_allow_html=True)
    c[2].markdown(cartao("Pendentes", str(i.por_status["pendente"]), f"{i.criticos_abertos} com alerta crítico", "atencao" if i.por_status["pendente"] else None), unsafe_allow_html=True)
    c[3].markdown(cartao("Aprovados", str(i.por_status["aprovado"]), formatar_percentual(i.por_status["aprovado"], i.registros) + " do lote", "destaque"), unsafe_allow_html=True)
    c[4].markdown(cartao("Rejeitados", str(i.por_status["rejeitado"]), formatar_percentual(i.por_status["rejeitado"], i.registros) + " do lote"), unsafe_allow_html=True)
    estado_lote = "Aprovado por pessoa" if i.lote_aprovado else f"Não aprovado ({i.aguardando_decisao} sem decisão)"
    st.caption(f"Lote: {estado_lote}. “Consistente” significa que as validações automáticas passaram; não é aprovação.")

    st.subheader("Alertas")
    a1, a2 = st.columns([1, 2], gap="large")
    with a1:
        s = i.alertas_por_severidade
        st.markdown(cartao("Críticos", str(s["critica"]), tom="critico" if s["critica"] else None), unsafe_allow_html=True)
        st.write("")
        st.markdown(cartao("Atenção", str(s["atencao"]), tom="atencao" if s["atencao"] else None), unsafe_allow_html=True)
        st.write("")
        st.markdown(cartao("Informativos", str(s["informativo"])), unsafe_allow_html=True)
    with a2:
        if i.alertas_por_categoria:
            linhas = [
                {"Categoria": cat, **{ROTULO_SEVERIDADE[k]: v for k, v in sev.items()}, "Total": sum(sev.values())}
                for cat, sev in i.alertas_por_categoria.items()
            ]
            st.dataframe(linhas, hide_index=True, width="stretch")
        else:
            st.caption("Nenhum alerta neste lote.")
    st.write("")
    with st.expander("Alertas por código"):
        st.dataframe(
            [{"Código": c, "Severidade": ROTULO_SEVERIDADE[sv_], "Categoria": cat, "Ocorrências": n} for c, sv_, cat, n in i.alertas_por_codigo],
            hide_index=True, width="stretch",
        )

    st.subheader("Evidências")
    e1, e2 = st.columns([1, 2], gap="large")
    with e1:
        st.markdown(cartao(
            "Registros com valor verificado", str(i.registros_com_valor_verificado),
            f"{formatar_percentual(i.registros_com_valor_verificado, i.registros)} dos registros · {i.registros_sem_evidencia_de_valor} sem evidência de valor",
            "destaque",
        ), unsafe_allow_html=True)
    with e2:
        st.dataframe(
            [{"Origem da evidência": ROTULO_VERIFICACAO.get(k, k), "Evidências": n} for k, n in sorted(i.evidencias_por_estado.items())],
            hide_index=True, width="stretch",
        )
        st.caption("Só “verificada automaticamente” e “confirmada por pessoa” contam como verificação. O que a IA indicou sem verificação local é “não verificado”.")

    st.subheader("Custo e desempenho")
    origem_medida = "desta execução" if sessao.origem is sv.Origem.AO_VIVO else "da execução original"
    d = st.columns(4)
    d[0].markdown(cartao("Custo de processamento", formatar_usd(i.custo_usd), f"{origem_medida}; adicional nesta sessão: US$ {i.custo_adicional_nesta_sessao}"), unsafe_allow_html=True)
    d[1].markdown(cartao("Latência da IA (soma)", formatar_segundos(i.latencia_ia_s), f"{i.chamadas if i.chamadas is not None else 'n/d'} chamada(s) · " + (", ".join(formatar_segundos(t) for t in i.latencia_por_chamada_s) or "sem detalhe")), unsafe_allow_html=True)
    d[2].markdown(cartao("Tempo local", formatar_segundos(i.tempo_local_s), "conversão, regras, evidências, validação"), unsafe_allow_html=True)
    d[3].markdown(cartao("Tokens (entrada / saída)", f"{i.tokens_entrada if i.tokens_entrada is not None else 'não medido'} / {i.tokens_saida if i.tokens_saida is not None else 'não medido'}", i.modelo or "modelo não registrado"), unsafe_allow_html=True)
    st.caption("Tempo de trabalho humano: não medido (há roteiro controlado de medição na documentação).")


# ------------------------------------------------------------------- 3 · Conferência


@st.cache_data(show_spinner=False, max_entries=128)
def _imagem_da_pagina(sha: str, pagina: int, trechos: tuple[str, ...], _conteudo: bytes):
    return renderizar_pagina(_conteudo, pagina, trechos)


def _painel_do_pdf(sessao: sv.Sessao, det: dict) -> None:
    st.subheader("Página do PDF original")
    trechos = det["trechos_de_valor"]
    paginas = det["paginas"]
    abas = st.tabs([f"Página {p}" for p in paginas]) if len(paginas) > 1 else [st.container()]
    for aba, pagina in zip(abas, paginas):
        with aba:
            marcas = tuple(t for p, t in trechos if p == pagina)
            try:
                img = _imagem_da_pagina(sessao.lote.documento.arquivo_id, pagina, marcas, sessao.documento.conteudo)
            except ErroDeRenderizacao as erro:
                st.warning(str(erro))
                continue
            st.image(img.png, width="stretch")
            legenda = "Marcado: trecho indicado pela IA como evidência do valor." if img.marcas else "Sem marca na imagem."
            st.caption(f"{legenda} A marca é uma ajuda visual (busca de texto) e não substitui a conferência. " + (img.aviso or ""))
    with st.expander("Texto da camada de texto do PDF (páginas de origem)"):
        for pagina, texto in det["paginas_de_origem"].items():
            st.caption(f"Página {pagina}")
            html(trecho(texto))


def _bloco_de_dados(det: dict, *, completo: bool = True) -> None:
    """Cabeçalho do registro (estado e preços); com `completo`, também campos e vigências."""
    r = det["registro"]
    html(" ".join([
        chip(det["status_rotulo"], TOM_STATUS[r["status_validacao"]]),
        chip(ROTULO_TIPO_PRECO.get(r["tipo_preco"], r["tipo_preco"]), "neutro"),
        *( [chip("exige fonte para aprovar", "critico")] if det["exige_fonte_para_aprovar"] else [] ),
    ]))
    st.write("")
    m = st.columns(3)
    for coluna, rotulo in zip(m, ("Preço impresso", "Preço original", "Preço reconciliado")):
        coluna.markdown(cartao(rotulo, det["campos"][rotulo], pequeno=True), unsafe_allow_html=True)
    if completo:
        _campos_e_vigencias(det)


def _campos_e_vigencias(det: dict) -> None:
    r = det["registro"]
    html(pares(det["campos"]))
    st.subheader("Vigências")
    html(pares(det["vigencias"]))
    if det["periodos"]:
        with st.expander("Períodos de preço"):
            st.dataframe(det["periodos"], hide_index=True, width="stretch")
    if r["classificacao_da_variacao"]:
        with st.expander("Tipo dos atributos da variação"):
            st.dataframe(
                [{"campo": c["campo"], "valor": c["valor"], "tipo": c["tipo"], "base": c["base"], "ambígua": "sim" if c["ambigua"] else "não", "observação": c["observacao"] or ""} for c in r["classificacao_da_variacao"]],
                hide_index=True, width="stretch",
            )
    if r["marcas_de_nota"]:
        with st.expander("Marcas de nota impressas no atributo"):
            st.dataframe(r["marcas_de_nota"], hide_index=True, width="stretch")


def _bloco_de_alertas_e_evidencias(det: dict) -> None:
    st.subheader("Alertas")
    if not det["alertas"]:
        st.caption("Nenhum alerta neste registro.")
    exigem = set(det["alertas_que_exigem_fonte"])
    for a in det["alertas"]:
        html(bloco_de_alerta(a["codigo"], ROTULO_SEVERIDADE[a["severidade"]], TOM_SEVERIDADE[a["severidade"]], a["motivo"], a["codigo"] in exigem))
    st.subheader("Evidência indicada pela IA e sua verificação")
    if not det["evidencias"]:
        st.caption("Sem evidência registrada.")
    for e in det["evidencias"]:
        html(
            f'{chip(e["papel"], "neutro")} {chip("página " + str(e["pagina"]), "neutro")} '
            f'{chip(ROTULO_VERIFICACAO[e["verificacao"]], TOM_VERIFICACAO[e["verificacao"]])}'
        )
        html(trecho(e["trecho"]))
        if e["detalhe"]:
            st.caption(e["detalhe"])
    if det["condicoes_relacionadas"]:
        st.subheader("Condições comerciais relacionadas")
        for c in det["condicoes_relacionadas"]:
            with st.expander(f"{c['tipo']} · {c['situacao']} · página {', '.join(map(str, c['paginas']))}"):
                html(trecho(c["texto_original"]))
                if c.get("motivo_situacao"):
                    st.caption(c["motivo_situacao"])
    if det["historico_de_revisao"]:
        st.subheader("Histórico de revisão")
        for ev in det["historico_de_revisao"]:
            st.markdown(
                f"- **{ev['acao']}** por {ev['responsavel']} em {ev['data'][:16].replace('T', ' ')} UTC — {ev['motivo']}"
                + (f" _(fonte: {ev['fonte']})_" if ev.get("fonte") else "")
            )


def _formulario_de_decisao(sessao: sv.Sessao, det: dict) -> None:
    id_registro = det["registro"]["id_registro"]
    responsavel = st.session_state.get("responsavel", "")
    st.subheader("Decisão")
    if not responsavel.strip():
        st.warning("Informe o responsável na barra lateral para decidir.")
    if det["decidido"]:
        st.info(f"Registro {det['status_rotulo'].lower()}. Para alterar, reabra com justificativa.")
        with st.form(f"reabrir_{id_registro}", clear_on_submit=False):
            motivo = st.text_area("Justificativa da reabertura")
            if st.form_submit_button("Reabrir registro"):
                _decidir_e_recarregar(sessao, "reabrir", id_registro, responsavel, motivo)
        return
    precisa_fonte = det["exige_fonte_para_aprovar"]
    precisa_conferir = det["tem_evidencia_de_valor"] and not det["evidencia_de_valor_comprovada"]
    with st.form(f"decidir_{id_registro}", clear_on_submit=False):
        motivo = st.text_area("Justificativa (obrigatória)", help="Fica gravada na trilha de auditoria.")
        fonte = st.text_input(
            "Fonte que resolve o alerta (obrigatória para este registro)" if precisa_fonte else "Fonte (opcional)",
            help="Por exemplo: confirmação do fornecedor, e-mail, documento.",
        )
        conferiu = False
        if precisa_conferir:
            conferiu = st.checkbox("Conferi a evidência de valor na página do PDF", help="A evidência ainda não foi verificada automaticamente.")
        b1, b2 = st.columns(2)
        aprovar = b1.form_submit_button("Aprovar", type="primary", width="stretch")
        rejeitar = b2.form_submit_button("Rejeitar", width="stretch")
    if aprovar:
        _decidir_e_recarregar(sessao, "aprovar", id_registro, responsavel, motivo, fonte=fonte, conferiu_evidencia=conferiu)
    if rejeitar:
        _decidir_e_recarregar(sessao, "rejeitar", id_registro, responsavel, motivo, fonte=fonte)
    _formulario_de_edicao(sessao, det, responsavel)


def _formulario_de_edicao(sessao: sv.Sessao, det: dict, responsavel: str) -> None:
    r = det["registro"]
    id_registro = r["id_registro"]
    with st.expander("Editar campos (exige fonte; o registro volta a pendente)"):
        with st.form(f"editar_{id_registro}", clear_on_submit=False):
            tipos = [t.value for t in TipoPreco]
            tipo = st.selectbox("Tipo de preço", tipos, index=tipos.index(r["tipo_preco"]), format_func=lambda t: ROTULO_TIPO_PRECO[t])
            preco = st.text_input("Preço (ex.: 1234.50)", value="" if r["preco"] is None else str(r["preco"]))
            produto = st.text_input("Produto", value=r["produto"])
            variacao = st.text_input("Variação", value=r["variacao"])
            codigo = st.text_input("Código", value=r["codigo"] or "")
            motivo = st.text_area("Justificativa da edição (obrigatória)")
            fonte = st.text_input("Fonte da informação corrigida (obrigatória)")
            if st.form_submit_button("Salvar edição"):
                novos: dict = {}
                try:
                    if tipo != r["tipo_preco"]:
                        novos["tipo_preco"] = tipo
                    if preco.strip() != ("" if r["preco"] is None else str(r["preco"])) and preco.strip():
                        novos["preco"] = Decimal(preco.strip().replace(",", "."))
                except InvalidOperation:
                    st.error("Preço inválido: use números, por exemplo 1234.50.")
                    return
                for campo, novo, atual in (("produto", produto, r["produto"]), ("variacao", variacao, r["variacao"]), ("codigo", codigo, r["codigo"] or "")):
                    if novo.strip() != atual:
                        novos[campo] = novo.strip()
                assert set(novos) <= CAMPOS_EDITAVEIS
                _decidir_e_recarregar(sessao, "editar", id_registro, responsavel, motivo, fonte=fonte, alteracoes=novos or None)
    with st.expander("Acrescentar evidência de valor conferida por mim"):
        with st.form(f"evidencia_{id_registro}", clear_on_submit=False):
            pagina = st.selectbox("Página", det["paginas"])
            texto = st.text_input("Trecho conferido no PDF (opcional: sem trecho, confirma as evidências existentes)")
            motivo = st.text_area("Justificativa")
            if st.form_submit_button("Confirmar evidência"):
                _decidir_e_recarregar(sessao, "confirmar_evidencia", id_registro, responsavel, motivo, pagina=pagina if texto.strip() else None, trecho=texto)


def _decidir_e_recarregar(sessao: sv.Sessao, acao: str, id_registro: str, responsavel: str, motivo: str, **extra) -> None:
    nova = _executar(lambda: sv.decidir(sessao, acao, id_registro, responsavel, motivo, **extra))
    if nova is not None:
        _atualizar_sessao(nova)
        st.session_state["aviso"] = f"Decisão “{acao.replace('_', ' ')}” gravada em decisoes.jsonl."
        st.rerun()


def _escolher_registro(sessao: sv.Sessao, modo: str) -> str | None:
    lote = sessao.lote
    if modo == "Pendentes":
        linhas = sv.fila_de_conferencia(lote)
    else:
        linhas = [
            {"id": l["id"], "código": l["código"], "produto": l["produto"], "variação": l["variação"], "página": l["página"],
             "status": l["status"], "severidade": l["severidade"], "alertas": l["alertas"], "exige_fonte": False}
            for l in sv.linhas_consolidadas(lote)
            if modo == "Todos" or l["status_valor"] in ("aprovado", "rejeitado")
        ]
    if not linhas:
        st.success("Nenhum registro nesta visão." if modo != "Pendentes" else "Nenhum registro pendente de decisão.")
        return None
    vista = [{**{k: v for k, v in l.items() if k not in ("id", "exige_fonte")}, "severidade": ROTULO_SEVERIDADE.get(l["severidade"], "—")} for l in linhas]
    st.caption(f"{len(linhas)} registro(s). Clique em uma linha para abrir.")
    evento = st.dataframe(vista, hide_index=True, width="stretch", height=min(38 * len(vista) + 40, 260), on_select="rerun", selection_mode="single-row", key=f"fila_{modo}")
    ids = [l["id"] for l in linhas]
    if evento.selection.rows:
        st.session_state["registro_atual"] = ids[evento.selection.rows[0]]
    atual = st.session_state.get("registro_atual")
    return atual if atual in ids else ids[0]


def tela_conferencia() -> None:
    st.title("Conferência")
    sessao = _exigir_sessao()
    if sessao is None:
        return
    _lead("Compare o PDF original, os dados estruturados e a evidência. Nada é aprovado por máquina: a decisão é da pessoa identificada.")
    _faixa_da_origem(sessao)
    if aviso := st.session_state.pop("aviso", None):
        st.success(aviso)
    modo = st.segmented_control("Visão", ["Pendentes", "Decididos", "Todos"], default="Pendentes", key="modo_fila") or "Pendentes"
    id_registro = _escolher_registro(sessao, modo)
    if id_registro is None:
        return
    det = sv.detalhe(sessao, id_registro)
    st.divider()
    st.markdown(f"### {det['campos']['Código']} · {det['campos']['Produto']} · {det['campos']['Variação']}")
    esquerda, direita = st.columns([1, 1], gap="large")
    with esquerda:
        _bloco_de_dados(det, completo=False)
        _bloco_de_alertas_e_evidencias(det)
        _formulario_de_decisao(sessao, det)
        st.subheader("Dados estruturados")
        _campos_e_vigencias(det)
    with direita:
        html('<span class="pf-pdf-marker"></span>')
        _painel_do_pdf(sessao, det)


# ------------------------------------------------------------- 4 · Conferência agrupada


def tela_agrupada() -> None:
    st.title("Conferência agrupada")
    sessao = _exigir_sessao()
    if sessao is None:
        return
    _faixa_da_origem(sessao)
    _lead(
        "Agrupa só a <b>ambiguidade de tipo do atributo</b> (o documento não diz se o valor é acabamento, tecido, cor…) quando os "
        "registros têm, comprovadamente, o mesmo contexto: mesmo documento, mesmas páginas e o mesmo campo, tipo, base e observação."
    )
    html(faixa(
        "<b>O que nunca entra em grupo:</b> registros com anomalia de preço, divergência comercial, alerta crítico, qualquer outro alerta de atenção ou evidência ainda "
        "não verificada. Eles continuam na conferência individual. Cada registro do grupo recebe uma decisão <b>individual</b>, com o seu nome e a marca do grupo na justificativa.",
        "info", ja_seguro=True))
    if aviso := st.session_state.pop("aviso", None):
        st.success(aviso)
    grupos = sv.grupos_de_classificacao(sessao.lote)
    if not grupos:
        st.info("Nenhum grupo elegível (é preciso haver ao menos dois registros com o mesmo contexto e sem outros alertas).")
        return
    responsavel = st.session_state.get("responsavel", "")
    for g in grupos:
        campos = ", ".join(sorted({a[0] for a in g.atributos}))
        with st.container(border=True):
            st.markdown(f"**{len(g.elegiveis)} registros · atributo em dúvida: `{campos}` · páginas {', '.join(map(str, g.paginas))}**")
            for _campo, _tipo, _base, obs in g.atributos:
                st.caption(obs)
            st.dataframe(sv.membros_do_grupo(sessao.lote, g), hide_index=True, width="stretch")
            if g.excluidos:
                with st.expander(f"{len(g.excluidos)} registro(s) do mesmo contexto ficam na revisão individual"):
                    st.dataframe(sv.membros_do_grupo(sessao.lote, g, excluidos=True), hide_index=True, width="stretch")
            with st.form(f"grupo_{g.id_grupo}", clear_on_submit=False):
                conferiu = st.checkbox(f"Conferi os {len(g.elegiveis)} registros listados e o tipo do atributo")
                motivo = st.text_area("Justificativa da decisão em grupo (obrigatória)")
                if st.form_submit_button(f"Aprovar os {len(g.elegiveis)} registros", type="primary"):
                    resultado = _executar(lambda: sv.decidir_em_grupo(sessao, g.id_grupo, g.elegiveis, responsavel, motivo, conferiu_todos=conferiu))
                    if resultado is not None:
                        _atualizar_sessao(resultado[0])
                        st.session_state["aviso"] = f"{len(resultado[1])} registros aprovados, um a um, com a marca do grupo {g.id_grupo}."
                        st.rerun()


# ------------------------------------------------------------ 5 · Tabela consolidada

_COLUNAS_VISIVEIS = (
    "id", "código", "produto", "variação", "página", "preço impresso", "preço original", "preço reconciliado",
    "tipo de preço", "status", "alertas", "vigência da tabela", "vigência do preço", "vigência da promoção",
    "vigência da variação", "descontinuação", "vigente em", "evidência", "configuração", "medidas (cm)",
    "acabamento", "grade/tecido", "decisão",
)  # fmt: skip


def tela_tabela() -> None:
    st.title("Tabela consolidada")
    sessao = _exigir_sessao()
    if sessao is None:
        return
    _lead("Todos os registros do lote, inclusive indisponíveis, sob consulta e pendentes. Preço ausente aparece como o tipo (nunca como zero).")
    data = st.date_input("Vigente em", value=sessao.lote.data_referencia, format="DD/MM/YYYY", key="data_tabela", help="Só muda a coluna “vigente em”; as demais vigências são as do documento.")
    todas = sv.linhas_consolidadas(sessao.lote, data)
    f1, f2 = st.columns([2, 1])
    busca = f1.text_input("Buscar", placeholder="código, produto, variação, acabamento, alerta…", key="busca_tabela")
    vigentes = f2.segmented_control("Vigente na data", ["todos", "sim", "nao"], default="todos", format_func=lambda v: {"todos": "Todos", "sim": "Sim", "nao": "Não"}[v], key="vig_tabela") or "todos"
    g1, g2, g3, g4, g5 = st.columns(5)
    status = g1.multiselect("Status", list(ROTULO_STATUS), format_func=ROTULO_STATUS.get, key="f_status")
    tipos = g2.multiselect("Tipo de preço", sorted({l["tipo de preço"] for l in todas}), key="f_tipos")
    sever = g3.multiselect("Pior alerta", list(ROTULO_SEVERIDADE), format_func=ROTULO_SEVERIDADE.get, key="f_sever")
    codigos = g4.multiselect("Código de alerta", sorted({c for l in todas for c in l["alertas"].split(", ") if c}), key="f_codigos")
    paginas = g5.multiselect("Página", sorted({int(p) for l in todas for p in l["página"].split(", ")}), key="f_paginas")
    linhas = sv.filtrar(todas, busca=busca, status=tuple(status), tipos=tuple(tipos), severidades=tuple(sever), codigos=tuple(codigos), paginas=tuple(paginas), vigentes=vigentes)
    st.caption(f"{len(linhas)} de {len(todas)} registros.")
    vista = [{k: l[k] for k in _COLUNAS_VISIVEIS} for l in linhas]
    evento = st.dataframe(vista, hide_index=True, width="stretch", height=480, on_select="rerun", selection_mode="single-row", key="tabela_consolidada")
    if evento.selection.rows:
        id_registro = linhas[evento.selection.rows[0]]["id"]
        det = sv.detalhe(sessao, id_registro)
        st.divider()
        st.markdown(f"### Detalhes · {det['campos']['Código']} · {det['campos']['Produto']} · {det['campos']['Variação']}")
        c1, c2 = st.columns(2, gap="large")
        with c1:
            _bloco_de_dados(det)
        with c2:
            _bloco_de_alertas_e_evidencias(det)
        st.button("Abrir na conferência", on_click=_ir_para, args=(TELAS[2], id_registro), key="ir_conferencia")


# ------------------------------------------------------------------------ 6 · Exportação


def _baixar(rotulo: str, caminho: Path, chave: str) -> None:
    st.download_button(
        rotulo, caminho.read_bytes(), file_name=caminho.name, key=chave,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def tela_exportacao() -> None:
    st.title("Exportação")
    sessao = _exigir_sessao()
    if sessao is None:
        return
    _faixa_da_origem(sessao)
    if aviso := st.session_state.pop("aviso", None):
        st.success(aviso)
    i = sv.indicadores(sessao)
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.subheader("Planilha de conferência")
        _lead("Todos os registros, com alertas, evidências e vigências. Serve para conferir: <b>nunca</b> é publicada.")
        if st.button("Gerar planilha de conferência", key="gerar_conf"):
            caminho = _executar(lambda: sv.gerar_conferencia(sessao))
            if caminho is not None:
                st.session_state.setdefault("exportacao", {})["conferencia"] = caminho
        caminho = st.session_state.get("exportacao", {}).get("conferencia")
        if caminho:
            _baixar("Baixar planilha de conferência", caminho, "baixar_conf")
    with c2:
        st.subheader("Publicação (aprovados na data)")
        _lead("Só registros <b>aprovados por pessoa</b> e aplicáveis na data escolhida, pelas regras de vigência do pipeline.")
        if i.lote_aprovado:
            ap = sessao.lote.aprovacao
            html(faixa(f"Lote aprovado por <b>{ap.responsavel}</b> em {formatar_data_hora(ap.data)}.", "oliva", ja_seguro=True))
        else:
            html(faixa(f"Lote <b>não aprovado por inteiro</b> ({i.aguardando_decisao} registro(s) sem decisão). A publicação sairá marcada <b>PARCIAL</b>: não representa a tabela completa do fornecedor.", "atencao", ja_seguro=True))
        sugerida = sv.data_sugerida_de_publicacao(sessao.lote, date.today())
        data = st.date_input("Data da publicação", value=sugerida, format="DD/MM/YYYY", key="data_publicacao")
        if st.button("Pré-visualizar", key="btn_previa"):
            st.session_state["previa_de_publicacao"] = _executar(lambda: sv.previa_de_publicacao(sessao, data))
        previa = st.session_state.get("previa_de_publicacao")
        if previa is not None:
            html(chip("PUBLICAÇÃO INTEGRAL" if previa.integral else "PUBLICAÇÃO PARCIAL", "ok" if previa.integral else "atencao"))
            st.write(f"{previa.incluidos} registro(s) incluído(s); {len(previa.excluidos)} fora da publicação.")
            if previa.excluidos:
                with st.expander("Motivo da exclusão de cada registro"):
                    st.dataframe([{"id": a, "motivo": b} for a, b in previa.excluidos], hide_index=True, width="stretch")
        if st.button("Gerar planilha de publicação", type="primary", key="gerar_pub"):
            resultado = _executar(lambda: sv.gerar_publicacao(sessao, data))
            if resultado is not None:
                st.session_state.setdefault("exportacao", {})["publicacao"] = resultado
        resultado = st.session_state.get("exportacao", {}).get("publicacao")
        if resultado:
            html(chip("INTEGRAL" if resultado.integral else "PARCIAL", "ok" if resultado.integral else "atencao"))
            _baixar(f"Baixar publicação {'integral' if resultado.integral else 'PARCIAL'}", resultado.arquivo, "baixar_pub")
    st.divider()
    st.subheader("Aprovação do lote")
    _lead("O lote só é aprovado quando todo registro tem decisão humana, não há alerta crítico pendente e todas as páginas foram processadas.")
    if i.lote_aprovado:
        st.success("Lote já aprovado.")
        return
    with st.form("aprovar_lote", clear_on_submit=True):
        obs = st.text_input("Observação (opcional)")
        if st.form_submit_button("Aprovar o lote", disabled=i.aguardando_decisao > 0 or not i.lote_completo):
            nova = _executar(lambda: sv.aprovar_o_lote(sessao, st.session_state.get("responsavel", ""), obs))
            if nova is not None:
                _atualizar_sessao(nova)
                st.session_state["aviso"] = "Lote aprovado e gravado em decisoes.jsonl."
                st.rerun()
    if i.aguardando_decisao:
        st.caption(f"{i.aguardando_decisao} registro(s) ainda sem decisão: o botão fica desabilitado até a conferência terminar.")


# --------------------------------------------------------------------------- entrada


def executar(raiz: Path, publico: bool = False) -> None:
    st.set_page_config(page_title="PriceFlow", page_icon="▦", layout="wide", initial_sidebar_state="expanded")
    aplicar_tema()
    if publico:
        sv.ativar_modo_publico()
        st.session_state["publico"] = True
        st.session_state["demonstracao"] = True
    if destino := st.session_state.pop("destino", None):
        st.session_state["tela"] = destino
    st.session_state.setdefault("tela", TELAS[0])
    st.session_state.setdefault("responsavel", "")
    _barra_lateral(raiz)
    if _publico():
        _aviso_publico()
    tela = st.session_state["tela"]
    if tela == TELAS[0]:
        tela_importacao(raiz)
    elif tela == TELAS[1]:
        tela_painel()
    elif tela == TELAS[2]:
        tela_conferencia()
    elif tela == TELAS[3]:
        tela_agrupada()
    elif tela == TELAS[4]:
        tela_tabela()
    else:
        tela_exportacao()
