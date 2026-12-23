# Arquitetura

**Revisão 3 — 21/12/2026. Arquitetura aprovada; M3 implementada.** As medições reais da M3 estão
na seção 12. Acurácia ainda não foi avaliada (M5), e a comparação entre estratégias continua
sendo hipótese: a estratégia B existe no código, mas não foi executada na API.

## 1. Decisão

1. A leitura do documento é feita por uma **API de IA multimodal com suporte nativo a PDF**.
   O modelo recebe o PDF, não um texto pré-processado.
2. O **Python** fica responsável por validação determinística, normalização monetária,
   integridade, regras de negócio, rastreabilidade e exportação.
3. Duas estratégias, **documento inteiro** e **blocos com reconciliação global**, usam o mesmo
   contrato, o mesmo prompt e o mesmo pós-processamento. Escolhe-se por configuração.
4. A implementação começa pelo documento inteiro **por exigir menos código**, não por haver
   evidência de que é melhor. A escolha final segue o protocolo da seção 6.
5. **pypdf** (BSD-3-Clause) substitui o PyMuPDF.
6. **Não** se implementa agora um motor de extração convencional.

Isto diverge da especificação (seções 4 e 4.2), que propunha PyMuPDF, extração de texto com
coordenadas e imagens "quando necessário".

## 2. Fluxo

```mermaid
flowchart LR
    PDF --> I[ingestion<br/>hash, validação, texto por página]
    I --> D[dividir_em_blocos<br/>1 bloco ou N blocos]
    D --> E[extraction<br/>API multimodal, PDF nativo]
    E --> R[reconciliation<br/>global, em Python]
    R --> V[validation<br/>regras e alertas]
    V --> H[review<br/>decisão humana]
    V --> C[export<br/>XLSX de conferência]
    H --> P[export<br/>XLSX de publicação]
    E -.-> A[(provider<br/>adaptador)]
```

| A IA | O Python |
|---|---|
| lê texto, tabelas, imagem, colunas e riscado | valida arquivo, calcula SHA-256, divide em blocos |
| relaciona produto e variação, herda nomes | converte texto impresso em `Decimal` e datas |
| transcreve preços, notas, correções e condições | aplica correções, vigências e regras de negócio |
| informa página e trecho de cada item | confere páginas e trechos, gera alertas, define status |
| declara o que viu em cada página | controla revisão, auditoria e exportação |

A IA não converte valores, não calcula, não decide status e não aprova.

## 3. PDF nativo: o que a documentação informa

Consultada em 21/12/2026. Não testado neste projeto.

| | Claude | OpenAI | Gemini |
|---|---|---|---|
| Recebe PDF direto | sim | sim | sim |
| Vê imagem da página e texto | sim | sim, em modelos com visão | sim, depende do modelo e da configuração |
| Limites | 128 MB por requisição (varia por plataforma); 600 páginas (100 em contexto menor que 1M) | 50 MB por arquivo e no total; páginas não informadas | 1.000 páginas; 50 MB (\*) |
| Tokens por página | texto 1.500–3.000 (típico) + imagem até 1.568 | não informado | 258–1.120 (\*) |
| PDF + saída em JSON Schema | não informado nas páginas lidas | não informado | não informado |

(\*) Obtido de resumo automático do trecho final da página; conferir antes de usar.

Fontes: [Claude](https://platform.claude.com/docs/en/build-with-claude/pdf-support),
[OpenAI](https://developers.openai.com/api/docs/guides/pdf-files),
[Gemini](https://aistudio.google.com/docs/document-processing).

Outros pontos do Claude que afetam o desenho:

- [Saída estruturada](https://platform.claude.com/docs/en/build-with-claude/structured-outputs):
  até 16 parâmetros com tipo união e 24 opcionais; restrições numéricas não são aceitas. Por
  isso o contrato do modelo não tem campos anuláveis: `""` significa não impresso.
- [Citações](https://platform.claude.com/docs/en/build-with-claude/citations): incompatíveis
  com saída estruturada e não citam página digitalizada. Não serão usadas.
- PDF protegido por senha não é aceito.

**Benefícios:** um único mecanismo para página textual e digitalizada; o layout e o riscado
chegam como imagem; sem OCR nem regras por fornecedor; menos código e menos dependências.

**Limitações:** custo por documento; resultado não determinístico; sem coordenadas nativas;
o documento sai da máquina; dependência de um fornecedor externo; a qualidade em página
digitalizada e em texto riscado precisa ser demonstrada por teste.

O adaptador traduz `ParteDocumento` para o formato de cada fornecedor, e o pipeline não muda.

## 4. Estratégias

- **A — documento inteiro:** uma chamada com o PDF completo.
- **B — blocos:** o PDF é dividido (N páginas por bloco, sem sobreposição), cada bloco é uma
  chamada, e o contexto aberto no fim de um bloco vai para o seguinte. A reconciliação global
  é a mesma de A, em Python, sem uma segunda passagem de IA.

| Critério | A — documento inteiro | B — blocos | Como medir |
|---|---|---|---|
| Acurácia | o modelo relaciona notas e itens distantes; respostas longas podem degradar | foco maior por página; erro se a relação cruza blocos | acurácia de preço e de ausência |
| Cobertura | omissão é difícil de perceber; só há a declaração do modelo por página | falha e omissão ficam localizadas no bloco | recall, precisão, itens por página |
| Custo | instruções e schema enviados uma vez | repete instruções e schema por chamada; permite reprocessar só um bloco | tokens totais, com retries |
| Latência | uma resposta longa | sequencial com contexto é a soma das chamadas; paralelizar perde o contexto | tempo de parede |
| Complexidade | menor | divisão, contexto, junção e falha parcial | código e testes adicionais |
| Contexto | preservado | depende do contexto repassado e da reconciliação | casos entre páginas (R09, R10, R16) |
| Escala | limitada pelo tamanho da saída e pelo contexto | cresce com o número de páginas | PDF sintético longo |
| **Resultado** | **não medido** | **não medido** | |

As células de A e B são expectativas a testar, não conclusões.

## 5. Estimativas em papel

Não são medições. PDF do case medido com pypdf: 5 páginas, 153 KB, texto nas páginas 1–4 e
apenas imagem na página 5.

- **Entrada:** pelo teto da documentação do Claude, 5 × (3.000 + 1.568) ≈ 23 mil tokens, mais
  instruções e schema. As páginas deste PDF têm no máximo 3.151 caracteres, então o texto
  tende a ficar abaixo do típico.
- **Saída:** um item de exemplo serializado tem 372 caracteres. Para as 104 combinações da
  contagem preliminar, cerca de 10 mil tokens (4 caracteres por token), **sem** notas nem
  tokens de raciocínio. Por isso o limite de saída padrão é 64 mil, com streaming.
- **Custo, ordem de grandeza:** com Claude Opus 5.5 a US$ 4 / US$ 20 por milhão (tabela de
  03/11/2026, conferir), cerca de US$ 0,30 por execução **antes** de raciocínio e retries.
  A saída pesa mais que a entrada e é parecida nas duas estratégias.

## 6. Protocolo de comparação

Definido antes de qualquer resultado.

- **Fixo:** mesmo modelo, contrato, instruções e parâmetros.
- **Variações:** A; B com 1 página por bloco; B com 2 páginas, se houver tempo.
- **Documentos:** o PDF do case e ao menos dois sintéticos (um longo; um com correção distante
  do item e produto que continua na página seguinte).
- **Repetições:** 3 execuções por combinação, para expor variação.
- **Medidas:** as da especificação (seção 8), antes da revisão humana, mais tokens, tempo,
  falhas e respostas inválidas.
- **Regra de escolha, nesta ordem:** (1) nenhum preço inventado e todas as exceções críticas
  sinalizadas; (2) cobertura e acurácia de preço; (3) em empate, a mais simples; (4) custo e
  latência.
- **Limite:** um documento real de 5 páginas não permite generalizar. Os resultados serão
  relatados com denominadores em [relatorio_avaliacao.md](relatorio_avaliacao.md).

## 7. Rastreabilidade sem coordenadas

Cada evidência leva página e trecho literal. O Python:

1. confere se a página existe no bloco enviado;
2. em página textual, procura o trecho na camada de texto (normalizando espaços) e registra
   `localizado_no_texto`; valor não localizado gera alerta;
3. em página só-imagem, marca como não verificável (`null`), o que orienta a revisão humana;
4. em página textual, sinaliza valores monetários presentes no texto que não aparecem em
   nenhum item nem nota, como indício de omissão.

Os itens 2 e 4 são verificações genéricas, não um segundo extrator, e podem gerar alarmes
falsos quando a ordem do texto difere da visual. Previstos para a missão M4.

## 8. Bibliotecas de PDF

| Biblioteca | Licença | Uso |
|---|---|---|
| **pypdf** 7.4.2 | BSD-3-Clause | agora: validar, contar, texto por página, dividir |
| reportlab 5.1.3 + Pillow 13.0.0 | BSD / MIT-CMU | só testes: gerar PDFs sintéticos |
| pypdfium2 | BSD-3-Clause / Apache-2.0 | se a interface precisar renderizar páginas |
| pdfplumber | MIT | candidata ao caminho convencional em produção |
| PyMuPDF | AGPL-3.0 ou comercial | **removida** |

Com PDF nativo não é preciso renderizar páginas nem extrair coordenadas, que eram as razões
para o PyMuPDF. A AGPL impõe obrigações de abertura de código que exigiriam avaliação jurídica
antes do uso numa empresa. O que se perde: coordenadas para destacar o trecho na tela.

## 9. Alternativa convencional e arquitetura híbrida (produção, não implementada)

**Convencional:** pdfplumber ou pypdfium2 para texto e tabelas, OCR (por exemplo, Tesseract)
para páginas digitalizadas e regras por layout.

- A favor: determinístico, custo por documento muito baixo, coordenadas exatas, dados não
  saem da empresa.
- Contra: regras por fornecedor, quebra com layout novo, OCR e detecção de riscado exigem
  trabalho próprio, manutenção cresce com o número de formatos.

**Híbrida:** rotear por fornecedor e layout. Formatos estáveis e de alto volume vão pelo
caminho convencional; formatos novos, páginas digitalizadas e casos de baixa confiança vão
para a IA; numa amostra, os dois caminhos se conferem. Ambos produziriam o mesmo `Lote`, de
modo que validação, revisão e exportação não mudam.

Só faz sentido depois de medir volume, custo da IA e estabilidade dos layouts no piloto.

## 10. Módulos

| Módulo | Entrada → saída | Usa IA |
|---|---|---|
| `ingestion` | caminho → `DocumentoIngerido` → blocos | não |
| `extraction` | `BlocoDocumento` → `ExtracaoBloco` | sim |
| `reconciliation` | blocos extraídos → `Lote` (conversão determinística) | não |
| `commercial` | `Lote` → `Lote` com correções, promoções, vigências e descontinuação aplicadas | não |
| `evidence` | `Lote` + texto do PDF → evidências verificadas ou para conferência visual | não |
| `validation` | `Lote` → `Lote` com alertas (informativo, atenção, crítico) e status | não |
| `review` | registro + decisão humana → registro novo; diário `decisoes.jsonl` | não |
| `export` | `Lote` → XLSX de conferência ou de publicação | não |
| `trilha` | alertas, eventos de auditoria e texto normalizado, comuns às etapas | não |
| `pipeline` | orquestra as etapas automáticas | — |

Mantidas da revisão 1: contratos em duas camadas, invariantes no schema, provedor
substituível, registros imutáveis com eventos de revisão.

## 11. Em aberto

- Qualidade da extração: falta a avaliação contra o gabarito (M5).
- Estratégia B na API real e comparação com A, conforme a seção 6.
- Privacidade antes de usar PDFs reais: contrato de processamento, retenção e LGPD. O envio é
  em base64 na própria requisição, sem armazenar o arquivo na API de arquivos.
- `preco_original` quando há preço riscado e promocional: adotado na M4 o valor impresso
  vigente (o riscado fica em `valores_impressos`; as datas, em `periodos`).

## 12. Verificado na M3 (21/12/2026)

Medido com a API real, modelo `claude-sonnet-5-5`, esforço `medium`, estratégia A.

| Ponto | Resultado |
|---|---|
| PDF nativo junto com saída estruturada | aceito; o schema (sem anuláveis) foi aceito |
| Validação local do schema | executada em toda resposta (Pydantic) |
| Página só-imagem | lida em teste sintético e processada no PDF do case (qualidade: M5) |
| Valor riscado | reconhecido em teste sintético e no PDF do case |
| Contagem prévia de tokens | igual ao uso real nas duas chamadas (7.122 e 15.669) |
| PDF do case, estratégia A | 15.669 tokens de entrada, 20.931 de saída, 95,3 s, 1 chamada |
| Custo estimado | US$ 0,24 por tabela de preços (compatibilidade: US$ 0,02) |

A saída real (20,9 mil tokens, incluindo raciocínio) foi o dobro da estimativa em papel da
seção 5 (cerca de 10 mil, sem raciocínio nem notas). O teto configurado, 48 mil, deixou folga.

**Ausência de dados.** O contrato enviado ao modelo não admite nulos: texto vazio e lista vazia
significam "não impresso". No domínio, `reconciliation.py` converte para `None`, e o tipo de
preço distingue sob consulta, indisponível e sem valor informado. Preço ausente nunca vira zero.

**Controle de custo.** Antes de cada chamada o pipeline conta os tokens de entrada, calcula o
pior caso (saída no teto, vezes as tentativas) e recusa se o acumulado em `outputs/custos.jsonl`
mais esse valor passar de `PRICEFLOW_MAX_CUSTO_USD`. A resposta bruta fica em `outputs/` e
reprocessar não chama a API de novo, salvo `--forcar`. Se o modelo recusar por política, a
API repete a chamada em um modelo alternativo (`fallbacks`); o modelo que respondeu aparece
nas métricas.

**Rastreabilidade.** Página e trecho vêm do modelo e saem marcados como "não verificada". A
conferência no texto do PDF e as demais validações são da M4.

## 13. M4: reconciliação, validação, vigências e conferência (21/12/2026)

Tudo local, determinístico e sem custo de IA: parte da resposta bruta salva na M3, que nunca é
reescrita. As saídas vão para `outputs/<hash>/m4/`.

```
resposta salva → conversão → regras comerciais → verificação de evidências → validação
              → reaplicação das decisões humanas (decisoes.jsonl) → JSON, XLSX, auditoria, métricas
```

**Regras comerciais (`commercial.py`).** Precedência: (1) correção documentada, (2) promoção no
período, (3) valor impresso. Uma regra só é aplicada quando a nota identifica sem adivinhar:
- *correção* sem data: exige código, atributos e **valor anterior igual ao impresso** em um
  único registro. Se o valor não confere, há mais de um registro compatível ou duas notas
  disputam o registro, nada é aplicado e o registro recebe alerta crítico;
- *promoção*: exige período documentado e valor igual ao impresso vigente; gera período
  promocional e, após o fim, o período regular com o valor que a própria nota informa;
- *nota datada de correção*: só é aplicada como confirmação do retorno ao preço regular após uma
  promoção. Reajuste datado sem promoção correspondente **não** é aplicado (alerta de atenção);
- *descontinuação*: "até D" encerra em D; "a partir de D" em D−1; sem indicação, D inclusivo
  com alerta de atenção;
- notas sem código, ou com código ausente da tabela, viram alerta do documento.
A correção altera `preco`, mantém `preco_original` e `valores_impressos`, acrescenta evidência
de correção e **sempre exige aprovação humana**. O preço do registro é o do período vigente na
data de referência; `commercial.aplicavel_em(registro, data)` responde por qualquer data.

**Verificação de evidências (`evidence.py`).** Uma evidência nasce `indicada_pela_ia` e só vira
`verificada_automaticamente` se o código comprovar, no texto da página: o trecho (literal ou com
os termos na ordem em linhas vizinhas), o valor, o código que localiza a linha, o valor como
célula dessa linha e a associação à variação (posição da coluna no cabeçalho, ou linha única
com os atributos que distinguem a variação). Qualquer elo que falte vira
`conferencia_visual_necessaria`; página sem texto sempre vai para conferência visual; valor
ausente da página ou em coluna diferente é alerta crítico. `confirmada_por_pessoa` só nasce de
uma decisão humana. **Limite:** a checagem entende tabelas de colunas com cabeçalho e linhas
com um valor por variação; outro layout cai em conferência visual, não em aprovação.

**Validação (`validation.py`).** Alertas em três severidades. Heurísticas (preço atípico entre
variações comparáveis, valor sem centavos) são configuráveis (`RegrasValidacao`) e dizem "não
afirma que há erro". `consistente` = sem alerta de atenção ou crítico e com evidência de valor
verificada automaticamente; **não é aprovação**. O motor é idempotente e nunca altera registro
decidido por pessoa.

**Conferência humana (`review.py`, sem interface).** Aprovar, rejeitar, editar, reabrir,
confirmar evidência, aprovar em massa (só `consistente`) e aprovar o lote. Responsável precisa
ser pessoa identificada ("sistema", "ia", "modelo" são recusados); alerta crítico só é aprovado
com a fonte que o resolve; aprovar exige evidência comprovada; edição volta o registro a
`pendente`; o lote só é aprovado com todos os registros decididos. Cada decisão acrescenta
`EventoRevisao` ao registro, `EventoAuditoria` ao lote e uma linha em `decisoes.jsonl`, que é
reaplicado quando o lote é reconstruído (decisão cujo registro mudou vira "órfã", reportada).

**Exportação (`export.py`).** `exportar_conferencia`: todos os registros, com valor impresso,
original, reconciliado, status, evidência e alertas. `exportar_publicacao`: só `aprovado` e
aplicável na data, com o preço do período; recusa data anterior à vigência e lote incompleto;
`PARCIAL` no nome do arquivo e na aba Conferência, com a lista do que ficou de fora, a menos que o
lote tenha sido aprovado por inteiro (`INTEGRAL`). A planilha de conferência mantém as abas Precos,
Vigencias, Excecoes, Condicoes e Resumo. A de publicação tem três abas para a equipe de compras:
**Tabela de preços** (código, produto, variação com medidas, configuração, acabamento e revestimento,
preço em R$, situação, vigência inicial e final), **Condições comerciais** e **Conferência** (aprovação,
pendências, rejeições, origem no PDF, histórico de decisões e períodos de preço). O arquivo leva o
sufixo `_v2` e não sobrescreve os arquivos do layout anterior.

**Auditoria.** `Lote.auditoria` (e `auditoria.jsonl`): quando, etapa, registro, regra, campo,
valor anterior e novo, estado anterior e posterior, página, evidência, responsável e
justificativa. As etapas automáticas registram só o que mudou.

**Limitações conhecidas** (também em `docs/relatorio_avaliacao.md`): nenhuma decisão humana foi
tomada no PDF do case; a acurácia não foi medida; a verificação de colunas depende do layout;
notas de correção e promoção dependem de o modelo ter extraído código, atributo e valores
corretamente (a regra confere com o impresso, mas não consegue recuperar nota omitida); a
leitura de "até/a partir de" cobre português com datas completas (dd/mm/aaaa ou por extenso);
não há conversão de moeda nem aplicação de impostos, descontos ou derivados (ex.: acréscimo
por grade), que ficam registrados como condições.

## 14. M5: avaliação (21/12/2026)

Pacote `evaluation/`, fora de `src/`: é o único código que lê `tests/golden/`, e a aplicação não o importa
(teste de guardrail). Não faz chamada de rede nem reprocessa o documento.

- **Preservação:** `registro.congelar_saidas` copia as saídas da M3 e da M4 para `outputs/<hash>/m5/baseline/`
  (somente leitura, com hash); `registro.registrar_experimento` grava código (hash por arquivo), prompt
  (hash das instruções e do contrato), modelo, configuração pública e pacotes. Um rótulo não se reutiliza:
  mudança depois de consultar o gabarito exige rótulo novo.
- **Comparação:** pareamento por chave (código, acabamento, grade/tecido) com segunda passagem tolerante a marca
  de nota; etapa A (bruta) contra o preço impresso, etapa B (M4) contra o preço reconciliado na data de
  referência; toda taxa com numerador e denominador. Contagem igual à esperada não é tratada como identificação
  correta.
- **Casos críticos, vigências, condições:** derivados da estrutura do gabarito, não de valores no código.
  Condições comerciais são checadas por texto (proxy).
- **Política adicionada na M5 (`m5-politica-bloqueio-v1`):** alerta de preço suspeito
  (`CODIGOS_QUE_EXIGEM_CONFIRMACAO` em `schemas.py`) exige a fonte para aprovar, qualquer que seja a severidade;
  o invariante do contrato recusa registro aprovado sem fonte nesses casos.
- **Sintéticos:** `evaluation/sinteticos/` gera três PDFs (tabela textual, blocos, digitalizado) com gabarito por
  construção no mesmo formato. O código de extração não foi ajustado a eles.
- **Estado do gabarito:** anotado com assistência de IA; conferência humana independente não confirmada.

## 15. Versões experimentais v2 e v3 (21/12/2026)

Reprocessam localmente a mesma resposta bruta (sem API); os resultados das versões anteriores ficam preservados em
`outputs/<hash>/m5/`. Os documentos usados para desenhar essas versões **deixaram de ser amostras cegas**.

**v2 `m5-normalizacao-semantica-v2`:** marcas de nota (`*†‡¹²³`) saem dos atributos e ficam em `marcas_de_nota`
(texto impresso preservado); vigência do preço × vigência da variação.

**v3 `m5-reconciliacao-semantica-v3`:**

- **Cinco vigências distintas** (`RegistroPreco`): da tabela (`vigencia_da_tabela_*`, vinda do cabeçalho; nota de vigência só
  completa ou confirma), do preço (`vigencia_do_preco_*`), da promoção (`vigencia_da_promocao_*`), da variação
  (`vigencia_da_variacao_*`, até o último dia de venda) e a data de descontinuação da nota (`data_de_descontinuacao`).
  `vigencia_inicio`/`vigencia_fim` mantêm o significado original (intervalo dos `periodos`).
- **Precedência** (`commercial.PRECEDENCIA_DE_VIGENCIA`): 1) tabela; 2) variação (descontinuação); 3) promoção, dentro de 1 e 2;
  4) o período resultante decide o preço publicável; fim da tabela e da variação só encurtam o último período; 5) sem data
  documentada não há limite inventado. Texto de vigência com data de papel desconhecido: alerta de documento
  `VIGENCIA_DA_TABELA_AMBIGUA`, fim não inferido.
- **Publicável** somente se todas as condições temporais valem (`impedimentos_de_vigencia`); a publicação recusa data
  depois do fim da tabela e informa, por registro, a condição que falhou.
- **Tipo dos atributos da variação** (`variacoes.py`): o campo escolhido pela extração é preservado; se o texto das páginas
  não traz rótulo do tipo (acabamento, tecido/grade/revestimento, cor), ou traz o de outro tipo, o registro recebe
  `CLASSIFICACAO_DE_VARIACAO_AMBIGUA` (atenção) e vai à revisão. Página sem camada de texto: tipo declarado, não verificável.
  `configuracao` e `medidas_cm` não são verificados por rótulo.
- **Anomalia com pouca referência** (`validation.py`): uma única referência comparável e razão ≥ `razao_atipica` já configurada →
  `PRECO_ATIPICO_POUCA_REFERENCIA` (exige fonte para aprovar); nenhuma referência → `SEM_REFERENCIA_PARA_VALIDAR_PRECO`
  (informativo, registra que a verificação não foi possível). Nenhum limite comercial novo.
- **Promoção:** aplicada só com produto, variação, valor e período identificados; nota que serviria a mais de um registro não
  é aplicada (crítico). Promoção divergente do impresso continua não aplicada e pendente.
- **Custo:** a sinalização de tipo aumenta os registros pendentes quando o documento não rotula o atributo (tempo humano
  adicional não medido).
