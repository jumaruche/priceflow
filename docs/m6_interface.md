# M6 — Interface funcional e experiência operacional

Escrito para: o responsável técnico que aprova a M6 e quem vai avaliar a aplicação.

> **Nota (redesign):** na branch `redesign-ux` a navegação por seções descrita abaixo foi substituída por uma jornada em três passos (Importar, Conferir, Exportar). Ver `docs/redesign_ux.md`. Este documento descreve a M6 como foi entregue.

**Estado:** implementada e testada; o código está no repositório público `priceflow` (a aplicação não foi implantada). Nenhuma chamada paga
foi feita na M6 (`outputs/custos.jsonl` continua com as mesmas 5 linhas da M3/E1).

## 1. Como executar

Requer Python 3.12 ou 3.13 e Git:

```powershell
git clone https://github.com/jumaruche/priceflow.git
cd priceflow
py -3.13 -m venv .venv          # ou: py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pip install --no-deps -e .
.venv\Scripts\python -m streamlit run app.py
```

- **Sem chave de API:** ative "Modo demonstração" na barra lateral. As três execuções
  armazenadas (documentos **inventados**) abrem sem chamar a API.
- **Com chave:** preencha `.env` (veja `.env.example`). Extração ao vivo só ocorre depois de
  "Estimar custo" e da confirmação explícita; um PDF já processado é recuperado sem custo.
- A interface não tem login: a pessoa que decide digita o nome em "Responsável pela
  conferência". Sem nome, nenhuma decisão é gravada.

## 2. Arquitetura

A camada visual só orquestra; a regra de negócio continua em `src/priceflow`.

| Arquivo | Papel |
|---|---|
| `app.py` | ponto de entrada (`executar(RAIZ)`) |
| `src/priceflow/ui/servico.py` | camada de serviço pura (sem Streamlit): abre execuções, indicadores, filas, decisões, grupos, exportações |
| `src/priceflow/ui/formatos.py` | formatação pt-BR, rótulos, categorias de alerta |
| `src/priceflow/ui/render.py` | página do PDF e destaque da evidência (pypdfium2) |
| `src/priceflow/ui/tema.py` | identidade visual (CSS oliva/grafite) e componentes de HTML, com texto dinâmico sempre escapado |
| `src/priceflow/ui/telas.py` | telas Streamlit |
| `.streamlit/config.toml` | tema, limite de upload (25 MB), sem telemetria |
| `demo/` | três PDFs sintéticos e respostas salvas do modelo (o PDF do case **não** é distribuído) |

Alterações no pipeline: gancho opcional de progresso (`processar_pdf(..., progresso=...)`) e
`estimar_custo(...)`, que a linha de comando `--estimar` passou a usar (mesma saída).

## 3. Funcionalidades

1. **Importação.** Envio do PDF (validação da ingestão), identificação de documento,
   fornecedor, versão e vigência, estimativa de custo e teto antes de qualquer chamada, progresso
   real do processamento, e lista de execuções já armazenadas. Cada execução mostra a origem:
   *processada agora*, *recuperada de execução anterior* ou *demonstração*.
2. **Painel operacional.** Indicadores calculados dos resultados reais: extraídos, consistentes,
   pendentes, aprovados, rejeitados, alertas por categoria, custo, latência (API e local) e
   evidências verificadas. Tempo humano: "não medido" (a interface não cronometra a conferência).
3. **Conferência lado a lado.** Página do PDF com a evidência destacada, dados estruturados,
   evidência com origem (indicada pela IA / verificada automaticamente / confirmada por pessoa),
   alertas, preço impresso e reconciliado, condições e vigências. Aprovar, rejeitar, editar,
   confirmar evidência e reabrir usam as funções de `review`; justificativa e fonte são
   exigidas como no pipeline. Preço suspeito ou alerta crítico não resolvido é recusado com a
   mensagem do próprio pipeline.
4. **Conferência agrupada.** Ver seção 4.
5. **Tabela consolidada.** Todos os registros (inclusive indisponíveis, sob consulta e
   pendentes), com busca, filtros, coluna de status e "vigente em" para uma data, e detalhes.
6. **Exportação.** Planilha de conferência (todos os registros, nunca publicável) e planilha de
   publicação (aprovados por pessoa e aplicáveis na data, com pré-visualização). Lote não aprovado
   por inteiro sai marcado `PARCIAL`; o botão "Aprovar o lote" só habilita com todos os registros
   decididos. A lógica é a de `export`, sem cópia na interface.
7. **Modo demonstração.** Trabalha numa **cópia** em `outputs/_demonstracao/`, copiada de
   `demo/`. Os originais não mudam (há teste) e as decisões de teste ficam separadas das reais.
   "Reiniciar demonstração" refaz a cópia. Planilhas da demonstração levam `_DEMONSTRACAO` no
   nome.

## 4. Conferência agrupada: o que decidi e por quê

Só agrupa registros com o alerta `CLASSIFICACAO_DE_VARIACAO_AMBIGUA` (o documento não rotula o
atributo, o que gera dúvida de tipo e não de preço). Para entrar no grupo, o registro precisa:
ter a mesma origem (arquivo, páginas), a mesma ambiguidade (campo, tipo, base, observação), só
alertas informativos além dessa, nenhuma exigência de fonte e evidência do valor verificada. São
necessários ao menos dois registros.

A pessoa vê todos os afetados, marca a confirmação de que viu todos, informa justificativa e
nome. A decisão é revalidada no servidor contra o lote atual (conjunto exatamente igual), e cada
aprovação é gravada individualmente em `decisoes.jsonl` com motivo que cita o grupo, o número de
registros, o campo e as páginas.

Não entram, por desenho: anomalia de preço, preço suspeito, divergência comercial não confirmada
(promoção divergente do impresso), alerta crítico. Para esses a decisão continua individual.
Melhoria futura, não implementada: agrupar divergências comerciais com a mesma fonte
confirmada pelo fornecedor.

## 5. Testes

Execução em 2026-12-21 (ver relatório final para números do conjunto completo):

- `tests/unit/test_ui_servico.py` — serviço, indicadores, grupos, exportação, demonstração
- `tests/unit/test_ui_apresentacao.py` — formatação e escape de HTML
- `tests/integration/test_ui_app.py` — fluxo da aplicação com `streamlit.testing` (AppTest)
- `tests/unit/test_guardrails.py` — isolamento de `streamlit`/`pypdfium2`/`pypdf`, `.gitignore`
  da pasta `demo/`, e ausência de códigos/produtos do gabarito em `src/` e `app.py`

Interfaces e indicadores são testados após cada mudança (decisão persistida, indicadores
consistentes entre telas e com o lote reaberto). Nenhum teste chama a API.

Instalação em ambiente limpo: um venv novo com `requirements-dev.txt` e `pip install --no-deps
-e .` (Python 3.13.5, Windows) instalou e passou 88 testes (interface e guardrails).

## 6. Capturas de tela

Em `docs/m6_capturas/` (modo demonstração, dados inventados, pessoa fictícia):
`01_importacao_ao_vivo`, `02_importacao_demonstracao`, `03_painel_execucao_armazenada`,
`04_conferencia_lado_a_lado`, `05_protecao_preco_suspeito`, `06_conferencia_agrupada`,
`07_tabela_consolidada`, `08_exportacao`.

## 7. Limitações

- Extração ao vivo testada só com provedor falso; nunca executada contra a API real (exige sua
  autorização). "Estimar custo" chama o endpoint de contagem de tokens do provedor.
- A extração é uma chamada única: o progresso mostra início e fim, não etapas internas.
- Sem login; o nome é digitado. Uma sessão por aba, sem mescla entre usuários simultâneos.
- Decisões persistem em `decisoes.jsonl`; `lote_m4.json` e a planilha em `m4/` só são
  atualizados ao recarregar a execução.
- O destaque da evidência usa busca de texto: não funciona em páginas só de imagem (aviso na
  tela). Os componentes nativos do Streamlit (envio de arquivo) aparecem em inglês.
- Os documentos de demonstração são inventados e passaram pela v3 desenhada após ver os
  gabaritos: não são amostras cegas, e o que mostram não prova generalização.
- Tempo humano de conferência: a interface não o mede nem o registra; há uma medição informada fora dela (46 min, uma pessoa). Conferência humana independente do gabarito: não
  confirmada. Verificado só no Windows e no Chromium (Playwright).
- A tabela consolidada não tem exportação CSV própria (use a planilha de conferência).
- O teste automatizado não simula a seleção de linha na tabela; a seleção foi verificada no navegador.
