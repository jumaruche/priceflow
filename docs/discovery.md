# Discovery (E01)

Escrito para: quem decide se o PriceFlow vai a um piloto na empresa (gestor do processo, compras, cadastro, comercial, financeiro e TI) e para quem conduzirá as entrevistas e as medições.

## 0. Como ler este documento

**Nada neste documento descreve a operação real da empresa.** Nenhuma entrevista, observação ou medição foi feita. O que se sabe da empresa vem só do material do case; o resto é hipótese que o discovery deve confirmar ou derrubar.

Cada afirmação traz um selo:

| Selo | Significa |
|---|---|
| **[CASE]** | consta do material do case (enunciado e PDF de exemplo) |
| **[PROJETO]** | foi observado ou medido neste protótipo, com dados do case ou sintéticos; **não** é dado da empresa |
| **[HIPÓTESE]** | suposição de trabalho, a confirmar |
| **[A MEDIR]** | indicador sem valor: "não medido" |

Se a empresa respondeu algo que contradiz uma hipótese, a hipótese cai e o desenho muda.

## 1. Contexto do problema

- **[CASE]** O case pede um protótipo que leia um PDF de tabela de preços de fornecedor e gere uma planilha com produto, variação e preço, além do plano de discovery, da arquitetura, do material de apresentação e do resumo das ferramentas. O PDF de exemplo é uma tabela **fictícia** de 5 páginas de um fornecedor de móveis, que **substitui a tabela anterior** e tem vigência a partir de uma data futura.
- **[PROJETO]** O PDF de exemplo mistura o que torna o trabalho manual propenso a erro: produto com nome herdado em linhas seguintes e entre páginas, variações por grade e acabamento, preço sem centavos, travessão, "sob consulta", **um valor impresso corrigido numa nota de outra página**, promoção com período e retorno ao preço regular, descontinuação com data, duas colunas com notas e **uma página digitalizada**. São 104 combinações explícitas de código e variação.
- **[HIPÓTESE]** Na empresa, atualizar a tabela de um fornecedor significa digitar ou colar esses valores num sistema ou planilha de cadastro, conferir contra o PDF e publicar para o comercial. O custo do processo seria tempo humano, atraso na vigência do preço e risco de erro de preço (preço errado em orçamento).
- **[HIPÓTESE]** O problema não é só ler: é **decidir o que vale quando o documento se contradiz** (valor impresso × nota de correção, promoção × preço regular, preço atípico). Por isso o desenho coloca a IA na leitura, regras determinísticas na validação e uma pessoa nas decisões.

## 2. Hipóteses de negócio

| ID | Hipótese | Como confirmar | Se for falsa |
|---|---|---|---|
| H1 | A atualização de tabelas de fornecedores é um processo recorrente, com volume suficiente para justificar automação | Contar documentos, páginas e variantes por mês, e a sazonalidade | O ganho não paga o custo de implantação: manter o fluxo manual, ou limitar a fornecedores de maior volume |
| H2 | O gargalo é tempo humano de digitação e conferência, não a chegada do arquivo | Observar uma atualização completa e separar tempo ativo, de espera e de retrabalho | O esforço de automação deve ir para o recebimento e a aprovação, não para a extração |
| H3 | Os fornecedores usam formatos diferentes (tabela, cartões, escaneado), e novos formatos aparecem | Amostrar PDFs de fornecedores e formatos | Se houver poucos formatos estáveis, um extrator convencional por layout pode custar menos que IA (ver `arquitetura.md`, seção 9) |
| H4 | Há versões corrigidas, tabelas parciais e notas de correção em documentos reais | Pedir exemplos de correções e de divergências já ocorridas | As regras de reconciliação (correção, promoção, descontinuação) pesam menos do que no case |
| H5 | O erro de preço tem custo comercial relevante (orçamento errado, margem, retrabalho) | Levantar casos e impacto com comercial e financeiro | A exigência de aprovação humana para preço suspeito pode ser relaxada |
| H6 | Existe um sistema de destino (ERP ou planilha) com chave de cadastro, e a publicação exige um responsável que aprova | Entrevista com TI/ERP e gestor | O contrato de dados e o formato de publicação precisam ser redesenhados para o destino real |
| H7 | A empresa aceita processar documentos de fornecedores numa API externa de IA, sob política de dados | Entrevista com jurídico/privacidade e TI | Sem aceite, só cabe o caminho convencional ou um modelo local |
| H8 | A conferência humana por exceção (o que o sistema sinaliza) é aceita pelos operadores e leva menos tempo que a digitação | Experimento controlado de tempo (`roteiro_medicao_trabalho_humano.md`) e piloto em modo sombra | O fluxo vira revisão total: o ganho de tempo desaparece |
| H9 | A definição de "preço" é única (base sem imposto, sem frete, sem desconto) | Perguntar ao financeiro: bruto/líquido, IPI, desconto à vista, frete, regras de tecido do cliente | Se o preço desejado for outro, é preciso derivar valores (hoje **não** implementado) |
| H10 | Fornecedores confirmam divergências quando consultados, e há um responsável pela consulta | Entrevista com compras | Preços suspeitos ficam pendentes sem prazo: é preciso definir regra de fallback |

## 3. Stakeholders

Todos **[HIPÓTESE]**: os nomes de áreas vêm da especificação; os papéis são suposição.

| Área | Papel provável | Decide / é impactado por | Interesse | Risco de resistência |
|---|---|---|---|---|
| Gestor do processo | patrocina e define qualidade aceitável | prazo, qualidade aceitável, quem aprova | prazo e previsibilidade | quer garantias antes de abrir mão da digitação |
| Compras e relacionamento com fornecedor | recebe os arquivos, confirma divergências | fonte para resolver preço suspeito | menos retrabalho | pode ver a consulta ao fornecedor como carga extra |
| Cadastro de produtos / operação | executa a atualização | como o trabalho é feito hoje | menos digitação | medo de perder função ou de ser responsabilizado por erro da IA |
| Comercial / lojas | usa a tabela nova | atraso e erro de preço | preço correto na data da vigência | desconfiança de dado automático |
| Financeiro | define preço, impostos, margem | definição de preço e custo-hora | margem e controle | exige trilha de auditoria |
| TI / ERP | integra e opera | destino, permissões, homologação, rollback | segurança e manutenção | custo de integração e de suporte |
| Jurídico / privacidade (LGPD) | aprova processamento externo | contrato com o provedor de IA, retenção | conformidade | pode vetar IA externa |
| Fornecedores | emitem os PDFs | formato e correções | previsibilidade | alheios ao projeto |

## 4. Roteiro de entrevistas por área

Duração sugerida de 30 a 45 minutos cada. Gravar só com consentimento; anotar o que a pessoa **faz**, não só o que diz que faz. Pedir sempre um exemplo real (anonimizado, se preciso).

| Área | Perguntas | Evidência a pedir |
|---|---|---|
| **Gestor** | Qual o objetivo do projeto e o prazo? Qual erro é inaceitável? Quem aprova a publicação de uma tabela? Que volume e que fornecedores são prioridade? Como o sucesso será medido? | critérios de sucesso, responsável pela decisão |
| **Compras** | Como os arquivos chegam (e-mail, portal, WhatsApp)? Quantos fornecedores e com que frequência atualizam? Há versões corrigidas ou tabelas parciais? Quem confirma uma divergência com o fornecedor e em quanto tempo? | amostra de PDFs, e-mails de correção, registros de validação |
| **Cadastro / operação** | Descreva uma atualização do começo ao fim. Onde se perde mais tempo? O que exige interpretação? Como se tratam travessão, "sob consulta", promoções e descontinuações? Quantas variantes e linhas por documento? Quais erros já ocorreram? | observação de uma atualização completa, planilhas de trabalho atuais |
| **Comercial / lojas** | Como se descobre que um preço mudou? Qual o impacto de um preço errado ou atrasado? Que informação a tabela precisa trazer (vigência, promoção, descontinuação)? | exemplos de divergências, orçamentos corrigidos |
| **Financeiro** | O que é "preço" para a empresa: com ou sem imposto, frete, desconto à vista? Como tratar tecido do cliente? Qual o custo-hora carregado de quem faz o trabalho? | política comercial, definição de campos, custo-hora |
| **TI / ERP** | Qual o sistema de destino e a chave de cadastro? Como se importa um preço? Há versionamento, homologação e rollback? Quais permissões e requisitos de segurança? Onde o sistema pode rodar? | dicionário de campos, documentação de integração |
| **Jurídico / privacidade** | Documentos de fornecedores podem ir a uma API externa de IA? Sob que contrato, com que retenção e que sub-processadores? Há política de uso de IA? | política, modelo de contrato de processamento |
| **Operadores (grupo)** | O que a ferramenta precisaria mostrar para você confiar numa extração? Que alerta seria inútil? Que decisão você não quer tomar sozinho? | feedback registrado após a demonstração |

## 5. Observação da rotina operacional

**[A MEDIR]** Nada foi observado. Protocolo proposto:

1. **Amostra:** acompanhar de 3 a 5 atualizações reais e **representativas** (ao menos um formato de tabela, um de cartões e um digitalizado, se existirem; um documento com correção e outro com promoção). Menos de 3 não permite nem comparar.
2. **Registro:** uma ficha por atualização, com início e fim de cada etapa e a categoria do tempo.
3. **Categorias de tempo, separadas:** *ativo* (a pessoa trabalha), *espera* (aguarda fornecedor, aprovação ou sistema) e *retrabalho* (refaz algo que já havia feito). O tempo total de ponta a ponta é registrado à parte.
4. **Por documento e por registro:** minutos por documento e por 100 variantes; erros por campo e por registro; quantas consultas ao fornecedor.
5. **Incluir os casos difíceis:** preço sem valor, correções, variações temporais, página digitalizada.
6. **Cuidados:** explicar que se observa o processo, não a pessoa; não cronometrar sem aviso; guardar dados com código de participante (P01, P02), sem nome completo.

Ficha de observação (modelo):

| Campo | Preenchimento |
|---|---|
| Documento / fornecedor / formato | |
| Páginas, variantes, notas de correção e promoção | |
| Etapa (recebimento, identificação de versão, digitação, conferência, consulta ao fornecedor, publicação) | |
| Início / fim / categoria (ativo, espera, retrabalho) | |
| Ferramentas usadas | |
| Erro encontrado depois (campo, valor, quando) | |
| Observações do operador | |

## 6. SIPOC (hipotético)

| Suppliers (fornecedores) | Inputs (entradas) | Process (processo) | Outputs (saídas) | Customers (clientes) |
|---|---|---|---|---|
| Fornecedores de produtos | PDF de tabela de preços, e-mail de envio, notas de correção, condições comerciais | 1. receber e identificar versão e vigência; 2. conferir formato e condições; 3. digitar ou atualizar preços; 4. conferir divergências e consultar o fornecedor; 5. aprovar; 6. publicar no sistema ou planilha | tabela de preços atualizada no destino, registro de versão e vigência | Comercial e lojas (orçamento e venda) |
| Compras (confirma divergências) | histórico e contatos de fornecedores | | histórico de divergências resolvidas | Financeiro (margem e custo) |
| TI / ERP | sistema de destino e suas chaves | | importação ou carga | Gestor (prazo e qualidade) |

## 7. Fluxo AS-IS hipotético

**[HIPÓTESE]** derivado da especificação (seção 2.1); a confirmar em observação.

```mermaid
flowchart LR
    A[Fornecedor envia o PDF] --> B[Responsável recebe e identifica versão e vigência]
    B --> C[Confere formato e condições]
    C --> D[Digita ou atualiza preços]
    D --> E{Divergência ou dúvida?}
    E -- sim --> F[Consulta o fornecedor]
    F --> D
    E -- não --> G[Publica em sistema ou planilha]
    G --> H[Comercial usa a nova tabela]
```

## 8. Fluxo TO-BE proposto

O que o PriceFlow desenha. **Implementado no protótipo** (local, sem ERP): todas as etapas até a exportação. **Não implementado:** recebimento automático, integração ERP, autenticação, histórico.

```mermaid
flowchart LR
    A[Recebe o PDF] --> B[Ingestão: hash, validação, páginas textuais e digitalizadas]
    B --> C[IA multimodal lê o PDF e transcreve com evidência]
    C --> D[Python converte, aplica correção, promoção, vigência e descontinuação]
    D --> E[Validação: alertas informativo, atenção e crítico]
    E --> F{Registro consistente?}
    F -- não --> G[Fila de conferência humana: aprovar, rejeitar ou editar com justificativa e fonte]
    F -- sim --> H[Conferência por amostra ou aprovação em massa pela pessoa]
    G --> I[Aprovação do lote]
    H --> I
    I --> J[Planilha de publicação: só aprovados e aplicáveis na data]
    E --> K[Planilha de conferência: todos os registros, nunca publicada]
```

Pontos de decisão humana (cada um exige **pessoa identificada** e justificativa): correção documental aplicada, preço atípico ou promoção divergente (só com a fonte), tipo de atributo sem rótulo, registro sem evidência verificada (página digitalizada) e aprovação do lote. Um registro `consistente` **não** é `aprovado`.

## 9. Gargalos e riscos operacionais

### 9.1 Gargalos prováveis no processo atual **[HIPÓTESE]**

| Gargalo | Por quê | Como confirmar |
|---|---|---|
| Digitação de centenas de combinações | trabalho repetitivo proporcional ao número de variantes | cronometrar atualização completa |
| Conferência contra o PDF | exige olhar cada valor e as notas das outras páginas | medir tempo de conferência e erros achados |
| Interpretação de correções e promoções | a regra está numa nota, em outra página | contar documentos com notas e o tempo gasto |
| Espera pelo fornecedor | divergência sem fonte oficial | medir tempo de espera e de ponta a ponta |
| Publicação fora da data de vigência | atraso entre receber e publicar | comparar data de vigência com data de publicação |

### 9.2 Riscos da solução proposta

Os marcados **[PROJETO]** foram observados neste protótipo.

| Risco | Evidência | Mitigação já implementada | O que falta |
|---|---|---|---|
| Preço lido errado e publicado | [PROJETO] concordância de 100/100 preços no case, mas com gabarito sem conferência humana independente e **sem amostra cega** | evidência por registro; verificação automática; aprovação humana; publicação só de aprovados | testar em documentos novos (**não medido**) |
| Atributo de coluna sem rótulo classificado de forma divergente | [PROJETO] num documento sintético, 0/15 combinações pareadas por chave; no case, 22/104 sinalizados | valor preservado e registro **sinalizado**, sem reclassificar por palpite | definir a regra com o cadastro; medir o tempo extra da sinalização (**n/m**) |
| Correção ou promoção não aplicada por ambiguidade | [PROJETO] dois sintéticos com promoção divergente do impresso: pendentes com alerta crítico | regras conservadoras; alerta crítico só resolve com fonte | estudar aplicação com segunda evidência |
| Página digitalizada sem verificação por texto | [PROJETO] 7 registros do case e todo um sintético exigem conferência visual | alerta de conferência visual; PDF ao lado na interface | OCR local comparativo (não feito) |
| Aumento da carga de revisão | [PROJETO] pendentes no case de 11/104 para 32/104 após a v3 | agrupamento seguro só para ambiguidade de tipo | medir o tempo humano real |
| Dados de fornecedor numa API externa | [HIPÓTESE] | chave em `.env`; PDF do case é fictício | contrato de processamento, retenção e LGPD (decisão da empresa) |
| Dependência de um único provedor e modelo | [PROJETO] um modelo testado | adaptador substituível | comparar modelos; plano de contingência |
| Custo por documento | [PROJETO] US$ 0,24 por tabela de 5 páginas, **por tabela de preços, não pela fatura** | estimativa prévia, teto e registro de custos | custo em volume real |
| Instrução embutida no PDF tentando alterar o comportamento | [HIPÓTESE] | o PDF é tratado como dado; o modelo só transcreve | teste adversarial (**não feito**) |
| Resposta de IA variável entre execuções | [PROJETO] uma execução por documento: variância **não medida** | resposta bruta guardada e reaproveitada | repetir execuções |

## 10. Métricas de baseline

Todas **[A MEDIR]** na empresa. A coluna "Protótipo" mostra o que já existe como medida **do protótipo**, nunca da empresa.

| Métrica | Definição | Fonte na empresa | Protótipo |
|---|---|---|---|
| Documentos, páginas, códigos, combinações por mês | contagem por fornecedor; sazonalidade | e-mails, pastas, cadastro | n/a |
| Tempo humano por documento e por 100 variantes | minutos ativos, separando espera e retrabalho | observação cronometrada | parcial: conferência de 46 min informada por uma pessoa (uma sessão); demais **n/m** |
| Tempo de ponta a ponta | do recebimento à publicação | registros de e-mail e sistema | n/m |
| Erros por campo e por registro | divergência entre cadastro e documento | auditoria por amostra | concordância com gabarito não independente |
| Retrabalho e atraso de atualização | refações; dias entre vigência e publicação | observação e sistema | n/m |
| Divergência pós-publicação | correções feitas depois de publicado | comercial e TI | n/m |
| Custo de mão de obra | custo-hora carregado × horas | financeiro (**a confirmar**) | n/m |
| Custo de IA por documento | tokens × tabela de preços | n/a | US$ 0,240648 (case, 1 chamada); não conferido na fatura |
| Registros aprovados sem edição e taxa de exceção | aprovados sem alteração / total; encaminhados / total | piloto | 32/104 pendentes na v3 (case); **nenhum** aprovado por pessoa |
| Adoção | documentos elegíveis processados pelo fluxo; revisões concluídas; satisfação | piloto | n/a |

**Fórmulas** (especificação, seção 2.3):

- Economia de horas = (tempo humano médio antes − tempo humano médio depois) × volume mensal ÷ 60.
- Benefício bruto = horas poupadas × custo-hora carregado.
- Benefício líquido = benefício bruto − custos recorrentes adicionais (IA, infraestrutura, manutenção, treinamento).
- **Não** confundir latência da IA (95 s para o documento do case) com tempo humano economizado.
- Projeção hipotética, sensibilidade e fórmula completa (com amortização do investimento): [estimativa_impacto_operacional.md](estimativa_impacto_operacional.md). Dali, só a conferência assistida (46 min, informada por uma pessoa) é medida; os demais tempos humanos são **hipóteses**.

## 11. Estratégia de mensuração antes e depois

1. **Baseline (antes):** observar atualizações reais pelo protocolo da seção 5, antes de qualquer mudança de processo. Sem baseline, nenhum ganho é declarável.
2. **Modo sombra:** o fluxo manual segue como o oficial. O PriceFlow processa os mesmos documentos em paralelo, **sem publicar**; comparar o resultado automático com o cadastro manual (divergências, erros de cada lado).
3. **Operação assistida (depois):** a pessoa usa a conferência do PriceFlow; medir o tempo humano pelas mesmas etapas e categorias do baseline.
4. **Comparabilidade:** mesmos fornecedores e tamanhos de documento; comparar **segundos por registro** e só entre amostras comparáveis; ordem alternada entre pessoas para evitar efeito de aprendizado (`roteiro_medicao_trabalho_humano.md`).
5. **Apresentação:** mostrar cada medição, não só a média; com poucas pessoas não há intervalo de confiança. Um experimento controlado em condição de teste **não** representa a operação real.
6. **Custo:** registrar custo de IA por documento (incluindo repetições) e conferi-lo com a fatura do provedor; somar infraestrutura e manutenção.
7. **Qualidade:** auditoria por amostra de registros aprovados, feita por pessoa que **não** os aprovou; confirmar o gabarito do piloto por conferência humana independente.

## 12. Critérios de sucesso

Os **limites inegociáveis** valem em qualquer cenário. As **metas** só devem ser fixadas depois do baseline e **a pactuar** com o gestor; nenhum número abaixo é resultado.

| Tipo | Critério |
|---|---|
| Inegociável | nenhum preço chega ao destino sem aprovação por pessoa identificada |
| Inegociável | nenhum alerta crítico ou preço suspeito é aprovado sem a fonte que o resolve |
| Inegociável | todo registro publicado tem evidência, justificativa de decisão e trilha de auditoria |
| Inegociável | lote com página falha ou registro pendente nunca é publicado como completo (publicação parcial é rotulada `PARCIAL`) |
| Meta a pactuar | redução do tempo humano ativo por documento em relação ao baseline (**meta: a definir**) |
| Meta a pactuar | taxa de erro de preço pós-publicação igual ou menor que a do baseline |
| Meta a pactuar | cobertura e precisão por formato de fornecedor no piloto (a especificação propõe 100% no exemplo e acurácia de preço de 99% ou mais; **generalização não medida**) |
| Meta a pactuar | tempo entre recebimento e publicação dentro da data de vigência |
| Meta a pactuar | adoção: proporção de documentos elegíveis processados pelo fluxo, e satisfação dos operadores |
| Condição de parada | o tempo extra de revisão (sinalizações) anular o ganho de tempo: simplificar regras ou não escalar |

## 13. Plano de implantação, treinamento e adoção

Baseado no roadmap da especificação (seção 10). Durações são **estimativas a ajustar** depois do discovery.

| Fase | Objetivo | Entregas | Critério para avançar |
|---|---|---|---|
| 0. Discovery e baseline | confirmar hipóteses e medir o processo atual | entrevistas, observação, baseline, definição de preço, destino e responsável pela aprovação | metas pactuadas; decisão de privacidade sobre IA externa |
| 1. Piloto em modo sombra | comparar automático × manual em fornecedores e formatos representativos | relatório de divergências por fornecedor e formato | divergências entendidas; nenhuma publicação feita pelo piloto |
| 2. Operação assistida | usar o fluxo com aprovação humana em fornecedores selecionados | tempo humano, custo, erro e adoção medidos; feedback registrado | critérios de sucesso atingidos; nenhum incidente de preço errado atribuível ao fluxo |
| 3. Integração ERP em homologação | publicar em ambiente de teste | mapeamento de IDs, idempotência, versionamento, reconciliação e rollback | homologação aprovada por TI |
| 4. Expansão gradual | novos fornecedores e formatos | monitoramento de custo, erro, volume de exceções, atraso e drift de layout | responsáveis operacional e técnico nomeados |

**Treinamento**

- **Quem:** operadores (conferência), compras (resolver divergência com fonte), comercial (ler a planilha de publicação e seus rótulos), TI (operação) e gestor (aprovação do lote).
- **Como:** sessões curtas com o **modo demonstração** (dados sintéticos, sem chave de API), depois exercícios com documentos reais anonimizados em modo sombra. Material: guia de uso da interface (`docs/m6_interface.md`), glossário de alertas e o roteiro de demonstração.
- **O que ensinar:** a diferença entre `consistente` e `aprovado`; evidência indicada, verificada e confirmada; quando a justificativa e a fonte são obrigatórias; como tratar página digitalizada; que a planilha de conferência **nunca** é publicada.

**Acompanhamento da adoção**

- Indicadores semanais: documentos elegíveis × processados pelo fluxo, revisões concluídas, tempo por documento, exceções por tipo, decisões revertidas, custo por documento.
- Canal de feedback e reunião quinzenal na fase assistida; registrar pedidos de mudança de regra (cada mudança de extração ou regra exige nova versão experimental e reavaliação).
- Governança: responsável operacional (aprova lotes) e responsável técnico (modelo, custo, versões); política de acesso mínimo, retenção e registro de uso de IA.
- Sinais de alerta: aumento da taxa de pendência, queda de adoção, decisões sem justificativa, fornecedor com layout novo, custo acima do teto.
- Retorno ao processo manual: cada fase mantém o fluxo anterior disponível até o critério de avanço ser cumprido.

## 14. Perguntas em aberto (decisões que o discovery precisa fechar)

- Qual é o sistema de destino e a sua chave de cadastro? A publicação é em ERP ou em planilha?
- Quem aprova uma tabela e quem pode aprovar um preço suspeito?
- Qual é a definição de "preço": quanto ao imposto, frete, desconto à vista e tecido do cliente? É preciso derivar valores?
- A empresa aceita enviar documentos de fornecedores a uma API de IA externa? Sob que contrato e retenção?
- Qual o volume, a sazonalidade e os formatos dos fornecedores?
- Qual a meta de tempo e qualidade, e o custo-hora carregado?
- Qual é a data e hora exatas de entrega do case e as exigências de formato?
