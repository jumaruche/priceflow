# PriceFlow — resumo executivo

**Estado em 23/12/2026, versão 0.1.0:** protótipo local, escopo congelado, código em repositório público (sem licença), aplicação não implantada. Os números do PDF do case são **agregados**.

> **Três ressalvas valem para todo número abaixo.** (1) O gabarito foi anotado com assistência de IA e **não tem conferência humana independente**: os percentuais medem concordância com ele, não acurácia certificada. (2) Nenhum dos quatro documentos avaliados é amostra cega: as melhorias v2 e v3 vieram depois de ver os resultados, e a melhora neles não prova que um documento novo seria bem lido. (3) **Nenhum registro do PDF do case foi aprovado por pessoa.**

## 1. Problema de negócio

Fornecedores enviam tabelas de preços em PDF com nome de produto herdado entre linhas e páginas, valores corrigidos por notas, promoções com prazo, descontinuações, "sob consulta" e traços. Transformar isso em dados que o cadastro ou o comercial possam usar é trabalho manual lento, e um preço errado vira orçamento errado. O objetivo é **reduzir digitação e levar a atenção humana às decisões que importam**, sem automatizar a aprovação.

*Hipótese ainda não confirmada:* o gargalo é o tempo humano de digitação e conferência. A operação real da empresa não foi observada nem medida.

## 2. Quem faz o quê

| Quem | Responsabilidade | Nunca faz |
|---|---|---|
| **IA multimodal** (lê o PDF nativo) | ler texto, tabelas, imagem e riscado; transcrever produto, variação, preço, notas e condições; informar a página e o trecho de cada item | converter, calcular, decidir status, aprovar, preencher preço ausente |
| **Regras determinísticas** (Python) | converter para `Decimal`; aplicar correção, promoção, vigência e descontinuação só quando a nota permite sem adivinhar; verificar o trecho citado no texto do PDF; gerar alertas em três severidades; decidir o status; bloquear publicação fora da vigência | aplicar imposto, desconto ou frete; corrigir preço por conta própria |
| **Pessoa identificada** | decidir o que o sistema não pode decidir: divergência sem correção oficial, tipo de atributo sem rótulo, página digitalizada, preço suspeito (com a fonte), aprovação do lote | ser "sistema" ou "IA" (a decisão é recusada) |

Os três status de registro têm significados distintos:

- **`consistente`**: passou nas validações automáticas e não tem alerta que exija pessoa. **Não é aprovado.**
- **`pendente`**: exige decisão de uma pessoa (por exemplo, atributo sem rótulo, evidência só visual, preço atípico).
- **`aprovado`**: decidido por pessoa identificada. Preço suspeito e alerta crítico só chegam aqui com a fonte; o lote só é aprovado quando todos os registros foram decididos, e a publicação parcial se declara `PARCIAL`.

## 3. Resultados técnicos medidos

**PDF do case** (5 páginas, uma execução, versão v3, saída do protótipo contra o gabarito anotado com IA):

| Medida | Resultado |
|---|---|
| Combinações | 104 (100 com preço, 2 indisponíveis, 2 sob consulta), 24 códigos, 14 famílias |
| Cobertura e preços numéricos | 104/104 e 100/100 (a primeira execução cobriu 103/104; a normalização que fechou a diferença foi desenhada depois de ver o resultado) |
| Exceções críticas | 5/5 detectadas; 10/10 tratadas corretamente; nenhuma falha silenciosa |
| Status | **72 `consistente` · 32 `pendente` · 0 `aprovado`** |
| Tempo da máquina | 95,33 s de chamada à IA e 0,15 s de processamento local |
| Custo | US$ 0,240648 pelo documento e US$ 0,416232 pelo projeto inteiro (5 chamadas). Por tabela de preços, **não conferido na fatura** |

**Três documentos sintéticos** (inventados, 43 combinações): cobertura estrita 28/43 (65%). A tabela com colunas sem rótulo ficou 0/15 na classificação estrita e foi sinalizada para decisão humana, em vez de adivinhada; nos três documentos, todos os registros ficaram `pendente`.

**Testes:** 468, nenhum chama a API real. Detalhes: [relatorio_avaliacao.md](relatorio_avaliacao.md) e [versao_final.md](versao_final.md).

## 4. Economia operacional potencial (projeção, não medição)

**Tempo humano e economia não foram medidos.** O quadro abaixo é um cenário hipotético sobre um documento com as características do case; só a linha "processamento da IA" vem de medição.

| | Manual (hipótese) | Assistido (hipótese) |
|---|---|---|
| Leitura, preparação e importação | 10,0 min | 2,0 min |
| Transcrição / processamento da IA | 52,0 min (104 × 30 s) | 1,6 min (**medido**) |
| Conferência | 26,0 min (104 × 15 s) | 6,0 min (72 × 5 s) |
| Revisão dos pendentes | — | 16,0 min (32 × 30 s) |
| Exceções comerciais / aprovação e exportação | 10,0 min | 4,4 min |
| **Total por documento** | **98 min** | **30 min** |

Projeção: **68 min a menos por documento (69,4%)**, cerca de 113 horas a cada 100 documentos semelhantes, com custo de IA próximo de US$ 24 nesses 100 (extrapolação de uma execução). Em três cenários de conferência humana a redução projetada vai de **46,9% a 77,3%**, e **ela pode se tornar negativa** se quase todos os registros ficarem pendentes e a revisão por registro for lenta. Premissas, cálculos, sensibilidade e a fórmula de benefício líquido (volume, custo-hora, custo da API, manutenção e infraestrutura): [estimativa_impacto_operacional.md](estimativa_impacto_operacional.md).

## 5. Limitações

- Sem amostra cega: desempenho em documento novo **não medido**; um modelo, uma configuração, uma execução por documento (sem variância).
- Gabarito não independente; conferência humana independente **pendente**.
- Integral × blocos **não medido** (E2 não autorizado). A extração ao vivo na interface só foi testada com provedor falso.
- Sem login, sem ERP, sem uso concorrente. A interface escuta só em `localhost`.
- Documento com instruções embutidas: tratado como dado por desenho, **não testado** com documento adversarial.
- O envio a uma API externa exige contrato de processamento, retenção e avaliação de LGPD antes de documentos reais.
- 1 vulnerabilidade conhecida (Pillow, sem correção publicada; caminho não usado; risco baixo). Isso não equivale a "livre de riscos".

## 6. Critérios de sucesso para um piloto

Os limites **não negociáveis** valem em qualquer cenário: nenhum preço chega ao destino sem aprovação por pessoa identificada; nenhum alerta crítico ou preço suspeito é aprovado sem a fonte; todo registro publicado tem evidência, justificativa e trilha de auditoria; lote incompleto ou com pendência nunca é publicado como completo.

As **metas** só devem ser fixadas depois de medir o processo atual (baseline) e pactuadas com o gestor; nenhum número abaixo é resultado:

| Critério | Como medir |
|---|---|
| Redução do tempo humano ativo por documento | segundos por registro, manual × assistido, mesmas pessoas e documentos equivalentes |
| Taxa de erro de preço pós-publicação igual ou menor que a do baseline | auditoria por amostra feita por pessoa que não aprovou os registros |
| Cobertura e precisão por formato de fornecedor | conferência humana independente do gabarito do piloto; a especificação propõe 99% ou mais para preço |
| Fração de `pendente` suportável | proporção de pendentes por fornecedor; **parar ou simplificar regras se o tempo de revisão anular o ganho** |
| Custo real por documento | custo registrado conferido com a fatura, incluindo repetições |
| Prazo | tempo entre recebimento e publicação dentro da data de vigência |
| Adoção | documentos elegíveis processados pelo fluxo e satisfação dos operadores |

## 7. Próximos passos até a integração com ERP

1. **Definir o destino:** qual é o sistema, qual é a chave de cadastro, o que é "preço" (imposto, frete, desconto) e quem aprova. Hoje não há resposta a isso.
2. **Medir e validar:** conferência humana independente do gabarito, baseline do processo atual e medição do tempo manual × assistido ([roteiro_medicao_trabalho_humano.md](roteiro_medicao_trabalho_humano.md)).
3. **Piloto em modo sombra** com amostra cega de fornecedores reais (com autorização de dados e decisão de privacidade): o fluxo manual continua oficial e o PriceFlow não publica.
4. **Preparar a integração:** autenticação e identidade real da pessoa que decide, mapeamento de IDs e do formato da planilha de publicação (hoje o contrato com o destino), idempotência, versionamento, reconciliação e retorno (rollback).
5. **Homologar em ambiente de teste do ERP**, depois operar de forma assistida e expandir por fornecedor, com custo, erro e mudança de layout monitorados.
6. Antes de qualquer uso real: reexecutar o pip-audit, fixar hashes das dependências e executar o E2 (integral × blocos) se a decisão exigir.

*Fontes:* [documentacao_executiva.md](documentacao_executiva.md), [relatorio_avaliacao.md](relatorio_avaliacao.md), [discovery.md](discovery.md), [auditoria_dependencias.md](auditoria_dependencias.md), [matriz_rastreabilidade.md](matriz_rastreabilidade.md), [estimativa_impacto_operacional.md](estimativa_impacto_operacional.md).
