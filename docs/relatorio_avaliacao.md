# Relatório de avaliação

Escrito para: avaliadores técnicos e de negócio.

Este é o relatório **público** (sem códigos, produtos nem preços do PDF do case). O relatório completo da M5, com a análise registro a registro, reproduz valores do PDF do case e fica **fora do Git** (`docs/relatorio_avaliacao_m5.md`, gerado por `python -m evaluation e1`). Atualizado na M7 em 22/12/2026.

## 1. Leia antes dos números

- **O gabarito do case foi anotado com assistência de IA e não teve conferência humana independente.** Os gabaritos dos três sintéticos foram escritos por construção, pelo mesmo assistente que preparou o avaliador; ninguém os conferiu. **Os percentuais medem concordância com esses gabaritos, não acurácia certificada.**
- **Nenhum dos quatro documentos é amostra cega.** As versões v2 e v3 foram desenhadas depois de ver os resultados do case e do E1: a melhora **não prova** generalização. O desempenho em documento novo **não foi medido**.
- Uma execução por documento, um modelo (`claude-sonnet-5-5`, esforço `medium`): **variância não medida**.
- **Tempo humano: só a conferência foi medida (46 min, informada, uma pessoa); o processo manual e as demais etapas não foram medidos. Integral × blocos: não medido** (a estratégia "blocos" só foi testada com provedor falso).
- Custos vêm da tabela de preços do projeto, **não da fatura**.

## 2. Versões avaliadas

| Rótulo | O que é |
|---|---|
| M3 (bruta) | transcrição literal do modelo |
| M4 v1 `m4-aprovada` / `m5-politica-bloqueio-v1` | reconciliação e validação da primeira execução |
| v2 `m5-normalizacao-semantica-v2` | marcas de nota fora dos atributos; vigência do preço × da variação |
| v3 `m5-reconciliacao-semantica-v3` | cinco vigências com precedência; atributo sem rótulo vira alerta; anomalia com poucas referências; promoção só com uma variação identificada |

v2 e v3 reprocessam **a mesma resposta bruta, sem nova chamada**. Cada versão tem hash de código, prompt e configuração registrado (`outputs/<hash>/m5/experimento_*.json`) e a saída anterior preservada.

## 3. Resultados por documento (M4; critério principal: chave exata)

| Documento | Combinações | Cobertura estrita v1 → v3 | Preços numéricos v3 | Registro completo (critério original) v1 → v3 | Pendentes v1 → v3 |
|---|---|---|---|---|---|
| CASE (tabela em 5 páginas, uma digitalizada) | 104 | 103/104 (99,04%) → 104/104 (100,00%) | 100/100 | 103/104 → 103/104 | 11/104 (10,58%) → 32/104 (30,77%) |
| S1 (tabela com colunas sem rótulo) | 15 | 0/15 → 0/15 (diagnóstico: 15/15) | 0/13 (nenhum registro pareado) | 0/15 → 0/15 | 5/15 → 15/15 |
| S2 (cartões em blocos de duas colunas) | 13 | 12/13 (92,31%) → 13/13 (100,00%) | 11/11 | 0/13 → 12/13 (92,31%) | 4/13 → 13/13 |
| S3 (digitalizado, só imagem) | 15 | 15/15 → 15/15 | 13/13 | 0/15 → 15/15 | 15/15 → 15/15 |
| Sintéticos somados | 43 | 27/43 (62,79%) → 28/43 (65,12%) | 24/37 (64,86%) | 0/43 → 27/43 (62,79%) | 24/43 → 43/43 |

- **CASE, casos críticos (v3):** anomalia de preço 1/1; indisponíveis 2/2; correção documental 1/1; sob consulta 2/2; descontinuação 1/1; preço sem centavos 1/1; promoção 1/1; retorno ao preço regular 1/1; página digitalizada 7/7; continuidade de produto 45/45. Exceções detectadas 5/5; tratadas corretamente 10/10; **nenhuma falha silenciosa**.
- **S1 falha por completo na identificação estrita**: o documento não rotula as colunas e o modelo as classificou em outro campo que o do gabarito. O sistema **não reclassifica por palpite**: valor preservado e registro sinalizado para a pessoa.
- **Os pendentes aumentaram na v3** (regressão declarada): sinalizar atributo sem rótulo manda mais registros à revisão. O tempo extra **não foi medido**.

## 4. Métricas da especificação (seção 8) no PDF do case, v3

| Métrica | Meta proposta | Medido | Status |
|---|---|---|---|
| Cobertura / recall | 100% | 104/104 (100,00%) | concordância com gabarito não independente |
| Precisão de identificação | 100% | 104/104; 0 extras; 0 duplicados | idem |
| Acurácia de preço | ≥ 99% | 100/100 | idem |
| Classificação de ausência | 100% | 4/4 | idem |
| Detecção de exceções críticas | 100% | 5/5 detectadas; 10/10 tratadas | idem |
| Preço inventado | 0 | preço onde se espera nulo: 0; preço zero: 0 | sem medida independente além desta |
| Rastreabilidade | 100% | 104/104 com evidência indicada; 102 de 110 evidências verificadas no texto; 8 para conferência visual | verificação automática não prova que o registro esteja correto |
| Tempo | medir | API 95,33 s; local 0,15 s; conferência humana 46 min (informado, uma pessoa); demais tempos humanos **não medidos** | parcial |
| Custo | medir | US$ 0,240648 (case); E1 US$ 0,154100; total do projeto US$ 0,416232 | por tabela de preços |
| Taxa de revisão | medir | 32/104 (30,77%) `pendente`; 72 `consistente`; **0 `aprovado`** (por pessoa) | medida |

## 5. Falhas dos experimentos (E1)

| Falha | Causa | Situação na v3 |
|---|---|---|
| Opção de coluna sem rótulo em outro campo que o do gabarito (S1) | o PDF não rotula a coluna | **não resolvida de propósito**; 15/15 sinalizados |
| Fim da vigência da tabela não guardado (S2, S3) | o pipeline lia só a data inicial | resolvida |
| Promoção divergente do valor impresso não aplicada (S1, S2) | regra conservadora | mantida; pendente com alerta crítico |
| Preço atípico sem alerta (S1) | heurística exigia 2 referências | detectado; alerta nos dois preços do par |

## 6. O que não foi feito

Documento novo nunca visto; repetição de execuções; outro modelo; integral × blocos (E2); conferência humana independente do gabarito; medição controlada de tempo humano (manual e assistido); conferência do custo na fatura; teste com PDF com instruções embutidas.

## Execução da M3 (processamento; **não** é avaliação de acurácia)

Medido em 21/12/2026, estratégia A, `claude-sonnet-5-5`, esforço `medium`, uma chamada.

| Medida | Valor |
|---|---|
| Páginas do PDF | 5 (4 com texto, 1 só imagem) |
| Tokens de entrada / saída (com raciocínio) | 15.669 / 20.931 |
| Duração da chamada | 95,3 s |
| Tempo de processamento local | 0,006 s |
| Custo estimado (tabela de preços, não fatura) | US$ 0,2406 |
| Respostas inválidas / retries de validação | 0 / 0 |
| Registros gerados | 104 (100 com preço numérico; 2 indisponíveis; 2 sob consulta) |
| Registros por página | p2: 45, p3: 30, p4: 22, p5: 7 |
| Registros com evidência indicada pelo modelo | 104 de 104 (nenhuma verificada) |
| Registros com alerta crítico | 10 (12 alertas de nota não aplicada, 1 de valor riscado) |
| Condições e notas registradas | 16 |
| Chaves lógicas duplicadas | 0 |
| Gasto acumulado da etapa (incluindo o teste de compatibilidade) | US$ 0,26 |

Os totais coincidem com a contagem preliminar da especificação (R20). Isso **não** prova que
cada registro esteja correto: a comparação campo a campo com o gabarito é da M5. Uma
execução só não mostra variação entre execuções.

## Execução da M4 (processamento local; **não** é avaliação de acurácia)

Medido em 21/12/2026 sobre a resposta salva da M3 (nenhuma chamada à API). Três execuções
consecutivas deram tempos locais de 0,20 a 0,59 s (variação da máquina, sem a leitura do PDF,
que levou 0,18 a 0,24 s). Custo adicional de IA: **US$ 0** (`outputs/custos.jsonl` inalterado).

| Medida | Valor |
|---|---|
| Registros processados | 104 |
| Preços corrigidos por nota documental | 1 (2 notas de correção avaliadas: 1 aplicada ao preço; 1 só confirma o retorno ao preço regular após a promoção) |
| Promoções / descontinuações / notas de vigência aplicadas | 1 / 1 / 1 (confirma o cabeçalho) |
| Alertas por severidade (registros) | informativo 75, atenção 5, crítico 0 |
| Alertas por tipo | PRODUTO_HERDADO 62 (inf.), CONFERENCIA_VISUAL_NECESSARIA 8 (inf.), PRECO_SOB_CONSULTA 2 (inf.), PROMOCAO_APLICADA 1, DESCONTINUACAO_PROGRAMADA 1, VALOR_RISCADO_EXPLICADO 1 (inf.); TRACO_COMO_INDISPONIVEL 2, PRECO_CORRIGIDO 1, PRECO_ATIPICO 1, FORMATO_DE_VALOR_ATIPICO 1 (atenção) |
| Registros `consistente` / `pendente` / `aprovado` | 93 / 11 / 0 (nenhuma decisão humana foi tomada) |
| Evidências verificadas automaticamente | 102 de 110 (96 registros com evidência de valor verificada) |
| Evidências para conferência visual | 8 (7 da página só imagem; 1 de valor impresso em formato que a checagem de colunas não cobre) |
| Eventos de auditoria | 222 (reconciliação 7, verificação de evidências 118, validação 97) |
| Alertas críticos | 0; os 10 registros críticos da M3 eram notas ainda não aplicadas, hoje avaliadas |

Leitura correta: "verificada automaticamente" significa que trecho, código, valor e coluna
conferem no **texto** do PDF, não que o registro está certo. As 5 atenções e os 8 registros de
conferência visual são o que a pessoa precisa olhar primeiro. A M4 não mede acurácia: a
comparação com o gabarito é da M5.

## Avaliação da M5 (contra o gabarito)

O relatório completo da M5 está em `docs/relatorio_avaliacao_m5.md` (gerado por `python -m evaluation avaliar`;
fora do Git porque reproduz valores do PDF do case). As seções acima (M3 e M4) são o registro histórico das
execuções; as taxas de acurácia só existem no relatório da M5, com a ressalva de que o gabarito foi anotado com
assistência de IA e não teve conferência humana independente confirmada.
