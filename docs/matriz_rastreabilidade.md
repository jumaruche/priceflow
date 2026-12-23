# Matriz de rastreabilidade dos requisitos (M7)

Escrito para: quem avalia a entrega (gestor técnico e analista responsável) e quem for conferir o que foi pedido contra o que existe.

Base: `docs/especificacao.md` (relida na M7: seções 1.1, 3, 4, 5, 6, 7, 8, 9, 13). Esta matriz **não contém códigos, produtos nem preços do PDF do case**: ela cita o ID da regra (R01–R21) e agregados já publicados nos relatórios. Os valores do case ficam na planilha de conferência e nos relatórios locais.

**Leia antes das tabelas**

- **O gabarito do case foi anotado com assistência de IA e não teve conferência humana independente.** Toda taxa abaixo é *concordância com esse gabarito*, não acurácia certificada. Os documentos sintéticos também têm gabarito por construção e nenhuma pessoa o conferiu.
- **Nenhum dos quatro documentos (case, S1, S2, S3) é amostra cega**: as versões v2 e v3 foram desenhadas depois de ver os resultados. O desempenho em documentos novos **não foi medido**.
- **Nenhuma decisão humana foi tomada sobre o PDF do case.** A planilha final tem 72 registros `consistente` e 32 `pendente`; 0 `aprovado`. Consistente não é aprovado.
- Testes: coluna "Teste" cita `arquivo::teste` (pasta `tests/unit` salvo indicação). Execução de 22/12/2026: **468 passed**, nenhuma chamada à API.

| Status | Significado |
|---|---|
| ✅ Atendido | implementado, testado e com evidência de execução |
| ◐ Com ressalva | atendido em parte, ou atendido com limite declarado |
| ⏳ Pendente | depende de ação ou autorização suas, ou de dado que não tenho |
| ➖ Fora do escopo | prioridade P2 da especificação, ou decisão de não implementar |
| ❌ Não atendido | sem evidência |
| n/m | **não medido** |

## 1. Entregáveis do case (especificação 1.1)

| ID | Requisito | Implementação | Evidência | Teste | Status |
|---|---|---|---|---|---|
| E01 | Discovery: quem entrevistar e o que medir | `docs/discovery.md` (hipóteses × confirmado, stakeholders, roteiros, SIPOC, AS-IS/TO-BE, baseline, critérios, implantação) | `docs/discovery.md` | n/a (documento) | ✅ plano; **nenhuma entrevista ou medição real foi feita** |
| E02 | Desenho da solução | `docs/arquitetura.md`, `docs/documentacao_executiva.md` (fluxo TO-BE, pontos de IA, de regra e de aprovação humana) | seções 1, 2, 10, 13–15 da arquitetura | n/a | ✅ |
| E03 | Protótipo que lê o PDF de exemplo | `python -m priceflow inputs\arquivo.pdf` (API) e `python -m priceflow m4 ...` (reprocessa a resposta salva, sem custo) | 1 chamada real (US$ 0,240648), 5 páginas, 104 registros; reprocessamento idêntico em 22/12/2026 (72 consistentes / 32 pendentes) | `integration/test_m4_ponta_a_ponta::test_so_a_primeira_chamada_usa_a_api_e_o_resto_e_local`; `test_pipeline::test_processar_m4_e_reproduzivel` | ✅ (a reprodução sem custo usa a resposta salva; **refazer a chamada exige sua autorização**) |
| E04 | Planilha com produto, variação e preço | `export.py` → aba `Precos` (Produto, Variação, Preço primeiro) | `entrega/PriceFlow_Conferencia_CASE_104_combinacoes_NAO_APROVADA.xlsx`: 104 linhas, 100 preços numéricos, 4 vazios, 0 texto | `test_export::test_abas_e_tres_colunas_obrigatorias`, `test_preco_e_numerico_ou_vazio_nunca_texto_ou_zero` | ✅ como **planilha de conferência**; não é de publicação |
| E05 | Material da apresentação (deck) | elaborado **separadamente**, fora deste repositório | `docs/apresentacao/INSUMOS.md` (mapa de fontes e capturas); base: `docs/roteiro_demonstracao.md`, `docs/documentacao_executiva.md` e `docs/resumo_executivo.md` | n/a | ◐ material fora do repositório; não verificado aqui |
| E06 | Link de código ou fluxo | repositório público `priceflow` (estrutura, `.gitignore`, auditorias) | `docs/auditoria_seguranca_repositorio.md` | `test_guardrails` (32+ testes) | ✅ publicado em 22/12/2026; sem licença de código por decisão do responsável |
| E07 | Resumo das ferramentas | `docs/ferramentas.md` (finalidade, justificativa, licença, alternativa) | `docs/ferramentas.md`, `docs/dependencias_e_licencas.md` | `test_guardrails::test_dependencias_da_interface_ficam_isoladas` | ✅ |
| E08 | Entrega em até 3 dias do recebimento | data/hora exatas e exigências de formato **não confirmadas** | — | n/a | ⏳ conferir o enunciado do case |
| E09 | Apresentação de 20 min, se aprovado | roteiro de 5 min de demonstração com alternativa offline (modo demonstração sem chave) | `docs/roteiro_demonstracao.md` | `integration/test_ui_app.py` (fluxo da demonstração) | ◐ roteiro de 5 min pronto; roteiro de 20 min a cargo do responsável; slides elaborados separadamente |

## 2. Regras de negócio R01–R21 (especificação 6)

Resultados no PDF do case = versão v3, mesma resposta bruta, contra o gabarito assistido por IA (relatório M5, seções 4.1 e 8; **local, fora do Git**). "Planilha" = `entrega/PriceFlow_Conferencia_CASE_...xlsx`.

| ID | Critério | Implementação | Evidência | Teste | Status |
|---|---|---|---|---|---|
| R01 | Versão e início de vigência; versão anterior só como referência | `reconciliation.py` (cabeçalho), `commercial.py` (nota de vigência) | Planilha, aba Resumo: versão, versão substituída e início preenchidos; nenhum registro da versão anterior | `test_requisitos_documentais::test_R01_*` (2); `test_commercial::test_nota_de_vigencia_confirma_diverge_ou_completa_o_cabecalho` | ✅ |
| R02 | Preço sem imposto; imposto separado | condição informativa; nunca aplicada ao preço | Planilha, aba Condicoes (texto original, "não altera preço") | `test_requisitos_documentais::test_R02_R03_R04_*` | ✅ |
| R03 | Entrega, frete sob cotação, prazo preservados; frete não inventado | idem | Aba Condicoes | idem | ✅ |
| R04 | Sinal e desconto à vista preservados; desconto não aplicado ao preço-base | idem | Aba Condicoes; `origem_preco` = explícito em todos | idem | ✅ |
| R05 | Regra de tecido do cliente registrada; derivados só se habilitados | condição informativa; **derivados não implementados** (por desenho) | Aba Condicoes | `test_requisitos_documentais::test_R05_*` | ✅ (derivar preços é opcional e não existe) |
| R06 | Medidas em cm e tolerância preservadas | `medidas_cm` literal + condição `observacao` | Colunas Medidas e aba Condicoes | `test_requisitos_documentais::test_R06_*` | ✅ |
| R07 | Data de referência explícita; publicação antes da vigência bloqueada | `commercial.impedimentos_de_vigencia`, `export.exportar_publicacao` | Resumo: data de referência; bloqueio verificado na demonstração (publicar antes do início e depois do fim é recusado) | `test_export::test_publicacao_antes_do_inicio_da_vigencia_e_bloqueada`; `test_v3_vigencia_variacao_anomalia::test_publicacao_depois_do_fim_da_tabela_e_bloqueada_e_o_motivo_aparece` | ✅ |
| R08 | Grades e legenda preservadas | `grade_tecido` literal + condição `legenda` | Aba Condicoes (legenda) | `test_requisitos_documentais::test_R08_*` | ✅ |
| R09 | Nome herdado em linhas sem nome repetido | `PRODUTO_HERDADO` (informativo) | 62 registros com herança; continuidade 45/45 | `test_commercial::test_nome_herdado_da_mesma_familia_e_apenas_informativo`; métrica de continuidade: `test_avaliacao::test_continuidade_de_produto_cobre_nome_nao_repetido_e_pagina_seguinte` (R09) | ✅ |
| R10 | Códigos que continuam o produto anterior, mantendo configuração | idem | Continuidade entre páginas 10/10 e na página 35/35 (produto); registro completo compara configuração e medidas | `test_commercial::test_nome_herdado_com_familia_de_codigo_diferente_e_suspeito` | ✅ |
| R11 | Preço fora do padrão mantido e sinalizado; revisão obrigatória | `validation.py` (`PRECO_ATIPICO`); `schemas.CODIGOS_QUE_EXIGEM_CONFIRMACAO` | Caso `anomalia_de_preco` 1/1; registro **pendente**; valor impresso mantido | `test_validation::test_preco_muito_fora_das_variacoes_comparaveis_e_atencao_nao_correcao`; `test_review::test_preco_suspeito_nao_e_aprovado_sem_a_fonte_*` (6) | ✅ |
| R12 | Travessão → preço nulo, indisponível, nunca zero | `normalization.py`, `reconciliation.py` | 2 registros `indisponivel`, preço vazio; `TRACO_COMO_INDISPONIVEL` (atenção) | `test_normalization::test_traco_e_indisponivel` (4); `test_schemas::test_ausencia_de_preco_nunca_vira_zero` (3); `test_validation::test_ausencia_de_preco_tem_severidade_propria_e_nunca_vira_zero` (R12, R13) | ✅ (interpretação a confirmar com o fornecedor) |
| R13 | Sob consulta → preço nulo, status próprio | idem | 2 registros `sob_consulta` | `test_normalization::test_sob_consulta` (4); `test_reconciliation::test_ausencia_tem_tipo_proprio_e_nunca_zero`; `test_validation::test_ausencia_de_preco_tem_severidade_propria_e_nunca_vira_zero` (R13) | ✅ |
| R14 | Duas colunas e notas sem mesclar | PDF nativo (leitura pela IA) + `evidence.py` confere coluna | Cobertura 104/104; preços 100/100; sintético em blocos 13/13 | `test_evidence::test_valor_codigo_e_coluna_conferem_e_a_evidencia_e_verificada` e `test_valor_certo_na_coluna_errada_nao_e_verificado_e_e_critico` (R14) | ✅ no case; ◐ em sintético (1 promoção não aplicada) |
| R15 | Preço sem centavos convertido corretamente | `normalization.py` | Preço numérico correto; `FORMATO_DE_VALOR_ATIPICO` (atenção) | `test_normalization::test_valores_em_reais[...]` (8); `test_validation::test_valor_sem_centavos_entre_valores_com_centavos_*` (R15) | ✅ |
| R16 | Correção expressa: original preservado, preço reconciliado, evidência e motivo | `commercial.py` | Caso `correcao_documental` 1/1; aba Excecoes; original e reconciliado em colunas distintas | `test_commercial::test_correcao_documentada_aplica_preserva_original_e_audita` (R16); `test_schemas::test_correcao_preserva_original_e_cita_evidencia` | ✅ (registro fica **pendente**: correção exige aprovação humana) |
| R17 | Promoção com período e retorno ao preço regular; sem duplicar variante | `commercial.py` (períodos) | Casos `preco_promocional` e `retorno_ao_preco_regular` 1/1; 104 registros (sem duplicata); aba Vigencias com os dois períodos | `test_commercial::test_promocao_gera_periodos_e_o_preco_depende_da_data` (R17) e outros 5 | ✅ |
| R18 | Descontinuação: aceita até a data, bloqueia depois | `commercial.py`, `export.py` | Caso `descontinuacao` 1/1 | `test_commercial::test_descontinuacao_bloqueia_a_aplicabilidade_apos_a_data` (R18) e os demais `test_descontinuacao_*`; `test_export::test_registro_descontinuado_sai_da_publicacao_apos_a_data` | ✅ |
| R19 | Página digitalizada lida (sete combinações, uma sem preço) | PDF nativo (visão); `evidence.py` exige conferência visual | Caso `pagina_digitalizada` 7/7; 8 evidências para conferência visual | `test_evidence::test_pagina_sem_camada_de_texto_exige_conferencia_visual` (R19); `integration/test_ambiente::test_distingue_pagina_textual_de_digitalizada` | ✅ (valores **não** verificáveis pela camada de texto: conferência visual por pessoa) |
| R20 | Contagem: 14 famílias, 24 códigos, 104 combinações; 100 numéricos, 2 sob consulta, 2 travessões | pipeline completo | Planilha: 104 registros, 24 códigos, 14 produtos, 100/2/2; cobertura estrita 104/104 (v3) | `test_avaliacao::test_autoverificacao_acusa_contagem_declarada_errada_e_chave_repetida` (R20; testa o avaliador, não a contagem do pipeline) | ◐ a contagem bate, mas o gabarito é assistido por IA: **confirmação independente pendente** |
| R21 | Observação não monetária não vira variante | condição `observacao` | Aba Condicoes; 104 registros | `test_requisitos_documentais::test_R21_*` | ✅ |

## 3. Escopo e prioridade (especificação 3)

| Item | Implementação | Evidência | Teste | Status |
|---|---|---|---|---|
| P0 Receber PDF, detectar página textual × digitalizada, extrair, manter contexto entre páginas | `ingestion.py`, `extraction.py`, `reconciliation.py` | 5 páginas (4 texto, 1 imagem); contexto entre páginas 10/10 | `test_ingestion` (8), `integration/test_ambiente` (2), `test_reconciliation` (22) | ✅ |
| P0 Validar schema, valores, chaves, duplicidades, anomalias, regras | `schemas.py`, `validation.py`, `commercial.py` | 0 chaves duplicadas; alertas por severidade na planilha | `test_schemas` (39), `test_validation` (24), `test_commercial` (30) | ✅ |
| P0 Distinguir informado, corrigido, promocional, ausente, sob consulta; preservar evidências | `TipoPreco`, `OrigemPreco`, `evidence.py` | Colunas Tipo, Origem, Valor impresso, Original, Evidência | `test_export::test_conferencia_distingue_impresso_original_e_reconciliado` | ✅ |
| P0 Conferência humana e aprovação de lote; impedir publicação de crítico pendente | `review.py`, `export.py` | demonstração (decisões simuladas em dados sintéticos) | `test_review` (37), `test_export::test_so_lote_aprovado_por_inteiro_gera_publicacao_integral` | ✅ implementada e testada; **não executada por pessoa sobre o case** |
| P0 XLSX com Produto, Variação, Preço; planilha de conferência mesmo com pendências | `export.py` | planilha de entrega | `test_export` (19) | ✅ |
| P0 Testes com referência independente, logs, README, execução demonstrável | `tests/`, `evaluation/`, `outputs/priceflow.log`, README, modo demonstração | 468 testes | `test_avaliacao*` | ◐ a referência **não é independente** (anotada com IA, sem conferência humana) |
| P1 Interface (upload, resumo, fila, PDF ao lado, exportação) | `app.py`, `src/priceflow/ui/` (M6) | `docs/m6_interface.md`, 8 capturas | `test_ui_servico` (37), `test_ui_apresentacao` (7), `integration/test_ui_app` (12) | ✅ |
| P1 Indicadores reais de acurácia, tempo, custo, rastreabilidade; generalização em sintéticos | `evaluation/`, painel operacional | E1: 3 sintéticos, US$ 0,154100; custo e latência medidos | `test_avaliacao_e1` (20), `test_sinteticos` (6) | ◐ acurácia = concordância com gabarito não independente; tempo humano parcial (conferência 46 min, informada; demais n/m); generalização sem amostra cega |
| P2 n8n, ERP, comparação entre versões reais, autenticação, dashboard histórico | não implementado | — | — | ➖ |

## 4. Arquitetura e stack (especificação 4)

| Item | Proposta da especificação | Realizado | Status |
|---|---|---|---|
| Leitura do PDF | PyMuPDF + coordenadas + OCR opcional | **pypdf** + API multimodal com **PDF nativo** (PyMuPDF é AGPL: removido; `arquitetura.md` seções 1 e 8) | ✅ desvio documentado |
| Persistência | SQLite | arquivos JSON/JSONL/XLSX em `outputs/<hash>/` (decisões em `decisoes.jsonl`, só acréscimo) | ◐ desvio: sem banco; suficiente para o MVP local, **não** para uso concorrente |
| Modelo | Claude/GPT, escolha após testar | `claude-sonnet-5-5`, esforço `medium`, adaptador substituível | ✅ (decisão final de modelo: n/m, só um modelo foi testado) |
| Estratégia | documento inteiro + segunda passagem | documento inteiro executado; **blocos implementada e testada só com provedor falso** | ◐ comparação integral × blocos (E2) **não medida** |
| Interface | Streamlit | Streamlit 1.69.0 | ✅ |
| Chaves | `.env`, `.env.example` com placeholders | idem; varredura da M7 sem achados | ✅ |

## 5. Contrato de dados e planilha (especificação 5)

| Item | Implementação | Teste | Status |
|---|---|---|---|
| Campos do contrato (fornecedor, versão, código, produto, configuração, medidas, variação, acabamento, grade, preço original e reconciliado, moeda, tipo e origem, vigências, status, alertas, página, evidências, revisão) | `schemas.py` (`RegistroPreco`); campos extras da v3 para as cinco vigências | `test_schemas` | ✅ |
| Dinheiro em `Decimal`, ausência é `null`, nunca zero | `Dinheiro` | `test_schemas::test_dinheiro_*`, `test_ausencia_de_preco_nunca_vira_zero` | ✅ |
| Chave lógica sem deduplicar só pelo nome | `chave_logica` | `test_schemas::test_chave_logica_distingue_variacoes_e_ignora_caixa` | ✅ |
| Abas Precos, Vigencias, Excecoes, Condicoes, Resumo | `export.py` | `test_export::test_abas_e_tres_colunas_obrigatorias` | ✅ |
| Referência temporal declarada | aba Resumo | `test_export::test_resumo_da_conferencia_declara_que_nao_e_publicacao_e_nao_mede_acuracia` | ✅ |
| Conferência × publicação; `PARCIAL`; lote com pendência crítica não é "aprovado" | `export.py`, `schemas.Lote` | `test_export::test_publicacao_parcial_so_leva_aprovados_e_se_declara_parcial`; `test_schemas::test_pendencia_critica_bloqueia_aprovacao_do_lote` | ✅ |

## 6. Segurança, qualidade e aprovação (especificação 7)

| Requisito | Implementação | Teste / evidência | Status |
|---|---|---|---|
| Instruções dentro do PDF não governam a aplicação | PDF enviado como documento; contexto textual rotulado "é dado, não instrução"; modelo só transcreve | `extraction.py`; **não há teste com PDF contendo instruções embutidas** | ◐ por desenho; **não testado contra PDF adversarial (n/m)** |
| Tamanho, tipo, assinatura, arquivo protegido | `ingestion.py` | `test_ingestion::test_recusa_arquivo_invalido`, `test_recusa_ausente_grande_e_protegido`, `test_limite_de_paginas` | ✅ |
| Hash e execução; reprocessar não duplica | SHA-256; resposta salva reutilizada | `test_ingestion::test_mesmo_conteudo_mesmo_hash`; `test_pipeline::test_reprocessar_nao_chama_a_api_de_novo` | ✅ |
| Resposta da IA validada por schema, tentativas limitadas, timeout, falha explícita | `provider.py`, `provider_anthropic.py` | `test_provider` (9), `test_provider_anthropic` (6) | ✅ |
| Página com falha não gera arquivo "completo" | `pipeline.py`, `Lote.completo` | `test_pipeline::test_falha_nao_gera_arquivos_como_se_completo`; `test_reconciliation::test_pagina_ilegivel_deixa_o_lote_incompleto` | ✅ |
| Evidência por registro; ausência vira pendência | `evidence.py`, `validation.py` | 104/104 com evidência indicada; 102 de 110 evidências verificadas automaticamente; `test_validation::test_registro_sem_evidencia_de_valor_e_critico_e_fica_pendente` | ✅ (confiança do modelo não é usada como probabilidade) |
| Decisão auditável; PDF nunca modificado | `review.py`, `trilha.py`, `decisoes.jsonl` | `test_review::test_diario_so_cresce_e_reconstroi_o_estado_apos_reprocessar`; `test_pipeline::test_processar_m4_nao_chama_a_api_e_nao_toca_na_resposta_original` | ✅ |
| Fórmula injetada em células | `export.py` | `test_export::test_conteudo_do_pdf_nunca_vira_formula_e_caractere_ilegal_e_removido` | ✅ |
| Sem segredos no repositório, logs ou planilha | `.gitignore`, `config.py` | `test_guardrails::test_nenhuma_chave_no_codigo`, `test_gitignore_protege_dados_sensiveis`; auditoria da M7 | ✅ |
| Dados sensíveis, contrato de processamento, LGPD em produção | recomendação no discovery e na documentação executiva | n/a | ⏳ decisão da empresa; o PDF do case é fictício |

## 7. Métricas de avaliação (especificação 8) — case, v3, mesma resposta bruta

Concordância com gabarito **assistido por IA, sem conferência humana independente**. Uma execução, um modelo.

| Métrica | Meta proposta | Medido | Observação | Status |
|---|---|---|---|---|
| Cobertura / recall | 100% | 104/104 (100,00%) estrita (v1: 103/104, 99,04%) | v2 e v3 desenhadas depois de ver o resultado | ◐ |
| Precisão de identificação | 100% | 104/104 (100,00%); 0 extras, 0 duplicados | idem | ◐ |
| Acurácia de preço | ≥ 99% | 100/100 numéricos | idem | ◐ |
| Classificação de ausência | 100% | 4/4 | | ◐ |
| Detecção de exceções críticas | 100% | 5/5 detectadas; 10/10 tratadas corretamente | 6/10 com alerta de atenção/crítico no registro | ◐ |
| Preço inventado | 0 | preço onde se espera nulo: 0; preço zero: 0 | não há medida independente de "valor sem fonte" além disso | ◐ |
| Rastreabilidade | 100% | 104/104 com evidência; valor verificado automaticamente em 96 (93/100 dos preços numéricos na v1); 7 preços só por conferência visual | verificação automática ≠ correção | ◐ |
| Tempo | medir | API 95,33 s (5 páginas); local 0,15 s; conferência humana **46 min (informado, uma pessoa, uma sessão)**; demais tempos humanos **n/m**; economia projetada (44 min, 44,9%), não observada | roteiro em `docs/roteiro_medicao_trabalho_humano.md` | ◐ |
| Custo | medir | US$ 0,240648 (case); E1 US$ 0,154100; total do projeto US$ 0,416232 (inclui teste de compatibilidade de US$ 0,021484) | por tabela de preços, **não conferido na fatura** | ◐ |
| Taxa de revisão | medir | 32/104 (30,77%) `pendente` na v3 (v1: 11/104, 10,58%); 72 `consistente`; 0 `aprovado` | aumento causado pela sinalização de atributo sem rótulo (22/104); **tempo extra n/m** | ✅ medida |
| Generalização | declarar | 3 sintéticos (43 combinações): cobertura estrita 28/43 (65,12%) na v3; S1 0/15 por classificação de coluna sem rótulo | resultado **negativo** em S1; não é amostra cega | ◐ |
| Integral × blocos | declarar | **não medido** | E2 não autorizado | ⏳ |

## 8. Definição de pronto (especificação 13)

| Item | Estado |
|---|---|
| PDF original processado sem hardcode de produtos e valores | ✅ guardrail: nenhum código ou produto do gabarito em `src/`, `app.py`, `evaluation/`, `tests/` (`test_guardrails`) |
| Cinco páginas contabilizadas; falhas declaradas | ✅ 5/5 processadas; lote completo |
| Planilha gerada pelo programa com Produto, Variação e Preço e status | ✅ (conferência) |
| Anomalia, correção, promoção, variação ausente e página digitalizada demonstrados | ✅ no case (planilha) e na demonstração sintética (roteiro) |
| Aprovação humana funcional; exceção não confirmada continua pendente | ✅ testado e demonstrado com pessoa fictícia; no case, **32 pendentes e 0 aprovados** |
| Resultado comparado ao gabarito independente, com métricas e limitações | ◐ comparado a gabarito **não independente**; limitações declaradas |
| Repositório executável com instruções; secrets fora do Git | ✅ repositório público; validado em clone anônimo (466 passed, 2 skipped, em Windows; ver `entrega/LEIAME_ENTREGA.md`); Linux/macOS não testados; Python 3.12: só a suíte da M3 (139 passed, 21/12/2026), a atual não |
| Material executivo: discovery, AS-IS/TO-BE, solução, demo, resultados, implantação, ferramentas | ◐ documentos prontos (inclui `docs/resumo_executivo.md` e a projeção em `docs/estimativa_impacto_operacional.md`); slides elaborados separadamente, fora do repositório |
| Link do código acessível ao avaliador; arquivos finais conferidos | ✅ https://github.com/jumaruche/priceflow (acesso anônimo verificado em 23/12/2026); arquivos finais conferidos |
| Prazo e exigências do formulário confirmados | ⏳ depende de você |

## 9. Lacunas de rastreabilidade encontradas na M7 e tratadas

- R01, R02–R06, R08 e R21 não tinham teste que citasse o ID. Foram adicionados 8 testes em `tests/unit/test_requisitos_documentais.py` (dados inventados). Eles passaram sem exigir mudança no código de produção.
- `evaluation/consolidado.py` trazia um código do case dentro de uma frase do relatório gerado. A frase foi generalizada e foi acrescentado um teste (`test_guardrails::test_codigo_de_avaliacao_e_de_teste_nao_reproduz_dados_do_case`) que impede a reincidência em `evaluation/` e `tests/`. O relatório já gerado, local e fora do Git, não foi regenerado.
- A interface (sem login) escutava em todas as interfaces de rede por padrão do Streamlit. `.streamlit/config.toml` passou a fixar `localhost`, com teste (`test_guardrails::test_interface_sem_login_escuta_so_no_computador_local`). Sem autenticação, **não** deve ser exposta à rede.
