# Plano de experimentos adicionais (pós-M5)

Escrito para: quem aprova gastos e conduz a avaliação do PriceFlow (gestor técnico e analista responsável).

**Situação (2026-12-21):** o E1 foi executado, com autorização e teto de US$ 0,50 para a etapa (gasto real US$ 0,154100,
3 chamadas, sem falhas nem repetições; ver `docs/relatorio_avaliacao_m5.md` e `outputs/e1_generalizacao/etapa.json`).
O **E2 não foi executado e não está autorizado**. As estimativas da seção 2 abaixo foram mantidas como estavam antes da
execução; os valores medidos estão no relatório. Toda chamada paga adicional espera aprovação explícita; os custos abaixo são
**estimativas de ordem de grandeza**, com o método declarado, e serão substituídas pela contagem real de
tokens (`python -m priceflow arquivo.pdf --estimar`) antes de cada execução.

## 1. Regras que valem para todos os experimentos

- Cada execução usa o mesmo modelo, contrato (`ExtracaoBloco`), instruções e parâmetros, salvo a variável do
  experimento. Mudou algo? Registre nova versão com `evaluation.registro.registrar_experimento` (rótulo novo;
  o mesmo rótulo não pode ser reutilizado) **antes** de olhar o resultado.
- O gabarito continua isolado: só `evaluation/` o lê; o pipeline de extração não o importa nem o recebe no
  prompt (teste de guardrail).
- Cada resposta bruta é salva e nunca reescrita; cada execução paga passa pelo pipeline (estimativa, teto,
  `outputs/custos.jsonl`).
- Resultados negativos entram no relatório. Número não medido é "não medido".
- Teto de gasto: pedir aprovação antes de ultrapassar US$ 1 acumulado numa etapa.

## 2. E1 — Generalização com os três documentos sintéticos

**Objetivo:** verificar se o pipeline, sem nenhuma alteração, lida com outros layouts e valores.

**Documentos** (já gerados em `evaluation/sinteticos/`, dados inventados, gabarito por construção):

| Id | Layout | Páginas | Combinações | O que testa |
|---|---|---|---|---|
| S1 | tabela textual com colunas | 3 | 15 | nome de produto omitido, continuação, valor sem centavos, "consulte", traço, anomalia de preço sem correção, correção distante do item, promoção cujo preço está só na nota, descontinuação |
| S2 | cartões em blocos de duas colunas | 2 | 13 | marca de nota (*) colada ao nome da opção, vigência com fim, produto que continua com cabeçalho, correção sem valor antigo, promoção com retorno |
| S3 | digitalizado (só imagem, ruído, rotação) | 2 | 15 | leitura visual, traço, "consulte", produto que continua |

**Não é um teste justo para todo caso:** S1 (promoção só na nota) e S2 (correção sem valor antigo) foram escritos
para expor limites conhecidos das regras comerciais da M4; resultado negativo ali é informação, não falha do plano.

**Execução:** estratégia "documento", 1 execução por documento. **Estimativa de custo:** saída ≈ 200 tokens por
combinação (medido no documento do case: 20.931 tokens de saída para 104 combinações) e entrada de 5 a 10 mil
tokens por documento (hipótese; o documento do case usou 15.669 em 5 páginas). Com o preço usado no projeto
(US$ 2 entrada, US$ 10 saída por milhão), cerca de US$ 0,04 a 0,08 por documento, **US$ 0,12 a 0,25 no total**.
Latência: hipótese de 15 a 60 s por documento (no case, 95 s para 20,9 mil tokens de saída, e a latência parece dominada pela saída; não medido nos sintéticos).
**Medidas:** as da seção 8 da especificação, por documento e agregadas, avaliadas com `python -m evaluation`
estendido para vários documentos (mesma comparação por etapa A e B).

## 3. E2 — Documento integral × blocos

**Hipótese a testar (não é conclusão):** processar por blocos melhora cobertura e localiza falhas, ao custo de
mais chamadas e de perda de contexto entre páginas.

| Variação | Descrição |
|---|---|
| A | documento inteiro, uma chamada |
| B1 | blocos de 1 página, contexto aberto repassado ao bloco seguinte |
| B2 | blocos de 2 páginas (se B1 mostrar diferença) |

**Documentos:** o PDF do case, S1 e S2 (S3 por último, por ser só imagem). **Repetições:** 3 por combinação, para
expor variação (3 não dá intervalo de confiança; apresentar cada repetição).
**Fixo:** modelo, contrato, instruções, esforço, `max_tokens`, critérios e gabarito.
**Medidas:** cobertura, precisão, acurácia de preço, registros completos, casos críticos, evidências, chamadas
inválidas, tentativas, tokens, custo, latência (soma das chamadas), pendências.
**Regra de decisão** (arquitetura, seção 6): (1) nenhum preço inventado e todas as exceções críticas sinalizadas;
(2) cobertura e acurácia de preço; (3) em empate, a mais simples; (4) custo e latência.
**Atenção ao critério de empate:** com concordância de 100% da estratégia A no documento do case, B só pode
**igualar** A nele; a diferença, se existir, aparecerá nos sintéticos e nas repetições.

**Estimativa de custo** (hipótese: cada chamada repete instruções e contrato, cerca de 5 mil tokens a mais por
chamada, dado não medido):

| Execução | Chamadas | Custo estimado |
|---|---|---|
| A no case, mais 2 repetições (já existe 1) | 2 | ≈ US$ 0,48 (2 × US$ 0,24, valor medido) |
| B1 no case, 3 repetições | 15 | ≈ US$ 0,70 a 0,95 |
| A e B1 em S1 e S2, 3 repetições cada (A: 6 chamadas; B1: 9 em S1 e 6 em S2) | 21 | ≈ US$ 0,45 a 0,70 |
| **Total E2** | 38 | **≈ US$ 1,6 a 2,1** |

Passa de US$ 1: pedir aprovação em duas etapas (case primeiro, sintéticos depois) e confirmar com `--estimar`.

## 4. E3 — Conferência humana independente do gabarito

O gabarito foi anotado com assistência de IA e a conferência humana independente **não foi confirmada**.
Antes de citar acurácia a terceiros:

1. Dois revisores, sem ver a saída do pipeline, conferem contra o PDF: todos os registros divergentes ou de
   exceção (hoje 10 casos mais 2 divergências) e uma amostra estratificada de pelo menos 30 dos 104 registros,
   cobrindo as quatro páginas com itens e a digitalizada.
2. Registrar por registro: valor lido, tipo, página, decisão (concorda, discorda) e justificativa. Discordância
   entre revisores é resolvida por um terceiro e fica registrada.
3. Reportar a concordância entre revisores e a concordância deles com o gabarito. Corrigir o gabarito em nova
   versão (hash novo) e reavaliar sem mexer no pipeline.

## 5. E4 — Redução do trabalho humano

**Não se conhece o tempo anterior da empresa e nenhum valor foi estimado.** Esta é a metodologia para medi-lo.

**Definições.** Tempo humano ativo = tempo do operador executando a tarefa (cronometrado), excluindo espera pela
IA. Latência da IA não entra como economia. Unidades: minutos por documento e minutos por 100 variantes.

**Fase 1 — baseline AS-IS (processo atual).** 3 a 5 operadores × 3 a 5 documentos comparáveis em tamanho e
complexidade, cronometrando tarefas separadas (leitura e digitação, conferência de exceções, correção, entrega).
Registrar erros e retrabalho (campos errados por documento) com o mesmo gabarito usado na avaliação. Incluir
documentos de diferentes tamanhos para não medir só o caso fácil.

**Fase 2 — simulação controlada TO-BE.** Mesmos operadores e documentos equivalentes (outros documentos de mesmo
perfil, para evitar efeito de memória), usando a saída do pipeline e o fluxo de conferência. Desenho cruzado:
metade dos operadores faz AS-IS antes e metade depois, alternando documentos, para neutralizar aprendizado.
Medir: tempo ativo de revisão (cronômetro da sessão e eventos de `decisoes.jsonl` e `auditoria.jsonl`),
registros aprovados sem edição, editados, rejeitados, erros que escaparam (comparação com o gabarito, depois da
conferência humana independente da E3, ainda pendente) e satisfação do operador (escala curta).

**Fase 3 — operação real.** Instrumentar a aplicação para gravar início e fim de sessão por documento, contagem
de decisões e tempo entre decisões (intervalos longos são pausa, não trabalho: usar o cronômetro de sessão, não só
a diferença de timestamps), divergências pós-publicação e atraso de atualização. Amostrar por mês, com
sazonalidade, e comparar com o baseline.

**Cálculo** (especificação, seção 2.3): economia de horas = (tempo humano médio antes − depois) × volume mensal
÷ 60; benefício bruto = horas × custo-hora carregado (a confirmar); benefício líquido = bruto − custos
recorrentes (IA, infraestrutura, manutenção). Custo-hora e volume mensal são dados do cliente: sem eles, não
calcular valor monetário.

**Cuidados.** Amostra pequena não generaliza; reportar mediana e dispersão, não só a média; não comparar
documentos de perfis diferentes; separar tempo de aprendizado; declarar quem foi o operador e a experiência.

## 6. E5 — Melhorias candidatas (cada uma em nova versão experimental)

Não implementadas na M5, para não ajustar o pipeline ao gabarito sem registro:

| Id | Mudança candidata | Motivo (evidência) | Como avaliar |
|---|---|---|---|
| M-1 | separar marca de nota (`*`, `†`, `¹`) do nome da opção | divergência medida no documento do case; S2 reproduz o caso | métricas de campo e chave em S2 e no case, sem regressão |
| M-2 | `vigencia_fim` do registro refletir o período vigente, ou documentar `periodos` como fonte | divergência de representação medida | testes de exportação e publicação |
| M-3 | aplicar promoção cujo preço aparece só na nota (S1) e correção sem valor antigo (S2) | limites conhecidos das regras da M4 | casos críticos em S1 e S2; manter alerta quando houver ambiguidade |
| M-4 | convenção de `origem_preco` para registros sem preço | diferença de convenção entre pipeline e gabarito | alinhar com o responsável do gabarito |

## 7. Ordem sugerida e critério de parada

1. E3 em paralelo (não custa chamada). 2. E1 (≈ US$ 0,25 no máximo). 3. E2 no case. 4. E2 nos sintéticos.
5. E4 fase 1. Parar e relatar se: houver preço inventado; uma exceção crítica não for sinalizada; o custo
acumulado passar do teto aprovado; ou uma resposta for truncada ou inválida de forma recorrente.
