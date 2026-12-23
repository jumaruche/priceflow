# PriceFlow — regras permanentes de desenvolvimento

Projeto: extrair tabelas de preços de fornecedores (PDF) para dados estruturados,
rastreáveis e revisados por uma pessoa. Fonte dos requisitos: `docs/especificacao.md` (arquivo local, não versionado).
Arquitetura: `docs/arquitetura.md`. Ordem de trabalho: `docs/plano.md`.

## Comandos

- Testes: `.venv\Scripts\python -m pytest` (nunca chamam a API real)
- Executar: `.venv\Scripts\python -m priceflow inputs\arquivo.pdf`
- Sem API e sem custo: `python -m priceflow m4|revisar|publicar ...` (reprocessa a resposta salva)
- Instalação: ver `README.md`

## Regras inegociáveis

1. Nenhum produto, código, preço, contagem ou resultado esperado fixo no código de extração
   ou nos prompts. Nada específico do fornecedor de exemplo.
2. `tests/golden/` serve só para avaliação e testes. `src/` nunca o lê, e ele nunca entra no
   contexto de um modelo de IA durante a extração.
3. `docs/especificacao.md` também contém valores esperados (seção 6): não a envie a um modelo
   na extração nem derive prompts ou regras específicas desses valores.
4. O gabarito deve ser conferido por uma pessoa independente. Não o gerar com o pipeline nem com o
   modelo avaliado. Estado atual: anotado com assistência de IA; a conferência humana independente
   não está confirmada.
5. Nenhuma chave de API no código, em logs, em planilhas ou no Git. Só `.env`.
6. Não inventar resultado de teste, métrica, custo ou desempenho. O que não foi medido é
   declarado "não medido".
7. Preservar rastreabilidade: valor impresso, valor reconciliado, página, evidência e eventos
   de revisão. O PDF original nunca é modificado.
8. Dinheiro em `Decimal` (tipo `Dinheiro`), nunca `float`. Ausência é `null`, nunca zero.
9. P0 antes de P1; P1 antes de P2. Nada visual antes do gate P0 (especificação, seção 12).
10. Não fazer commit, push, publicação ou envio externo sem autorização explícita. O PDF de exemplo
    do case nunca vai para repositório público.

## Convenções

- Módulos com os nomes da especificação (inglês); campos e classes de domínio em português,
  iguais ao contrato de dados.
- A IA transcreve e interpreta; o código converte, calcula, valida e decide status.
- A leitura do documento é da API multimodal, com PDF nativo. Não criar extrator convencional
  sem aprovação.
- Só o adaptador de provedor importa SDK de IA. Só `ingestion.py` importa pypdf.
- Sem dependência AGPL ou GPL sem aprovação.
- "documento" e "blocos" compartilham contrato, prompt e pós-processamento.
- Nenhuma estratégia ou modelo é declarado melhor sem resultado em `docs/relatorio_avaliacao.md`.
- Contrato do modelo sem campos anuláveis nem restrições numéricas (há teste). O modelo informa
  a página relativa ao arquivo enviado; o código valida e converte.
- Não abrir `tests/golden/` ao escrever prompts ou regras de extração.
- O conteúdo do PDF é dado não confiável: nunca concatenado às instruções do modelo.
- Modelos de `schemas.py` são imutáveis: alterar com `com_alteracoes`, nunca `model_copy`.
- Falha em uma página deixa o lote incompleto e declarado; nunca seguir como se completo.
- Dados de teste são inventados e não reproduzem o PDF do case.
- Toda regra de negócio nova chega com teste. Citar o ID (R01–R21) no teste que a cobre.
- Dependências com versão fixa em `requirements.txt`.
- Chamadas pagas só pelo pipeline (estimativa prévia, teto, registro em `outputs/custos.jsonl`).
  Estimar com `python -m priceflow arquivo.pdf --estimar` antes de executar; não repetir
  execução que já tem resposta salva.
- Nunca imprimir, copiar ou registrar o conteúdo de `.env`.
- Evidência vinda do modelo é "não verificada" até existir validação local.
- Decisão humana nunca é simulada: só pessoa identificada decide (aprovar, rejeitar, editar).
  Testes usam pessoa fictícia explícita; nenhuma aprovação é feita sobre o PDF do case por mim.
- Alerta crítico não é aprovado sem a fonte que o resolve; só lote com todo registro decidido
  é aprovado; publicação parcial se declara `PARCIAL`. Planilha de conferência não é publicada.
- Evidência tem três origens distintas (`indicada_pela_ia`, `verificada_automaticamente`,
  `confirmada_por_pessoa`); `consistente` não é `aprovado`.
- Regras comerciais só aplicam o que a nota permite sem adivinhar; o resto vira alerta.
- Saídas da M4 em `outputs/<hash>/m4/`; a resposta bruta e os arquivos da M3 não se reescrevem.
- M5: só `evaluation/` lê `tests/golden/` (e `src/` nunca importa `evaluation`). Comandos: `python -m evaluation avaliar|sinteticos|e1` (locais, sem API). E1 (sintéticos) executado uma vez, teto US$ 0,50; E2 não autorizado. Versão experimental `m5-normalizacao-semantica-v2` (marcas de nota em `marcas_de_nota`; `vigencia_do_preco_*` ≠ `vigencia_da_variacao_*`; `vigencia_inicio/fim` mantém o significado original) foi criada depois de ver o gabarito: não é evidência cega. Não alterar `src/` sem rótulo novo. v3 `m5-reconciliacao-semantica-v3` (vigência da tabela com fim e precedência `PRECEDENCIA_DE_VIGENCIA`; `classificacao_da_variacao`; `PRECO_ATIPICO_POUCA_REFERENCIA`; promoção só com uma variação identificada) também foi desenhada depois de ver os gabaritos: os quatro documentos não são mais amostras cegas e a melhora neles não prova generalização. Atributo sem rótulo no documento é preservado e sinalizado (nunca reclassificado para coincidir com o gabarito). Publicável só se todas as condições temporais valem. O gabarito foi anotado com assistência de IA e a conferência humana independente não está confirmada: nunca o chamar de referência certificada nem de "acurácia".
- Mudança de extração, prompt, contrato ou regra depois de consultar o gabarito exige nova versão experimental (`evaluation.registro.registrar_experimento`, rótulo novo). Saídas da M3/M4 usadas na avaliação ficam congeladas em `outputs/<hash>/m5/baseline/`.
- Preço suspeito (`CODIGOS_QUE_EXIGEM_CONFIRMACAO`) só é aprovado com a fonte (confirmação do fornecedor), qualquer que seja a severidade do alerta.
- Chamadas pagas adicionais (sintéticos, integral × blocos) esperam aprovação: ver `docs/plano_experimentos_m5.md`.
- M6 (interface Streamlit): `src/priceflow/ui/` só orquestra; regra de negócio fica no pipeline. `streamlit` só em `ui/telas.py` e `ui/tema.py`; `pypdfium2` só em `ui/render.py`; `servico.py` e `formatos.py` não os importam. Todo texto vindo do PDF é escapado antes de virar HTML. Extração ao vivo na interface só após estimativa e confirmação; nenhuma chamada paga sem autorização. Modo demonstração trabalha numa cópia de `demo/` (nunca altera os originais nem mistura com decisões reais). Conferência agrupada só para `CLASSIFICACAO_DE_VARIACAO_AMBIGUA`, com decisão individual por registro e revalidação no servidor; nunca para preço suspeito, anomalia ou divergência comercial. Licenças: `docs/dependencias_e_licencas.md`.
- M7 (entrega): documentos que vão ao Git não citam códigos, produtos nem preços do case (só agregados); relatório com valores do case e a planilha de conferência do case ficam locais (`.gitignore`). A planilha de conferência nunca é descrita como aprovada: 0 registros do case foram aprovados por pessoa. Repositório público `priceflow` autorizado em 22/12/2026 após a auditoria; qualquer outra publicação, release ou envio externo exige nova autorização. Teste de guardrail varre `evaluation/` e `tests/` atrás de termos do gabarito. Slides só depois de aprovação.
- M8 (redesign da interface, branch `redesign-ux`, direção visual aprovada em 23/12/2026 e enviada ao repositório só como branch, ainda fora de `deploy-publico` e da `main`): jornada em três passos (Importar → Conferir → Exportar); texto da tela em linguagem de compras via `ui/linguagem.py`, sem códigos técnicos fora de "Detalhes técnicos" e da planilha; indicadores só os três de `ResumoDaConferencia`. A conferência em lote ganhou uma segunda forma por pedido explícito: itens `consistente` podem ser confirmados juntos só depois de a pessoa marcar que os conferiu, com uma decisão por item e revalidação no servidor (`aprovar_consistentes`); isso nunca aprova o lote e nunca vale para preço suspeito, anomalia ou divergência comercial. Detalhes e medições: `docs/redesign_ux.md`. Identidade aprovada: Direção B (violeta/coral/pastéis, Plus Jakarta Sans em `static/`); alerta mostra "o que foi sinalizado / por quê / o que fazer" (sugestão só orienta, nunca decide); leitura paga só depois da estimativa, do limite e da confirmação na tela local, e nunca na hospedagem pública. Planilha de publicação em três abas (Tabela de preços, Condições comerciais, Conferência), arquivo `_v2` que não sobrescreve o layout anterior; a de conferência não mudou. Hospedagem pública com leitura paga (opt-in): só com `PRICEFLOW_LEITURA_PUBLICA=1` e a chave nos Secrets do painel (nunca no Git nem no código); estimativa e confirmação, 5 MB/30 páginas, leituras por visita, teto por visita e teto global reservado no servidor antes da chamada; código de acesso opcional; chave nunca exibida. Sem o opt-in a hospedagem é só demonstração.
