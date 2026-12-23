# PriceFlow — documentação executiva

Escrito para: gestores e avaliadores técnicos que precisam entender o problema, a solução, o que foi medido e o que ainda não foi, sem ler o código.

**Estado em 23/12/2026:** protótipo local funcional, com interface web, 468 testes automatizados e uma demonstração que roda **sem chave de API**. Código publicado em repositório público (sem arquivo de licença); a aplicação não foi implantada. Nenhuma pessoa aprovou registros do PDF do case: a planilha final é de **conferência**, não de publicação.

> **Duas ressalvas valem para todo número deste documento.** (1) O gabarito do PDF do case foi anotado com assistência de IA e **não teve conferência humana independente**; os percentuais medem concordância com ele, não acurácia certificada. (2) As versões de melhoria (v2 e v3) foram desenhadas **depois** de ver os resultados do case e dos três documentos sintéticos: nenhum dos quatro é amostra cega, e a melhora neles **não prova** que o sistema acertaria um documento novo.

## 1. O problema de negócio

Fornecedores enviam tabelas de preços em PDF. Alguém precisa transformar cada tabela em dados que o cadastro ou o comercial possam usar: produto, variação (configuração, acabamento, grade ou tecido), preço e vigência. O trabalho manual é lento e arriscado, porque o PDF:

- repete o nome do produto só na primeira linha e continua em outra página;
- imprime um valor errado e o **corrige numa nota** em outra página;
- tem promoção com período, descontinuação com data, preço sob consulta ou traço;
- mistura tabela em colunas, cartões e páginas digitalizadas.

O risco não é só o tempo: um preço errado vira orçamento errado. Por isso o objetivo é **reduzir digitação e levar a atenção humana às decisões que importam**, sem automatizar a aprovação. *Hipótese de negócio a confirmar:* o gargalo é tempo humano de digitação e conferência (ver `docs/discovery.md`). Nada sobre a operação real da empresa foi medido.

## 2. Arquitetura

```mermaid
flowchart LR
    PDF[PDF] --> I[Ingestão<br/>hash, validação, páginas]
    I --> E[IA multimodal<br/>lê o PDF e transcreve]
    E --> R[Reconciliação em Python<br/>Decimal, correções, promoções, vigências]
    R --> V[Validação<br/>alertas e status]
    V --> H[Conferência humana<br/>aprovar, rejeitar, editar]
    V --> C[Planilha de conferência<br/>todos os registros]
    H --> P[Planilha de publicação<br/>só aprovados, na data]
    E -.-> A[(Adaptador de provedor<br/>substituível)]
```

Cada etapa produz arquivos em `outputs/<hash do PDF>/` e a resposta bruta do modelo é guardada: **reprocessar não chama a API de novo e não custa nada**. A interface (Streamlit) só orquestra esses módulos e não reimplementa regra de negócio. Detalhes: `docs/arquitetura.md`.

## 3. Papéis: IA, regras e pessoa

| Quem | Faz | Não faz |
|---|---|---|
| **IA** (modelo multimodal, PDF nativo) | lê texto, tabelas, imagem e riscado; relaciona produto e variação; herda nomes entre linhas e páginas; transcreve preços, notas e condições; informa página e trecho de cada item | não converte valores, não calcula, não decide status, não aprova, não preenche preço ausente |
| **Regras determinísticas** (Python) | converte "R$ 2.350" em `Decimal`; aplica correção, promoção, vigência e descontinuação **só quando a nota permite sem adivinhar**; confere o trecho citado no texto do PDF; gera alertas em três severidades; calcula o preço vigente na data; recusa publicar fora da vigência | não aplica imposto, desconto nem frete; não corrige preço por conta própria |
| **Pessoa identificada** | resolve divergência sem correção oficial; confirma o tipo de um atributo sem rótulo; confere página digitalizada; aprova correções e o lote; informa justificativa e fonte | não pode ser "sistema" nem "IA" (a decisão é recusada) |

Princípios que o código faz cumprir (cada um tem teste): preço ausente é `null`, nunca zero; o valor impresso é sempre preservado ao lado do reconciliado; uma evidência tem três estados distintos (indicada pela IA, verificada automaticamente, confirmada por pessoa); `consistente` não é `aprovado`; alerta crítico ou preço suspeito só é aprovado com a fonte; só um lote com todos os registros decididos é aprovado; publicação parcial é rotulada `PARCIAL`.

## 4. Tecnologias e por que foram escolhidas

| Escolha | Motivo | Alternativa considerada e por que não |
|---|---|---|
| **API de IA multimodal com PDF nativo** (`claude-sonnet-5-5`) | lê texto, colunas, imagem e riscado sem motor por layout | extrator convencional (pdfplumber/OCR) + regras por fornecedor: quebra com layout novo e exige manutenção; fica como **caminho híbrido de produção**, não implementado |
| **pypdf** (BSD-3) | validar, contar páginas, dividir e ler o texto para verificar evidências | **PyMuPDF** estava na proposta, mas é AGPL: removido por risco de licença |
| **Python + Pydantic** | contratos imutáveis e validação da resposta do modelo | JSON livre: falha silenciosa |
| **Decimal** | dinheiro exato | `float` |
| **OpenPyXL** | células numéricas ou vazias, abas, proteção contra fórmula injetada | CSV: perde tipos |
| **Streamlit** + **pypdfium2** | interface simples; página do PDF ao lado dos campos | aplicação web completa: fora do escopo do case |
| Arquivos JSON/JSONL/XLSX | MVP local, trilha de decisões só de acréscimo | SQLite estava na proposta: **não adotado**; não serve para uso concorrente |
| Estratégia "documento inteiro" | exige menos código; um contexto só | "blocos com reconciliação global": **implementada e testada só com provedor falso; comparação não medida** |

Licenças de todas as dependências: `docs/dependencias_e_licencas.md`. Um modelo só foi testado: a escolha definitiva de modelo e provedor **não foi feita**.

## 5. Resultados obtidos

**PDF do case** (5 páginas; 1 chamada; US$ 0,240648; 95,3 s de API; 0,15 s locais; **conferência humana: 46 min, informada por uma pessoa, em uma sessão**; demais tempos humanos não medidos):

| Medida | Resultado | Leitura |
|---|---|---|
| Combinações geradas | 104 (100 com preço, 2 indisponíveis, 2 sob consulta); 24 códigos; 14 famílias | confere com a contagem manual da especificação |
| Cobertura e precisão por chave | 104/104 (v3); 103/104 na primeira execução | a melhora veio de normalização desenhada após ver o resultado |
| Preços numéricos | 100/100 | concordância com gabarito não independente |
| Exceções esperadas | 5/5 detectadas; 10/10 tratadas corretamente; nenhuma falha silenciosa | inclui preço atípico, correção, promoção, descontinuação, traços |
| Evidência | 104/104 com evidência indicada; 102 de 110 verificadas no texto; 8 só por conferência visual | verificação automática não prova que o registro esteja certo |
| Registros para a pessoa | 32 `pendente` de 104 (30,77%); 72 `consistente`; **0 `aprovado`** | `consistente` não é `aprovado`; a primeira execução tinha 11 `pendente` (10,58%) |

**Documentos sintéticos** (3 documentos inventados, US$ 0,154100, 43 combinações): cobertura estrita 28/43 (65,12%). Formato digitalizado: 15/15. Cartões em duas colunas: 13/13 após a v2. Tabela com colunas sem rótulo: **0/15** na identificação estrita.

**Custo acumulado do projeto:** US$ 0,416232 (teste de compatibilidade, case e sintéticos), por tabela de preços, **não conferido na fatura**.

## 6. Falhas identificadas nos experimentos

| Falha | Documento | Causa confirmada | Situação |
|---|---|---|---|
| Opção de coluna sem rótulo classificada em outro campo que o do gabarito | sintético tabular | o PDF não rotula a coluna; a classificação do gabarito é convenção | **não resolvida de propósito**: o sistema não reclassifica por palpite; sinaliza os 15 registros para decisão humana |
| Fim da vigência da tabela não guardado | sintéticos em blocos e digitalizado | pipeline lia só a data inicial | resolvida na v3 |
| Promoção divergente do valor impresso não aplicada | dois sintéticos | regra conservadora: só aplica se a nota confere com o impresso | mantida; registro pendente com alerta crítico |
| Preço atípico sem alerta | sintético tabular | a heurística exigia 2 referências; havia 1 | detectado na v3, com alerta nos dois preços do par |
| Mais trabalho humano depois da v3 | case e sintéticos | sinalizar atributos sem rótulo manda mais registros à revisão | **regressão aceita e declarada**; tempo extra **não medido** |

Outras limitações observadas: uma só execução por documento (sem variância), páginas digitalizadas não são verificáveis pela camada de texto, e a confiança relatada pelo modelo não é usada como probabilidade.

## 7. Melhorias implementadas

1. **Política de bloqueio** (`m5-politica-bloqueio-v1`): preço suspeito só é aprovado com a fonte, qualquer que seja a severidade.
2. **Normalização semântica** (`m5-normalizacao-semantica-v2`): marcas de nota saem dos atributos (texto impresso preservado); vigência do preço separada da vigência da variação.
3. **Reconciliação semântica** (`m5-reconciliacao-semantica-v3`): cinco vigências distintas com precedência documentada; publicação só se todas as condições temporais valem; atributo sem rótulo vira alerta em vez de palpite; anomalia com poucas referências; promoção só com uma variação identificada.
4. **Interface (M6):** importação com estimativa e confirmação de custo, painel, conferência lado a lado, conferência agrupada **só** para ambiguidade de tipo (decisão individual por registro), tabela consolidada, exportação e modo demonstração sobre cópia dos dados.

Cada versão foi registrada com hash do código, do prompt e da configuração, e preservou a saída anterior. Nenhuma versão foi usada para declarar uma estratégia superior.

## 8. Limitações

- **Sem amostra cega**: desempenho em documento novo não medido; um modelo, uma configuração, uma execução por documento.
- **Gabarito não independente**; conferência humana independente **pendente**.
- **Tempo humano: medição parcial; economia: projeção.** Só a conferência foi medida (46 min, informada, uma pessoa, sem aprovação formal dos registros). O processo atual da empresa não foi observado nem cronometrado, e a preparação e a aprovação e exportação são estimadas. A economia projetada de [estimativa_impacto_operacional.md](estimativa_impacto_operacional.md) (44 min por documento, 44,9%) **não é resultado observado** e pode até se inverter se quase todos os registros ficarem `pendente`.
- **Integral × blocos: não medido** (E2 não autorizado).
- Verificação de evidência entende tabelas com cabeçalho; outros layouts caem em conferência visual.
- Sem login, sem integração com ERP, sem recebimento automático por e-mail, sem histórico entre execuções, sem uso concorrente.
- PDF com instruções embutidas: tratado como dado por desenho, **não testado** com documento adversarial.
- Privacidade: o envio a uma API externa exige contrato de processamento, retenção e avaliação de LGPD antes de usar documentos reais.

## 9. Estratégia de implantação (resumo)

Fases, critérios e treinamento completos em `docs/discovery.md`, seção 13.

1. **Discovery e baseline**: observar o processo, definir "preço", destino, aprovador e política de dados.
2. **Piloto em modo sombra**: o fluxo manual continua oficial; o PriceFlow processa em paralelo, sem publicar.
3. **Operação assistida**: pessoas conferem e aprovam pelo PriceFlow; medir tempo humano, custo, erro e adoção.
4. **Homologação de ERP**: idempotência, versionamento, rollback.
5. **Expansão gradual**, com monitoramento de custo, exceções e mudança de layout.

Limites inegociáveis em todas as fases: nada chega ao destino sem aprovação por pessoa identificada; nenhum lote incompleto ou com pendência é publicado como completo.
