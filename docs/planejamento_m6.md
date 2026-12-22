# Planejamento da M6 — interface simples do fluxo

Escrito para: quem aprova o início da M6 (gestor técnico e analista responsável).

**Estado:** plano executado; ver `docs/m6_interface.md` (implementação, testes e limitações).

## 1. Objetivo

Uma interface **simples e funcional** que demonstra o fluxo: **importar → extrair → validar → conferir por pessoa → exportar**. Sem login, sem menus complexos, sem funcionalidade de ERP (especificação, seção 9). A interface **não implementa regra de negócio**: chama os módulos que já existem e testados (`pipeline`, `review`, `export`, `commercial`).

## 2. O que a interface precisa deixar claro (decorre das regras do projeto)

| Tema | Como aparece na tela |
|---|---|
| Custo | Antes de qualquer chamada paga: estimativa, teto, gasto acumulado e confirmação explícita. Reprocessar uma resposta salva **não** pede confirmação (não chama a API). |
| Rastreabilidade | Valor impresso, valor reconciliado, página, evidência e eventos de revisão em cada registro. O PDF original nunca é alterado. |
| Origem da evidência | Três rótulos distintos: indicada pela IA, verificada automaticamente, confirmada por pessoa. "Consistente" nunca é mostrado como "aprovado". |
| Alertas | Críticos primeiro; explicação em linguagem clara; alerta de preço suspeito só se aprova com a fonte. |
| Tipo do atributo ambíguo (v3) | Registros com `CLASSIFICACAO_DE_VARIACAO_AMBIGUA` aparecem agrupados por documento e atributo, para a pessoa confirmar o tipo uma vez e aplicar a decisão aos registros iguais (cada decisão continua individual e identificada na trilha). |
| Vigências | Colunas separadas: tabela, preço, promoção, variação, descontinuação; o motivo de um registro não ser publicável na data aparece por extenso. |
| Decisão humana | Só pessoa identificada (nome informado na sessão) aprova, rejeita ou edita. Nenhuma aprovação automática; testes usam pessoa fictícia. |
| Lote incompleto | Página que falhou deixa o lote marcado como incompleto; nunca se segue como se completo. |
| Exportação | Duas saídas separadas e rotuladas: **conferência** (nunca publicar) e **publicação** (só aprovados e publicáveis na data; `PARCIAL` se o lote não foi aprovado por inteiro). |
| Medição | Tempo de extração (API) e tempo local mostrados como medidos; tempo humano "não medido" até haver medição (roteiro controlado). |

## 3. Telas (três passos)

1. **Importar:** escolher o PDF (validação da ingestão: assinatura, tamanho, páginas, senha), mostrar páginas textuais/imagem e a **estimativa de custo**. Botões: "Estimar", "Extrair (usa a API)", "Reprocessar resposta salva" (quando existir).
2. **Conferir:** resumo no topo (fornecedor, versão, vigência da tabela com início e fim, registros, pendências, páginas processadas, tempos medidos). Fila de revisão com filtros (status, severidade, alerta, página). Ao selecionar um registro: campos à esquerda e **página do PDF com a evidência** à direita; ações aprovar, rejeitar, editar (com justificativa e fonte quando exigida), reabrir; histórico de eventos.
3. **Exportar:** botão de planilha de conferência e de publicação (com data de publicação), com os motivos de exclusão por registro e a declaração `PARCIAL`/integral.

## 4. Tecnologia e dependências (a aprovar)

- **Streamlit** (já previsto na especificação), versão fixa em `requirements.txt`; licença Apache-2.0.
- **pypdfium2** só para renderizar a página ao lado da evidência (BSD-3-Clause/Apache-2.0, já listada como opção na arquitetura). Se não for aprovada, a tela mostra o texto da página e o número, sem imagem.
- Nada AGPL/GPL. Só o adaptador de provedor importa o SDK de IA; `ingestion.py` continua o único a importar pypdf.
- Camada fina `src/priceflow/app/` (ou `app/` fora de `src/`) que só orquestra; sem regra de negócio nova. `src/` continua sem importar `evaluation` nem ler `tests/golden/`.

## 5. Ordem de trabalho e critério de pronto

1. Camada de serviço da interface: funções puras que montam o que a tela mostra (resumo, fila, detalhe, estimativa), com testes (sem Streamlit).
2. Tela **Importar** com estimativa e confirmação de custo; teste de que a confirmação é obrigatória e de que "reprocessar" nunca chama a API.
3. Tela **Conferir** (fila, detalhe, evidência, decisões); testes das regras: crítico não aprova sem fonte; decisão exige pessoa identificada; edição auditada.
4. Tela **Exportar** com os dois tipos de planilha e os motivos de exclusão.
5. Teste de ponta a ponta com PDF sintético e provedor falso (sem API real) e roteiro de demonstração.
6. Documentação do uso e das limitações.

**Pronto quando:** o fluxo completo roda com PDF sintético e provedor falso nos testes; a demonstração com resposta já salva roda sem custo; `pytest` passa; nenhuma regra de negócio duplicada na interface; limitações declaradas na tela.

## 6. Riscos e decisões que dependem de você

1. **Carga de revisão da v3:** a sinalização de tipo de atributo levou o case de 11 para 32 registros pendentes (e S1/S2 para 100%). A interface precisa agilizar essa confirmação (agrupamento por atributo), mas a decisão continua humana. **Pergunta:** manter a sinalização como atenção (pendente) ou torná-la informativa depois de medir o tempo humano?
2. **Imagem da página:** aprovar pypdfium2 (renderização) ou ficar só com texto e número da página?
3. **Identificação da pessoa:** basta nome digitado na sessão (sem login), registrado na trilha? É o que o plano prevê; qualquer autenticação real fica fora do escopo.
4. **Execução com a API real na demonstração:** nenhuma chamada paga será feita sem a sua autorização e sem a estimativa mostrada; a demonstração padrão usa resposta já salva.
5. **E2 (integral × blocos)** continua não autorizado e fora da M6.

Nada será commitado, publicado ou enviado sem autorização.
