# Redesign de UX/UI — jornada em três passos

**Estado:** implementado e testado na branch `redesign-ux`. **Não publicado**: aguarda aprovação visual antes de
ir para a branch usada pela hospedagem pública. Nenhuma chamada paga foi feita (`outputs/custos.jsonl` segue com as
mesmas 5 linhas da M3/E1). Todas as capturas usam documentos sintéticos (inventados) e uma pessoa fictícia.

Princípio: **simplicidade operacional, não demonstração da complexidade técnica**. A tela mostra o que a equipe de
compras precisa para decidir; o rastro técnico continua completo, só que recolhido.

## 1. Diagnóstico da interface anterior

Medido com o mesmo critério nas duas versões (elementos interativos visíveis e palavras na tela, desktop 1440 px,
documento sintético S1, modo demonstração pública; contagem feita com Playwright):

| Aspecto | Anterior | Nova |
|---|---|---|
| Navegação | 6 seções na barra lateral (Importação, Painel operacional, Conferência, Conferência agrupada, Tabela consolidada, Exportação) | 3 passos no topo: Importar → Conferir → Exportar |
| Importação (interativos / palavras) | 14 / 361 | 7 / 119 |
| Conferência (interativos / palavras) | 64 / 531 | 27 / 195 (primeiro item da fila) |
| Exportação (interativos / palavras) | 22 / 271 | 24 / 149 (com o lote ainda sem decisões) |
| Códigos técnicos na jornada principal | presentes (códigos de alerta, severidade, status) | nenhum; só dentro de "Detalhes técnicos" |
| Tela com PDF ao lado do item | sim, abaixo da tabela | sim, ao lado do item, fixa ao rolar |

Leitura honesta dos números: a exportação nova tem 2 elementos interativos a mais que a antiga porque mostra o botão de
baixar, o de aprovar o lote e os blocos recolhidos na mesma tela; o ganho dela está no texto (menos de 60%) e na ordem
das ações, não na contagem. **Não foram medidos**: tempo de conferência, taxa de erro, satisfação nem facilidade de uso
com pessoas reais. Nenhum ganho de tempo é afirmado.

## 2. A jornada

### Importar
- Título "Importe sua tabela de preços", área de anexar PDF, nome do arquivo escolhido e um botão principal: **Processar tabela**.
- **Versão local:** se o PDF já tem leitura salva, ela é reaberta sem custo. Se precisar ler com IA, aparece uma estimativa
  discreta do custo e uma caixa de confirmação antes do botão liberar; sem a configuração da leitura, a tela explica em
  uma frase o que fazer (sem chamada nem erro técnico).
- **Versão pública:** escolhe-se um dos três exemplos sintéticos e a tela diz, em destaque, "Nenhuma nova chamada à IA".
  Não há upload nem processamento de mentira: o envio e a leitura ao vivo continuam bloqueados no servidor.

### Conferir
- Três números apenas: **itens encontrados**, **itens sem inconsistências**, **itens que precisam de atenção**.
- A fila abre sozinha no primeiro item pendente ("Pendência 3 de 12" e barra de progresso). Cada item mostra produto,
  variação, preço e, em linguagem simples, por que precisa de atenção, com a página original do PDF ao lado e o trecho
  destacado.
- Ações: **Confirmar**, **Corrigir**, **Rejeitar**, **Conferir depois** (o item volta ao fim da fila). Depois de decidir,
  a tela avança sozinha.
- "Todos os produtos": tabela com busca e filtro de situação; marcar uma linha abre o item.
- Itens que dividem a mesma dúvida de tipo de variação podem ser confirmados juntos, com decisão individual por item.
- Quando não resta pendência, itens **sem inconsistências** podem ser confirmados em lote, de forma explícita
  (ver seção 4: "consistente" não é "aprovado").

### Exportar
- Números de itens encontrados, aprovados e rejeitados e o botão principal **Baixar planilha Excel**; o secundário é
  **Processar outro documento**.
- Lote incompleto ou com itens sem decisão: aviso claro, selo **PUBLICAÇÃO PARCIAL** e quantos itens entram.
  Só a aprovação do lote por uma pessoa gera **PUBLICAÇÃO INTEGRAL**. Com tudo decidido e o lote ainda não aprovado, o
  botão principal é "Aprovar o lote" e o download fica em segundo plano, com o selo parcial e o motivo.
- A planilha de publicação começa por Produto, Variação e Preço e mantém todas as abas de rastreabilidade. A planilha de
  conferência continua separada e nunca é descrita como aprovada.
- Recolhido: "Opções da planilha" (data de referência, planilha de conferência) e "Detalhes técnicos e auditoria"
  (alertas por código, evidências, custo, latência, tokens, modelo).

### Planilha final em dia com cada decisão

Cada decisão (confirmar, corrigir, rejeitar, decisão em grupo) regrava a planilha de publicação pela regra de `export`: só entram itens aprovados e aplicáveis na data. Enquanto houver item sem decisão ela é declarada PARCIAL; a tela mostra a hora da última gravação, quantos itens estão nela e um botão "Baixar Excel". Depois da decisão, a tela segue para a próxima pendência. Quando todos os itens têm decisão, segue sozinha para Exportar, onde a pessoa aprova o lote (a planilha só deixa de ser parcial depois dessa aprovação). Só rejeições não geram planilha de publicação. A chave de cache da planilha inclui o estado das decisões.

## 3. Linguagem

Os códigos técnicos viram mensagens curtas (`src/priceflow/ui/linguagem.py`), por exemplo:

| Código (só nos detalhes técnicos) | O que a pessoa lê |
|---|---|
| `CLASSIFICACAO_DE_VARIACAO_AMBIGUA` | Confirme o tipo desta variação |
| `PRECO_ATIPICO_POUCA_REFERENCIA` | Este preço é muito diferente de outro semelhante |
| evidência não verificada | Confira esta informação no PDF |
| código novo, ainda sem tradução | Confira esta informação no PDF (mensagem genérica; o código nunca some dos detalhes) |

Mensagens de erro que citam um código também são traduzidas (`sem_codigos_tecnicos`).

## 4. O que foi preservado e o que mudou na regra de lote

Preservado, com teste: extração, validação, reconciliação, vigências, correções com justificativa e fonte, rastreabilidade
(valor impresso, reconciliado, página, evidência, eventos de revisão), auditoria e exportação; preço suspeito e alerta
crítico só são confirmados com a fonte; só lote com todo registro decidido é aprovado; publicação parcial se declara
`PARCIAL`; nenhuma decisão é simulada (o nome de quem decide é obrigatório); modo demonstração trabalha numa cópia de
`demo/`; na versão pública, cada visitante tem uma pasta de sessão própria.

**Mudança de regra, a pedido explícito deste redesenho:** a conferência em lote, que era só para
`CLASSIFICACAO_DE_VARIACAO_AMBIGUA`, ganhou uma segunda forma: confirmar de uma vez itens `consistente`
(sem alerta, com valor verificado) depois de a pessoa marcar que os conferiu. Cada item recebe uma decisão `aprovar`
própria com o nome da pessoa e a marca "aprovação explícita em lote de N itens consistentes"; o servidor revalida que o
conjunto enviado é exatamente o conjunto elegível e recusa preço suspeito, anomalia e divergência comercial. Isso **não**
aprova o lote. Os três documentos sintéticos não têm itens consistentes, então essa via foi exercitada só em testes
de unidade e de interface (com registros montados nos testes), e não no navegador.

Os números da tela: "sem inconsistências" soma os itens consistentes à espera de confirmação e os já confirmados por
pessoa; "precisam de atenção" são os abertos que não estão nessa categoria.

## 5. Identidade visual (Direção B, aprovada)

A proposta foi desenhada em duas direções (A, "papel e tinta"; B, colorida) e a **Direção B** foi a aprovada para
implementar. Quadro creme `#FFF8F0` sobre fundo pêssego `#FFE6CC`; cartões de destaque em violeta `#3A2E8F`; coral
`#C93A26` só na ação principal; tintas pastel (menta, manteiga, lilás, rosado) nos estados; amarelo `#FFD84D` para marcar o
trecho do PDF; texto `#1F1B3A`, apoio `#5A5675`. Cantos arredondados, botões em pílula, sombras suaves. Fonte Plus Jakarta Sans,
servida da pasta `static/` do app (sem serviço externo). Estados sempre com texto além da cor.

Contraste calculado por teste (`tests/unit/test_ui_identidade_b.py`, WCAG, mínimo 4,5:1): branco/violeta, branco/coral,
texto/creme, apoio/creme e cada par texto/tinta dos selos. Barra lateral, menu de ferramentas e botão "Deploy" do Streamlit
continuam ocultos. Mudanças de comportamento pedidas na aprovação visual:

- A faixa de aviso fixa no topo (demonstração) saiu; o aviso fica só na tela Importar.
- Importar (versão local) é o envio do PDF: o cartão violeta mostra a área de anexar, e a **estimativa de custo e o
  limite de gasto aparecem antes de qualquer leitura paga**, que só roda depois da confirmação (checkbox) da pessoa. Os
  exemplos de demonstração ficam atrás de um interruptor discreto; na hospedagem pública não há envio de PDF nem chamada
  paga, e os exemplos continuam sendo a única opção.
- Cada alerta mostra três coisas: **o que foi sinalizado**, **por quê** e **o que fazer** (`ui/linguagem.py`, sugestão por
  código, com texto geral para código novo). A sugestão só orienta: nenhuma decisão é automática e preço suspeito continua
  exigindo fonte.
- Corrigir: preço, produto, variação, código e tipo de preço, com motivo e fonte obrigatórios, histórico e valor original
  preservados. Datas (vigência) não são editáveis na tela: a sugestão diz para rejeitar e pedir a tabela corrigida.
- Exportar: cartão violeta com os quatro números, selo "publicação parcial/integral", baixar planilha; ao lado, a prévia da
  planilha (aba Preços, lida do arquivo gerado, sem float e sem transformar ausência em zero).
- O trecho do PDF passou de verde-oliva para amarelo.

## 6. Testes

- Suíte completa: **555 passados, 2 ignorados** (os 2 são guardrails do gabarito, ausente neste checkout). Antes do
  redesenho, na mesma base: 485 passados, 2 ignorados. A Direção B acrescentou `tests/unit/test_ui_identidade_b.py` (17) e
  `tests/integration/test_ui_leitura_nova.py` (3: estimativa antes de cobrar, leitura só após confirmar, bloqueio acima do
  limite, tudo com dublês, sem chamada à API).
- Novos: `tests/unit/test_ui_jornada.py` (resumo, fila, lote de consistentes, linguagem) e
  `tests/integration/test_ui_app.py` / `test_ui_publico.py` reescritos para a nova jornada (fluxo local, fluxo
  público, isolamento entre visitantes, reinício, bloqueio de preço suspeito, XLSX, nenhuma chamada paga, sem upload).
- Navegador (Chromium, Windows, Playwright), 1440 px e 390 px: os três documentos sintéticos percorridos até o download
  da planilha integral; corrigir, rejeitar, "conferir depois", confirmação em grupo, busca/filtro, abertura de item pela
  tabela, exportação parcial, bloqueio sem fonte, dois visitantes isolados, sem rolagem horizontal em 390 px, log do
  servidor sem erros, planilhas abertas com `openpyxl`.

### Planilha final simplificada (somente a geração do Excel)

A planilha de publicação passou a ter três abas, pensadas para a equipe de compras (`export.exportar_publicacao`):

| Aba | Conteúdo |
| --- | --- |
| Tabela de preços | Código do produto, Produto, Variação, Preço (R$), Situação, Vigência inicial, Vigência final. Uma linha por combinação. |
| Condições comerciais | Notas do documento (impostos, frete, pagamento, observações, correções, promoções, descontinuação) em português, com a situação de cada uma. |
| Conferência | Aprovação do lote, pendências, rejeições, origem no PDF (página e trecho), verificação da evidência, períodos de preço, histórico de decisões e o ID do registro. |

- **Variação** reúne configuração, medidas, acabamento e revestimento (só o que o documento trouxe, sem repetir nem inventar). Duas
  mesas com o mesmo acabamento e medidas diferentes têm variações diferentes. Se ainda houver linhas idênticas, a aba Conferência avisa.
- **Padronização:** preço numérico em reais com duas casas; datas DD/MM/AAAA; indisponível e sob consulta ficam com preço vazio (nunca
  zero); situações Regular, Promocional, Indisponível e Sob consulta (e "Sem valor informado" quando o documento não traz valor).
- **Visual:** cabeçalho verde-escuro (`#24382F`) com texto branco, linhas alternadas, cabeçalho congelado, filtros, larguras pelo
  conteúdo, valores à direita, destaque discreto só na célula de situação, sem células mescladas. A aba da tabela fica verde na
  publicação integral e âmbar na parcial; o aviso de parcial está no nome do arquivo e no topo da aba Conferência.
- **Arquivos anteriores:** o novo arquivo termina em `_v2.xlsx` e não sobrescreve os `priceflow_publicacao_*.xlsx` do layout anterior.
  A planilha de conferência (`exportar_conferencia`) não mudou. Os registros internos, as regras comerciais e as validações também não.
- **Ajuste mínimo na interface:** a prévia lê a aba "Tabela de preços" e dois textos que citavam "aba Preços" foram corrigidos. O
  restante da interface não mudou.
- **Não verificado:** o arquivo não foi aberto no Excel nem no LibreOffice (não instalados nesta máquina); o layout foi conferido
  pelos atributos gravados (cores, formatos, filtros, painéis congelados) em testes automatizados.

## 7. Limitações

- Verificado apenas em Windows com Chromium; não houve teste em Safari, Firefox nem em aparelhos reais.
- Nenhum teste de usabilidade com pessoas. As respostas às perguntas de usabilidade são julgamento de projeto, não medição.
- Em telas estreitas as duas colunas se empilham (decisão primeiro, página do PDF depois); a ordem foi vista nas capturas de 390 px só até os botões de decisão.
- A tabela "Todos os produtos" depende do componente de tabela do Streamlit: a seleção de linha é por caixa à esquerda.
- **A leitura paga pela tela não foi executada por mim**: o fluxo (estimativa, limite, confirmação) é coberto por testes com
  dublês e o desenho foi visto no navegador, mas nenhuma chamada à API foi feita; o custo real de um PDF novo é "não medido".
- A fonte e o tema precisam de `enableStaticServing = true` e da pasta `static/` junto do script. Rodando de outra pasta,
  passe `--server.enableStaticServing true` e as cores do tema na linha de comando (o CSS cai para a fonte do sistema se o
  arquivo não for servido).
- O componente de tabela do Streamlit (Todos os produtos) usa o tema global, não o CSS próprio: ele não ganha os cantos
  arredondados.
- O limite de envio de arquivo vem de `.streamlit/config.toml`: a branch da hospedagem pública fixa 1 MB (o envio está
  desativado lá) e a `main` fixa 25 MB. Esta branch herda o de 1 MB; ao integrar, a versão local precisa manter o de 25 MB.
  O texto do limite foi ocultado da área de anexar por ser do próprio componente, em inglês.
- O texto "Selecionar arquivo" e a área de anexar são traduzidos por CSS, porque o componente de envio do Streamlit
  não permite trocar esses rótulos.
- A hospedagem pública (Streamlit Community Cloud) ainda não foi criada; este redesenho não está publicado.

## 8. Como ver localmente

```powershell
git switch redesign-ux            # ou: git worktree add ..\PriceFlow_redesign redesign-ux
.venv\Scripts\python -m streamlit run app_publico.py   # versão pública: só os exemplos sintéticos
.venv\Scripts\python -m streamlit run app.py           # versão local: anexar PDF; "Usar os exemplos de demonstração" sem chave
```

## 9. Capturas

Direção B, documentos sintéticos. Desktop (1440 px): `docs/redesign_ux/novo_1_importar.png`, `novo_1_importar_local.png`,
`novo_2_conferir.png`, `novo_2b_decisao.png`, `novo_2c_todos_os_produtos.png`, `novo_2d_corrigir.png`,
`novo_3a_exportar_parcial.png`, `novo_3b_exportar_integral.png`.
Celular (390 px): `novo_m1_importar_celular.png`, `novo_m2_conferir_celular.png`.
Interface anterior, para comparação (não mostra a Direção B): `antigo_importar.png`, `antigo_conferencia.png`, `antigo_exportacao.png`.
