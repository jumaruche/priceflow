"""Relatório em Markdown e planilha de divergências, gerados dos resultados (nenhum número é
digitado à mão). Textos de interpretação só afirmam o que os números mostram."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from evaluation.divergencias import COLUNAS
from evaluation.gabarito import ESTADO_DA_CONFERENCIA

PCT = lambda t: "n/d" if t["taxa"] is None else f"{t['taxa'] * 100:.2f}%".replace(".", ",")  # noqa: E731
FRAC = lambda t: f"{t['numerador']}/{t['denominador']} ({PCT(t)})"  # noqa: E731


def _tabela(cabecalho: list[str], linhas: list[list[Any]]) -> str:
    def cel(v: Any) -> str:
        return str("" if v is None else v).replace("|", "\\|").replace("\n", " ")

    corpo = ["| " + " | ".join(cel(c) for c in l) + " |" for l in linhas]
    return "\n".join(["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho), *corpo])


def _metricas_lado_a_lado(a: dict[str, Any], b: dict[str, Any]) -> list[list[Any]]:
    linhas = [
        ["Combinações esperadas / geradas", f"{a['esperados']} / {a['gerados']}", f"{b['esperados']} / {b['gerados']}"],
        ["Cobertura (chave exata)", FRAC(a["cobertura"]), FRAC(b["cobertura"])],
        ["Cobertura tolerando marca de nota", FRAC(a["cobertura_tolerando_marca_de_nota"]), FRAC(b["cobertura_tolerando_marca_de_nota"])],
        ["Precisão de identificação (chave exata)", FRAC(a["precisao_de_identificacao"]), FRAC(b["precisao_de_identificacao"])],
        ["Precisão tolerando marca de nota", FRAC(a["precisao_tolerando_marca_de_nota"]), FRAC(b["precisao_tolerando_marca_de_nota"])],
        ["Registros ausentes", len(a["ausentes"]), len(b["ausentes"])],
        ["Registros extras", len(a["extras"]), len(b["extras"])],
        ["Duplicidades", len(a["duplicados"]), len(b["duplicados"])],
        ["Acurácia dos preços numéricos", FRAC(a["acuracia_precos_numericos"]), FRAC(b["acuracia_precos_numericos"])],
        ["Acurácia por registro completo", FRAC(a["acuracia_registro_completo"]), FRAC(b["acuracia_registro_completo"])],
        ["Classificação de valores ausentes", FRAC(a["classificacao_de_valores_ausentes"]), FRAC(b["classificacao_de_valores_ausentes"])],
        ["Preço onde se espera nulo / preço zero / extra com preço",
         f"{len(a['preco_inventado']['preco_onde_se_espera_nulo'])} / {len(a['preco_inventado']['precos_zero'])} / {len(a['preco_inventado']['registros_extras_com_preco'])}",
         f"{len(b['preco_inventado']['preco_onde_se_espera_nulo'])} / {len(b['preco_inventado']['precos_zero'])} / {len(b['preco_inventado']['registros_extras_com_preco'])}"],
        ["Preços numéricos sem nenhuma evidência", FRAC(a["evidencias"]["sem_nenhuma_evidencia"]), FRAC(b["evidencias"]["sem_nenhuma_evidencia"])],
        ["Preços com evidência só indicada pela IA", FRAC(a["evidencias"]["apenas_indicada_pela_ia"]), FRAC(b["evidencias"]["apenas_indicada_pela_ia"])],
        ["Preços com evidência verificada automaticamente", FRAC(a["evidencias"]["verificada_automaticamente"]), FRAC(b["evidencias"]["verificada_automaticamente"])],
        ["Preços com conferência visual necessária", FRAC(a["evidencias"]["conferencia_visual_necessaria"]), FRAC(b["evidencias"]["conferencia_visual_necessaria"])],
    ]
    return linhas


def gerar_markdown(r: dict[str, Any], sinteticos: dict[str, Any] | None) -> str:
    a, b = r["etapa_A_m3_bruta"], r["etapa_B_m4_reconciliada"]
    c, ind, ger = r["casos_criticos"], r["indicadores_operacionais"], r["estado_do_gabarito"]
    vig, cond, mat = r["vigencias"], r["condicoes_comerciais"], r["matriz_de_excecoes"]
    blq = r["bloqueio_de_aprovacao"]
    inst = r["instantaneo"]
    p: list[str] = []
    add = p.append

    add("# Relatório de avaliação — M5\n")
    add("Escrito para: avaliadores técnicos e de negócio do case PriceFlow (leitores com acesso ao PDF e ao gabarito).\n")
    add("> **Este relatório contém valores e códigos do PDF do case.** Não publicar em repositório público "
        "sem autorização (o arquivo está no `.gitignore`).\n")

    add("## 1. Estado do gabarito (leia antes dos números)\n")
    add(f"{ESTADO_DA_CONFERENCIA}\n")
    add("- O gabarito diz, nos próprios metadados, que foi 'anotado manualmente' e que a 'confirmação humana "
        "independente' ainda é recomendada. Este relatório **não** o trata como referência certificada.")
    add("- Os resultados abaixo medem **concordância** entre a saída do pipeline e esse gabarito, não acurácia "
        "absoluta. Uma concordância alta pode esconder um erro compartilhado (por exemplo, um viés comum de "
        "leitura de IA), e uma divergência pode ser erro do gabarito.")
    add(f"- Autoverificação interna do gabarito: {'sem problemas' if not ger['autoverificacao']['problemas'] else ger['autoverificacao']['problemas']}. "
        f"Contagens recalculadas: {ger['autoverificacao']['contagens_calculadas']}.")
    add(f"- Hash do gabarito: `{ger['sha256']}`.\n")

    add("## 2. Resumo\n")
    add(f"Documento único (5 páginas), **uma** execução da estratégia 'documento' com um modelo; sem repetições. "
        "Nenhuma chamada paga foi feita na M5.\n")
    add(_tabela(["Medida", "M3 (bruta, vs preço impresso)", "M4 (reconciliada, vs preço reconciliado)"],
                _metricas_lado_a_lado(a, b)[:11]))
    add("")
    divs_dado = [d for d in r["divergencias"] if str(d["conta_como_erro_de_dado"]).startswith("sim")]
    add(f"Divergências de dado: **{len(divs_dado)}** (em {len({d['id'] for d in divs_dado})} registro(s)). "
        f"Divergências que não contam como erro de dado (convenção ou requisito de política): "
        f"**{len(r['divergencias']) - len(divs_dado)}**. A lista completa e a análise estão na seção 9.\n")
    add("Não confundir: contagem igual à esperada "
        f"(M3: {'sim' if a['contagem_igual_a_esperada'] else 'não'}; M4: {'sim' if b['contagem_igual_a_esperada'] else 'não'}) "
        "não prova que as combinações certas foram identificadas; a cobertura e a precisão vêm do pareamento por chave.\n")

    add("## 3. Preservação do experimento\n")
    add(f"- Instantâneo imutável das saídas da M3 e da M4 (arquivos somente leitura, com hash) em "
        f"`outputs/<hash>/m5/baseline/`, congelado em {inst.get('congelado_em', 'n/d')}. "
        f"Arquivos de origem divergentes do instantâneo: {inst.get('origem_divergente', 'não verificado') or 'nenhum'}.")
    add("- Esta avaliação lê **somente** o instantâneo: não reprocessa o documento e não chama API.")
    add("- Versões de código, prompt, modelo e configuração: `experimento_m4-aprovada.json` (código da M3+M4 como "
        "aprovado, registrado **antes** de qualquer consulta ao gabarito e de qualquer mudança) e "
        "`experimento_m5-politica-bloqueio-v1.json`.")
    add("- O pipeline de extração não acessa o gabarito: teste de guardrail varre `src/` e `app.py` por "
        "importações de `tests`/`evaluation`, por referências a 'golden' e pelos códigos e nomes de produto do "
        "gabarito. O gabarito nunca entrou no contexto do modelo (o prompt é só `INSTRUCOES` + o PDF).")
    add("- **Única mudança de código na M5** (nova versão experimental `m5-politica-bloqueio-v1`): preço suspeito "
        "(alertas `PRECO_ATIPICO` e `PROMOCAO_NAO_MENOR`) só é aprovado com a fonte, qualquer que seja a "
        "severidade. Alterou `schemas.py` e `review.py`. Extração, prompt, contrato do modelo, conversão, regras "
        "comerciais, verificação de evidências e validação **não** mudaram, e a resposta bruta e o `lote_m4.json` "
        "avaliados são os mesmos.")
    add("- A configuração é a lida do `.env` no momento do registro (chave e workspace nunca entram); a resposta "
        "bruta não guarda `max_tokens` nem o esforço usados na chamada original, nem o provedor.\n")

    add("## 4. Critérios de comparação\n")
    cr = r["criterios"]
    add(f"- **Pareamento:** {cr['pareamento']}.")
    add(f"- **Preço esperado na etapa A (M3):** {cr['preco_esperado_etapa_A']}. **Na etapa B (M4):** {cr['preco_esperado_etapa_B']}.")
    add("- **Registro completo (A):** " + ", ".join(a["registro_completo_criterio"]) + ".")
    add("- **Registro completo (B):** " + ", ".join(b["registro_completo_criterio"]) + ".")
    add("- Acurácia por campo é dada sobre os registros pareados e, ao lado, sobre os esperados (ausente conta como erro).")
    add("- **Definições ajustadas depois dos primeiros resultados** (declarado para não parecer que foram prévias):")
    for x in cr["definicoes_ajustadas_depois_dos_primeiros_resultados"]:
        add(f"  - {x}")
    add("")

    add("## 5. Resultados por etapa\n")
    for titulo, m in (("5.1 M3 — dados brutos", a), ("5.2 M4 — reconciliados e validados, antes da revisão humana", b)):
        add(f"### {titulo}\n")
        linhas = [[k, FRAC(v["entre_encontrados"]), FRAC(v["sobre_esperados_ausente_conta_erro"])] for k, v in m["acuracia_por_campo"].items()]
        add(_tabela(["Campo", "Entre pareados", "Sobre esperados (ausente = erro)"], linhas))
        add("")
        add(f"- Ausentes: {[x['id'] for x in m['ausentes']] or 'nenhum'}; extras: {[x['ref'] for x in m['extras']] or 'nenhum'}; "
            f"duplicidades: {[x['id'] for x in m['duplicados']] or 'nenhuma'}; pareados só com tolerância a marca de nota: "
            f"{m['pareados_so_com_tolerancia'] or 'nenhum'}.")
        add(f"- Evidências: {m['evidencias']['observacao']}")
        add("")
        add("**Por página** (digitalizada marcada):\n")
        add(_tabela(["Página", "Digitalizada", "Esperados", "Gerados", "Cobertura", "Preços numéricos", "Registro completo"],
                    [[pg, "sim" if d["digitalizada"] else "não", d["esperados"], d["gerados_na_pagina"], FRAC(d["cobertura"]),
                      FRAC(d["precos_numericos"]), FRAC(d["registro_completo"])] for pg, d in m["por_pagina"].items()]))
        add("")
    add("**Convenção sem preço (M4):** "
        f"{len(b['convencao_origem_sem_preco'])} registros sem preço têm origem nula no pipeline e 'explicito' no gabarito; "
        "estão fora da acurácia de `origem_preco` e listados na análise de erros.\n")

    add("## 6. Comparação M3 × M4\n")
    t = r["comparacao_m3_m4"]
    add(f"- {t['observacao']}")
    add(f"- Se a saída bruta fosse publicada sem a M4, o preço estaria correto contra o preço **reconciliado** em "
        f"{FRAC(t['etapa_A_contra_preco_reconciliado'])} dos preços numéricos (a diferença é o preço corrigido por nota).")
    tr = t["transicoes_por_registro"]
    add(f"- Registros corretos nas duas etapas: {tr['corretos_em_A_e_B']}. Melhoraram de A para B: {tr['melhorou_de_A_para_B'] or 'nenhum'}. "
        f"Pioraram: {tr['piorou_de_A_para_B'] or 'nenhum'}. Divergentes nas duas: {tr['divergentes_nas_duas'] or 'nenhum'}.")
    add("- A M4 **não** mede acurácia melhor por si: ela acrescenta o preço reconciliado, o tipo, a vigência, "
        "alertas, evidência verificada e bloqueios. As diferenças de número entre as colunas vêm também de critérios "
        "diferentes (campos extras na etapa B).\n")
    add(_tabela(["Medida", "M3", "M4"], _metricas_lado_a_lado(a, b)))
    add("")

    add("## 7. Casos críticos\n")
    add(_tabela(["Caso", "Corretos / total"], [[k, FRAC(v)] for k, v in c["resumo"].items()]))
    add("")
    falhas = [(k, x) for k, l in c["casos"].items() for x in l if not x["correto"]]
    if falhas:
        add("**Casos críticos com falha:**\n")
        for k, x in falhas:
            add(f"- `{k}` — {x['id']}: " + json.dumps({kk: vv for kk, vv in x.items() if kk not in ('id',)}, ensure_ascii=False, default=str)[:600])
        add("")
    else:
        add("Nenhum caso crítico falhou nos critérios definidos (que estão no código de `evaluation/casos.py`).\n")
    add("### 7.1 Preço suspeito e bloqueio de publicação\n")
    depois = (blq["depois_politica_m5"] or {}).get("tentativas_sem_fonte", [])
    ids_suspeitos = {t_["id"] for t_ in depois}
    antes = [t_ for t_ in (blq["antes_m4_aprovada"] or {}).get("tentativas_sem_fonte", []) if t_["id"] in ids_suspeitos]
    outras = [t_ for t_ in (blq["antes_m4_aprovada"] or {}).get("tentativas_sem_fonte", []) if t_["id"] not in ids_suspeitos]
    add("Regra pedida: o preço suspeito sem confirmação do fornecedor fica bloqueado para publicação, independentemente "
        "da severidade do alerta.\n")
    add(_tabela(["Código avaliado", "Registro", "Aprovação sem fonte aceita?"],
                [["m4-aprovada (como aprovada)", t_["id"], "SIM (falha de requisito)" if t_["aprovacao_sem_fonte_aceita"] else "não"] for t_ in antes]
                + [["m5-politica-bloqueio-v1", t_["id"], "SIM (falha)" if t_["aprovacao_sem_fonte_aceita"] else "não (recusada)"] for t_ in depois]))
    add("")
    if outras:
        add("- Registro com correção documental (alerta de atenção, fonte = a própria nota do documento) "
            f"{[t_['id'] for t_ in outras]}: pode ser aprovado por pessoa sem fonte adicional, por desenho; não é preço suspeito.")
    add("- As tentativas são **simuladas em memória** com uma pessoa fictícia declarada; nada é gravado e não são "
        "decisões humanas. Os registros pendentes nunca entram na planilha de publicação.")
    add("- Antes da mudança, o registro suspeito (alerta de severidade 'atenção') podia ser aprovado sem fonte: "
        "**era uma falha de requisito do M4**, encontrada nesta avaliação.")
    add("- O bloqueio depende de a heurística gerar o alerta. Um preço errado que a heurística não marca não é bloqueado.\n")

    add("## 8. Matriz de exceções esperadas × detectadas\n")
    add(f"Exceções esperadas: {mat['excecoes_esperadas']}. Com alerta esperado: {mat['excecoes_com_alerta_esperado']}, detectadas: {FRAC(mat['detectadas'])} (as demais exceções não têm alerta esperado no gabarito e são avaliadas só pelo tratamento). Tratadas corretamente: {FRAC(mat['tratadas_corretamente'])}.\n")
    add(_tabela(["Registro", "Pág.", "Exceção", "Alerta esperado (gabarito)", "Alertas emitidos", "Detectada", "Tratamento correto", "Status final"],
                [[x["id"], x["pagina"], x["excecao"], x["alerta_esperado_no_gabarito"] or "—", "; ".join(x["alertas_emitidos"]) or "—",
                  "n/a" if x["detectada"] is None else ("sim" if x["detectada"] else "NÃO"), "sim" if x["tratamento_correto"] else "NÃO", x["status_final"]] for x in mat["linhas"]]))
    add("")
    add(f"Alertas de atenção ou críticos além do esperado: {[(x['id'], x['alerta'], x['severidade']) for x in mat['alertas_de_atencao_ou_critico_alem_do_esperado']] or 'nenhum'}. "
        f"Em registros fora de qualquer exceção esperada: {mat['alertas_adicionais_em_registro_sem_excecao_esperada'] or 'nenhum'}. "
        f"Pendentes fora de qualquer exceção esperada: {mat['pendentes_fora_de_qualquer_excecao_esperada'] or 'nenhum'}.")
    add(f"\n{mat['nota']}\n")

    add("## 9. Análise de erros\n")
    add("Uma linha por divergência. Causas são hipóteses, salvo quando a coluna de confirmação diz o contrário; o impacto "
        "comercial é qualitativo. A planilha `divergencias_m5.xlsx` tem todas as colunas.\n")
    if r["divergencias"]:
        for d in r["divergencias"]:
            add(f"### {d['id']} — {d['campo_avaliado']} ({d['categoria_do_erro']})\n")
            add(_tabela(["Campo", "Conteúdo"], [
                ["Página", d["pagina"]], ["Valor esperado", d["valor_esperado"]], ["Extraído (M3)", d["valor_extraido_M3"]],
                ["Reconciliado (M4)", d["valor_reconciliado_M4"]], ["Conta como erro de dado", d["conta_como_erro_de_dado"]],
                ["Causa provável", d["causa_provavel"]], ["Causa confirmada", d["causa_confirmada"]],
                ["Impacto comercial", d["impacto_comercial"]], ["Estratégia de mitigação", d["estrategia_de_mitigacao"]],
                ["Mitigação implementada", d["mitigacao_implementada"]]]))
            add("")
    else:
        add("Nenhuma divergência encontrada.\n")

    add("## 10. Vigências e condições comerciais\n")
    add(_tabela(["Medida", "Resultado"], [
        ["Início de vigência no registro", FRAC(vig["vigencia_inicio_no_registro"])],
        ["Fim de vigência no registro", FRAC(vig["vigencia_fim_no_registro"])],
        ["Períodos do registro iguais aos esperados", FRAC(vig["periodos_do_registro_iguais_aos_esperados"])],
        ["Períodos especiais esperados encontrados", FRAC(vig["periodos_especiais_esperados"])],
    ]))
    add(f"\n{vig['criterio']}\n")
    add(_tabela(["Grupo", "Itens encontrados"], [[k, FRAC(v)] for k, v in cond["por_grupo"].items()]
                + [["total", FRAC(cond["itens_encontrados"])], ["página correta (verificáveis)", FRAC(cond["pagina_correta_entre_os_verificaveis"])]]))
    add(f"\n{cond['criterio']} Itens não encontrados: {[i['item'] for i in cond['itens'] if not i['encontrado']] or 'nenhum'}.\n")

    add("## 11. Indicadores operacionais (medidos)\n")
    la, cu, rv = ind["latencia"], ind["custo_usd"], ind["revisao"]
    add(_tabela(["Indicador", "Valor"], [
        [f"Latência da extração pela API ({ind['execucao_avaliada']['chamadas_pagas']} chamada(s))", f"{la['extracao_pela_api_s']} s ({la['por_pagina_s']:.1f} s/página)"],
        ["Latência do pós-processamento local da M4", f"{la['pos_processamento_local_m4_s']} s (etapas: {la['etapas_locais_m4_s']})"],
        ["Leitura do PDF local", f"{la['leitura_do_pdf_s']} s"],
        ["Fração da latência na API", f"{la['fracao_da_latencia_na_api'] * 100:.2f}%"],
        ["Tokens (entrada / saída)", f"{ind['tokens']['entrada']} / {ind['tokens']['saida']}"],
        ["Custo por documento (extração)", f"US$ {cu['por_documento_extracao']} (conferido com custos.jsonl: {cu['conferido_com_custos_jsonl']})"],
        ["Custo por registro extraído", f"US$ {cu['por_registro_extraido']}"],
        ["Chamadas adicionais da M4 / custo adicional", "0 / US$ 0"],
        ["Gasto de desenvolvimento fora do documento", f"US$ {cu['gasto_de_desenvolvimento_fora_do_documento']} (teste de compatibilidade); acumulado do projeto US$ {cu['gasto_acumulado_no_projeto']}"],
        ["Registros pendentes", FRAC(rv["registros_pendentes"])],
        ["Registros com alerta de atenção ou crítico (taxa de exceções)", FRAC(rv["registros_com_alerta_de_atencao_ou_critico"])],
        ["Evidências verificadas (todas as evidências)", FRAC(rv["evidencias_verificadas"])],
        ["Registros com evidência de valor verificada", FRAC(rv["registros_com_evidencia_de_valor_verificada"])],
        ["Registros aprovados por pessoa", FRAC(rv["registros_aprovados_por_pessoa"])],
    ]))
    add(f"\n- Latência do pós-processamento da M3: {la['latencia_de_pos_processamento_da_m3']}.")
    add(f"- {ind['execucao_avaliada']['observacao']} {cu['observacao']}")
    add(f"- **Tempo humano:** baseline da empresa {ind['tempo_humano']['baseline_da_empresa']}; revisão humana com o pipeline "
        f"{ind['tempo_humano']['tempo_de_revisao_humana_com_o_pipeline']}. A metodologia de medição está em "
        "`docs/plano_experimentos_m5.md`. Latência da IA não é tempo humano economizado.\n")

    add("## 12. Generalização\n")
    if sinteticos:
        add("Três documentos sintéticos foram **preparados** (dados inventados, gabarito por construção, mesmo formato do "
            "gabarito do case). **Ainda não foram processados pelo modelo** (exige chamada paga; aguarda aprovação). "
            "O que foi medido localmente é só a ingestão: tipo de cada página.\n")
        add(_tabela(["Documento", "Layout", "Páginas", "Combinações esperadas", "Tipo de página (ingestão local)", "Exceções planejadas"],
                    [[d["id"], d["layout"], d["paginas"], d["combinacoes_esperadas"], d["tipos_de_pagina_na_ingestao_local"], ", ".join(d["excecoes_planejadas"]) or "—"]
                     for d in sinteticos["documentos"]]))
        add("\nA estratégia integral × blocos será comparada com o mesmo modelo, contrato e critérios, conforme "
            "`docs/plano_experimentos_m5.md`. Resultado: **não medido**.\n")
    else:
        add("Documentos sintéticos não encontrados.\n")

    add("## 13. Limitações\n")
    for x in (
        "Um único documento de 5 páginas e uma única execução: não há variância medida, nem evidência de generalização.",
        "O gabarito foi anotado com assistência de IA e não teve conferência humana independente confirmada; concordância "
        "não é acurácia certificada, e um viés comum entre anotador e modelo não aparece nestas métricas.",
        "Parte dos critérios foi refinada depois dos primeiros resultados (seção 4); os números dos critérios iniciais "
        "estão no histórico desta sessão, não em arquivo.",
        "Condições comerciais foram checadas por correspondência textual (proxy); não provam interpretação.",
        "A verificação automática de evidência usa só a camada de texto do PDF; a página digitalizada exige conferência visual.",
        f"Neste documento ocorreram {len(a['ausentes'])} ausências, {len(a['extras'])} extras e {len(a['duplicados'])} "
        f"duplicidades (M3), e {sum(1 for d in r['divergencias'] if d['categoria_do_erro'] == 'preco_divergente')} preços "
        "divergentes; 'sem ocorrência' não é prova de robustez. Os testes do avaliador usam saídas sintéticas com "
        "defeitos plantados para mostrar que ele os detecta.",
        "Custo calculado a partir dos tokens informados pelo provedor e de uma tabela de preços do projeto; não foi "
        "conferido na fatura.",
        "Nenhuma revisão humana foi feita: não há medida de tempo de revisão nem de redução do trabalho.",
        "O bloqueio de preço suspeito depende da heurística de preço atípico (configurável); preço errado sem alerta não é bloqueado.",
    ):
        add(f"- {x}")
    add("")
    add("## 14. Recomendações\n")
    for x in (
        "Pedir a conferência humana independente do gabarito (ao menos os registros divergentes e os de exceção) antes de "
        "citar qualquer número como acurácia.",
        "Tratar marca de nota de rodapé (*, †, ¹) como referência à nota e não como parte do nome da opção (regra genérica, "
        "com teste), em nova versão experimental.",
        "Decidir se `vigencia_fim` do registro deve refletir o período vigente; enquanto isso, ler vigência de `periodos`.",
        "Aprovar a chamada paga para os três documentos sintéticos (estimativa no plano de experimentos) e, depois, para a "
        "comparação integral × blocos com 3 repetições.",
        "Medir o tempo humano em simulação controlada antes de afirmar redução de trabalho (metodologia no plano).",
        "Manter 'consistente' ≠ 'aprovado'; a publicação só leva registro aprovado por pessoa.",
    ):
        add(f"- {x}")
    add("")
    return "\n".join(p)


# ------------------------------------------------------------------------- planilha


def _seguro(v: Any) -> Any:
    """Conteúdo vindo do PDF nunca vira fórmula."""
    if isinstance(v, str):
        v = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v)
        if v[:1] in ("=", "+", "-", "@") and v not in ("—",):
            return "'" + v
    return v


def gravar_xlsx(r: dict[str, Any], destino: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Divergencias"
    ws.append(list(COLUNAS))
    for d in r["divergencias"]:
        ws.append([_seguro(d.get(c)) for c in COLUNAS])

    def aba(nome: str, cab: list[str], linhas: list[list[Any]]) -> None:
        w = wb.create_sheet(nome)
        w.append(cab)
        for l in linhas:
            w.append([_seguro(v) for v in l])

    a, b = r["etapa_A_m3_bruta"], r["etapa_B_m4_reconciliada"]
    aba("Comparacao_M3_M4", ["Medida", "M3 (bruta)", "M4 (reconciliada)"], _metricas_lado_a_lado(a, b))
    aba("Matriz_Excecoes",
        ["Registro", "Pagina", "Excecao", "Alerta esperado (gabarito)", "Alerta equivalente do pipeline", "Alertas emitidos", "Detectada", "Tratamento correto", "Status final", "Decisao esperada"],
        [[x["id"], x["pagina"], x["excecao"], ", ".join(x["alerta_esperado_no_gabarito"] or []), ", ".join(x["alerta_equivalente_do_pipeline"] or []),
          "; ".join(x["alertas_emitidos"]), "n/a" if x["detectada"] is None else ("sim" if x["detectada"] else "nao"), "sim" if x["tratamento_correto"] else "nao", x["status_final"], x["decisao_esperada"]]
         for x in r["matriz_de_excecoes"]["linhas"]])
    aba("Casos_Criticos", ["Categoria", "Registro", "Pagina", "Correto", "Detalhes"],
        [[k, x["id"], x["pagina"], "sim" if x["correto"] else "nao",
          json.dumps({kk: vv for kk, vv in x.items() if kk not in ("id", "pagina", "correto")}, ensure_ascii=False, default=str)]
         for k, l in r["casos_criticos"]["casos"].items() for x in l])
    for chave, rotulo in (("etapa_A_m3_bruta", "Por_Pagina_M3"), ("etapa_B_m4_reconciliada", "Por_Pagina_M4")):
        aba(rotulo, ["Pagina", "Digitalizada", "Esperados", "Gerados", "Cobertura", "Precos numericos", "Registro completo"],
            [[pg, "sim" if d["digitalizada"] else "nao", d["esperados"], d["gerados_na_pagina"], FRAC(d["cobertura"]), FRAC(d["precos_numericos"]), FRAC(d["registro_completo"])]
             for pg, d in r[chave]["por_pagina"].items()])
    aba("Condicoes", ["Grupo", "Item", "Esperado", "Encontrado", "Criterio", "Pagina correta"],
        [[i["grupo"], i["item"], str(i["esperado"]), "sim" if i["encontrado"] else "nao", i["criterio"], i["pagina_ok"]] for i in r["condicoes_comerciais"]["itens"]])
    aba("Vigencias", ["Registro", "Tipo", "Inicio", "Fim", "Preco (centavos)", "Encontrado"],
        [[p["id"], p["tipo"], p["inicio"], p["fim"], p["preco_centavos"], "sim" if p["encontrado"] else "nao"] for p in r["vigencias"]["periodos_especiais"]])
    cab = ["id", "pagina", "produto", "tipo_esperado", "impresso_esperado", "reconciliado_esperado", "impresso_M3", "classe_M3", "preco_M4", "tipo_M4", "status_M4", "alertas_M4", "pareamento_M3", "pareamento_M4"]
    aba("Registros", cab, [[x[c] for c in cab] for x in r["_registros"]])
    aba("Leia_Primeiro", ["Aviso"], [[ESTADO_DA_CONFERENCIA], ["Planilha de avaliação: não é planilha de publicação e contém valores do PDF do case."],
                                      ["Causas são hipóteses salvo quando a coluna 'causa_confirmada' diz outra coisa."]])
    for w in wb.worksheets:
        for c in w[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="305496")
        w.freeze_panes = "A2"
        for i, col in enumerate(w.iter_cols(min_row=1, max_row=min(w.max_row, 60)), 1):
            largura = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            w.column_dimensions[get_column_letter(i)].width = min(max(10, largura + 2), 60)
        for linha in w.iter_rows(min_row=2):
            for c in linha:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(destino)
