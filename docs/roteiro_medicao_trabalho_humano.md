# Roteiro de medição do trabalho humano (experimento controlado)

Escrito para: a pessoa que vai executar a medição e quem vai interpretá-la (gestor técnico e analista responsável).

**Situação: este roteiro não foi executado.** Existe só um tempo informado fora do protocolo: uma conferência humana de 46 min
(uma pessoa, uma sessão, escopo não registrado). O tempo do processo manual real da empresa **não foi cronometrado**; o valor
usado nas projeções (98 min) é uma estimativa. Este roteiro só prepara a medição; quem executa é uma **pessoa**, não o assistente de IA
nem qualquer script que simule tempo.

> **Como os resultados devem ser chamados:** "experimento controlado, executado por uma pessoa em condição de teste".
> **Não** são indicadores reais da empresa, não representam o processo da empresa e não permitem afirmar economia de tempo em operação.

## 1. O que se mede

Quatro tempos, cada um por documento e por pessoa:

| Etapa (`--etapa`) | Tarefa da pessoa | Começa | Termina |
|---|---|---|---|
| `transcricao_manual` | Digitar numa planilha vazia os registros do PDF (código, opção, preço, vigência), **sem a ferramenta** | ao abrir o PDF | planilha preenchida e relida |
| `conferencia_com_ferramenta` | Conferir, contra o PDF, os registros que a ferramenta extraiu (planilha de conferência) | ao abrir a planilha de conferência | todos os registros conferidos (corretos ou marcados) |
| `resolucao_de_excecoes` | Tratar os alertas da ferramenta: buscar a fonte, confirmar com o fornecedor (ou registrar que não há), editar ou rejeitar | ao abrir a primeira exceção | última exceção com decisão registrada |
| `aprovacao` | Aprovar/rejeitar os registros restantes e fechar o lote | ao iniciar a aprovação | lote fechado (aprovado ou `PARCIAL`) |

O tempo de **extração pela API** (latência) já é medido pelo pipeline e fica à parte: não entra nas quatro etapas humanas.

## 2. Desenho

- **Participantes:** quantas pessoas forem possíveis; cada uma recebe um código (`P01`, `P02`…). Não registrar nome completo.
  Com poucas pessoas não há intervalo de confiança: apresentar cada medição, não só a média.
- **Documentos:** os que a pessoa ainda não conhece. O PDF do case e os sintéticos têm tamanhos diferentes (104, 15, 13 e 15 combinações);
  comparar **segundos por registro**, e só entre etapas medidas no **mesmo documento**.
- **Ordem alternada (cruzada):** metade das pessoas faz primeiro a transcrição manual, metade primeiro a conferência com a ferramenta,
  **em documentos diferentes**, para que ninguém confira um documento que já digitou (o aprendizado distorceria o tempo).
  Se isso não for possível, declarar a limitação no relatório.
- **Instrução igual para todos:** mesma descrição das tarefas, mesma planilha modelo, sem tempo-limite.
- **Preparação:** a pessoa lê a instrução **antes** de iniciar o cronômetro; o tempo de leitura não conta.
- **Interrupções:** se houver pausa, anotar na observação (e, se possível, repetir a medição); não descontar tempo por estimativa.

## 3. Como executar (cada medição)

```powershell
# a pessoa marca o início e o fim (dois Enter); o programa só mede o intervalo
.venv\Scripts\python -m evaluation medir --participante P01 --etapa transcricao_manual --documento S1
.venv\Scripts\python -m evaluation medir --participante P01 --etapa conferencia_com_ferramenta --documento S2
.venv\Scripts\python -m evaluation medir --participante P01 --etapa resolucao_de_excecoes --documento S2
.venv\Scripts\python -m evaluation medir --participante P01 --etapa aprovacao --documento S2

# resumo (etapa sem medição aparece como "não medido")
.venv\Scripts\python -m evaluation medir-resumo
```

O programa pede a confirmação de que quem executa é uma pessoa e pergunta quantos registros foram tratados. Os dados ficam em
`outputs/medicao_humana/medicoes.jsonl` (pasta ignorada pelo Git). Se a pessoa usar cronômetro externo, o módulo
`evaluation.medicao_humana.registrar_tempo_informado` registra o tempo como "informado_pela_pessoa".

## 4. Regras que não podem ser quebradas

- **Decisão humana nunca é simulada.** As aprovações, rejeições e edições da etapa `aprovacao` e de `resolucao_de_excecoes` são tomadas
  pela pessoa identificada, na ferramenta de revisão. Nenhuma aprovação sobre o PDF do case é feita pelo assistente.
- O programa **não gera, completa nem estima** tempos. Sem registro: "não medido".
- A medição da `conferencia_com_ferramenta` usa as saídas já congeladas (sem nova chamada paga).
- Se a pessoa, ao conferir, encontrar erro que a ferramenta não sinalizou, anotar na observação (é achado de qualidade, não de tempo).
- O gabarito não é mostrado à pessoa durante a medição (ela confere contra o PDF), e a comparação com o gabarito é feita depois, em `evaluation/`.
- Todo relatório com esses números repete o rótulo do experimento controlado e as limitações abaixo.

## 5. O que fazer com os resultados

- Por etapa: segundos por registro (agregado, mediana das medições, mínimo e máximo), número de medições e de pessoas.
- Comparação transcrição manual × conferência com a ferramenta, só no mesmo documento; informar a latência da extração à parte.
- **Não** extrapolar para volume mensal, custo de mão de obra nem economia da empresa: isso exige o processo real, que não foi medido.
- Registrar no relatório de avaliação, em seção própria, com o rótulo "experimento controlado".

## 6. Limitações declaradas desde já

- Poucas pessoas, poucos documentos, sem intervalo de confiança.
- Documentos sintéticos têm gabarito escrito por construção e sem conferência humana independente; o PDF do case tem gabarito anotado com assistência de IA e sem conferência humana independente confirmada.
- A transcrição manual e a conferência medem tarefas parecidas, não idênticas.
- Efeito de aprendizado e de fadiga entre etapas, mesmo com a ordem alternada.
- O ambiente de teste não reproduz o contexto real (interrupções, volume, outros fornecedores).
