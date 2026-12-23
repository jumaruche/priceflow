# Estimativa de impacto operacional (projeção, não medição)

> **Este documento é uma projeção.** Nenhum tempo humano foi medido: nem o do processo manual, nem o do processo assistido. O PriceFlow mediu apenas o que a máquina faz (tempo e custo da chamada à IA, contagens de registros). Todo tempo humano abaixo é **hipótese operacional**, escolhida para ilustrar a ordem de grandeza e para mostrar de que premissas o ganho depende. Ele **não** prova economia. A medição real está prevista em [roteiro_medicao_trabalho_humano.md](roteiro_medicao_trabalho_humano.md).

## 1. O que foi medido e o que é hipótese

| Dado | Valor | Origem | Natureza |
|---|---|---|---|
| Páginas do documento | 5 | PDF do case | **medido** |
| Combinações produto × variação | 104 | saída do protótipo (v3) | **medido** (concordância com gabarito anotado com IA; não é acurácia certificada) |
| Registros `consistente` / `pendente` / `aprovado` | 72 / 32 / 0 | lote do case, versão v3 | **medido** |
| Latência da chamada à IA | 95,33 s (≈ 1,6 min) | uma execução registrada | **medido** (uma execução, sem variância) |
| Processamento local (conversão, regras, validação) | 0,15 s | uma execução registrada | **medido** |
| Custo de IA do documento | US$ 0,240648 | 15.669 tokens de entrada e 20.931 de saída, por tabela de preços | **medido** pelo pipeline; **não conferido na fatura** |
| Tempo de leitura e interpretação manual (10 min) | 10 min | — | **hipótese** |
| Transcrição manual (30 s por registro) | 52 min | — | **hipótese** |
| Conferência manual (15 s por registro) | 26 min | — | **hipótese** |
| Exceções comerciais no manual (10 min) | 10 min | — | **hipótese** |
| Preparação e importação (2 min) | 2 min | — | **hipótese** |
| Conferência dos consistentes (≈ 5 s por registro) | 6 min | — | **hipótese** |
| Revisão dos pendentes (≈ 30 s por registro) | 16 min | — | **hipótese** |
| Aprovação final e exportação | 4,4 min | — | **hipótese** |
| Volume de documentos, custo-hora do operador, manutenção, infraestrutura | — | — | **a levantar** com o cliente |

**Nenhuma pessoa aprovou qualquer registro do PDF do case.** A coluna "assistido" abaixo descreve o que *seria* feito, não o que foi feito.

## 2. Cenário-base: um documento como o do case

Documento hipotético com as mesmas características do case (5 páginas, 104 combinações), seguindo a distribuição de status que o protótipo produziu: 72 `consistente` e 32 `pendente`.

### 2.1 Processo manual (hipótese)

| Etapa | Cálculo | Minutos |
|---|---|---|
| Leitura e interpretação inicial | premissa | 10,0 |
| Transcrição | 104 registros × 30 s = 3.120 s | 52,0 |
| Conferência | 104 registros × 15 s = 1.560 s | 26,0 |
| Tratamento de exceções comerciais | premissa | 10,0 |
| **Total manual** | | **98,0** |

### 2.2 Processo assistido (hipótese, exceto a linha da IA)

| Etapa | Cálculo | Minutos |
|---|---|---|
| Preparação e importação | premissa | 2,0 |
| Processamento da IA | 95,33 s ≈ 1,6 min (**medido**) | 1,6 |
| Conferência dos 72 `consistente` | 72 × 5 s = 360 s | 6,0 |
| Revisão dos 32 `pendente` | 32 × 30 s = 960 s | 16,0 |
| Aprovação final e exportação | premissa | 4,4 |
| **Total assistido** | | **30,0** |

`consistente` **não** é `aprovado`: o registro só passa a `aprovado` quando uma pessoa identificada decide. A linha "conferência dos 72 consistentes" é o tempo dessa conferência. Preço suspeito e alerta crítico só são aprovados com a fonte que os resolve, e o tempo de obtê-la (por exemplo, perguntar ao fornecedor) **não** está incluído.

### 2.3 Resultados projetados

| Indicador | Cálculo | Resultado |
|---|---|---|
| Economia por documento | 98,0 − 30,0 | **68,0 min** |
| Redução de tempo | 68 ÷ 98 | **69,4%** |
| Economia a cada 100 documentos | 100 × 68 min = 6.800 min ÷ 60 | **≈ 113,3 h** |
| Custo de IA a cada 100 documentos semelhantes | 100 × US$ 0,240648 | **≈ US$ 24** (US$ 24,06) |

O custo de IA é uma **extrapolação linear de uma única execução**. Ele supõe documentos do mesmo tamanho e da mesma complexidade, o mesmo modelo, nenhuma repetição por falha e preços de tabela inalterados. Documentos maiores, digitalizados ou com layout difícil podem custar mais; isso **não foi medido**. Cerca de 87% do custo da execução registrada vem dos tokens de saída (a transcrição).

## 3. Sensibilidade

### 3.1 Três cenários para a conferência humana no processo assistido

Variam só os dois tempos de conferência. O processo manual fica em 98,0 min, e as demais linhas do assistido não mudam (2,0 + 1,6 + 4,4 = 8,0 min).

| Cenário | Por `consistente` | Por `pendente` | Conferência dos 72 | Revisão dos 32 | Total assistido | Economia por documento | Redução | A cada 100 documentos |
|---|---|---|---|---|---|---|---|---|
| Conservador | 10 s | 60 s | 12,0 min | 32,0 min | **52,0 min** | 46,0 min | 46,9% | ≈ 76,7 h |
| Intermediário (base) | 5 s | 30 s | 6,0 min | 16,0 min | **30,0 min** | 68,0 min | 69,4% | ≈ 113,3 h |
| Otimista | 3 s | 20 s | 3,6 min | 10,7 min | **22,3 min** | 75,7 min | 77,3% | ≈ 126,2 h |

Cálculos: conservador, 72 × 10 s = 720 s = 12,0 min e 32 × 60 s = 1.920 s = 32,0 min, total 8,0 + 12,0 + 32,0 = 52,0. Otimista, 72 × 3 s = 216 s = 3,6 min e 32 × 20 s = 640 s ≈ 10,7 min, total 8,0 + 3,6 + 10,7 ≈ 22,3. A economia a cada 100 documentos é `100 × economia ÷ 60`.

### 3.2 E se o processo manual for mais rápido ou mais lento?

O processo manual é a premissa menos conhecida. A tabela mostra a **redução de tempo** para três manuais e os três cenários acima.

| Processo manual | Total manual | Conservador (52,0) | Intermediário (30,0) | Otimista (22,3) |
|---|---|---|---|---|
| Rápido (20 s de transcrição e 10 s de conferência por registro) | 72,0 min | 27,8% | 58,3% | 69,1% |
| Base (30 s e 15 s) | 98,0 min | 46,9% | 69,4% | 77,3% |
| Lento (45 s e 20 s) | 132,7 min | 60,8% | 77,4% | 83,2% |

Nas três linhas, leitura inicial e exceções ficam em 10 min cada.

### 3.3 Cenário de estresse: quase tudo pendente

No case, 32 de 104 registros ficaram `pendente` (30,8%). Nos três documentos sintéticos avaliados, **todos** os registros ficaram `pendente` na v3 (15 de 15, 13 de 13 e 15 de 15). O sistema prefere sinalizar a adivinhar (por exemplo, um atributo de coluna sem rótulo), e isso custa revisão. Se um documento real se comportar assim, a economia cai:

| Cenário | Cálculo (assistido) | Total assistido | Economia por documento | Redução |
|---|---|---|---|---|
| 104 pendentes a 20 s | 8,0 + 104 × 20 s (34,7) | 42,7 min | 55,3 min | 56,5% |
| 104 pendentes a 30 s | 8,0 + 104 × 30 s (52,0) | 60,0 min | 38,0 min | 38,8% |
| 104 pendentes a 60 s | 8,0 + 104 × 60 s (104,0) | 112,0 min | **−14,0 min** | **−14,3%** (perda) |

A conclusão que vale é condicional: **o ganho depende da fração de registros pendentes e do tempo por registro pendente.** O protótipo ainda não mediu nenhum dos dois com pessoas, e a fração de pendentes em documentos novos é desconhecida (generalização não medida).

## 4. Benefício líquido

Para decidir se o projeto compensa, o tempo economizado precisa entrar numa conta com os custos recorrentes e o investimento.

```
BL_mês = V × [ ((T_man − T_ass) ÷ 60) × C_h − C_API ] − ( M + I + A ÷ n )
```

| Símbolo | Significado | Origem |
|---|---|---|
| `BL_mês` | benefício líquido mensal | resultado |
| `V` | documentos por mês | **a levantar** |
| `T_man`, `T_ass` | minutos por documento, manual e assistido | hipóteses das seções 2 e 3; **medir** no piloto |
| `C_h` | custo-hora do operador, com encargos | **a levantar** |
| `C_API` | custo de IA por documento | US$ 0,240648 no case (**medido**, por tabela de preços); recalcular por documento no piloto |
| `M` | manutenção mensal: correções, mudança de layout, atualização de dependências e do modelo, suporte | **a levantar** |
| `I` | infraestrutura mensal: hospedagem, autenticação, armazenamento, backup, monitoramento | **a levantar** |
| `A` e `n` | investimento inicial (piloto, integração com ERP, treinamento) e meses de amortização | **a levantar** |

Todos os valores na mesma moeda (converter o custo de IA, que é em dólares). Um termo opcional, `V × (E_man − E_ass) × C_erro`, representaria o custo dos erros de preço evitados ou introduzidos. **Não há dado** para estimá-lo: a taxa de erro dos dois processos não foi medida.

O volume mínimo para o projeto se pagar é:

```
V* = ( M + I + A ÷ n ) ÷ [ ((T_man − T_ass) ÷ 60) × C_h − C_API ]
```

### Exemplo numérico com valores arbitrários

Os valores abaixo **não vêm de nenhum cliente**. Servem só para mostrar a conta: `C_h` = US$ 12 por hora, `V` = 40 documentos por mês, `M` = US$ 100 e `I` = US$ 30 por mês, `A` = 0 (ignorado).

| Cenário | Economia de tempo por documento | Valor do tempo (× US$ 12 ÷ 60) | Menos custo de IA | Líquido por documento | `BL_mês` (× 40 − 130) | `V*` |
|---|---|---|---|---|---|---|
| Intermediário | 68 min | US$ 13,60 | US$ 0,24 | US$ 13,36 | **US$ 404,37** | ≈ 10 documentos |
| Conservador | 46 min | US$ 9,20 | US$ 0,24 | US$ 8,96 | **US$ 228,37** | ≈ 15 documentos |

A leitura útil do exemplo não é o valor absoluto, e sim a estrutura: com estas premissas, o **custo de IA é pequeno perto do valor do tempo humano**, e o resultado é governado por volume, tempo por registro pendente e custos fixos de manutenção e infraestrutura. Ele mostra também por que o piloto precisa medir o tempo real antes de qualquer promessa de retorno.

## 5. Como transformar hipótese em medição

1. Cronometrar o processo manual atual e o assistido com a mesma pessoa, em documentos equivalentes, seguindo [roteiro_medicao_trabalho_humano.md](roteiro_medicao_trabalho_humano.md).
2. Registrar a fração de `pendente` por fornecedor e por formato (generalização).
3. Registrar o custo real por documento (e conferi-lo na fatura).
4. Levantar `V`, `C_h`, `M`, `I` e `A` com o cliente.
5. Medir erros de preço pós-publicação nos dois processos (modo sombra), para preencher o termo de erro.

## 6. Limites desta estimativa

- Um único documento (o do case) e uma única execução da IA: nada sobre variação entre execuções ou entre fornecedores.
- Os tempos humanos são ilustrativos. O ganho projetado muda de sinal em condições plausíveis (seção 3.3).
- A conferência da IA tem como referência um gabarito anotado com assistência de IA e sem conferência humana independente. Registros `consistente` e `pendente` descrevem o que o sistema sinalizou, não o que está certo.
- Não inclui o tempo de consulta ao fornecedor, de integração com ERP, de treinamento nem de atendimento a erros.
- O custo de IA é por tabela de preços, não é a fatura.
