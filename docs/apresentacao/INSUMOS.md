# Insumos para a apresentação executiva

Este arquivo **só organiza o material** (fontes e capturas). O material de apresentação foi elaborado **separadamente**, fora deste repositório. Nenhum valor do PDF do case aparece nos arquivos versionados: o que for do case vem como agregado.

## 1. Sugestão de sequência e fontes

| # | Tópico do slide | Mensagem em uma frase | Fonte principal | Captura ou figura |
|---|---|---|---|---|
| 1 | Problema | PDFs de fornecedores misturam herança de nomes, correções em notas, promoções e traços; digitar é lento e arriscado | `docs/resumo_executivo.md`, `docs/documentacao_executiva.md` §1 | — |
| 2 | Proposta | A IA lê e transcreve, o código calcula e valida, a pessoa aprova | `docs/documentacao_executiva.md` §3 | tabela de papéis |
| 3 | Arquitetura | Fluxo PDF → IA → reconciliação → validação → conferência → planilha | `docs/documentacao_executiva.md` §2, `docs/arquitetura.md` | diagrama mermaid de §2 |
| 4 | Demonstração | Fluxo completo sem chave de API, com dados inventados | `docs/roteiro_demonstracao.md` | `02_importacao_demonstracao.png`, `03_painel_execucao_armazenada.png`, `04_conferencia_lado_a_lado.png` |
| 5 | Proteções | Preço suspeito não é aprovado sem fonte; consistente não é aprovado | `docs/roteiro_demonstracao.md` cena 3 | `05_protecao_preco_suspeito.png` |
| 6 | Escala da conferência | Ambiguidade de tipo pode ser decidida em grupo, com decisão individual por registro | `docs/m6_interface.md` | `06_conferencia_agrupada.png` |
| 7 | Resultados | 104/104 combinações, 100/100 preços, 5/5 exceções, 32 pendentes, 0 aprovados | `docs/relatorio_avaliacao.md`, `docs/resumo_executivo.md` | números do quadro |
| 8 | Generalização | 3 documentos inventados: 28/43; tabela sem rótulo 0/15, sinalizada | `docs/relatorio_avaliacao.md` | quadro por documento |
| 9 | Custos e impacto | US$ 0,24 (case) e US$ 0,42 (projeto), por tabela de preços; conferência humana medida: 46 min (informado, uma pessoa); processo manual estimado; economia só como **projeção** rotulada (44 min, 44,9%, 73,3 h por 100 documentos) | `docs/resumo_executivo.md`, `docs/estimativa_impacto_operacional.md`, `outputs/custos.jsonl` (local) | quadro de custos; quadro manual × assistido marcado como hipótese |
| 10 | Saída | Planilha de conferência e de publicação (`PARCIAL`/integral) | `docs/m6_interface.md` | `07_tabela_consolidada.png`, `08_exportacao.png` |
| 11 | Limitações e honestidade | Gabarito com IA, sem amostra cega, sem medição humana | `docs/documentacao_executiva.md` §8 | — |
| 12 | Próximos passos e implantação | Medir, validar com pessoa, piloto em modo sombra | `docs/discovery.md` §13, `docs/resumo_executivo.md` | fases |
| Apêndice | Rastreabilidade e segurança | requisito → teste; auditorias | `docs/matriz_rastreabilidade.md`, `docs/auditoria_seguranca_repositorio.md`, `docs/auditoria_dependencias.md` | — |

## 2. Capturas disponíveis (`docs/m6_capturas/`)

Todas feitas em **modo demonstração**, com a "Pessoa Fictícia de Teste" e documentos inventados.

| Arquivo | Mostra |
|---|---|
| `01_importacao_ao_vivo.png` | tela de importação com um PDF sintético enviado e o botão **Estimar custo** (a extração só é liberada depois da estimativa e da confirmação; nenhuma estimativa nem chamada aparece na captura) |
| `02_importacao_demonstracao.png` | lista das execuções armazenadas da demonstração |
| `03_painel_execucao_armazenada.png` | painel operacional (indicadores da execução original) |
| `04_conferencia_lado_a_lado.png` | campos do registro ao lado da página do PDF |
| `05_protecao_preco_suspeito.png` | aprovação recusada sem a fonte |
| `06_conferencia_agrupada.png` | decisão por grupo de ambiguidade de tipo |
| `07_tabela_consolidada.png` | tabela de registros, com indisponível e sob consulta vazios |
| `08_exportacao.png` | exportação de conferência e de publicação |

## 3. O que **não** pode ir para slides públicos

- Códigos, produtos e preços do PDF do case, a planilha `entrega/*.xlsx`, o gabarito e `docs/especificacao.md`: ficam locais.
- Qualquer frase do tipo "acurácia", "aprovado" ou "referência certificada" para o case.
- Qualquer afirmação de economia de tempo como resultado observado: o processo manual **não foi cronometrado**. Pode-se mostrar a conferência medida (46 min, informada) e a projeção de `docs/estimativa_impacto_operacional.md` (44 min por documento, 44,9%, 73,3 h por 100 documentos, US$ 24,06 de IA), sempre rotulada "projeção com hipóteses". Os números antigos (30 min, 68 min, 69,4%, 113,3 h) só aparecem como "projeção histórica, anterior à medição humana".

## 4. Cuidados de redação

- Diga sempre: gabarito anotado com assistência de IA; os quatro documentos não são amostras cegas; um modelo, uma execução por documento.
- Diga que a demonstração usa **resposta armazenada** de uma execução real anterior e **decisões simuladas** de pessoa fictícia.
- Custos são calculados pela tabela de preços, **não conferidos na fatura**.
