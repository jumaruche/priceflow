"""Telas Streamlit: uma jornada de três etapas (Importar → Conferir → Exportar).

Só apresentação: toda decisão passa por `priceflow.ui.servico`, que encaminha para `review` (as
proteções continuam as mesmas). Quem decide é uma pessoa que digita o nome na etapa Conferir (sem
login: o nome fica registrado em cada decisão). O PDF original só é lido. Tudo o que é técnico
(códigos de alerta, evidências, vigências, custos, auditoria) fica em seções recolhidas.
"""

import hashlib
import os
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import streamlit as st

from priceflow.config import Configuracao
from priceflow.export import ErroPublicacao
from priceflow.ingestion import ErroIngestao
from priceflow.pipeline import ErroPipeline, OrcamentoExcedido
from priceflow.provider import ErroProvedor, criar_provedor
from priceflow.review import CAMPOS_EDITAVEIS, ErroRevisao
from priceflow.schemas import TipoPreco
from priceflow.ui import linguagem
from priceflow.ui import servico as sv
from priceflow.ui.formatos import (
    ROTULO_SEVERIDADE,
    ROTULO_TIPO_PRECO,
    ROTULO_VERIFICACAO,
    formatar_data_hora,
    formatar_percentual,
    formatar_segundos,
    formatar_usd,
)
from priceflow.ui.render import ErroDeRenderizacao, renderizar_pagina
from priceflow.ui.tema import (
    TOM_SEVERIDADE,
    TOM_STATUS,
    TOM_VERIFICACAO,
    aplicar_tema,
    aviso,
    aviso_de_demonstracao,
    bloco_de_alerta,
    cartao,
    chip,
    custo_estimado,
    faixa,
    ilustracao,
    item,
    motivo,
    numero,
    pares,
    passos_da_importacao,
    previa_da_planilha,
    resumo_da_exportacao,
    topo,
    trecho,
)

ETAPAS = ("Importar", "Conferir", "Exportar")
VISOES = ("Pendências", "Todos os produtos")
_ERROS_ESPERADOS = (
    sv.ErroInterface, ErroRevisao, ErroPublicacao, ErroIngestao, ErroPipeline, OrcamentoExcedido, ErroProvedor,
)  # fmt: skip
_MOTIVO_PADRAO_CONFIRMAR = "Conferido no PDF pela pessoa responsável."
_MOTIVO_PADRAO_REJEITAR = "Rejeitado na conferência."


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
        subpasta = "_demonstracao" if st.session_state.get("demonstracao") else "leitura"
        return sv.configuracao_publica(_pasta_da_sessao() / subpasta)
    base = Configuracao()
    if st.session_state.get("demonstracao"):
        return Configuracao(outputs_dir=base.outputs_dir / "_demonstracao")
    return base


def _sessao() -> sv.Sessao | None:
    return st.session_state.get("sessao")


def _invalidar_exportacoes() -> None:
    """Planilhas descrevem um estado do lote; depois de uma decisão já não valem."""
    st.session_state.pop("exportacao", None)


def _definir_sessao(sessao: sv.Sessao | None) -> None:
    st.session_state["sessao"] = sessao
    for chave in ("registro_atual", "corrigindo", "pendencias_iniciais", "planilha_atualizada", "todas_decididas"):
        st.session_state.pop(chave, None)
    st.session_state["adiados"] = []
    _invalidar_exportacoes()


def _atualizar_sessao(sessao: sv.Sessao) -> None:
    """Guarda a sessão decidida e regrava a planilha final: cada decisão já fica no Excel.

    A planilha segue a regra de `export` (só itens aprovados); enquanto houver item sem decisão
    ela é declarada PARCIAL. Quando todos os itens têm decisão, a tela segue sozinha para Exportar.
    """
    st.session_state["sessao"] = sessao
    _invalidar_exportacoes()
    resultado, _erro = _planilha_aprovada(sessao)
    st.session_state["planilha_atualizada"] = resultado is not None
    resumo = sv.resumo_da_conferencia(sessao.lote)
    if resumo.lote_completo and resumo.encontrados and not resumo.aguardando_decisao:
        st.session_state["todas_decididas"] = True
        _ir_para_etapa(2)


def _ir_para_etapa(indice: int) -> None:
    """Pede a troca de etapa. Ela vale no início da próxima execução."""
    st.session_state["destino"] = indice


def _abrir(sessao: sv.Sessao) -> None:
    _definir_sessao(sessao)
    st.session_state["pendencias_iniciais"] = sv.resumo_da_conferencia(sessao.lote).atencao
    _ir_para_etapa(1)


def _recomecar() -> None:
    _definir_sessao(None)
    _ir_para_etapa(0)


def _mensagem_de_erro(erro: Exception) -> str:
    """Erro esperado, dito em linguagem de quem usa e com o próximo passo."""
    if isinstance(erro, ErroIngestao):
        return f"Não foi possível ler este PDF ({erro}). Confira se o arquivo é uma tabela de preços em PDF e tente de novo."
    if isinstance(erro, OrcamentoExcedido):
        return "O custo estimado passa do limite configurado, então o processamento foi bloqueado. Fale com quem administra o PriceFlow."
    if isinstance(erro, ErroProvedor) and re.search(r"credit|billing|balance|saldo|cr[eé]dito", str(erro), re.I):
        return (
            "O crédito usado pela leitura automática acabou ou o serviço recusou o uso por saldo. Nada foi publicado. "
            "Use os exemplos de demonstração e avise quem administra o PriceFlow."
        )
    if isinstance(erro, ErroProvedor):
        return f"O serviço de leitura não respondeu ({erro}). Tente de novo em alguns minutos; nada foi publicado."
    if isinstance(erro, ErroPipeline):
        return f"O processamento não terminou ({erro}). Nada foi publicado nem marcado como completo."
    return linguagem.sem_codigos_tecnicos(str(erro))


def _executar(acao):
    """Roda uma ação do serviço e mostra a mensagem de erro esperada sem derrubar a tela."""
    try:
        return acao()
    except _ERROS_ESPERADOS as erro:
        st.error(_mensagem_de_erro(erro))
    except KeyError:
        st.error("Não encontramos este item. Volte para a lista e tente de novo.")
    return None


def _responsavel() -> str:
    return st.session_state.get("responsavel", "")


def _campo_de_nome() -> None:
    """Pede o nome de quem decide. O valor é guardado à parte: o campo some quando a etapa muda."""
    st.session_state["responsavel"] = st.text_input(
        "Seu nome", value=_responsavel(), key="campo_nome", placeholder="Ex.: Maria Souza",
        help="Sem login. O nome fica registrado em cada decisão.",
    )


# ------------------------------------------------------------------------- 1 · Importar


def _nome_do_exemplo(e: sv.ExecucaoArmazenada) -> str:
    """Título curto do exemplo (o manifesto da demonstração), nunca a descrição técnica."""
    titulo = (e.titulo or e.nome).replace("Documento sintético", "Exemplo")
    return titulo


def _importar_exemplo(raiz: Path, config: Configuracao) -> None:
    sv.preparar_demonstracao(raiz / "demo", config.outputs_dir)
    _lead("Escolha um exemplo e veja a conferência acontecer. São tabelas de preços inventadas.")
    execs = sorted((e for e in sv.listar_execucoes(config) if e.pdf is not None), key=lambda e: e.titulo or e.nome)
    if not execs:
        st.warning("Os exemplos não foram encontrados. Recarregue a página.")
        return
    por_hash = {e.hash12: e for e in execs}
    escolhido = st.radio("Exemplo", list(por_hash), format_func=lambda h: _nome_do_exemplo(por_hash[h]), key="exemplo", label_visibility="collapsed")
    html(aviso(
        "<b>Nenhuma nova chamada à IA.</b> Usamos a leitura que já está salva para este exemplo; ela foi feita antes, "
        "uma única vez." + (" O que você decidir fica só nesta sessão e não aparece para outras pessoas." if _publico() else ""),
        "ok", ja_seguro=True,
    ))
    if st.button("Processar tabela", type="primary", key="processar_exemplo"):
        e = por_hash[escolhido]
        with st.spinner("Processando a tabela…"):
            sessao = _executar(lambda: sv.abrir_execucao(e.pdf, config, sv.Origem.DEMONSTRACAO, None))
        if sessao is not None:
            _abrir(sessao)
            st.rerun()


def _acesso_publico_liberado() -> bool:
    """Código de acesso opcional da leitura pública. Sem código configurado, o envio já está liberado."""
    if not sv.codigo_de_acesso_exigido() or st.session_state.get("acesso_liberado"):
        return True
    with st.form("codigo_de_acesso", clear_on_submit=False):
        digitado = st.text_input("Código de acesso", type="password", help="Peça a quem administra o PriceFlow.")
        if st.form_submit_button("Liberar o envio de PDF"):
            if sv.codigo_de_acesso_confere(digitado):
                st.session_state["acesso_liberado"] = True
                st.rerun()
            st.error("Código incorreto.")
    return False


def _aviso_da_leitura_publica() -> None:
    html(aviso(
        "<b>Antes de enviar:</b> o PDF é enviado ao serviço de IA para leitura e fica numa pasta temporária desta sessão, "
        f"apagada ao final. Envie só documentos que podem ser compartilhados. Limites: até {sv.MAX_PDF_MB_PUBLICO} MB e "
        f"{sv.MAX_PAGINAS_PUBLICO} páginas, {sv.leituras_por_sessao()} leitura(s) por visita e um limite total de uso da "
        "demonstração. Quando ele acaba, a leitura para e os exemplos continuam funcionando.", "atencao", ja_seguro=True,
    ))


def _importar_pdf(raiz: Path, config: Configuracao) -> None:
    if _publico():
        if not _acesso_publico_liberado():
            return
        _aviso_da_leitura_publica()
    _lead("Envie o PDF do fornecedor. Antes de ler, mostramos a estimativa de custo e você decide se continua.")
    enviado = st.file_uploader("PDF da tabela de preços", type=["pdf"], key="upload", label_visibility="collapsed")
    if enviado is None:
        st.button("Processar tabela", type="primary", disabled=True, key="processar_vazio")
        return
    conteudo = enviado.getvalue()
    pdf = _executar(lambda: sv.guardar_pdf(enviado.name, conteudo, config))
    if pdf is None:
        return
    existente = next((e for e in sv.listar_execucoes(config) if e.hash12 == hashlib.sha256(conteudo).hexdigest()[:12]), None)
    if existente is not None:
        st.caption("Este arquivo já foi lido antes. Abrir a leitura salva não tem custo.")
        if st.button("Processar tabela", type="primary", key="abrir_existente"):
            with st.spinner("Processando a tabela…"):
                sessao = _executar(lambda: sv.abrir_execucao(pdf, config, sv.Origem.ARMAZENADA, None))
            if sessao is not None:
                _abrir(sessao)
                st.rerun()
        return
    _ler_com_ia(pdf, config)


def _ler_com_ia(pdf: Path, config: Configuracao) -> None:
    """Primeira leitura de um PDF: estimativa discreta e confirmação antes de qualquer chamada paga."""
    try:
        provedor = criar_provedor(config)
    except ErroProvedor:
        onde = "nesta demonstração" if _publico() else "neste computador"
        html(aviso(
            f"A leitura automática ainda não está configurada {onde}. Peça a quem administra o PriceFlow para "
            "configurá-la, ou use os exemplos de demonstração (opção abaixo).", "atencao",
        ))
        st.button("Processar tabela", type="primary", disabled=True, key="processar_sem_provedor")
        return
    if _publico() and st.session_state.get("leituras_pagas", 0) >= sv.leituras_por_sessao():
        st.warning("Você já usou as leituras disponíveis nesta visita. Os exemplos de demonstração continuam disponíveis.")
        return
    guardada = st.session_state.get("estimativa")
    if not guardada or guardada[0] != str(pdf):
        if st.button("Processar tabela", type="primary", key="processar"):
            with st.spinner("Calculando o custo estimado…"):
                est = _executar(lambda: sv.estimar(pdf, provedor, config))
            if est is not None:
                st.session_state["estimativa"] = (str(pdf), est)
                st.rerun()
        st.caption("Antes de ler a tabela, mostramos o custo estimado e pedimos a sua confirmação.")
        return
    est = guardada[1]
    if not est.cabe_no_teto:
        st.error(
            f"O custo estimado (até {formatar_usd(est.pior_caso_usd)}) passa do limite configurado "
            f"({formatar_usd(est.teto_usd)}), então o processamento está bloqueado. Fale com quem administra o PriceFlow."
        )
        return
    html(custo_estimado(formatar_usd(est.pior_caso_usd), formatar_usd(est.teto_usd)))
    confirmado = st.checkbox(f"Confirmo o custo de até {formatar_usd(est.pior_caso_usd)}", key="confirma_gasto")
    if st.button("Processar tabela", type="primary", disabled=not confirmado, key="extrair"):
        if _publico():  # conta a tentativa já na saída: falha também pode custar
            st.session_state["leituras_pagas"] = st.session_state.get("leituras_pagas", 0) + 1
        with st.spinner("Lendo a tabela… isto pode levar alguns minutos."):
            sessao = _executar(lambda: sv.processar_ao_vivo(
                pdf, provedor, config, custo_confirmado=confirmado, data_referencia=None, pior_caso_usd=est.pior_caso_usd,
            ))
        if sessao is not None:
            _abrir(sessao)
            st.rerun()


def _escapar(texto: str) -> str:
    from html import escape

    return escape(texto)


def _anteriores(raiz: Path, config: Configuracao) -> None:
    execs = [e for e in sv.listar_execucoes(config, (raiz / "inputs",)) if e.pdf is not None]
    if not execs:
        return
    with st.expander("Abrir um processamento anterior"):
        for e in execs:
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"**{e.nome}**  \n<span class='pf-nota'>{formatar_data_hora(e.gerada_em)}</span>", unsafe_allow_html=True)
            if c2.button("Abrir", key=f"abrir_anterior_{e.hash12}", width="stretch"):
                sessao = _executar(lambda: sv.abrir_execucao(e.pdf, config, sv.Origem.ARMAZENADA, None))
                if sessao is not None:
                    _abrir(sessao)
                    st.rerun()


MODO_ENVIAR = "Enviar meu PDF"
MODO_EXEMPLO = "Ver um exemplo"


def _alternar_modo() -> None:
    """A escolha só existe na etapa Importar; o modo é guardado à parte para valer nas outras etapas."""
    escolhido = st.session_state.get("modo_importar")
    if escolhido is None:  # clicar de novo na opção marcada a desmarca: mantém o modo atual
        return
    st.session_state["demonstracao"] = escolhido == MODO_EXEMPLO
    _definir_sessao(None)


def _escolha_do_modo(demonstracao: bool) -> None:
    """Duas opções sempre visíveis (enviar o seu PDF ou ver um exemplo), no lugar de um interruptor discreto."""
    st.session_state["modo_importar"] = MODO_EXEMPLO if demonstracao else MODO_ENVIAR
    st.segmented_control(
        "Como começar", [MODO_ENVIAR, MODO_EXEMPLO], key="modo_importar", label_visibility="collapsed",
        on_change=_alternar_modo, help="Os exemplos são tabelas inventadas, com a leitura já salva: sem custo.",
    )


def etapa_importar(raiz: Path) -> None:
    config = _config(raiz)
    demonstracao = bool(st.session_state.get("demonstracao"))
    with st.container(key="heroi"):
        texto, desenho = st.columns([3, 2], gap="large", vertical_alignment="center")
        with texto:
            st.title("Importe sua tabela de preços")
            if not _publico() or sv.leitura_publica_ativa():
                _escolha_do_modo(demonstracao)
            if demonstracao:
                _importar_exemplo(raiz, config)
            else:
                _importar_pdf(raiz, config)
        with desenho:
            html(ilustracao())
    if not demonstracao:
        st.write("")
        html(passos_da_importacao())
        st.write("")
        _anteriores(raiz, config)


# ------------------------------------------------------------------------- 2 · Conferir


@st.cache_data(show_spinner=False, max_entries=128)
def _imagem_da_pagina(sha: str, pagina: int, trechos: tuple[str, ...], _conteudo: bytes):
    return renderizar_pagina(_conteudo, pagina, trechos)


def _painel_do_pdf(sessao: sv.Sessao, det: dict) -> None:
    st.markdown("**Página original do PDF**")
    trechos = det["trechos_de_valor"]
    paginas = det["paginas"]
    abas = st.tabs([f"Página {p}" for p in paginas]) if len(paginas) > 1 else [st.container()]
    for aba, pagina in zip(abas, paginas):
        with aba:
            marcas = tuple(t for p, t in trechos if p == pagina)
            try:
                img = _imagem_da_pagina(sessao.lote.documento.arquivo_id, pagina, marcas, sessao.documento.conteudo)
            except ErroDeRenderizacao:
                st.warning("Não foi possível mostrar esta página. Abra o PDF original para conferir.")
                continue
            st.image(img.png, width="stretch")
            if img.marcas:
                st.caption("O trecho marcado é onde a leitura encontrou o valor. A marca ajuda, mas não substitui a sua conferência.")
            else:
                st.caption("Não foi possível marcar o trecho nesta página: procure o item na imagem.")


def _tabela_de_itens(sessao: sv.Sessao, ids: list[str]) -> list[dict]:
    return [
        {"Produto": r.produto, "Variação": r.variacao or "—", "Preço": sv.preco_para_exibir(r), "Página": ", ".join(map(str, r.pagina_origem))}
        for r in (sessao.lote.registro(i) for i in ids)
    ]


def _numeros_da_conferencia(resumo: sv.ResumoDaConferencia) -> None:
    c = st.columns(3)
    c[0].markdown(numero("Itens encontrados", resumo.encontrados), unsafe_allow_html=True)
    c[1].markdown(numero("Itens sem inconsistências", resumo.sem_inconsistencias, "ok"), unsafe_allow_html=True)
    c[2].markdown(numero("Itens que precisam de atenção", resumo.atencao, "atencao" if resumo.atencao else None), unsafe_allow_html=True)
    if resumo.consistentes_a_confirmar:
        st.caption(
            f"Sem inconsistências não é o mesmo que aprovado: {resumo.consistentes_a_confirmar} ainda aguardam a sua confirmação."
        )


def _para_baixar_completa(resumo: sv.ResumoDaConferencia) -> str:
    """O que falta para a planilha deixar de ser parcial (frase única, usada nas telas Conferir e Exportar)."""
    if not resumo.lote_completo:
        return "Algumas páginas do PDF não foram lidas: o lote precisa estar completo antes de qualquer aprovação."
    if resumo.aguardando_decisao:
        return (
            f"Para baixar a planilha <b>completa</b>, falta decidir <b>{resumo.aguardando_decisao} itens</b> "
            "(confirmar, corrigir ou rejeitar cada um) e, depois, aprovar o lote na tela Exportar."
        )
    if not resumo.lote_aprovado:
        return "Todos os itens foram decididos. Para a planilha ficar <b>completa</b>, falta aprovar o lote na tela Exportar."
    return ""


def _planilha_em_andamento(sessao: sv.Sessao, resumo: sv.ResumoDaConferencia) -> None:
    """Faixa com a planilha final, sempre em dia com as decisões já tomadas, e o que falta para ela ficar completa."""
    resultado, _erro = _planilha_aprovada(sessao)
    falta = _para_baixar_completa(resumo)
    if resultado is None:
        st.caption("A planilha começa a ser gravada na primeira confirmação. Cada decisão sua entra nela na hora.")
    else:
        hora = datetime.fromtimestamp(resultado.arquivo.stat().st_mtime).strftime("%H:%M")
        estado = "completa" if resultado.integral else "<b>parcial</b>: só os itens aprovados"
        texto, botao = st.columns([3, 1], vertical_alignment="center")
        with texto:
            html(f'<div class="pf-nota">Planilha final atualizada às {hora} · {resultado.incluidos} de {resumo.encontrados} itens nela · {estado}.</div>')
        with botao:
            _baixar("Baixar Excel parcial" if not resultado.integral else "Baixar Excel", resultado.arquivo, "baixar_planilha_parcial", primario=False)
    if falta:
        html(aviso(falta, "atencao", ja_seguro=True))


def _progresso(resumo: sv.ResumoDaConferencia) -> None:
    inicial = max(st.session_state.get("pendencias_iniciais", resumo.atencao), resumo.atencao)
    feitas = inicial - resumo.atencao
    if resumo.atencao:
        html(f'<div class="pf-progresso">Pendência {feitas + 1} de {inicial}</div>')
        st.progress(feitas / inicial if inicial else 1.0)
    elif resumo.consistentes_a_confirmar:
        # Itens com alerta resolvidos, mas os "sem inconsistências" ainda não são aprovados: falta a pessoa.
        html(
            f'<div class="pf-progresso">Itens com alerta resolvidos. Faltam confirmar '
            f'{resumo.consistentes_a_confirmar} itens sem inconsistências</div>'
        )
        st.progress((resumo.confirmados + resumo.rejeitados) / resumo.encontrados if resumo.encontrados else 1.0)
    else:
        html('<div class="pf-progresso">Todos os itens foram decididos</div>')
        st.progress(1.0)


def _decidir(sessao: sv.Sessao, acao: str, id_registro: str, motivo_texto: str, mensagem: str, *, manter_em_tela: bool = False, **extra) -> None:
    nova = _executar(lambda: sv.decidir(sessao, acao, id_registro, _responsavel(), motivo_texto, **extra))
    if nova is not None:
        _atualizar_sessao(nova)
        st.session_state["aviso"] = mensagem
        st.session_state.pop("corrigindo", None)
        if manter_em_tela:  # a correção devolve o item à fila: ele fica na tela para ser confirmado
            st.session_state["registro_atual"] = id_registro
        else:
            st.session_state.pop("registro_atual", None)
        st.rerun()


def _ler_preco(texto: str) -> Decimal:
    """Aceita 1234.50 e 1.234,50 (com ou sem R$). Vírgula marca os centavos."""
    limpo = texto.replace("R$", "").strip().replace(" ", "")
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    return Decimal(limpo)


def _motivos_do_item(det: dict) -> tuple[list[linguagem.Mensagem], int]:
    exigem = set(det["alertas_que_exigem_fonte"])
    motivos, extras = linguagem.motivos_simples(det["alertas"], exigem)
    if det["tem_evidencia_de_valor"] and not det["evidencia_de_valor_comprovada"] and not any(m.titulo == linguagem.CONFERIR_NO_PDF for m in motivos):
        motivos = [*motivos, linguagem.mensagem_do_alerta("CONFERENCIA_VISUAL_NECESSARIA")]
    return motivos, extras


def _cartao_do_item(det: dict, adiado: bool) -> None:
    r = det["registro"]
    c = det["campos"]
    selos = []
    if r["status_validacao"] != "pendente":
        selos.append(chip(linguagem.SITUACAO[r["status_validacao"]], TOM_STATUS[r["status_validacao"]]))
    selos.append(chip("Página " + ", ".join(map(str, det["paginas"])), "neutro"))
    if r["tipo_preco"] != "regular":
        selos.append(chip(ROTULO_TIPO_PRECO.get(r["tipo_preco"], r["tipo_preco"]), "atencao"))
    if adiado:
        selos.append(chip("Conferir depois", "info"))
    nota = f"preço original {c['Preço original']}" if c["Preço original"] not in ("—", c["Preço reconciliado"]) else ""
    html(item(c["Produto"], c["Variação"], c["Preço reconciliado"], nota, " ".join(selos)))


def _grupo_seguro(sessao: sv.Sessao, id_registro: str) -> None:
    grupo = sv.grupo_do_registro(sessao.lote, id_registro)
    if grupo is None:
        return
    n = len(grupo.elegiveis)
    with st.expander(f"Outros {n - 1} itens têm a mesma dúvida de tipo: confirmar juntos"):
        for _campo, _tipo, _base, observacao in grupo.atributos:
            st.caption(observacao)
        st.dataframe(_tabela_de_itens(sessao, list(grupo.elegiveis)), hide_index=True, width="stretch")
        with st.form(f"grupo_{grupo.id_grupo}", clear_on_submit=False):
            conferiu = st.checkbox(f"Conferi os {n} itens e o tipo da variação")
            nota = st.text_input("Observação (opcional)")
            if st.form_submit_button(f"Confirmar os {n} itens", type="primary"):
                resultado = _executar(lambda: sv.decidir_em_grupo(
                    sessao, grupo.id_grupo, grupo.elegiveis, _responsavel(), nota.strip() or "Tipo da variação conferido pela pessoa.",
                    conferiu_todos=conferiu,
                ))
                if resultado is not None:
                    _atualizar_sessao(resultado[0])
                    st.session_state["aviso"] = f"{len(resultado[1])} itens confirmados, um a um, com o seu nome."
                    st.session_state.pop("registro_atual", None)
                    st.rerun()


def _formulario_de_decisao(sessao: sv.Sessao, det: dict) -> None:
    id_registro = det["registro"]["id_registro"]
    precisa_fonte = det["exige_fonte_para_aprovar"]
    precisa_conferir = det["tem_evidencia_de_valor"] and not det["evidencia_de_valor_comprovada"]
    with st.form(f"decidir_{id_registro}", clear_on_submit=False):
        fonte = ""
        if precisa_fonte:
            fonte = st.text_input("Fonte que resolve a dúvida (obrigatória)", placeholder="Ex.: e-mail de confirmação do fornecedor")
        conferiu = st.checkbox("Conferi este valor no PDF ao lado") if precisa_conferir else False
        nota = st.text_input("Observação (opcional)")
        b = st.columns([1.3, 1.1, 1.1, 1.7])
        confirmar = b[0].form_submit_button("Confirmar", type="primary", width="stretch")
        corrigir = b[1].form_submit_button("Corrigir", width="stretch")
        rejeitar = b[2].form_submit_button("Rejeitar", width="stretch")
        depois = b[3].form_submit_button("Conferir depois", width="stretch")
    if confirmar:
        _decidir(sessao, "aprovar", id_registro, nota.strip() or _MOTIVO_PADRAO_CONFIRMAR, "Item confirmado.", fonte=fonte, conferiu_evidencia=conferiu)
    elif rejeitar:
        _decidir(sessao, "rejeitar", id_registro, nota.strip() or _MOTIVO_PADRAO_REJEITAR, "Item rejeitado.", fonte=fonte)
    elif corrigir:
        st.session_state["corrigindo"] = id_registro
        st.rerun()
    elif depois:
        adiados = [i for i in st.session_state.get("adiados", []) if i != id_registro] + [id_registro]
        st.session_state["adiados"] = adiados
        st.session_state.pop("registro_atual", None)
        st.session_state["aviso"] = "Item deixado para depois: ele volta no fim da fila."
        st.rerun()


def _formulario_de_correcao(sessao: sv.Sessao, det: dict) -> None:
    r = det["registro"]
    id_registro = r["id_registro"]
    with st.form(f"corrigir_{id_registro}", clear_on_submit=False):
        st.markdown("**Corrigir este item**")
        st.caption("Mude só o que está errado. O motivo e a fonte ficam registrados no histórico, junto com o valor original lido pela IA.")
        preco = st.text_input("Preço correto", value="" if r["preco"] is None else str(r["preco"]).replace(".", ","), help="Use vírgula nos centavos. Ex.: 1.234,50")
        c1, c2 = st.columns(2)
        produto = c1.text_input("Produto", value=r["produto"])
        variacao = c2.text_input("Variação", value=r["variacao"])
        with st.expander("Mais campos"):
            tipos = [t.value for t in TipoPreco]
            tipo = st.selectbox("Tipo de preço", tipos, index=tipos.index(r["tipo_preco"]), format_func=lambda t: ROTULO_TIPO_PRECO[t])
            codigo = st.text_input("Código", value=r["codigo"] or "")
        porque = st.text_input("Por que está corrigindo? (obrigatório)")
        fonte = st.text_input("De onde vem a informação correta? (obrigatório)", placeholder="Ex.: página 3 do PDF, e-mail do fornecedor")
        b1, b2 = st.columns([1.5, 1])
        salvar = b1.form_submit_button("Salvar correção", type="primary", width="stretch")
        cancelar = b2.form_submit_button("Cancelar", width="stretch")
    if cancelar:
        st.session_state.pop("corrigindo", None)
        st.rerun()
    if salvar:
        novos: dict = {}
        try:
            if tipo != r["tipo_preco"]:
                novos["tipo_preco"] = tipo
            if preco.strip() and preco.strip() != str(r["preco"] or "").replace(".", ","):
                novos["preco"] = _ler_preco(preco)
        except InvalidOperation:
            st.error("Não entendemos esse preço. Use números, com vírgula nos centavos. Ex.: 1.234,50")
            return
        for campo, novo, atual in (("produto", produto, r["produto"]), ("variacao", variacao, r["variacao"]), ("codigo", codigo, r["codigo"] or "")):
            if novo.strip() != atual:
                novos[campo] = novo.strip()
        assert set(novos) <= CAMPOS_EDITAVEIS
        if not novos:
            st.warning("Nada foi alterado. Mude algum campo ou cancele.")
            return
        _decidir(
            sessao, "editar", id_registro, porque, "Correção salva. Confira o item corrigido e confirme.",
            fonte=fonte, alteracoes=novos, manter_em_tela=True,
        )


def _reabrir(sessao: sv.Sessao, det: dict) -> None:
    id_registro = det["registro"]["id_registro"]
    html(aviso(f"Este item está <b>{det['status_rotulo'].lower()}</b>. Para alterar a decisão, reabra com uma justificativa.", ja_seguro=True))
    with st.form(f"reabrir_{id_registro}", clear_on_submit=False):
        porque = st.text_input("Justificativa para reabrir")
        if st.form_submit_button("Reabrir item"):
            _decidir(sessao, "reabrir", id_registro, porque, "Item reaberto.")


def _detalhes_tecnicos_do_item(det: dict) -> None:
    with st.expander("Detalhes técnicos deste item"):
        r = det["registro"]
        html(pares(det["campos"]))
        st.markdown("**Alertas**")
        exigem = set(det["alertas_que_exigem_fonte"])
        if not det["alertas"]:
            st.caption("Nenhum alerta.")
        for a in det["alertas"]:
            html(bloco_de_alerta(a["codigo"], ROTULO_SEVERIDADE[a["severidade"]], TOM_SEVERIDADE[a["severidade"]], a["motivo"], a["codigo"] in exigem))
        st.markdown("**Evidências e sua verificação**")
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
        st.markdown("**Vigências**")
        html(pares(det["vigencias"]))
        if det["periodos"]:
            st.dataframe(det["periodos"], hide_index=True, width="stretch")
        if r["classificacao_da_variacao"]:
            st.markdown("**Tipo dos atributos da variação**")
            st.dataframe(
                [{"campo": c["campo"], "valor": c["valor"], "tipo": c["tipo"], "base": c["base"], "ambígua": "sim" if c["ambigua"] else "não", "observação": c["observacao"] or ""} for c in r["classificacao_da_variacao"]],
                hide_index=True, width="stretch",
            )
        if det["condicoes_relacionadas"]:
            st.markdown("**Condições comerciais relacionadas**")
            for c in det["condicoes_relacionadas"]:
                st.caption(f"{c['tipo']} · {c['situacao']} · página {', '.join(map(str, c['paginas']))}")
                html(trecho(c["texto_original"]))
        if det["historico_de_revisao"]:
            st.markdown("**Histórico de revisão**")
            for ev in det["historico_de_revisao"]:
                st.markdown(
                    f"- **{ev['acao']}** por {ev['responsavel']} em {ev['data'][:16].replace('T', ' ')} UTC — {ev['motivo']}"
                    + (f" _(fonte: {ev['fonte']})_" if ev.get("fonte") else "")
                )
        st.markdown("**Texto da camada de texto do PDF (páginas de origem)**")
        for pagina, texto in det["paginas_de_origem"].items():
            st.caption(f"Página {pagina}")
            html(trecho(texto))


def _item_em_conferencia(sessao: sv.Sessao, id_registro: str) -> None:
    det = sv.detalhe(sessao, id_registro)
    esquerda, direita = st.columns([1, 1], gap="large")
    with esquerda:
        _cartao_do_item(det, id_registro in st.session_state.get("adiados", []))
        motivos, extras = _motivos_do_item(det)
        tem_fonte_faltando = det["exige_fonte_para_aprovar"]
        if (motivos or tem_fonte_faltando) and not det["decidido"]:
            html('<div class="pf-rotulo-secao">O que foi sinalizado</div>')
        for m in motivos:
            html(motivo(m.titulo, m.detalhe, sugestao=m.sugestao))
        if tem_fonte_faltando:
            html(motivo("Falta a fonte para confirmar", linguagem.EXIGE_FONTE, exige_fonte=True, sugestao=linguagem.SUGESTAO_DA_FONTE))
        if extras:
            st.caption(f"Há mais {extras} aviso(s). Veja nos detalhes técnicos.")
        if not motivos and not det["decidido"]:
            st.caption("Nenhuma dúvida automática. Confira o preço no PDF e confirme.")
        if not _responsavel().strip() and not det["decidido"]:
            st.caption("Informe o seu nome acima para registrar a decisão.")
        if det["decidido"]:
            _reabrir(sessao, det)
        else:
            if st.session_state.get("corrigindo") == id_registro:
                _formulario_de_correcao(sessao, det)
            else:
                _formulario_de_decisao(sessao, det)
                _grupo_seguro(sessao, id_registro)
        _detalhes_tecnicos_do_item(det)
    with direita:
        html('<span class="pf-pdf-marker"></span>')
        _painel_do_pdf(sessao, det)


def _pendencias_concluidas(sessao: sv.Sessao, resumo: sv.ResumoDaConferencia) -> None:
    ids = sv.consistentes_para_aprovar(sessao.lote)
    if ids:
        html(aviso(f"Nenhum item precisa de atenção. <b>{len(ids)} itens estão sem inconsistências</b>, mas só contam como aprovados depois da sua confirmação, e a planilha completa só existe com todos aprovados.", "atencao", ja_seguro=True))
        st.dataframe(_tabela_de_itens(sessao, list(ids)), hide_index=True, width="stretch")
        with st.form("aprovar_consistentes", clear_on_submit=False):
            conferiu = st.checkbox(f"Conferi os {len(ids)} itens listados")
            nota = st.text_input("Observação (opcional)")
            if st.form_submit_button(f"Confirmar os {len(ids)} itens", type="primary"):
                resultado = _executar(lambda: sv.aprovar_consistentes(sessao, ids, _responsavel(), nota, conferiu_todos=conferiu))
                if resultado is not None:
                    _atualizar_sessao(resultado[0])
                    st.session_state["aviso"] = f"{len(resultado[1])} itens confirmados, um a um, com o seu nome."
                    st.rerun()
        return
    html(aviso("Todas as pendências foram resolvidas. Você já pode exportar a planilha.", "ok"))
    st.button("Continuar para exportar", type="primary", on_click=_ir_para_etapa, args=(2,), key="continuar_exportar")


def _vista_pendencias(sessao: sv.Sessao, resumo: sv.ResumoDaConferencia) -> None:
    lote = sessao.lote
    escolhido = st.session_state.get("registro_atual")
    existentes = {r.id_registro for r in lote.registros}
    fila = sv.fila_com_adiados(lote, tuple(st.session_state.get("adiados", [])))
    if escolhido in existentes:
        atual = escolhido
        st.button("← Voltar para a fila de pendências", key="voltar_fila", on_click=lambda: st.session_state.pop("registro_atual", None))
    elif fila:
        atual = fila[0]["id"]
    else:
        _pendencias_concluidas(sessao, resumo)
        return
    _item_em_conferencia(sessao, atual)
    if fila:
        st.divider()
        st.button(
            "Ir para exportar" if not resumo.atencao else "Exportar mesmo com pendências",
            type="primary" if not resumo.atencao else "secondary", on_click=_ir_para_etapa, args=(2,), key="ir_exportar",
        )


def _abrir_item_da_tabela(id_registro: str) -> None:
    st.session_state["registro_atual"] = id_registro
    st.session_state["visao_destino"] = VISOES[0]


def _vista_todos(sessao: sv.Sessao) -> None:
    linhas = sv.produtos_da_tabela(sessao.lote)
    f1, f2 = st.columns([2, 1])
    busca = f1.text_input("Buscar produto, variação ou preço", key="busca_produto", placeholder="Ex.: estante, carvalho, 5.250")
    situacao = f2.selectbox("Situação", ["Todas", *linguagem.SITUACAO.values()], key="filtro_situacao")
    termos = sv.normalizar(busca).split()
    filtradas = [
        l for l in linhas
        if (situacao == "Todas" or linguagem.SITUACAO[l["situacao_valor"]] == situacao)
        and all(t in sv.normalizar(f"{l['Produto']} {l['Variação']} {l['Preço']}") for t in termos)
    ]
    st.caption(f"{len(filtradas)} de {len(linhas)} produtos. Clique em uma linha para abrir o item.")
    vista = [{**{k: l[k] for k in ("Produto", "Variação", "Preço", "Página")}, "Situação": linguagem.SITUACAO[l["situacao_valor"]]} for l in filtradas]
    evento = st.dataframe(vista, hide_index=True, width="stretch", height=min(38 * max(len(vista), 1) + 40, 460), on_select="rerun", selection_mode="single-row", key="tabela_de_produtos")
    if evento.selection.rows:
        _abrir_item_da_tabela(filtradas[evento.selection.rows[0]]["id"])
        st.rerun()


def etapa_conferir(raiz: Path) -> None:
    sessao = _sessao()
    lote = sessao.lote
    resumo = sv.resumo_da_conferencia(lote)
    st.title("Confira os itens")
    html(chip(lote.documento.nome_arquivo, "info"))
    st.write("")
    _numeros_da_conferencia(resumo)
    st.write("")
    if not resumo.lote_completo:
        html(aviso("Algumas páginas não foram lidas. O lote não pode ser aprovado nem publicado até que todas sejam processadas.", "critico"))
    if sessao.orfas:
        html(aviso(f"{len(sessao.orfas)} decisão(ões) salva(s) não puderam ser reaplicadas porque o item mudou.", "atencao"))
    nome, progresso = st.columns([1, 2], gap="large")
    with nome:
        _campo_de_nome()
    with progresso:
        st.write("")
        _progresso(resumo)
    if aviso_texto := st.session_state.pop("aviso", None):
        extra = " Planilha final atualizada." if st.session_state.pop("planilha_atualizada", False) else ""
        st.success(aviso_texto + extra)
    _planilha_em_andamento(sessao, resumo)
    visao = st.segmented_control("Visão", list(VISOES), default=VISOES[0], key="visao", label_visibility="collapsed") or VISOES[0]
    if visao == VISOES[0]:
        _vista_pendencias(sessao, resumo)
    else:
        _vista_todos(sessao)
    st.divider()
    st.button("← Importar outro documento", on_click=_recomecar, key="voltar_importar")


# ------------------------------------------------------------------------- 3 · Exportar


def _baixar(rotulo: str, caminho: Path, chave: str, *, primario: bool = True) -> None:
    st.download_button(
        rotulo, caminho.read_bytes(), file_name=caminho.name, key=chave, type="primary" if primario else "secondary",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def _planilha_aprovada(sessao: sv.Sessao):
    """Publicação (aprovados e aplicáveis na data), gerada uma vez por estado do lote e data."""
    cache = st.session_state.setdefault("exportacao", {})
    data = st.session_state.get("data_publicacao") or sv.data_sugerida_de_publicacao(sessao.lote, date.today())
    # A chave inclui o estado das decisões: a planilha nunca descreve um lote que já mudou.
    estado = (tuple(len(r.revisao) for r in sessao.lote.registros), sessao.lote.aprovacao is not None)
    chave = ("publicacao", data, estado)
    if chave not in cache:
        try:
            cache[chave] = (sv.gerar_publicacao(sessao, data), None)
        except ErroPublicacao as erro:
            cache[chave] = (None, str(erro))
    return cache[chave]


def _painel_tecnico(sessao: sv.Sessao) -> None:
    i = sv.indicadores(sessao)
    with st.expander("Detalhes técnicos e auditoria"):
        st.markdown("**Documento**")
        html(pares(sv.identificacao(sessao)))
        html(faixa(sv.ROTULO_ORIGEM[sessao.origem], "info"))
        st.markdown("**Alertas**")
        if i.alertas_por_categoria:
            st.dataframe(
                [{"Categoria": cat, **{ROTULO_SEVERIDADE[k]: v for k, v in sev.items()}, "Total": sum(sev.values())} for cat, sev in i.alertas_por_categoria.items()],
                hide_index=True, width="stretch",
            )
            st.dataframe(
                [{"Código": c, "Severidade": ROTULO_SEVERIDADE[s], "Categoria": cat, "Ocorrências": n} for c, s, cat, n in i.alertas_por_codigo],
                hide_index=True, width="stretch",
            )
        else:
            st.caption("Nenhum alerta neste lote.")
        st.markdown("**Evidências**")
        st.dataframe(
            [{"Origem da evidência": ROTULO_VERIFICACAO.get(k, k), "Evidências": n} for k, n in sorted(i.evidencias_por_estado.items())],
            hide_index=True, width="stretch",
        )
        st.caption(
            f"{i.registros_com_valor_verificado} de {i.registros} registros ({formatar_percentual(i.registros_com_valor_verificado, i.registros)}) "
            "têm o valor verificado. Só “verificada automaticamente” e “confirmada por pessoa” contam como verificação."
        )
        st.markdown("**Execução da leitura**")
        origem_medida = "desta execução" if sessao.origem is sv.Origem.AO_VIVO else "da execução original"
        d = st.columns(4)
        d[0].markdown(cartao("Custo de processamento", formatar_usd(i.custo_usd), origem_medida), unsafe_allow_html=True)
        d[1].markdown(cartao("Latência da IA (soma)", formatar_segundos(i.latencia_ia_s), f"{i.chamadas if i.chamadas is not None else 'n/d'} chamada(s)"), unsafe_allow_html=True)
        d[2].markdown(cartao("Tempo local", formatar_segundos(i.tempo_local_s), "conversão, regras e validação"), unsafe_allow_html=True)
        d[3].markdown(cartao("Tokens (entrada / saída)", f"{i.tokens_entrada if i.tokens_entrada is not None else 'não medido'} / {i.tokens_saida if i.tokens_saida is not None else 'não medido'}", i.modelo or "modelo não registrado"), unsafe_allow_html=True)
        st.caption("Tempo de trabalho humano: não medido nesta tela.")


def _numeros_e_texto_da_exportacao(sessao: sv.Sessao, resumo: sv.ResumoDaConferencia, resultado) -> tuple[str, str]:
    """Selo e frase do cartão violeta. Tudo o que vem do documento é escapado."""
    lote = sessao.lote
    sem_decisao = resumo.aguardando_decisao
    if resultado is None:
        selo = chip("Sem planilha aprovada", "critico")
    elif resultado.integral:
        selo = chip("PUBLICAÇÃO INTEGRAL", "ok")
    else:
        selo = chip("PUBLICAÇÃO PARCIAL", "atencao")
    if not resumo.lote_completo:
        texto = "Algumas páginas do PDF não foram lidas. O lote está <b>incompleto</b> e não pode ser aprovado nem publicado."
    elif resumo.lote_aprovado:
        ap = lote.aprovacao
        texto = f"Lote aprovado por <b>{_escapar(ap.responsavel)}</b> em {formatar_data_hora(ap.data)}. A planilha tem todos os itens aprovados."
    elif sem_decisao:
        incluidos = f"{resultado.incluidos} de {resumo.encontrados}" if resultado is not None else "nenhum"
        texto = (
            f"<b>{sem_decisao} itens ainda não foram decididos.</b> A planilha será uma <b>publicação parcial</b>: "
            f"só tem os itens aprovados ({incluidos}) e não representa a tabela completa do fornecedor. "
            "Para a planilha completa, decida todos os itens e aprove o lote."
        )
    else:
        texto = "Todos os itens foram decididos. Aprove o lote para gerar a planilha final."
    return selo, texto


def etapa_exportar(raiz: Path) -> None:
    sessao = _sessao()
    lote = sessao.lote
    resumo = sv.resumo_da_conferencia(lote)
    st.title("Planilha pronta para baixar")
    html(chip(lote.documento.nome_arquivo, "info"))
    if aviso_texto := st.session_state.pop("aviso", None):
        st.success(aviso_texto)
    if st.session_state.pop("todas_decididas", False):
        st.success("Todos os itens foram decididos. A planilha já está atualizada com as suas decisões.")
    sem_decisao = resumo.aguardando_decisao
    resultado, erro = _planilha_aprovada(sessao)
    aguarda_aprovacao = resumo.lote_completo and not resumo.lote_aprovado and not sem_decisao
    st.write("")
    resumo_col, previa_col = st.columns([1.1, 1], gap="large")
    with resumo_col:
        with st.container(key="resumo_export"):
            selo, texto = _numeros_e_texto_da_exportacao(sessao, resumo, resultado)
            html(resumo_da_exportacao(
                (("Itens encontrados", resumo.encontrados), ("Itens aprovados", resumo.confirmados),
                 ("Itens rejeitados", resumo.rejeitados), ("Sem decisão", sem_decisao)),
                selo, texto,
            ))  # fmt: skip
            if aguarda_aprovacao:
                _campo_de_nome()
                if st.button("Aprovar o lote", type="primary", key="aprovar_lote"):
                    nova = _executar(lambda: sv.aprovar_o_lote(sessao, _responsavel(), ""))
                    if nova is not None:
                        _atualizar_sessao(nova)
                        st.rerun()
                st.caption("Todos os itens estão na planilha, mas ela só deixa de ser parcial depois que o lote for aprovado.")
            if resultado is not None:
                _baixar("Baixar planilha Excel", resultado.arquivo, "baixar_planilha", primario=not aguarda_aprovacao)
            if sem_decisao and resumo.lote_completo:
                st.button("← Voltar para a conferência", on_click=_ir_para_etapa, args=(1,), key="voltar_conferir")
        if resultado is None:
            html(aviso(
                f"Ainda não há planilha aprovada para baixar: {_escapar(erro or '')}. Você pode baixar a planilha de conferência, "
                "que lista todos os itens e <b>não é uma planilha aprovada</b>.", "atencao", ja_seguro=True,
            ))
            cache = st.session_state.setdefault("exportacao", {})
            if "conferencia" not in cache:
                cache["conferencia"] = _executar(lambda: sv.gerar_conferencia(sessao))
            if cache.get("conferencia"):
                _baixar("Baixar planilha de conferência", cache["conferencia"], "baixar_conferencia")
    with previa_col:
        if resultado is not None:
            with st.container(key="previa"):
                linhas, total = sv.previa_da_planilha(resultado.arquivo)
                rodape = (
                    f"A aba Tabela de preços tem {total} linha(s)." if total <= len(linhas)
                    else f"Mostrando {len(linhas)} de {total} linhas da aba Tabela de preços."
                )
                rodape += " A planilha também traz as abas Condições comerciais e Conferência, para rastrear cada preço."
                html(previa_da_planilha(resultado.arquivo.name, linhas, rodape))

    with st.expander("Opções da planilha"):
        sugerida = sv.data_sugerida_de_publicacao(lote, date.today())
        st.date_input("Data de referência da planilha", value=sugerida, format="DD/MM/YYYY", key="data_publicacao", help="Só entram os itens aprovados e válidos nesta data.")
        st.caption("Planilha de conferência: lista todos os itens, com alertas e evidências, para quem confere. Nunca é uma planilha aprovada.")
        cache = st.session_state.setdefault("exportacao", {})
        if st.button("Gerar planilha de conferência", key="gerar_conferencia"):
            cache["conferencia"] = _executar(lambda: sv.gerar_conferencia(sessao))
        if cache.get("conferencia") and resultado is not None:
            _baixar("Baixar planilha de conferência (não aprovada)", cache["conferencia"], "baixar_conferencia_extra", primario=False)
    _painel_tecnico(sessao)
    st.divider()
    st.button("Processar outro documento", on_click=_recomecar, key="processar_outro")


# --------------------------------------------------------------------------- entrada


def _avisos_da_demonstracao() -> None:
    # Sem faixa fixa no topo (decisão da aprovação visual): o aviso fica na própria tela Importar.
    if st.session_state.get("demonstracao") and not _publico() and st.session_state.get("etapa", 0) == 0:
        html(aviso_de_demonstracao("Modo demonstração: documentos inventados, com a leitura já salva. Nenhuma chamada à IA é feita."))


def _rodape(raiz: Path) -> None:
    if st.session_state.get("demonstracao"):
        st.write("")
        if st.button("Reiniciar demonstração", key="reiniciar_demo", type="tertiary", help="Descarta as decisões de teste desta sessão e volta ao início."):
            sv.preparar_demonstracao(raiz / "demo", _config(raiz).outputs_dir, reiniciar=True)
            _recomecar()
            st.rerun()


def _carregar_segredos_da_hospedagem() -> None:
    """Passa os Secrets da hospedagem (`PRICEFLOW_*`) para o ambiente do processo, sem sobrescrever o que já existe.

    Os valores nunca são lidos de arquivo do repositório nem mostrados na tela.
    """
    try:
        for nome in list(st.secrets):
            valor = st.secrets[nome]
            if str(nome).startswith("PRICEFLOW_") and isinstance(valor, (str, int, float)):
                os.environ.setdefault(str(nome), str(valor))
    except Exception:  # noqa: BLE001 - sem Secrets configurados (execução local): nada a carregar
        return


def executar(raiz: Path, publico: bool = False) -> None:
    st.set_page_config(page_title="PriceFlow", page_icon="▦", layout="wide", initial_sidebar_state="collapsed")
    aplicar_tema()
    if publico:
        _carregar_segredos_da_hospedagem()
        sv.ativar_modo_publico()
        st.session_state["publico"] = True
        st.session_state.setdefault("demonstracao", True)
    if (destino := st.session_state.pop("destino", None)) is not None:
        st.session_state["etapa"] = destino
    if (visao := st.session_state.pop("visao_destino", None)) is not None:
        st.session_state["visao"] = visao
    st.session_state.setdefault("etapa", 0)
    st.session_state.setdefault("responsavel", "")
    st.session_state.setdefault("adiados", [])
    etapa = st.session_state["etapa"]
    if etapa > 0 and _sessao() is None:
        etapa = st.session_state["etapa"] = 0
    html(topo(etapa))
    _avisos_da_demonstracao()
    (etapa_importar, etapa_conferir, etapa_exportar)[etapa](raiz)
    _rodape(raiz)
