# Estimativa de impacto operacional (projeção atualizada com uma medição parcial)

> **Este documento continua sendo uma projeção.** Desde 23/12/2026 ele incorpora **uma** medição humana: a conferência durou **46 minutos**, tempo informado por quem a realizou (uma pessoa, uma sessão). O tempo do **processo manual** (98 min) e das demais etapas humanas (preparação, aprovação e exportação) **continua estimado**, e o processo manual **nunca foi cronometrado**. Por isso a redução de **44,9%** é uma **projeção, não um resultado observado**. A medição controlada do processo manual e do assistido está prevista em [roteiro_medicao_trabalho_humano.md](roteiro_medicao_trabalho_humano.md).

## 1. O que foi medido, o que foi informado e o que é estimado

| Indicador | Valor | Natureza |
|---|---:|---|
| Páginas do documento | 5 | **medido** |
| Combinações produto × variação | 104 | **medido** (concordância com gabarito anotado com IA; não é acurácia certificada) |
| Registros `consistente` / `pendente` / `aprovado` | 72 / 32 / 0 | **medido** (versão v3) |
| Latência da chamada à IA | 95,33 s (≈ 1,6 min) | **medido** (uma execução, sem variância) |
| Processamento local (conversão, regras, validação) | 0,15 s | **medido** |
| Custo de IA do documento | US$ 0,240648 | **medido** pelo pipeline (15.669 tokens de entrada e 20.931 de saída, por tabela de preços; **não conferido na fatura**) |
| **Conferência humana** | **46 min** | **medido (informado)**: uma pessoa, uma sessão; sem registro no repositório |
| Processo manual completo | 98 min | **estimado** (não cronometrado) |
| Preparação e importação | 2 min | **estimado** |
| Aprovação final e exportação | 4,4 min | **estimado** |
| Processo assistido total | 54 min | **projeção atualizada** (mistura de medido e estimado) |
| Economia potencial por documento | 44 min | **projetada** |
| Redução potencial de tempo | 44,9% | **projetada** |
| Economia a cada 100 documentos semelhantes | 73,3 h | **projetada** |
| Custo de IA a cada 100 documentos semelhantes | US$ 24,06 | **projetado** (extrapolação linear de uma execução) |
| Volume de documentos, custo-hora do operador, manutenção, infraestrutura | — | **a levantar** com o cliente |

### O que os 46 minutos são e o que não são

- São o tempo de **conferência humana**, e só isso. Não incluem preparação, importação, aprovação final nem exportação, e essas etapas **não foram medidas**.
- **Não** significam que houve aprovação formal dos registros: o lote do case não tem nenhum evento de revisão e tem 0 registros `aprovado`. `consistente` não é `aprovado`.
- **Não** validam o gabarito, que foi anotado com assistência de IA e continua sem conferência humana independente.
- **Não** medem o processo manual. A comparação com os 98 min é entre uma medição parcial e uma estimativa.
- O escopo exato da sessão (quantos registros foram revisados e com qual ferramenta) **não está registrado**: confirmar antes de usar o número em decisões.
- É um único valor. Não há variação entre pessoas, entre documentos nem efeito de aprendizado.

## 2. Cenário-base atualizado: um documento como o do case

Documento com as mesmas características do case (5 páginas, 104 combinações; 72 `consistente` e 32 `pendente`).

### 2.1 Processo manual (estimado, não cronometrado)

| Etapa | Cálculo | Minutos |
|---|---|---|
| Leitura e interpretação inicial | premissa | 10,0 |
| Transcrição | 104 registros × 30 s = 3.120 s | 52,0 |
| Conferência | 104 registros × 15 s = 1.560 s | 26,0 |
| Tratamento de exceções comerciais | premissa | 10,0 |
| **Total manual** | | **98,0** |

### 2.2 Processo assistido (parte medida, parte estimada)

| Etapa | Cálculo | Minutos | Natureza |
|---|---|---:|---|
| Preparação e importação | premissa | 2,0 | estimado |
| Processamento da IA | 95,33 s ≈ 1,6 min | 1,6 | medido |
| **Conferência humana** | informada | **46,0** | **medido (informado)** |
| Aprovação final e exportação | premissa | 4,4 | estimado |
| **Total assistido** | 2,0 + 1,6 + 46,0 + 4,4 | **54,0** | projeção atualizada |

### 2.3 Resultados projetados

| Indicador | Cálculo | Resultado |
|---|---|---|
| Economia por documento | 98,0 − 54,0 | **44,0 min** |
| Redução de tempo | 44 ÷ 98 | **44,9%** |
| Economia a cada 100 documentos | 100 × 44 min = 4.400 min ÷ 60 | **≈ 73,3 h** |
| Custo de IA a cada 100 documentos semelhantes | 100 × US$ 0,240648 | **US$ 24,06** |

O custo de IA supõe documentos do mesmo tamanho e da mesma complexidade, o mesmo modelo, nenhuma repetição por falha e preços de tabela inalterados. Cerca de 87% dele vem dos tokens de saída (a transcrição). O comportamento com documentos maiores, digitalizados ou de layout difícil **não foi medido**.

## 3. Da estimativa inicial à medição

A primeira versão deste documento (22 e 23/12/2026) estimava a conferência assistida em **22 min** (6 min para os 72 `consistente`, a 5 s cada, mais 16 min para os 32 `pendente`, a 30 s cada). A medição informada permitiu refinar a projeção:

| Indicador | Projeção inicial (histórica, anterior à medição humana) | Projeção atualizada |
|---|---:|---:|
| Conferência humana | 22 min (hipótese) | **46 min (medido, informado)** |
| Processo assistido total | 30 min | **54 min** |
| Economia por documento | 68 min | **44 min** |
| Redução de tempo | 69,4% | **44,9%** |
| Economia a cada 100 documentos | 113,3 h | **73,3 h** |
| Custo de IA a cada 100 documentos | US$ 24,06 | US$ 24,06 |

O que a comparação mostra:

- A conferência real ficou **24 min (109%) acima** da hipótese: 46 min equivalem a cerca de 26,5 s por registro em média, contra 12,7 s presumidos. A projeção inicial era otimista, e os números iniciais **não devem mais ser citados como expectativa**.
- A conferência assistida (46 min) é **maior** que a conferência do processo manual estimada em 26 min. As atividades não são equivalentes (a assistida inclui ler evidências e decidir os pendentes), mas isso mostra que o ganho projetado vem de **evitar a transcrição** (52 min estimados), e não de conferir mais rápido. A estimativa da transcrição manual é, por isso, o número mais importante a cronometrar.
- Os 46 min ficaram um pouco **acima** do cenário conservador da projeção inicial (44 min de conferência, total de 52 min): o resultado caiu na região do pior caso previsto, não na do caso-base.

## 4. Tempo humano ativo e latência da API

São grandezas diferentes e não se somam como economia.

- **Latência da API (95,33 s):** tempo de espera da máquina. Não é trabalho humano e **não é economia de tempo**: o processo manual não tem essa etapa.
- **Tempo humano ativo:** o que a pessoa executa. No cenário assistido, 2,0 + 46,0 + 4,4 = **52,4 min**.
- O total de **54 min** é o tempo **decorrido**, que inclui a espera de 1,6 min. Ele é o indicador adotado (44 min e 44,9%).
- Só se a pessoa puder usar a espera em outra tarefa vale olhar o tempo ativo: 98,0 − 52,4 = 45,6 min, ou 46,5%. É uma leitura de apoio; o indicador oficial é o do tempo decorrido.

## 5. Sensibilidade

### 5.1 Três cenários para a conferência humana (processo manual fixo em 98,0 min)

Há **uma** medição. Os cenários variam **±30%** em torno dela, por escolha arbitrária, só para mostrar a sensibilidade. As demais linhas ficam fixas (2,0 + 1,6 + 4,4 = 8,0 min).

| Cenário | Conferência humana | Total assistido | Economia por documento | Redução | A cada 100 documentos |
|---|---:|---:|---:|---:|---:|
| Otimista (−30%, ≈ 32 min) | 32 min | **40,0 min** | 58,0 min | 59,2% | ≈ 96,7 h |
| **Base (medido)** | **46 min** | **54,0 min** | **44,0 min** | **44,9%** | **≈ 73,3 h** |
| Conservador (+30%, ≈ 60 min) | 60 min | **68,0 min** | 30,0 min | 30,6% | ≈ 50,0 h |

Cálculo: total = 8,0 + conferência; economia = 98,0 − total; redução = economia ÷ 98,0; horas = 100 × economia ÷ 60.

### 5.2 E se o processo manual for mais rápido ou mais lento?

O processo manual é a premissa menos conhecida. A tabela mostra a **redução de tempo** para três manuais.

| Processo manual | Total manual | Otimista (40,0) | Base (54,0) | Conservador (68,0) |
|---|---|---:|---:|---:|
| Rápido (20 s de transcrição e 10 s de conferência por registro) | 72,0 min | 44,4% | 25,0% | 5,6% |
| Base (30 s e 15 s) | 98,0 min | 59,2% | 44,9% | 30,6% |
| Lento (45 s e 20 s) | 132,7 min | 69,8% | 59,3% | 48,7% |

Nas três linhas, leitura inicial e exceções ficam em 10 min cada. **Ponto de equilíbrio:** com o assistido em 54,0 min, o projeto **não economiza tempo** se o processo manual real levar 54 min ou menos por documento. O manual estimado de 98 min deixa uma folga de 44 min; um manual 45% mais rápido que o estimado a elimina.

### 5.3 Estresse: documento com quase todos os registros `pendente`

No case, 32 de 104 registros ficaram `pendente` (30,8%). Nos três documentos sintéticos, **todos** ficaram `pendente` na v3 (15 de 15, 13 de 13 e 15 de 15). A medição de 46 min não separa o tempo dos `consistente` do dos `pendente`; para ilustrar, supõe-se que cada `consistente` custe `c` segundos e atribui-se o resto aos 32 `pendente` (**hipótese de ilustração**):

| `c` (por `consistente`) | Implica, por `pendente` | Conferência com 104 `pendente` | Total assistido | Redução |
|---|---:|---:|---:|---:|
| 5 s | 75,0 s | 130,0 min | 138,0 min | **−40,8%** |
| 10 s | 63,8 s | 110,5 min | 118,5 min | **−20,9%** |
| 15 s | 52,5 s | 91,0 min | 99,0 min | **−1,0%** |

Cálculo: por `pendente` = (2.760 s − 72 × `c`) ÷ 32; conferência = 104 × esse valor ÷ 60; total = 8,0 + conferência. Se um documento real se comportar como os sintéticos, o processo assistido pode levar **tanto quanto ou mais que** o manual estimado. O ganho depende da fração de `pendente`, que é desconhecida para documentos novos (generalização não medida).

## 6. Benefício líquido

```
BL_mês = V × [ ((T_man − T_ass) ÷ 60) × C_h − C_API ] − ( M + I + A ÷ n )

V* = ( M + I + A ÷ n ) ÷ [ ((T_man − T_ass) ÷ 60) × C_h − C_API ]
```

| Símbolo | Significado | Origem |
|---|---|---|
| `BL_mês` | benefício líquido mensal | resultado |
| `V` | documentos por mês | **a levantar** |
| `T_man`, `T_ass` | minutos por documento, manual e assistido | `T_man` = 98 (estimado); `T_ass` = 54 (projeção atualizada, com 46 medidos) |
| `C_h` | custo-hora do operador, com encargos | **a levantar** |
| `C_API` | custo de IA por documento | US$ 0,240648 no case (**medido**, por tabela de preços) |
| `M` | manutenção mensal: correções, mudança de layout, dependências e modelo, suporte | **a levantar** |
| `I` | infraestrutura mensal: hospedagem, autenticação, armazenamento, backup, monitoramento | **a levantar** |
| `A` e `n` | investimento inicial (piloto, integração com ERP, treinamento) e meses de amortização | **a levantar** |

Todos os valores na mesma moeda (converter o custo de IA, que é em dólares). Um termo opcional, `V × (E_man − E_ass) × C_erro`, representaria o custo dos erros de preço evitados ou introduzidos; **não há dado** para estimá-lo.

### Exemplo numérico com valores arbitrários

Os valores abaixo **não vêm de nenhum cliente**: `C_h` = US$ 12 por hora, `V` = 40 documentos por mês, `M` = US$ 100 e `I` = US$ 30 por mês, `A` = 0 (ignorado). Só os tempos e o custo de IA vêm deste documento.

| Cenário | Economia por documento | Valor do tempo (× US$ 12 ÷ 60) | Menos custo de IA | Líquido por documento | `BL_mês` (× 40 − 130) | `V*` |
|---|---:|---:|---:|---:|---:|---|
| Otimista (40,0 min) | 58 min | US$ 11,60 | US$ 0,24 | US$ 11,36 | **US$ 324,37** | ≈ 12 documentos por mês |
| **Base (54,0 min)** | **44 min** | **US$ 8,80** | **US$ 0,24** | **US$ 8,56** | **US$ 212,37** | **≈ 16 documentos por mês** |
| Conservador (68,0 min) | 30 min | US$ 6,00 | US$ 0,24 | US$ 5,76 | **US$ 100,37** | ≈ 23 documentos por mês |

Com a projeção inicial (assistido em 30 min), o exemplo dava US$ 404,37 por mês e `V*` ≈ 10; é um valor **histórico**. O custo de IA segue pequeno perto do valor do tempo humano, e o resultado é governado por volume, tempo de conferência e custos fixos.

## 7. Como seguir

1. Cronometrar o processo manual atual, o ponto mais incerto, e repetir a conferência assistida com mais pessoas e documentos equivalentes, seguindo [roteiro_medicao_trabalho_humano.md](roteiro_medicao_trabalho_humano.md). Registrar o escopo de cada sessão.
2. Medir preparação, aprovação e exportação (hoje estimadas) e separar o tempo dos `consistente` do dos `pendente`.
3. Registrar a fração de `pendente` por fornecedor e formato.
4. Registrar o custo real por documento e conferi-lo na fatura.
5. Levantar `V`, `C_h`, `M`, `I` e `A` com o cliente.
6. Medir erros de preço pós-publicação nos dois processos (modo sombra).

## 8. Limites desta estimativa

- Um documento, uma execução da IA e **uma** medição humana, informada: sem variação entre execuções, fornecedores ou pessoas.
- O processo manual é estimado e nunca foi cronometrado: a redução de 44,9% **não é resultado observado**.
- O resultado muda de sinal em condições plausíveis (seções 5.2 e 5.3).
- O gabarito foi anotado com assistência de IA e não tem conferência humana independente. Nenhum registro do case foi aprovado; `consistente` e `pendente` descrevem o que o sistema sinalizou, não o que está certo.
- Não inclui consulta ao fornecedor, integração com ERP, treinamento nem tratamento de erros.
- O custo de IA é por tabela de preços, não é a fatura.
