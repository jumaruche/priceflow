"""Relatório consolidado da M5 (PDF do case + E1 com os três sintéticos), gerado dos resultados.

Nenhum número é digitado: as tabelas vêm dos arquivos de resultados. As frases de interpretação só
afirmam o que os números mostram ou o que foi conferido nas saídas armazenadas.
"""

from __future__ import annotations

import json
from typing import Any

from evaluation import e1
from evaluation.gabarito import ESTADO_DA_CONFERENCIA
from evaluation.registro import RAIZ
from evaluation.relatorio import FRAC, _tabela

V1, V2, V3 = e1.VERSOES["v1"], e1.VERSOES["v2"], e1.VERSOES["v3"]
ORDEM = ("CASE", "S1", "S2", "S3")


def _completo(doc_id: str, dados: dict[str, Any], versao: str) -> dict[str, Any]:
    hash_ = dados["documentos"][doc_id]["hash"]
    caminho = RAIZ / "outputs" / hash_ / "m5" / f"resultados_{versao}_{e1.VERSOES[versao]}.json"
    return json.loads(caminho.read_text(encoding="utf-8"))


def _taxa(t: dict[str, Any] | None) -> str:
    return "n/a" if t is None else FRAC(t)


def _resposta_bruta(doc_id: str, dados: dict[str, Any]) -> dict[str, Any]:
    base = RAIZ / "outputs" / dados["documentos"][doc_id]["hash"] / "m5" / "baseline"
    return json.loads(next(base.glob("extracao_bruta_*.json")).read_text(encoding="utf-8"))


def _linhas_de_metricas(r1: dict[str, Any], r2: dict[str, Any], r3: dict[str, Any]) -> list[list[Any]]:
    a, b1, b2, b3 = r1["A"], r1["B"], r2["B"], r3["B"]
    dg = r1["diagnostico"]

    def lin(nome: str, chave: str) -> list[Any]:
        return [nome, _taxa(a[chave]), _taxa(b1[chave]), _taxa(b2[chave]), _taxa(b3[chave])]

    def par(nome: str, f) -> list[Any]:
        return [nome, f(a), f(b1), f(b2), f(b3)]

    return [
        par("Combinações esperadas / geradas", lambda x: f"{x['esperados']} / {x['gerados']}"),
        lin("Cobertura, correspondência estrita", "cobertura"),
        lin("Cobertura, com normalização tolerante (marca de nota)", "cobertura_tolerando_marca_de_nota"),
        lin("Precisão de identificação, estrita", "precisao_de_identificacao"),
        lin("Precisão de identificação, tolerante", "precisao_tolerando_marca_de_nota"),
        par("Esperados sem par: estrito / tolerante (= em ambos)", lambda x: f"{x['nao_pareados_estrito']} / {x['nao_pareados_tolerante']}"),
        par("Extras / duplicados (critério tolerante)", lambda x: f"{x['extras']} / {x['duplicados']}"),
        lin("Acurácia dos preços numéricos", "acuracia_precos_numericos"),
        lin("Acurácia por registro completo, critério original", "acuracia_registro_completo"),
        lin("Acurácia por registro completo, critério refinado (vigência corrente)", "acuracia_registro_completo_criterio_refinado"),
        lin("Diagnóstico: registro completo refinado sem os campos de fim de vigência", "diagnostico_registro_completo_refinado_sem_fim_de_vigencia"),
        lin("Valores ausentes classificados corretamente", "classificacao_de_valores_ausentes"),
        par("Preço onde se espera nulo / preço zero", lambda x: f"{x['preco_onde_se_espera_nulo']} / {x['precos_zero']}"),
        ["Diagnóstico (opção sem exigir o campo): cobertura / preços",
         f"{_taxa(dg['A']['cobertura_diagnostica'])} / {_taxa(dg['A']['acuracia_precos_numericos'])}",
         f"{_taxa(dg['B']['cobertura_diagnostica'])} / {_taxa(dg['B']['acuracia_precos_numericos'])}",
         "igual à v1 (não depende da versão)", "igual à v1 (não depende da versão)"],
    ]


def _grupo_de_falhas(r: dict[str, Any]) -> list[list[Any]]:
    grupos: dict[tuple[str, str], list[str]] = {}
    for d in r["divergencias_de_dado"]:
        grupos.setdefault((d["categoria_do_erro"], d["campo_avaliado"]), []).append(d["id"])
    linhas = []
    for (cat, campo), ids in sorted(grupos.items(), key=lambda x: -len(x[1])):
        unicos = sorted(set(ids))
        linhas.append([cat, campo, len(ids), ", ".join(unicos[:6]) + (" …" if len(unicos) > 6 else "")])
    return linhas


def _efeito(a: float | None, b: float | None, menor_e_melhor: bool = False) -> str:
    if a is None or b is None:
        return "n/d"
    if a == b:
        return "igual"
    return "melhora" if (b < a) == menor_e_melhor else "REGRESSÃO"


def _tabela_de_efeitos(docs: dict[str, Any]) -> list[list[Any]]:
    """v1, v2 e v3 lado a lado, com o efeito da v3 sobre a v1 (melhora, igual ou regressão)."""
    linhas: list[list[Any]] = []

    def num(t: dict[str, Any] | None) -> float | None:
        return None if t is None or t.get("taxa") is None else t["taxa"]

    for i, d in docs.items():
        r = {v: d["resultados"][v] for v in ("v1", "v2", "v3")}
        itens = [
            ("Cobertura estrita (M4)", lambda x: x["B"]["cobertura"], False),
            ("Preços numéricos (M4)", lambda x: x["B"]["acuracia_precos_numericos"], False),
            ("Registro completo, critério original (M4)", lambda x: x["B"]["acuracia_registro_completo"], False),
            ("Registro completo, critério refinado (M4)", lambda x: x["B"]["acuracia_registro_completo_criterio_refinado"], False),
            ("Exceções detectadas (principal)", lambda x: x["excecoes"]["detectadas"], False),
            ("Exceções tratadas corretamente (principal)", lambda x: x["excecoes"]["tratadas_corretamente"], False),
            ("Registros pendentes (custo de revisão)", lambda x: x["operacional"]["pendentes"], True),
        ]
        for nome, f, menor in itens:
            a, b, c = f(r["v1"]), f(r["v2"]), f(r["v3"])
            linhas.append([i, nome, _taxa(a), _taxa(b), _taxa(c), _efeito(num(a), num(c), menor)])
        fs = [len(x["excecoes"]["falhas_silenciosas"]) for x in r.values()]
        linhas.append([i, "Falhas silenciosas (principal), quantidade", fs[0], fs[1], fs[2], _efeito(fs[0], fs[2], True)])
        dg = [x["diagnostico"].get("matriz_de_excecoes") for x in r.values()]
        if all(dg):
            q = [len(m["falhas_silenciosas"]) for m in dg]
            linhas.append([i, "Falhas silenciosas (diagnóstico), quantidade", q[0], q[1], q[2], _efeito(q[0], q[2], True)])
            linhas.append([i, "Exceções tratadas corretamente (diagnóstico)", _taxa(dg[0]["tratadas_corretamente"]),
                           _taxa(dg[1]["tratadas_corretamente"]), _taxa(dg[2]["tratadas_corretamente"]),
                           _efeito(num(dg[0]["tratadas_corretamente"]), num(dg[2]["tratadas_corretamente"]))])
    return linhas


def _bloco_v3(r1: dict[str, Any], r3: dict[str, Any], add) -> None:
    """Medidas específicas da v3 (vigência da tabela, classificação, pendências, exceções)."""
    v1, v3 = r1["vigencias"], r3["vigencias"]
    cl = r3["classificacao_da_variacao"]
    add("**v3 — medidas específicas** (v1 → v3):\n")
    linhas = [
        ["Fim da vigência da tabela igual ao esperado (registros sem período especial)", "não existia", _taxa(v3.get("vigencia_da_tabela_fim"))],
        ["`vigencia_fim` no registro (campo original)", _taxa(v1["vigencia_fim_no_registro"]), _taxa(v3["vigencia_fim_no_registro"])],
        ["Período em vigor na data de referência: fim (critério refinado)", _taxa(v1["vigencia_corrente_fim"]), _taxa(v3["vigencia_corrente_fim"])],
        ["Registros pendentes (M4)", _taxa(r1["operacional"]["pendentes"]), _taxa(r3["operacional"]["pendentes"])],
        ["Registros pendentes fora de qualquer exceção esperada", len(r1["pendentes_fora_de_excecao"]), len(r3["pendentes_fora_de_excecao"])],
    ]
    if cl.get("disponivel"):
        linhas += [
            ["Registros com tipo de atributo sinalizado como ambíguo", "não existia", _taxa(cl["registros_sinalizados_ambiguos"])],
            ["Opção em campo diferente do gabarito e sinalizada", "não existia", _taxa(cl["campo_diferente_do_gabarito_e_sinalizado"])],
            ["Opção em campo igual ao do gabarito, mas sinalizada (custo de revisão)", "não existia", _taxa(cl["campo_igual_ao_gabarito_mas_sinalizado_ambiguo"])],
        ]
    add(_tabela(["Medida", "v1", "v3"], linhas))
    ex1, ex3 = r1["excecoes"], r3["excecoes"]
    add(f"\n  - Exceções (critério principal): detectadas {_taxa(ex1['detectadas'])} → {_taxa(ex3['detectadas'])}; "
        f"tratadas corretamente {_taxa(ex1['tratadas_corretamente'])} → {_taxa(ex3['tratadas_corretamente'])}; "
        f"falhas silenciosas {ex1['falhas_silenciosas'] or 'nenhuma'} → {ex3['falhas_silenciosas'] or 'nenhuma'}.")
    d1, d3 = r1["diagnostico"].get("matriz_de_excecoes"), r3["diagnostico"].get("matriz_de_excecoes")
    if d1 and d3:
        add(f"  - Com o pareamento diagnóstico: detectadas {_taxa(d1['detectadas'])} → {_taxa(d3['detectadas'])}; "
            f"tratadas corretamente {_taxa(d1['tratadas_corretamente'])} → {_taxa(d3['tratadas_corretamente'])}; "
            f"falhas silenciosas {d1['falhas_silenciosas'] or 'nenhuma'} → {d3['falhas_silenciosas'] or 'nenhuma'}.")
    add("")


def _secao_documento(doc_id: str, dados: dict[str, Any], add) -> None:
    doc = dados["documentos"][doc_id]
    r1, r2, r3 = doc["resultados"]["v1"], doc["resultados"]["v2"], doc["resultados"]["v3"]
    c1 = _completo(doc_id, dados, "v1")
    nome = "CASE" if doc_id == "CASE" else doc_id
    add(f"### 4.{ORDEM.index(doc_id) + 1} {nome} — {doc['formato']}\n")
    if doc.get("descricao"):
        add(f"Layout: {doc['descricao']} Exceções planejadas: {', '.join(doc['excecoes_planejadas'])}.\n")
    add("**Cobertura, precisão, preços e registro completo** (colunas: M3 bruta; M4 v1 = primeira execução; "
        "M4 v2 = mesma resposta, normalização semântica; M4 v3 = mesma resposta, reconciliação semântica):\n")
    add(_tabela(["Medida", "M3 (A)", "M4 v1 (B)", "M4 v2 (B)", "M4 v3 (B)"], _linhas_de_metricas(r1, r2, r3)))
    add("")
    dg = r1["diagnostico"]
    if dg["aplicavel"]:
        so = dg["registros_pareados_so_na_passagem_diagnostica"]
        add(f"**Pareamento diagnóstico (aplicável neste documento):** {len(so['A'])} registros da M3 e {len(so['B'])} da M4 só se "
            "pareiam se a opção for aceita em outro campo (acabamento × grade/tecido). Nos critérios principais (estrito e tolerante) "
            "eles contam como ausentes e extras. Com o diagnóstico, na M4: "
            f"cobertura {_taxa(dg['B']['cobertura_diagnostica'])}, preços {_taxa(dg['B']['acuracia_precos_numericos'])}, "
            f"registro completo exceto acabamento e grade {_taxa(dg['B']['acuracia_registro_completo_exceto_acabamento_e_grade'])}. "
            "Este diagnóstico foi criado depois de ver o resultado e não substitui os números principais.\n")
    ex = r1["excecoes"]
    add("**Exceções** (critério principal, v1): "
        f"esperadas {ex['excecoes_esperadas']}; com alerta equivalente esperado {ex['excecoes_com_alerta_esperado']}, detectadas {_taxa(ex['detectadas'])}; "
        f"com alerta de atenção/crítico no registro {_taxa(ex['sinalizadas_para_revisao'])}; tratadas corretamente {_taxa(ex['tratadas_corretamente'])}; "
        f"falhas silenciosas (tratamento errado sem alerta de atenção/crítico): {ex['falhas_silenciosas'] or 'nenhuma'}.")
    if dg["aplicavel"] and dg.get("matriz_de_excecoes"):
        m = dg["matriz_de_excecoes"]
        add(f"  - Com o pareamento diagnóstico: detectadas {_taxa(m['detectadas'])}, com alerta de atenção/crítico {_taxa(m['sinalizadas_para_revisao'])}, "
            f"tratadas corretamente {_taxa(m['tratadas_corretamente'])}, falhas silenciosas {m['falhas_silenciosas'] or 'nenhuma'}.")
    add(f"  - Alertas de atenção/crítico além do esperado: {[(x['id'], x['alerta'], x['severidade']) for x in r1['alertas_alem_do_esperado']] or 'nenhum'}.")
    add("  - Casos críticos (corretos/total): " + "; ".join(f"{k} {_taxa(v)}" for k, v in r1["casos_criticos"].items()) + ".")
    if dg["aplicavel"] and dg.get("casos_criticos"):
        add("  - Casos críticos com o pareamento diagnóstico: " + "; ".join(f"{k} {_taxa(v)}" for k, v in dg["casos_criticos"].items()) + ".")
    linhas = c1["matriz_de_excecoes"]["linhas"]
    if linhas:
        add("")
        add(_tabela(["Registro", "Exceção", "Alerta esperado", "Alertas emitidos", "Detectada", "Com alerta de atenção/crítico", "Tratamento correto", "Status final"],
                    [[x["id"], x["excecao"], x["alerta_esperado_no_gabarito"] or "—", "; ".join(x["alertas_emitidos"]) or "—",
                      "n/a" if x["detectada"] is None else ("sim" if x["detectada"] else "NÃO"), "sim" if x["sinalizada_para_revisao"] else "não",
                      "sim" if x["tratamento_correto"] else "NÃO", x["status_final"]] for x in linhas]))
    add("")
    o = r1["operacional"]
    add("**Latência e custo** (medidos; execução única, sem repetição):\n")
    add(_tabela(["Indicador", "Valor"], [
        ["Chamadas pagas", o["chamadas"]],
        ["Latência da extração pela API", f"{o['api_s']} s ({o['por_pagina_s']:.1f} s/página)"],
        ["Pós-processamento local (M4)", f"{o['local_s']} s"],
        ["Tokens entrada / saída", f"{o['tokens_entrada']} / {o['tokens_saida']}"],
        ["Custo do documento (extração)", f"US$ {o['custo_usd']} (conferido com custos.jsonl: US$ {o['custo_conferido_usd']})"],
        ["Custo por registro extraído", f"US$ {o['custo_por_registro_usd']}"],
    ]))
    add("")
    add("**Evidências** (preços numéricos extraídos):\n")
    ev_a, ev_b = r1["A"]["evidencias"], r1["B"]["evidencias"]
    add(_tabela(["Medida", "M3", "M4"], [
        ["Sem nenhuma evidência", _taxa(ev_a["sem_nenhuma_evidencia"]), _taxa(ev_b["sem_nenhuma_evidencia"])],
        ["Só indicada pela IA", _taxa(ev_a["apenas_indicada_pela_ia"]), _taxa(ev_b["apenas_indicada_pela_ia"])],
        ["Verificada automaticamente (camada de texto)", _taxa(ev_a["verificada_automaticamente"]), _taxa(ev_b["verificada_automaticamente"])],
        ["Conferência visual necessária", _taxa(ev_a["conferencia_visual_necessaria"]), _taxa(ev_b["conferencia_visual_necessaria"])],
        ["Evidência cita a página esperada", _taxa(ev_a["evidencia_cita_a_pagina_esperada"]), _taxa(ev_b["evidencia_cita_a_pagina_esperada"])],
        ["Registros pendentes (M4)", "", _taxa(o["pendentes"])],
        ["Registros com alerta de atenção/crítico (M4)", "", _taxa(o["com_alerta_relevante"])],
    ]))
    add("")
    add("**Falhas encontradas** (divergências de dado, critério principal, v1, agrupadas):\n")
    falhas = _grupo_de_falhas(r1)
    add(_tabela(["Categoria", "Campo", "Ocorrências", "Registros"], falhas) if falhas else "Nenhuma divergência de dado.")
    add("")
    if r2["divergencias_de_dado"] != r1["divergencias_de_dado"]:
        add("Na v2 (mesma resposta, normalização semântica) as divergências de dado são as abaixo. Atenção: a categoria "
            "`marca_de_nota_no_texto` continua listada porque a etapa A (M3, transcrição literal do modelo) **não muda** e ainda "
            "traz a marca ('Freijó*'); o que muda é o valor reconciliado da M4 (coluna `valor_reconciliado_M4` sem a marca), "
            "como mostram as métricas da etapa B acima.\n")
        falhas2 = _grupo_de_falhas(r2)
        add(_tabela(["Categoria", "Campo", "Ocorrências", "Registros"], falhas2) if falhas2 else "Nenhuma divergência de dado.")
        add("")
    if r3["divergencias_de_dado"] != r2["divergencias_de_dado"]:
        add("Na v3 (mesma resposta, reconciliação semântica) as divergências de dado são:\n")
        falhas3 = _grupo_de_falhas(r3)
        add(_tabela(["Categoria", "Campo", "Ocorrências", "Registros"], falhas3) if falhas3 else "Nenhuma divergência de dado.")
        add("")
    _bloco_v3(r1, r3, add)


def gerar(dados: dict[str, Any], etapa: dict[str, Any]) -> str:
    p: list[str] = []
    add = p.append
    docs = dados["documentos"]
    t1, t2, t3 = dados["totais"]["v1"], dados["totais"]["v2"], dados["totais"]["v3"]
    sint = ("S1", "S2", "S3")
    custo_e1 = sum(float(docs[i]["resultados"]["v1"]["operacional"]["custo_usd"]) for i in sint)
    api_e1 = sum(docs[i]["resultados"]["v1"]["operacional"]["api_s"] for i in sint)
    rb = {i: docs[i]["resultados"]["v1"]["B"] for i in docs}

    add("# Relatório de avaliação — M5 (consolidado: PDF do case + experimento E1 + versões v2 e v3)\n")
    add("Escrito para: avaliadores técnicos e de negócio do case PriceFlow (leitores com acesso ao PDF e aos gabaritos).\n")
    add("> **Este relatório contém valores e códigos do PDF do case.** Não publicar em repositório público sem autorização "
        "(o arquivo está no `.gitignore`). O relatório anterior, só do PDF original e anterior ao E1, está preservado em "
        "`docs/relatorio_avaliacao_m5_case_v1.md`.\n")

    add("> **Nenhum dos quatro documentos (PDF do case, S1, S2, S3) é mais amostra cega.** Os resultados do case e do E1 foram vistos "
        "antes de desenhar a v2 e a v3. A melhora da v3 neles **não é prova de generalização**: mede se o ajuste resolveu o problema "
        "observado, não se resolveria o de um documento novo. Só um documento novo, nunca visto, e uma nova execução podem medir isso.\n")
    add("## 1. Estado dos gabaritos (leia antes dos números)\n")
    add(f"- **Case:** {ESTADO_DA_CONFERENCIA}")
    add("- **Sintéticos (S1–S3):** os gabaritos foram escritos por construção, por quem também preparou o avaliador "
        "(assistente de IA), a partir da definição dos documentos; **nenhuma pessoa os conferiu**. Não são referência independente. "
        "Em S1 há uma escolha de classificação (a opção 'Carvalho/Nogueira/Laca branca' como acabamento) que o próprio PDF não rotula: ver seção 9.")
    add("- **Não há conferência humana independente de nenhum dos gabaritos.** Os números abaixo medem concordância com "
        "esses gabaritos, não acurácia certificada.\n")

    add("## 2. Resumo\n")
    add("**Execução do E1:** três documentos sintéticos (S1 tabela textual, S2 blocos em duas colunas, S3 digitalizado), uma chamada "
        f"por documento (3 chamadas), mesmo pipeline, modelo, instruções, contrato e configuração do experimento do case. Latência somada da API "
        f"{api_e1:.2f} s; custo US$ {custo_e1:.6f} (teto autorizado da etapa: US$ {etapa['teto_da_etapa_usd']}). Nenhuma chamada falhou; "
        "nenhuma foi repetida; os resultados da primeira execução de cada documento foram preservados.\n")
    linhas = []
    for i, d in docs.items():
        r = d["resultados"]["v1"]
        b = r["B"]
        linhas.append([i, d["formato"], b["esperados"], _taxa(b["cobertura"]), _taxa(b["cobertura_tolerando_marca_de_nota"]),
                       _taxa(b["precisao_de_identificacao"]), _taxa(b["acuracia_precos_numericos"]), _taxa(b["acuracia_registro_completo"]),
                       _taxa(r["diagnostico"]["B"]["cobertura_diagnostica"])])
    add("**M4 (reconciliada), v1 (primeira execução), critério principal:**\n")
    add(_tabela(["Doc", "Formato", "Esperados", "Cobertura estrita", "Cobertura tolerante", "Precisão estrita", "Preços", "Registro completo", "Cobertura diagnóstica (opção sem campo)"], linhas))
    add("")
    add("**Consolidado (soma de numeradores e denominadores; não é média de taxas):**\n")

    def lin_total(nome: str, etapa_: str, bloco: dict[str, Any]) -> list[Any]:
        return [nome, etapa_, bloco["esperados"], _taxa(bloco["cobertura"]), _taxa(bloco["cobertura_tolerando_marca_de_nota"]),
                _taxa(bloco["acuracia_precos_numericos"]), _taxa(bloco["acuracia_registro_completo"]),
                _taxa(bloco["acuracia_registro_completo_criterio_refinado"])]

    add(_tabela(["Conjunto", "Etapa", "Esperados", "Cobertura estrita", "Cobertura tolerante", "Preços", "Registro completo (orig.)", "Registro completo (refinado)"], [
        lin_total("Sintéticos (S1+S2+S3)", "M3", t1["sinteticos"]["A"]),
        lin_total("Sintéticos (S1+S2+S3)", "M4 v1", t1["sinteticos"]["B"]),
        lin_total("Sintéticos (S1+S2+S3)", "M4 v2", t2["sinteticos"]["B"]),
        lin_total("Sintéticos (S1+S2+S3)", "M4 v3", t3["sinteticos"]["B"]),
        lin_total("Case + sintéticos", "M3", t1["todos"]["A"]),
        lin_total("Case + sintéticos", "M4 v1", t1["todos"]["B"]),
        lin_total("Case + sintéticos", "M4 v2", t2["todos"]["B"]),
        lin_total("Case + sintéticos", "M4 v3", t3["todos"]["B"]),
    ]))
    add("")
    add("**Leitura honesta dos números:**\n")
    add("- O desempenho **não é uniforme entre formatos**. A identificação por chave exata na M4 foi "
        f"{_taxa(rb['CASE']['cobertura'])} no case, {_taxa(rb['S1']['cobertura'])} em S1, {_taxa(rb['S2']['cobertura'])} em S2 e {_taxa(rb['S3']['cobertura'])} em S3.")
    add("- **S1 falha por completo na identificação estrita** (nenhum registro pareado) porque o modelo classificou como `grade_tecido` as opções "
        "que o gabarito classifica como `acabamento`; o PDF não rotula as colunas (elas se chamam só 'Carvalho', 'Nogueira', 'Laca branca'). "
        "A leitura das combinações e dos preços foi quase toda correta (ver diagnóstico), mas o resultado estrito é o que vale como medida de "
        "identificação, e é negativo.")
    add("- **(v1) S2 e S3 tinham 0 registros completos na M4** nos dois critérios, por um único motivo: o fim da vigência da tabela "
        "('Tabela válida de … a …') não é guardado pelo pipeline. É uma lacuna do pipeline, não de leitura (o modelo transcreveu as duas datas). "
        "Sem esse campo, S2 e S3 têm "
        f"{_taxa(rb['S2']['diagnostico_registro_completo_refinado_sem_fim_de_vigencia'])} e {_taxa(rb['S3']['diagnostico_registro_completo_refinado_sem_fim_de_vigencia'])} registros completos (diagnóstico).")
    add("- A normalização v2 (seção 6) e a reconciliação v3 (seção 6.1) foram desenhadas **depois** de ver os resultados do case e do E1: os números v2 e v3 "
        "não são prova cega de generalização.")
    add("- **v3** (mesma resposta bruta, sem nova chamada): registro completo (critério original) em S2 "
        f"{_taxa(docs['S2']['resultados']['v1']['B']['acuracia_registro_completo'])} → {_taxa(docs['S2']['resultados']['v3']['B']['acuracia_registro_completo'])} e em S3 "
        f"{_taxa(docs['S3']['resultados']['v1']['B']['acuracia_registro_completo'])} → {_taxa(docs['S3']['resultados']['v3']['B']['acuracia_registro_completo'])} "
        "(fim da vigência da tabela preservado). **Custo da v3:** registros pendentes no case "
        f"{_taxa(docs['CASE']['resultados']['v1']['operacional']['pendentes'])} → {_taxa(docs['CASE']['resultados']['v3']['operacional']['pendentes'])}, "
        f"em S1 {_taxa(docs['S1']['resultados']['v1']['operacional']['pendentes'])} → {_taxa(docs['S1']['resultados']['v3']['operacional']['pendentes'])}, "
        f"em S2 {_taxa(docs['S2']['resultados']['v1']['operacional']['pendentes'])} → {_taxa(docs['S2']['resultados']['v3']['operacional']['pendentes'])}: "
        "quando o documento não rotula o tipo de um atributo, o registro vai para a pessoa em vez de ser classificado por palpite.")
    add("- Falha silenciosa (tratamento errado sem alerta de atenção/crítico) no critério principal: "
        + "; ".join(f"{i}: {d['resultados']['v1']['excecoes']['falhas_silenciosas'] or 'nenhuma'}" for i, d in docs.items())
        + ". Em S1 o critério principal não pareia nada; com o diagnóstico, as falhas silenciosas são: "
        f"{docs['S1']['resultados']['v1']['diagnostico']['matriz_de_excecoes']['falhas_silenciosas'] if docs['S1']['resultados']['v1']['diagnostico'].get('matriz_de_excecoes') else 'n/a'}.\n")

    add("## 3. Preservação e versões experimentais\n")
    add(_tabela(["Rótulo", "Quando / por quê", "O que mudou", "Documentos"], [
        ["m4-aprovada", "Antes de consultar o gabarito do case (início da M5)", "Código da M4 aprovada", "case"],
        [V1, "M5, depois de consultar o gabarito do case", "`schemas.py` e `review.py`: preço suspeito só é aprovado com a fonte", "case; também é o código que rodou os sintéticos no E1"],
        ["e1-primeira-execucao", "Registrado depois da chamada e **antes** de qualquer consulta ao gabarito dos sintéticos", f"Nada: mesmo código, prompt, modelo e configuração do {V1}", "S1, S2, S3"],
        [V2, "Depois de consultar o gabarito do case e ver os resultados do E1", "Separação de marcas de nota dos atributos; vigência do preço × vigência da variação (campos novos): `normalization.py`, `schemas.py`, `reconciliation.py`, `commercial.py`, `export.py`", "case, S1, S2, S3 (reprocessamento local da mesma resposta bruta)"],
        [V3, "Depois de consultar os gabaritos e ver o E1 e a v2 (autorização do usuário: rodada de ~60 min, sem chamada paga)", "Vigência da tabela com fim e precedência; tipo semântico dos atributos da variação com ambiguidade para revisão; verificação complementar de preço com pouca/nenhuma referência; promoção só com uma variação identificada: `normalization.py`, `variacoes.py` (novo), `schemas.py`, `reconciliation.py`, `commercial.py`, `validation.py`, `export.py`", "case, S1, S2, S3 (reprocessamento local da mesma resposta bruta)"],
    ]))
    add("")
    add("- Saídas da primeira execução de cada documento: `outputs/<hash>/m5/baseline/` (cópias somente leitura com hash). Os arquivos "
        "da v2 e da v3 ficam em `outputs/<hash>/m5/versoes/<rótulo>/` e não substituem nada da v1; `outputs/<hash>/m4/` e a resposta bruta não foram reescritos.")
    add("- O pipeline de extração não lê os gabaritos (teste de guardrail); eles nunca entraram no contexto do modelo. Prompt e contrato do modelo "
        "são os mesmos nas duas versões (hashes idênticos nos arquivos `experimento_*.json`).")
    add(f"- **Teto do E1:** US$ {etapa['teto_da_etapa_usd']} (gasto real US$ {custo_e1:.6f}). O pipeline recusa chamada cujo pior caso "
        "(saída no teto de 48.000 tokens) passa do teto global de US$ 0,90 (inalterado). O limite de US$ 0,50 da etapa foi aplicado ao gasto **real**, "
        "conferido entre as chamadas: o pior caso de uma única chamada (~US$ 0,49) já ocupa quase todo o limite, então ele não pode ser usado como "
        "barreira por chamada sem reduzir `max_tokens`, o que mudaria a configuração do experimento. Isso é uma limitação do controle, e não houve estouro.")
    add("")

    add("## 4. Resultados por documento\n")
    for i in ORDEM:
        _secao_documento(i, dados, add)

    add("## 5. Diferenças entre formatos\n")
    rows = []
    for i, d in docs.items():
        r = d["resultados"]["v1"]
        o = r["operacional"]
        rows.append([i, d["formato"], f"{o['api_s']} s", f"US$ {o['custo_usd']}", f"US$ {o['custo_por_registro_usd']}",
                     _taxa(o["pendentes"]), _taxa(o["valor_verificado"]), _taxa(r["B"]["evidencias"]["conferencia_visual_necessaria"])])
    add(_tabela(["Doc", "Formato", "Latência API", "Custo", "Custo/registro", "Pendentes", "Registros com valor verificado", "Preços só com conferência visual"], rows))
    add("")
    add("- O custo por registro foi maior nos sintéticos do que no case; há uma amostra por documento, então isso não é propriedade do formato.")
    add(f"- S3 (digitalizado): leitura visual correta nos critérios principais ({_taxa(rb['S3']['cobertura'])} combinações, {_taxa(rb['S3']['acuracia_precos_numericos'])} preços, "
        "incluindo traço e 'consulte'). Nenhum valor tem evidência verificada pela camada de texto: a página inteira exige conferência visual.")
    add("- S1 e S2 (textuais): parte dos valores tem evidência verificada automaticamente (tabela acima).")
    add("- Com um documento por formato e uma execução, **não há variância medida**: diferenças entre S1, S2 e S3 podem vir do layout, do conteúdo ou do acaso da geração.\n")

    add("## 6. Normalização semântica (nova versão experimental v2)\n")
    add(f"`{V2}` foi criada depois de consultar o gabarito do case e de ver o E1. Mudanças (código, com testes):\n")
    add("- **Marcas de nota** (`*`, `†`, `‡`, `¹²³`) coladas ao fim de produto, configuração, acabamento ou grade/tecido saem do atributo normalizado. "
        "O texto impresso é preservado em `marcas_de_nota` (atributo, texto impresso, marca e, só se houver uma única nota da mesma página que começa pela marca, o id da condição). "
        "A ligação com a nota não é adivinhada.")
    add("- **Vigências**, três significados: `vigencia_inicio`/`vigencia_fim` (campo original: intervalo coberto pelos períodos; significado **mantido**); "
        "`vigencia_do_preco_*` (período do preço em vigor na data de referência, sem o corte da descontinuação); `vigencia_da_variacao_*` "
        "(início da tabela; fim só quando uma nota de descontinuação o informa). Períodos e aplicabilidade por data não mudaram.")
    add("- O gabarito grava um único fim por registro. O avaliador (critério refinado) o lê como o fim do **período em vigor**: a promoção no registro com promoção "
        "e a data de descontinuação no registro que sai de linha. Essa leitura foi definida depois do primeiro resultado do case (seção 7.3).\n")
    linhas = []
    for i, d in docs.items():
        r1, r2 = d["resultados"]["v1"]["B"], d["resultados"]["v2"]["B"]
        linhas.append([i, f"{_taxa(r1['cobertura'])} → {_taxa(r2['cobertura'])}", f"{_taxa(r1['precisao_de_identificacao'])} → {_taxa(r2['precisao_de_identificacao'])}",
                       f"{_taxa(r1['acuracia_registro_completo'])} → {_taxa(r2['acuracia_registro_completo'])}",
                       f"{_taxa(r1['acuracia_registro_completo_criterio_refinado'])} → {_taxa(r2['acuracia_registro_completo_criterio_refinado'])}",
                       f"{r1['nao_pareados_estrito']} → {r2['nao_pareados_estrito']}"])
    add("**M4: v1 → v2 (mesma resposta bruta):**\n")
    add(_tabela(["Doc", "Cobertura estrita", "Precisão estrita", "Registro completo (original)", "Registro completo (refinado)", "Sem par no critério estrito"], linhas))
    add("")
    add("- A etapa A (M3, resposta bruta) **não muda**: é a transcrição literal do modelo e preserva a marca ('Freijó*', 'Pátina cinza*').")
    add("- Efeito conferido: o acabamento deixa de carregar o asterisco (no case e em S2) e a cobertura estrita da M4 passa a coincidir com a tolerante nesses dois documentos.")
    add("- O que a v2 **não** resolve: S1 (classificação da opção em `grade_tecido`), o fim da vigência da tabela (S2, S3), a promoção divergente do impresso (S1, S2) e a anomalia sem comparáveis suficientes (S1).")
    add("- Nada foi ajustado para S1–S3: as lacunas ficam como resultados negativos e candidatas a novas versões experimentais (seção 11).\n")

    add(f"### 6.1 Reconciliação semântica (nova versão experimental v3)\n")
    add(f"`{V3}` foi autorizada depois dos resultados do E1 e reprocessa **localmente** a mesma resposta bruta (nenhuma chamada paga). "
        "Os registros da v3 de uma tentativa anterior feita no mesmo dia, antes de congelar o código, foram apagados e refeitos "
        "(o registro do experimento grava o hash do código; nenhum resultado dessa tentativa foi usado).\n")
    add("**Regras da v3** (todas com testes; nenhuma usa produto, código ou valor do case ou dos sintéticos):\n")
    for x in (
        "**Vigência da tabela:** o cabeçalho passa a guardar início **e fim** (`DocumentoMeta.vigencia_fim`; nos registros, `vigencia_da_tabela_inicio/fim`). "
        "O texto de vigência é lido sem adivinhar: data com papel desconhecido gera o alerta de documento `VIGENCIA_DA_TABELA_AMBIGUA` e o fim não é inferido; "
        "uma nota de vigência só completa ou confirma (divergência gera `VIGENCIA_DIVERGENTE`). Antes, 'válida até X' era lido como início.",
        "**Cinco vigências distintas:** da tabela, do preço (`vigencia_do_preco_*`), da promoção (`vigencia_da_promocao_*`), da variação (`vigencia_da_variacao_*`, até o último dia de venda) e a "
        "**data de descontinuação** da nota (`data_de_descontinuacao`). Os campos originais `vigencia_inicio`/`vigencia_fim` mantêm o significado (intervalo dos períodos); "
        "como o fim da tabela agora encurta o último período, `vigencia_fim` passa a refletir o fim da tabela nos registros que antes ficavam sem fim.",
        "**Precedência** (registrada em `PRECEDENCIA_DE_VIGENCIA`, na aba Resumo da planilha e em `docs/arquitetura.md`): tabela, depois variação, depois promoção dentro desses limites, "
        "e o período resultante decide o preço; o fim da tabela e o da variação só encurtam, nunca estendem; sem data documentada não há limite inventado.",
        "**Publicável só se todas as condições valem** (`impedimentos_de_vigencia`): a planilha de publicação recusa data depois do fim da tabela e lista, por registro, "
        "qual condição falhou (antes/depois da tabela, variação descontinuada, nenhum período de preço).",
        "**Tipo semântico dos atributos** (`variacoes.py`, campo `classificacao_da_variacao`): para `acabamento` e `grade_tecido` verifica se o texto das páginas do registro traz um rótulo "
        "que nomeia o tipo (acabamento, tecido/grade/revestimento, cor). Sem rótulo, ou com rótulo de outro tipo, o registro recebe `CLASSIFICACAO_DE_VARIACAO_AMBIGUA` (atenção, vai à revisão) "
        "e **o valor é preservado no campo original**, sem reclassificar. Página sem camada de texto: o tipo declarado fica registrado como não verificável (a conferência visual já é exigida). "
        "`configuracao` e `medidas_cm` não são conferidos por rótulo (texto livre; rótulos como 'modelo' aparecem em nomes de empresa) — limitação declarada.",
        "**Anomalia de preço com pouca referência:** com exatamente 1 preço comparável, razão ≥ ao limite já configurado (`razao_atipica`, sem valor novo) gera "
        "`PRECO_ATIPICO_POUCA_REFERENCIA` (atenção; exige fonte para aprovar, como `PRECO_ATIPICO`); sem nenhum comparável, `SEM_REFERENCIA_PARA_VALIDAR_PRECO` (informativo) registra que a verificação "
        "não pôde ser feita. Com uma só referência o alerta aparece nos **dois** preços do par: a comparação não diz qual deles está errado.",
        "**Promoção conservadora:** só é aplicada com produto, variação, valor e período identificados. Se a nota serviria a mais de um registro, nenhuma é aplicada (`PROMOCAO_MULTIPLOS_REGISTROS`, crítico). "
        "Promoção divergente do impresso continua não aplicada e pendente.",
    ):
        add(f"- {x}")
    add("")
    add("**Comparação v1, v2 e v3 (M4; efeito da v3 sobre a v1):**\n")
    add(_tabela(["Doc", "Medida", "v1", "v2", "v3", "Efeito da v3"], _tabela_de_efeitos(docs)))
    add("")
    add("- 'REGRESSÃO' marca o que piorou; 'Registros pendentes' é custo de revisão (menos é melhor), e o aumento é consequência direta de sinalizar atributos sem rótulo no documento.")
    add("- O gabarito não foi usado para decidir a classificação: a v3 **não** passa a acertar S1 (opção continua em `grade_tecido`); ela passa a **sinalizar** os 15 registros para a pessoa decidir.")
    add("- O caso `anomalia_de_preco` de S1 só é atendido no pareamento diagnóstico (a identificação estrita de S1 continua 0/15).")
    add("- Nos documentos em que o rótulo falta no texto (case: acabamentos listados com pontilhado; S1; S2) a sinalização aumenta o trabalho humano: é o preço de não classificar por palpite. Não foi medido o tempo extra.\n")

    add("## 7. Revisão metodológica\n")
    add("### 7.1 Correspondência estrita × tolerante\n")
    add("- **Estrita:** chave (código, acabamento, grade/tecido) normalizada (caixa, espaços, '×' = 'x'); o texto tem de ser igual.")
    add("- **Tolerante:** segunda passagem, só para o que sobrou, que ignora marca de nota no fim do texto (`*†‡¹²³`).")
    add("- **Diagnóstico (nova, pós-resultado):** terceira passagem que pareia por código + texto da opção, sem exigir o campo; separa "
        "'a combinação foi lida' de 'a opção foi classificada no campo certo'. Não entra na cobertura nem na precisão principais.")
    add("- Cobertura = pareados / esperados; precisão de identificação = pareados / gerados, em cada critério. Contagem igual à esperada não é usada como prova.\n")
    linhas = []
    for i, d in docs.items():
        for v in ("v1", "v2", "v3"):
            b = d["resultados"][v]["B"]
            linhas.append([i, v, b["ids_nao_pareados_estrito"] or "nenhum", b["ids_nao_pareados_em_ambos"] or "nenhum"])
    add("**Registros esperados sem par (M4):**\n")
    add(_tabela(["Doc", "Versão", "Sem par no critério estrito", "Sem par também no tolerante (= em ambos)"], linhas))
    add("")
    add("### 7.2 Métrica de continuidade entre páginas\n")
    add("Definição (derivada da estrutura do gabarito, sem códigos escritos no avaliador): um registro entra se o nome do produto depende do contexto. "
        "Cada registro conta uma vez, em um de dois motivos: **entre páginas** (o produto aparece em mais de uma página e o registro está numa página posterior à "
        "primeira em que ele aparece) ou **na página** (o código não é o primeiro do seu produto, então o nome costuma estar só na primeira linha). "
        "Está correto quando o campo `produto` é igual ao esperado **nas duas etapas** (M3 e M4); registro ausente conta como erro. "
        "O denominador é o número de registros nessas situações, não o de registros do documento. A métrica mede só o nome do produto, não o preço, o código nem a página.\n")
    linhas = []
    for i, d in docs.items():
        cc = d["resultados"]["v1"]["casos_criticos"]
        linhas.append([i, _taxa(cc.get("continuidade_de_produto")), _taxa(cc.get("continuidade_entre_paginas")), _taxa(cc.get("continuidade_na_pagina")),
                       d["resultados"]["v1"]["B"]["esperados"]])
    add(_tabela(["Doc", "Continuidade (total)", "Entre páginas", "Na página", "Registros do documento"], linhas))
    add("")
    dg_s1 = docs["S1"]["resultados"]["v1"]["diagnostico"].get("casos_criticos") or {}
    add("O '45/45' do relatório anterior é o total do case acima, agora dividido em entre páginas e na página. Em S1 a métrica fica 0/6 no critério principal porque os registros "
        f"não são pareados (não é erro de nome do produto: com o pareamento diagnóstico o resultado é {_taxa(dg_s1.get('continuidade_de_produto'))}). "
        "O pipeline também declara a herança (`PRODUTO_HERDADO`); a taxa de acerto não mede se a herança foi feita pelo motivo certo.\n")
    add("### 7.3 Critérios refinados depois da primeira avaliação (declaração)\n")
    for x in (
        "Chave de pareamento inclui acabamento e grade (a primeira versão usava só a opção e colidia). [M5, antes do E1]",
        "Pareamento tolerante a marca de nota, com métricas estritas e tolerantes lado a lado. [M5, antes do E1]",
        "Origem do preço fora do cálculo nos registros sem preço (convenção null × 'explicito'). [M5, antes do E1]",
        "Vigência do registro: além do campo original (`vigencia_fim`), o critério refinado compara o período em vigor na data de referência, "
        "porque o gabarito grava esse período. Os dois números aparecem; o original continua reportado. [depois do E1]",
        "Pareamento diagnóstico por código + texto da opção; continuidade dividida em entre páginas × na página; falha silenciosa e alerta de atenção/crítico por exceção. [depois do E1]",
        "Interpretação do fim único do gabarito como fim do preço (promoção) ou da variação (descontinuação), usada só para avaliar os campos novos da v2. [depois do E1]",
        "Vigência da tabela: comparada com o fim do gabarito nos registros sem período especial nem descontinuação (onde o gabarito grava o fim da tabela, ou nulo). [v3, depois do E1]",
        "Exceção 'sinalizada para revisão' e 'falha silenciosa': os alertas `CLASSIFICACAO_DE_VARIACAO_AMBIGUA` e `SEM_REFERENCIA_PARA_VALIDAR_PRECO` não contam, porque valem para o registro todo e inflariam a métrica. [v3]",
        "`PRECO_ATIPICO_POUCA_REFERENCIA` é aceito como detecção equivalente a `PRECO_ATIPICO` no caso de anomalia de preço. [v3]",
        "Classificação do tipo de atributo: métrica nova (opção em campo diferente do gabarito e sinalizada; campo igual e sinalizado = custo de revisão). [v3]",
    ):
        add(f"- {x}")
    add("")

    add("## 8. Casos críticos\n")
    cats: list[str] = []
    for d in docs.values():
        for k in d["resultados"]["v1"]["casos_criticos"]:
            if k not in cats:
                cats.append(k)
    linhas = [[k] + [_taxa(d["resultados"]["v1"]["casos_criticos"].get(k)) if k in d["resultados"]["v1"]["casos_criticos"] else "—" for d in docs.values()] for k in cats]
    add("Corretos/total no critério principal (v1; inclui a política de bloqueio de preço suspeito). '—' = o documento não tem o caso:\n")
    add(_tabela(["Caso", *docs.keys()], linhas))
    add("")
    cats3: list[str] = []
    for d in docs.values():
        for k in d["resultados"]["v3"]["casos_criticos"]:
            if k not in cats3:
                cats3.append(k)
    linhas3 = [[k] + [_taxa(d["resultados"]["v3"]["casos_criticos"].get(k)) if k in d["resultados"]["v3"]["casos_criticos"] else "—" for d in docs.values()] for k in cats3]
    add("**Os mesmos casos na v3** (mesma resposta bruta):\n")
    add(_tabela(["Caso", *docs.keys()], linhas3))
    add("")
    dgs1 = docs["S1"]["resultados"]["v3"]["diagnostico"].get("casos_criticos") or {}
    add("Com o pareamento diagnóstico em S1 (v3): " + "; ".join(f"{k} {_taxa(v)}" for k, v in dgs1.items()) + ".\n")
    add("S1 não pontua em nenhum caso no critério principal porque nenhum registro é pareado; o diagnóstico (seção 4.2) mostra o resultado quando a opção é aceita em qualquer campo.\n")

    add("## 9. Análise das falhas do E1\n")
    add("Causas 'confirmada' foram conferidas nas saídas armazenadas, no texto do PDF ou no código; as demais são hipóteses.\n")
    itens_s1 = [it for b in _resposta_bruta("S1", dados)["blocos"] for it in b["extracao"]["itens"]]
    n_grade = sum(1 for it in itens_s1 if it["grade_tecido"].strip() and not it["acabamento"].strip())
    cab = {i: _resposta_bruta(i, dados)["blocos"][0]["extracao"]["cabecalho"]["vigencia_texto"] for i in ("S2", "S3")}
    add(_tabela(["Falha", "Onde", "Evidência", "Causa", "Impacto comercial", "Mitigação possível (não implementada)"], [
        ["Opção classificada em `grade_tecido` em vez de `acabamento`", "S1 (15 registros)",
         f"{n_grade} de {len(itens_s1)} itens da resposta bruta têm só `grade_tecido` preenchido; cobertura estrita {_taxa(rb['S1']['cobertura'])}",
         "Confirmada: as colunas do PDF não têm rótulo de atributo; a classificação do gabarito é convenção do autor, não está no documento.",
         "Chave do registro diferente da esperada em integração: risco de variante duplicada ou não encontrada no cadastro.",
         "Definir no contrato a regra para colunas sem rótulo; conferência humana da classificação."],
        ["Fim da vigência da tabela não guardado", "S2 (13 registros), S3 (15)",
         f"`vigencia_texto` da resposta bruta: S2 '{cab['S2']}'; S3 '{cab['S3']}'. Campos de fim da M4 vazios nos registros.",
         "Confirmada: o modelo transcreveu as duas datas; a reconciliação usa só a primeira (início).",
         "Preço de tabela vencida não é bloqueado pela data (publicação antes do início é bloqueada; depois do fim, não).",
         "Nova versão experimental: guardar o fim da vigência da tabela, com teste local e reavaliação sem nova chamada."],
        ["Promoção divergente do impresso não aplicada", "S1 TLX-11 Laca branca; S2 ORV-30 Pátina cinza",
         "Alerta crítico `PROMOCAO_DIVERGE_DO_IMPRESSO`; registros pendentes",
         "Confirmada no código: a promoção só é aplicada se o valor impresso vigente do item for o valor promocional da nota. Em S1 o item imprime o preço regular e a nota traz o promocional; "
         "em S2 a nota anuncia o preço posterior a um preço de lançamento e o modelo registrou valor novo e anterior com essa direção.",
         "Preço publicável seria o impresso, e não o da promoção; mas o registro fica pendente com alerta crítico: não há falha silenciosa nesses dois.",
         "Estudar a aplicação quando a nota traz o preço e o item o confirma por outra evidência; manter o alerta nos demais casos."],
        ["Anomalia de preço não sinalizada", "S1 BRM-05 Laca branca",
         "Sem alerta `PRECO_ATIPICO`; o caso `anomalia_de_preco` não é atendido (nem com o pareamento diagnóstico)",
         "Confirmada pela leitura do código: a heurística exige ao menos 2 outros preços numéricos comparáveis (mesmo código, configuração e medidas); a família tem 1.",
         "Preço suspeito sem o alerta não é bloqueado para aprovação: o bloqueio depende do alerta.",
         "Conferência humana; parâmetros da heurística; regra por formato já gera `FORMATO_DE_VALOR_ATIPICO` em outros casos."],
    ]))
    add("")
    s1_3, s2_3, s3_3 = (docs[i]["resultados"]["v3"] for i in ("S1", "S2", "S3"))
    add("**Situação de cada falha na v3** (mesma resposta bruta; sem nova chamada):\n")
    add(_tabela(["Falha", "Situação na v3"], [
        ["Opção em `grade_tecido` em vez de `acabamento` (S1)",
         f"**Não resolvida de propósito**: cobertura estrita {_taxa(s1_3['B']['cobertura'])}. O PDF não rotula a coluna, então a v3 não reclassifica; "
         f"sinaliza como ambíguos {_taxa(s1_3['classificacao_da_variacao']['registros_sinalizados_ambiguos'])} dos registros para decisão humana."],
        ["Fim da vigência da tabela não guardado (S2, S3)",
         f"**Resolvida**: fim da tabela igual ao esperado em S2 {_taxa(s2_3['vigencias']['vigencia_da_tabela_fim'])} e S3 {_taxa(s3_3['vigencias']['vigencia_da_tabela_fim'])}; "
         f"registro completo (critério original) S2 {_taxa(s2_3['B']['acuracia_registro_completo'])}, S3 {_taxa(s3_3['B']['acuracia_registro_completo'])}. "
         "O registro restante de S2 é o da promoção não aplicada."],
        ["Promoção divergente do impresso não aplicada (S1, S2)",
         "**Mantida como estava** (conservadora): continuam não aplicadas e pendentes com alerta crítico. Nenhuma regra foi afrouxada."],
        ["Anomalia de preço sem alerta (S1)",
         f"**Detectada** (diagnóstico): `anomalia_de_preco` {_taxa((s1_3['diagnostico'].get('casos_criticos') or {}).get('anomalia_de_preco'))}; falhas silenciosas "
         f"{(s1_3['diagnostico'].get('matriz_de_excecoes') or {}).get('falhas_silenciosas') or 'nenhuma'}. Efeito colateral: o alerta cai nos **dois** preços do par (BRM-05 Carvalho e Laca branca), porque há uma só referência."],
    ]))
    add("")
    add("Resultados que **não** falharam: S3 (digitalizado) teve todas as combinações e preços corretos; S2 aplicou a correção sem valor antigo "
        "('custa R$ 3.990,00 e não o valor impresso') e preservou o original.\n")

    add("## 10. Indicadores operacionais\n")
    o_sint = [docs[i]["resultados"]["v1"]["operacional"] for i in sint]
    add(f"- E1: {sum(o['chamadas'] for o in o_sint)} chamadas; tokens entrada/saída {sum(o['tokens_entrada'] for o in o_sint)} / {sum(o['tokens_saida'] for o in o_sint)}; "
        f"custo US$ {custo_e1:.6f}; latência da API somada {api_e1:.2f} s. O gasto acumulado do projeto está em `outputs/custos.jsonl`.")
    add("- Custo calculado pelo pipeline a partir dos tokens informados e da tabela de preços do projeto; **não foi conferido na fatura**.")
    add("- Tempo humano: **não medido**; o tempo anterior da empresa não foi estimado. Roteiro de medição: `docs/roteiro_medicao_trabalho_humano.md`.\n")

    add("## 11. Limitações, resultados negativos e recomendações\n")
    add("**Limitações**\n")
    for x in (
        "Uma execução por documento, um modelo, uma configuração: nenhuma variância medida; três documentos sintéticos pequenos (43 combinações) não provam generalização.",
        "Os gabaritos dos sintéticos foram escritos por construção, pelo mesmo assistente que preparou o avaliador; não houve conferência humana de nenhum gabarito.",
        "O gabarito do case foi anotado com assistência de IA; a conferência humana independente **não** ocorreu.",
        "S1 e S2 foram desenhados para expor limites conhecidos (promoção só na nota, correção sem valor antigo): o resultado negativo ali é esperado e informativo, não uma taxa de erro em documentos reais.",
        "Critérios refinados depois dos primeiros resultados (seção 7.3); a v2 e a v3 foram desenhadas depois de ver os resultados, então os números delas nos quatro documentos são favoráveis por construção e **não provam generalização**.",
        "A sinalização de tipo de atributo depende de rótulos no texto das páginas: em páginas digitalizadas ela não verifica nada; `configuracao` e `medidas_cm` não são verificados por rótulo.",
        "A verificação de anomalia com uma referência é heurística fraca e gera alerta nos dois preços; sem referência nenhuma, só registra que não verificou.",
        "Condições comerciais foram checadas por correspondência textual (proxy); evidência verificada só pela camada de texto; custo não conferido na fatura.",
        "Nenhuma pessoa revisou registros neste experimento: o tempo humano não foi medido.",
    ):
        add(f"- {x}")
    add("\n**Recomendações** (nenhuma foi implementada sem autorização)\n")
    for x in (
        "Testar a v3 em **documentos novos** (nunca vistos) antes de qualquer afirmação de generalização; isso exige chamadas pagas e aprovação.",
        "Colunas sem rótulo: a v3 só sinaliza. Uma instrução de prompt para o modelo informar se a coluna é rotulada exigiria **nova versão experimental e nova chamada paga** (não autorizada); a decisão de tipo continua humana.",
        "Medir o aumento do trabalho humano causado pela sinalização de tipo (roteiro controlado) antes de decidir se a regra fica em atenção ou vira informativa.",
        "A verificação com uma só referência alerta os dois preços do par; avaliar uma fonte de referência externa (histórico do fornecedor) em vez de elevar o limite.",
        "Estudar a aplicação de promoção quando a nota informa o novo preço e outra evidência do item o confirma, mantendo o alerta nos demais casos.",
        "Fazer a conferência humana independente dos gabaritos antes de citar qualquer taxa externamente.",
        "Só depois comparar documento integral × blocos (E2, aprovação em duas etapas).",
        "Medir o tempo humano pelo roteiro controlado e, em operação real, pela empresa; manter a distinção entre os dois.",
    ):
        add(f"- {x}")
    add("")
    return "\n".join(p)
