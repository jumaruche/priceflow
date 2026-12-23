# Roteiro de demonstração (cerca de 5 minutos)

Escrito para: quem vai apresentar o PriceFlow (ensaio e apresentação ao vivo) e para quem assistir e precisa saber de onde vêm os dados.

**Tempos estimados, não cronometrados por uma pessoa.** Ensaie uma vez antes. Esta demonstração **não chama a API**, **não precisa de chave** e usa só dados **inventados**.

## 0. O que dizer na abertura (15 s)

> "Tudo o que vou mostrar vem de três documentos **sintéticos, inventados** por nós. As respostas da IA são **armazenadas** de uma execução real anterior; nada é processado agora. As aprovações que eu fizer são **simuladas**, feitas por uma pessoa fictícia, e ficam numa cópia dos dados. O PDF do case, com 104 combinações, eu mostro só pela planilha, e **nenhum registro dele foi aprovado**."

## 1. Origem dos dados e das decisões (deixe visível)

| Elemento | Origem | Real ou simulado |
|---|---|---|
| Documentos S1 (tabela), S2 (cartões em blocos), S3 (digitalizado) | `demo/`, gerados por `evaluation/sinteticos`; fornecedores e produtos **inexistentes** | inventados |
| Leitura da IA | resposta bruta de **uma execução real** (modelo `claude-sonnet-5-5`, E1, 21/12/2026), guardada | **real**, armazenada (chip "Demonstração: execução armazenada") |
| Reconciliação, alertas, evidências, vigências | código atual do PriceFlow (v3), executado ao abrir | real (local, sem custo) |
| Aprovações, rejeições e justificativas feitas durante a demonstração | "Pessoa Fictícia de Teste" | **simuladas** |
| Fonte do preço suspeito ("e-mail do fornecedor") | digitada na hora | **simulada**: o fornecedor não existe |
| Arquivos gerados na demonstração | `outputs/_demonstracao/`, com `_DEMONSTRACAO` no nome | cópia de teste, separada dos dados reais |
| Planilha do case (104 combinações) | `entrega/PriceFlow_Conferencia_CASE_104_combinacoes_NAO_APROVADA.xlsx` | real, da resposta salva; **sem nenhuma decisão humana** |

## 2. Antes de começar (2 min antes, fora do tempo)

```powershell
.venv\Scripts\python -m streamlit run app.py
```

1. Abra o endereço mostrado (normalmente `http://localhost:8501`).
2. Na barra lateral: ligue **Modo demonstração**; em **Responsável pela conferência** digite `Pessoa Fictícia de Teste`.
3. Clique em **Reiniciar demonstração** (descarta decisões de ensaios anteriores).
4. Deixe aberta, em outra janela, a planilha do case (aba **Resumo**).
5. Plano B se a interface falhar: capturas em `docs/m6_capturas/` e a planilha do case.

## 3. Cenas

### Cena 1 — Carregar um processamento existente (0:15 a 1:00)
**Tela:** `1 · Importação`.
1. Mostre a lista de processamentos armazenados e abra **`sintetico_1_tabela_textual.pdf`** (clique em **Abrir**).
2. Aponte o chip de origem (**Demonstração**) e a identificação: fornecedor (Marcenaria Aurora), versão (Lista de preços nº 12), vigência, 3 páginas.
3. Diga: "abrir uma resposta salva é local, gratuito e nunca chama a API; extrair um PDF novo exigiria estimar o custo e confirmar".

### Cena 2 — Dados extraídos (1:00 a 1:40)
**Telas:** `2 · Painel operacional` e `5 · Tabela consolidada`.
1. Painel: 15 registros, todos pendentes, 0 aprovados, 1 alerta crítico, alertas por categoria, custo e latência **da execução original** (US$ 0,0622; 21,35 s de API; tempo local de centésimos de segundo) e evidências verificadas × para conferência visual.
2. Tabela consolidada: mostre as linhas, inclusive **indisponível** e **sob consulta** com preço vazio (nunca zero) e a busca por código.
3. Diga: "`consistente` não é `aprovado`: aqui nada está aprovado".

### Cena 3 — Preço suspeito (1:40 a 2:40)
**Tela:** `3 · Conferência`, documento S1.
1. Na fila, selecione o registro **BRM-05 · Laca branca · R$ 548,90** (r0015).
2. Mostre o alerta de atenção: o preço difere cerca de 11 vezes do único preço comparável (6.210,00), com o aviso "heurística fraca, confira com a fonte"; a página do PDF aparece ao lado.
3. Tente **Aprovar** com uma justificativa e **sem fonte**: a ação é **recusada** ("alerta não resolvido (PRECO_ATIPICO_POUCA_REFERENCIA): informe a fonte que o resolve… ou rejeite").
4. **Decisão simulada:** informe a fonte "e-mail fictício do fornecedor (simulado)", marque "Conferi a evidência de valor na página do PDF" e aprove; ou **Rejeitar**, que é o caminho natural quando não há fonte.
5. Diga: "o valor **não foi corrigido** pelo sistema: ele sinaliza e exige a fonte".

### Cena 4 — Correção documental (2:40 a 3:20)
**Tela:** `3 · Conferência`, abra **`sintetico_2_blocos.pdf`** na Importação e selecione **CER-90 · Jacarandá** (r0005).
1. Mostre **valor impresso R$ 3.920,00** e **preço reconciliado R$ 3.990,00**, o alerta `PRECO_CORRIGIDO` e a evidência da correção na página 2 (a nota diz que o valor correto é outro).
2. Diga: "o impresso fica preservado; o reconciliado só vale depois da aprovação de uma pessoa". Aprove com justificativa (**simulada**).

### Cena 5 — Página digitalizada (3:20 a 4:00)
**Tela:** `3 · Conferência`, abra **`sintetico_3_digitalizado.pdf`**.
1. Mostre que as duas páginas são imagem: nenhuma evidência foi verificada pela camada de texto, todas estão como **conferência visual necessária**.
2. Selecione um registro, confira o valor **olhando a imagem** da página, marque "Conferi a evidência" e aprove (**simulado**).
3. Diga: "para imagem, o sistema não finge verificar; a pessoa confere".

### Cena 6 — Revisão humana (4:00 a 4:25)
**Telas:** `2 · Painel operacional` e `4 · Conferência agrupada`.
1. Volte ao painel: o número de aprovados mudou e as pendências diminuíram; os indicadores são recalculados do lote.
2. Em **Conferência agrupada** (documento S1 ou S2) mostre um grupo de "tipo de atributo não confirmado": a pessoa vê todos os registros afetados, confirma e justifica; **preço suspeito e divergência comercial nunca entram no grupo**.

### Cena 7 — Exportação Excel (4:25 a 5:00)
**Tela:** `6 · Exportação`, documento S2.
1. **Gerar planilha de conferência**: todos os registros, pendentes e alertas preservados; o resumo diz que **não é planilha de publicação**.
2. **Data da publicação**: 10/03/2030, **Pré-visualizar** e **Gerar planilha de publicação**: sai **`PARCIAL`** (só os aprovados na data; os demais aparecem com o motivo da exclusão). Uma data anterior a 10/03/2030 é recusada.
3. Feche mostrando, no Excel, o **Resumo da planilha do case**: 104 registros, 72 consistentes, 32 pendentes, **lote aprovado por pessoa: NÃO**.

## 4. O que **não** dizer

- Não chame o resultado de "acurácia certificada": o gabarito foi anotado com assistência de IA e não teve conferência humana independente.
- Não diga que o sistema "generaliza": os quatro documentos não são amostras cegas.
- Não cite economia de tempo como resultado observado: só a conferência humana foi medida (46 min, informada, uma pessoa) e o processo manual **não foi cronometrado**. Se perguntarem, mostre a projeção de `docs/estimativa_impacto_operacional.md` (44 min por documento, 44,9%), dita como "projeção com hipóteses".
- Não apresente a planilha de conferência como arquivo aprovado para publicação comercial.

## 5. Perguntas prováveis

| Pergunta | Resposta honesta |
|---|---|
| "Funciona com PDF novo?" | O fluxo ao vivo existe (estimativa, confirmação e teto de custo), mas **só foi testado com provedor falso na interface**. A extração real foi feita pelo pipeline em 4 documentos. Um PDF novo exige sua autorização e chave. |
| "Quanto custa?" | US$ 0,24 por tabela de 5 páginas, por tabela de preços, **não conferido na fatura**. |
| "Quanto tempo economiza?" | Não há resultado observado. A conferência humana levou 46 min (informado, uma pessoa); o manual é estimado em 98 min e nunca foi cronometrado. A **projeção** é de 44 min por documento (44,9%). |
| "E se a IA errar?" | Há evidência por registro, verificação no texto, alertas e aprovação humana; para páginas digitalizadas, a conferência é visual. Erro silencioso em documento novo: **não medido**. |
| "Por que tantos registros pendentes?" | Atributo de coluna sem rótulo vira alerta em vez de palpite; o tempo extra de revisão **não foi medido**. |
| "Integra com ERP?" | Não: é P2. A planilha de publicação é o contrato para uma integração futura. |

## 6. Alternativa offline

Sem interface: abra `entrega/PriceFlow_Conferencia_CASE_104_combinacoes_NAO_APROVADA.xlsx` (abas Precos, Excecoes, Vigencias, Condicoes, Resumo) e as capturas `docs/m6_capturas/01` a `08`.
