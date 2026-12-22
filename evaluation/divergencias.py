"""Análise de erros: uma linha por divergência, com causa provável, impacto e mitigação.

Causas são HIPÓTESES, marcadas como tal, a não ser quando confirmadas no PDF (a coluna
'causa_confirmada' diz qual). O impacto comercial é qualitativo: não é valor monetário medido.
"""

from __future__ import annotations

from typing import Any

from evaluation.comparacao import Resultado
from evaluation.gabarito import Gabarito

COLUNAS = (
    "id", "pagina", "campo_avaliado", "valor_esperado", "valor_extraido_M3", "valor_reconciliado_M4",
    "categoria_do_erro", "conta_como_erro_de_dado", "causa_provavel", "causa_confirmada",
    "impacto_comercial", "estrategia_de_mitigacao", "mitigacao_implementada",
)  # fmt: skip

_MARCAS = "*†‡¹²³"


def _com_marca(valor: object) -> bool:
    return isinstance(valor, str) and valor.rstrip().endswith(tuple(_MARCAS))


def _linha(**d: Any) -> dict[str, Any]:
    base = {c: None for c in COLUNAS}
    base.update(d)
    return base


def _classificar(campo: str, esperado: object, extraido: object) -> str:
    if campo in ("acabamento", "grade_tecido", "produto", "configuracao", "medidas_cm"):
        return "marca_de_nota_no_texto" if _com_marca(extraido) else "texto_divergente"
    if campo in ("preco_impresso", "preco_reconciliado"):
        return "preco_divergente"
    if campo in ("tipo_preco", "classe_do_valor"):
        return "classificacao_divergente"
    if campo in ("vigencia_inicio", "vigencia_fim", "vigencia_corrente_inicio", "vigencia_corrente_fim"):
        return "vigencia_divergente_no_registro"
    if campo == "origem_preco":
        return "origem_do_preco_divergente"
    if campo == "pagina_origem":
        return "pagina_divergente"
    return "outro"


def _explicar(categoria: str, campo: str, esperado: object, extraido: object, periodos_corretos: bool) -> dict[str, Any]:
    if categoria == "marca_de_nota_no_texto":
        return dict(
            causa_provavel=(
                f"O PDF imprime o marcador de nota colado ao texto ('{extraido}'). A instrução ao "
                "modelo manda copiar literalmente e nenhuma etapa local separa o marcador do nome."
            ),
            causa_confirmada="sim: o texto da página impressa contém o marcador (conferido na camada de texto do PDF)",
            impacto_comercial=(
                "A opção deixa de coincidir com o nome do cadastro e das outras linhas do mesmo "
                "acabamento; a chave do registro fica diferente da esperada e pode gerar uma "
                "variante falsa em integração. Preço e vigência do registro não são afetados."
            ),
            estrategia_de_mitigacao=(
                "Regra genérica que separe marcas de nota (*, †, ¹) do nome da opção, preservando a "
                "marca como referência à nota. Pareamento tolerante a marca já mostra o impacto na "
                "avaliação. Revisão humana enquanto isso."
            ),
            mitigacao_implementada="não (mudaria o pipeline depois de consultar o gabarito; ver plano de experimentos)",
        )
    if categoria == "vigencia_divergente_no_registro" and campo in ("vigencia_inicio", "vigencia_fim"):
        return dict(
            causa_provavel=(
                "Diferença de definição: o campo `vigencia_*` do registro é o intervalo coberto pelos "
                "`periodos` (do início do primeiro ao fim do último); o gabarito grava nele a vigência do "
                "período em vigor na data de referência (por exemplo, o fim da promoção)."
            ),
            causa_confirmada="sim: o registro tem os períodos corretos e vigencia_fim vazia (lote_m4.json)"
            if periodos_corretos else "não",
            impacto_comercial=(
                "Quem lê só `vigencia_fim` do registro não vê o fim da promoção. A planilha de "
                "Vigências e a publicação usam os períodos e estão corretas; o risco é de leitura "
                "do campo errado em integrações futuras."
            ),
            estrategia_de_mitigacao=(
                "Tratar `periodos` como fonte de vigência (já é o caso da publicação) e documentar, "
                "ou decidir se o campo do registro deve refletir o período vigente."
            ),
            mitigacao_implementada="não",
        )
    if categoria == "origem_do_preco_divergente":
        return dict(
            causa_provavel="Diferença de convenção: sem preço, o pipeline grava origem nula (ausência é null).",
            causa_confirmada="sim: regra do projeto (CLAUDE.md); o gabarito grava 'explicito' para o status impresso",
            impacto_comercial="Nenhum sobre preço: o status 'indisponível' ou 'sob consulta' está correto.",
            estrategia_de_mitigacao="Acertar a convenção entre pipeline e gabarito; não exige mudança no pipeline.",
            mitigacao_implementada="não necessária",
        )
    modelos = {
        "preco_divergente": (
            "Possível erro de leitura do valor, de coluna ou de aplicação de regra comercial.",
            "Preço errado publicado: impacto financeiro direto.",
            "Conferência visual da evidência, verificação de coluna e alerta de divergência com o impresso.",
        ),
        "classificacao_divergente": (
            "Valor ausente lido como outro estado ou valor numérico lido como ausente.",
            "Item publicado com preço indevido ou omitido do catálogo.",
            "Classificação por texto impresso, sem inferir; revisão humana dos ausentes.",
        ),
        "texto_divergente": (
            "Transcrição ou herança de contexto divergente.",
            "Identificação do item incorreta em integração.",
            "Comparação com o texto da página e revisão humana.",
        ),
        "vigencia_divergente_no_registro": (
            "O período em vigor na data de referência, calculado dos períodos, difere do esperado: nota de vigência "
            "não aplicada ou data lida de forma diferente.",
            "Preço aplicado fora do período correto.",
            "Alerta de nota não aplicada e conferência das notas de vigência.",
        ),
        "pagina_divergente": (
            "Página relativa ao arquivo enviado informada incorretamente.",
            "Rastreabilidade prejudicada.",
            "Validar a página contra o texto do PDF.",
        ),
    }
    causa, impacto, mitigacao = modelos.get(categoria, ("Não analisada.", "Não analisado.", "Não definida."))
    return dict(
        causa_provavel=f"HIPÓTESE: {causa}", causa_confirmada="não",
        impacto_comercial=impacto, estrategia_de_mitigacao=mitigacao, mitigacao_implementada="não",
    )


def construir(
    g: Gabarito, a: Resultado, b: Resultado, veredito_a: dict[str, list[dict[str, Any]]],
    veredito_b: dict[str, list[dict[str, Any]]], casos: dict[str, Any], vigencias: dict[str, Any],
    condicoes: dict[str, Any], bloqueio_antes: dict[str, Any] | None, bloqueio_depois: dict[str, Any] | None,
    convencao_origem: list[str] | None = None,
) -> list[dict[str, Any]]:  # fmt: skip
    linhas: list[dict[str, Any]] = []
    periodos_ok = {r["id"] for r in vigencias["registros_divergentes"]}
    por_id_b = {p.esperado.id: p for p in b.pares}
    for e in g.registros:
        campos: dict[str, dict[str, Any]] = {}
        for etapa, vered in (("A", veredito_a), ("B", veredito_b)):
            for v in vered.get(e.id, []):
                if not v["ok"]:
                    c = campos.setdefault(v["campo"], {"esperado": v["esperado"], "A": None, "B": None, "A_ok": True, "B_ok": True})
                    c[etapa] = v["extraido"]
                    c[f"{etapa}_ok"] = False
        for campo, c in campos.items():
            ref = c["A"] if c["A"] is not None else c["B"]
            for etapa, vered in (("A", veredito_a), ("B", veredito_b)):
                if c[f"{etapa}_ok"]:
                    achado = next((v for v in vered.get(e.id, []) if v["campo"] == campo), None)
                    c[etapa] = achado["extraido"] if achado else None
            categoria = _classificar(campo, c["esperado"], ref)
            linhas.append(_linha(
                id=e.id, pagina=e.pagina, campo_avaliado=campo, valor_esperado=c["esperado"],
                valor_extraido_M3=c["A"] if campo in {x["campo"] for x in veredito_a.get(e.id, [])} else "n/a (etapa não produz o campo)",
                valor_reconciliado_M4=c["B"], categoria_do_erro=categoria, conta_como_erro_de_dado="sim",
                **_explicar(categoria, campo, c["esperado"], ref, e.id not in periodos_ok),
            ))  # fmt: skip
    for p in a.pares:
        if p.gerado is None:
            linhas.append(_linha(id=p.esperado.id, pagina=p.esperado.pagina, campo_avaliado="registro", valor_esperado="presente",
                                 valor_extraido_M3="ausente", categoria_do_erro="registro_ausente",
                                 conta_como_erro_de_dado="sim", causa_provavel="HIPÓTESE: omissão do modelo",
                                 impacto_comercial="Item fora do catálogo", estrategia_de_mitigacao="Contagem por página e comparação de páginas declaradas"))  # fmt: skip
    for r, nome in ((a, "M3"), (b, "M4")):
        for x in r.extras:
            linhas.append(_linha(id=x.ref, pagina=x.pagina, campo_avaliado="registro", valor_esperado="inexistente no gabarito",
                                 valor_extraido_M3=f"{x.codigo} / {x.opcao}" if nome == "M3" else None,
                                 valor_reconciliado_M4=f"{x.codigo} / {x.opcao}" if nome == "M4" else None,
                                 categoria_do_erro="registro_extra", conta_como_erro_de_dado="sim",
                                 causa_provavel="HIPÓTESE: invenção ou duplicação", impacto_comercial="Item inexistente no catálogo",
                                 estrategia_de_mitigacao="Evidência verificada por registro"))  # fmt: skip
    for r, nome in ((a, "M3"), (b, "M4")):
        for p in r.pares:
            if p.duplicados:
                linhas.append(_linha(id=p.esperado.id, pagina=p.esperado.pagina, campo_avaliado="duplicidade",
                                     valor_esperado="uma ocorrência", categoria_do_erro="duplicidade",
                                     conta_como_erro_de_dado="sim", valor_extraido_M3=f"{1 + len(p.duplicados)} ocorrências ({nome})",
                                     causa_provavel="HIPÓTESE: repetição na extração",
                                     impacto_comercial="Preço publicado em duplicidade", estrategia_de_mitigacao="Alerta de chave duplicada"))  # fmt: skip
    for id_esperado in convencao_origem or []:
        linhas.append(_linha(
            id=id_esperado, pagina=por_id_b[id_esperado].esperado.pagina, campo_avaliado="origem_preco",
            valor_esperado="explicito", valor_extraido_M3="n/a (etapa não produz o campo)", valor_reconciliado_M4=None,
            categoria_do_erro="convencao_origem_sem_preco", conta_como_erro_de_dado="não (convenção; fora da acurácia)",
            **_explicar("origem_do_preco_divergente", "origem_preco", "explicito", None, True),
        ))  # fmt: skip
    # requisito de bloqueio (política)
    for c in casos["casos"].get("anomalia_de_preco", []):
        antes = _aceita(bloqueio_antes, c["id"], por_id_b)
        if antes is True:
            linhas.append(_linha(
                id=c["id"], pagina=c["pagina"], campo_avaliado="bloqueio_de_aprovacao_sem_fonte",
                valor_esperado="aprovação recusada sem a fonte (confirmação do fornecedor)",
                valor_extraido_M3="n/a", valor_reconciliado_M4="código da M4 aceitou a aprovação sem fonte (alerta 'atenção')",
                categoria_do_erro="falha_de_requisito_de_bloqueio", conta_como_erro_de_dado="não (falha de política)",
                causa_provavel="O bloqueio por fonte valia só para alerta crítico; o preço atípico tem severidade 'atenção'.",
                causa_confirmada="sim: tentativa simulada em memória com o código da M4 (bloqueio_m4-aprovada.json)",
                impacto_comercial="Um preço suspeito poderia ser aprovado e publicado sem confirmação do fornecedor.",
                estrategia_de_mitigacao="Preço suspeito exige a fonte para aprovar, qualquer que seja a severidade.",
                mitigacao_implementada=(
                    "sim, em m5-politica-bloqueio-v1 (tentativa depois da mudança: "
                    f"{'recusada' if _aceita(bloqueio_depois, c['id'], por_id_b) is False else 'NÃO recusada'})"
                ),
            ))  # fmt: skip
    # condições e vigências especiais não encontradas
    for i in condicoes["itens"]:
        if not i["encontrado"]:
            linhas.append(_linha(id=f"condicao:{i['item']}", campo_avaliado="condicao_comercial", valor_esperado=i["esperado"],
                                 valor_reconciliado_M4="não encontrada", categoria_do_erro="condicao_nao_extraida",
                                 conta_como_erro_de_dado="sim", causa_provavel="HIPÓTESE: nota omitida ou texto diferente",
                                 impacto_comercial="Condição comercial ignorada", estrategia_de_mitigacao="Conferência da página 1"))  # fmt: skip
    for p in vigencias["periodos_especiais"]:
        if not p["encontrado"]:
            linhas.append(_linha(id=p["id"], campo_avaliado="periodo_especial", valor_esperado=str(p),
                                 valor_reconciliado_M4="não encontrado", categoria_do_erro="vigencia_nao_reconciliada",
                                 conta_como_erro_de_dado="sim", causa_provavel="HIPÓTESE: nota não aplicada",
                                 impacto_comercial="Preço fora do período correto", estrategia_de_mitigacao="Alerta de nota não aplicada"))  # fmt: skip
    for l in linhas:
        for k in ("valor_esperado", "valor_extraido_M3", "valor_reconciliado_M4"):
            if l[k] is None:
                l[k] = "null (vazio)"
    return linhas


def _aceita(bloqueio: dict[str, Any] | None, id_esperado: str, por_id_b: dict) -> bool | None:
    """Resultado da tentativa de aprovar sem fonte para o registro de um id esperado."""
    if not bloqueio:
        return None
    p = por_id_b.get(id_esperado)
    ref = p.gerado.ref if p and p.gerado else None
    for t in bloqueio.get("tentativas_sem_fonte", []):
        if t["id"] == ref:
            return t["aprovacao_sem_fonte_aceita"]
    return None
