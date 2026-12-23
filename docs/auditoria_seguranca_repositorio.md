# Auditoria de segurança antes do repositório Git (M7)

Escrito para: quem autoriza a publicação do código e precisa saber o que irá, o que ficará de fora e o que ainda depende de decisão.

**Data:** 22/12/2026. **Resultado:** nenhum achado aberto que impeça a publicação. O responsável autorizou, em 22/12/2026, o repositório **público** `priceflow`, condicionado às verificações da seção 7. Decisões tomadas: seção 6.

## 1. Método

A auditoria rodou **antes** do `git init`, com um repositório temporário apenas para listar o que o Git rastrearia (`git ls-files --others --exclude-standard`, com o `.gitignore` do projeto). Depois do `git init` local (branch `main`, **sem commit, sem remoto**), a lista foi conferida de novo. Nenhum valor de `.env` foi impresso: o script leu os valores e procurou por eles nos arquivos, relatando só nome do arquivo e do campo.

## 2. Resultados

| Verificação | Como | Resultado |
|---|---|---|
| Chave de API e ID de workspace | procura dos valores reais do `.env` e do padrão `sk-ant-…` em **280 arquivos** (código, testes, docs, demo, `outputs/`, logs, JSON, **conteúdo interno de XLSX**, PDFs e PNGs) | **0 ocorrências.** Um alerta do script sobre `MAX_TOKENS` foi falso positivo (nome contém "TOKEN"; o valor é um limite numérico, não segredo) |
| `.env.example` | leitura dos tamanhos dos valores | campos de chave, provedor, modelo e workspace **vazios**; só padrões numéricos e de estratégia |
| `.env` e `.streamlit/secrets.toml` | `git check-ignore` | ignorados (a regra de `secrets.toml` foi acrescentada na M7) |
| PDF do case | `git check-ignore` em `inputs/`; regra `*.pdf` | ignorado |
| Golden dataset | `git check-ignore` em `tests/golden/*`; só `tests/golden/README.md` é rastreável | ignorado |
| Especificação (contém valores esperados) | `docs/especificacao.md` | ignorada |
| Relatórios locais com valores do case | `docs/relatorio_avaliacao_m5*.md` | ignorados |
| Saídas, planilhas e logs | `outputs/*`, `*.xlsx`, `*.log` | ignorados; a planilha final do case (`entrega/*.xlsx`) também |
| Códigos e produtos do case nos arquivos rastreáveis | os 24 códigos e 14 produtos do gabarito, procurados em todos os textos rastreáveis | **1 achado**: um código do case dentro de uma frase gerada em `evaluation/consolidado.py`. **Corrigido** (frase generalizada). Depois: 0 achados |
| Mesma verificação como teste permanente | `test_guardrails::test_codigo_de_avaliacao_e_de_teste_nao_reproduz_dados_do_case` (cobre `evaluation/` e `tests/`; `src/` e `app.py` já eram cobertos) | passa |
| PDFs rastreáveis | texto extraído dos 3 PDFs de `demo/` | nenhum código nem produto do case; todos **sintéticos** |
| Dados pessoais (nome, e-mail, caminho local, usuário do sistema) nos arquivos rastreáveis | padrões de caminho, e-mail e nome | **0 ocorrências** |
| Capturas de tela | `docs/m6_capturas/` | feitas em modo demonstração, com a "Pessoa Fictícia de Teste" e dados inventados; sem dado pessoal visível |
| Logs | `outputs/priceflow.log` (1,8 KB) e logs do E1 | ignorados; sem segredo |
| Histórico Git | não existia repositório; agora há `main` sem nenhum commit | **nada no histórico**; qualquer vazamento futuro só ocorre por `add` de arquivo ignorado à força |
| Licenças das dependências | `docs/dependencias_e_licencas.md` | sem GPL/AGPL/LGPL; `certifi` MPL-2.0 sem modificação |
| Exposição de rede da interface | o Streamlit, por padrão, escuta em todas as interfaces e mostrava uma URL externa; a interface **não tem login** | **Achado corrigido**: `.streamlit/config.toml` passou a fixar `address = "localhost"` (a URL externa deixou de ser anunciada); teste `test_guardrails::test_interface_sem_login_escuta_so_no_computador_local` |
| Vulnerabilidades conhecidas das dependências | `pip-audit` executado em 22/12/2026 (envia só nomes e versões de pacotes ao serviço de consulta) | **1 achado** (Pillow 13.0.0, sem correção publicada, caminho de código não alcançado, risco baixo). Detalhes e recomendação em `docs/auditoria_dependencias.md` |

## 3. O que irá ao repositório (127 arquivos, em 22/12/2026)

| Pasta ou arquivo | Conteúdo | Observação |
|---|---|---|
| `src/priceflow/` | aplicação e camada de interface | sem dado do case |
| `app.py`, `.streamlit/config.toml` | ponto de entrada e tema | sem segredo |
| `evaluation/` | avaliação e gerador de sintéticos; gabaritos dos sintéticos (`evaluation/sinteticos/esperado/*.json`) | gabaritos **inventados** |
| `tests/` (menos `tests/golden/*`) | 468 testes e fixtures | dados inventados; `tests/golden/README.md` explica o formato |
| `demo/` | 3 PDFs sintéticos e as respostas armazenadas do modelo | permite a demonstração **sem chave de API** |
| `docs/` | documentação, **sem** valores do case | arquivos listados no README |
| `docs/m6_capturas/` | 8 capturas | modo demonstração |
| `README.md`, `requirements*.txt`, `pyproject.toml`, `.env.example`, `.gitignore` | instalação e configuração | |
| `entrega/LEIAME_ENTREGA.md` | índice e validação | cita o hash da planilha do case, não o conteúdo |
| `CLAUDE.md`, `AGENTS.md` | regras de trabalho do projeto | **decisão sua**: revelam o processo de desenvolvimento; podem ser omitidos |

**Fora do Git (existem só localmente):** `.env`, `.venv/`, `inputs/` (PDF do case), `outputs/` (respostas brutas, lotes, planilhas, logs, `custos.jsonl`), `tests/golden/` (gabarito), `docs/especificacao.md`, `docs/relatorio_avaliacao_m5*.md`, `entrega/*.xlsx` (planilha do case).

## 4. Exemplos sintéticos reproduzíveis

- **Sem chave e sem custo:** `demo/` traz os 3 PDFs e a resposta real do modelo para cada um; `python -m streamlit run app.py` com **Modo demonstração** mostra todo o fluxo.
- **Regerar os documentos sintéticos:** `python -m evaluation sinteticos` (local, sem API).
- **Reprocessar uma resposta salva pela linha de comando:** `python -m priceflow m4 <pdf>` com a resposta em `outputs/<hash>/` (sem API).
- O PDF do case **não é distribuído**; o README diz onde colocá-lo.

## 5. Estrutura recomendada para a publicação futura

1. **Repositório privado** com acesso para o avaliador (a especificação, seção 11, sugere esta opção, se o formulário a aceitar). O repositório **público** só depois de confirmar que o PDF fictício e o nome do processo podem ser citados (a documentação não reproduz o PDF).
2. Primeiro commit pelo conjunto listado na seção 3, conferido com `git status` e `git ls-files` **antes** do `git commit`.
3. Branch `main` e uma tag de entrega após a aprovação.
4. Nenhum `git add -f` em arquivo ignorado.

## 6. Decisões do responsável (22/12/2026)

| Tema | Decisão | Situação |
|---|---|---|
| Publicação | repositório **público** `priceflow`, só depois das verificações da seção 7 | cumprida na seção 7 |
| Referências à empresa destinatária, ao processo de avaliação e ao nome do arquivo original do PDF | **remover** dos arquivos rastreados | feito: troca por termos genéricos ("a empresa", "o case") em documentos, código de avaliação e testes; o caminho padrão do PDF passou a ser `inputs/pdf_do_case.pdf` |
| `CLAUDE.md` e `AGENTS.md` | manter após conferir ausência de informação sensível | conferidos (seção 7); mantidos, idênticos entre si |
| Licença do código | **não adicionar** neste momento | não há arquivo `LICENSE`: sem licença, o código é visível mas **não** concede direito de uso, cópia ou modificação a terceiros |
| Licenças das dependências | manter a documentação | `docs/dependencias_e_licencas.md` mantido; `certifi` (MPL-2.0) segue como dependência transitiva do SDK da IA, sem modificação |
| `pip-audit` | reexecutar e documentar | feito: `docs/auditoria_dependencias.md` |
| Histórico Git | ajustar o commit local antes do primeiro push | feito: commit refeito antes do primeiro push; depois do primeiro push foi acrescentado, sem reescrever o histórico público, um commit com o `.gitattributes` (23/12/2026); a lista atual está no GitHub |

## 7. Verificações antes da publicação (22/12/2026)

- **Conteúdo e histórico:** cada arquivo do commit foi relido por varredura automática (chave de API e valores do `.env`, caminho pessoal, e-mail, nome da pessoa autora, códigos e produtos do gabarito, e as referências removidas na seção 6) e a lista de arquivos foi comparada com a esperada. No momento do primeiro push o histórico tinha um único commit, sem remoto.
- **Fora do Git (confirmado com `git check-ignore` e `git ls-files`):** PDF do case, gabarito, especificação, `.env`, planilhas reais, saídas, logs e relatórios com valores do case.
- **Exposição:** a interface não tem login e escuta só em `localhost`; **nenhuma implantação pública** foi feita e o README não instrui a expor a aplicação à internet.
- **Depois do primeiro push (23/12/2026):** foi acrescentado, sem reescrever o histórico já público, um commit com o `.gitattributes` (`59521e1`); a árvore remota foi conferida pela API pública (sem arquivos sensíveis, sem `LICENSE`) e a revisão documental de 23/12/2026 repetiu a varredura nos arquivos alterados. A lista atual de commits está no GitHub.
- **Limite da auditoria:** verificação automática e leitura de amostras; **não é garantia de ausência de risco**. Dependências têm um achado conhecido, documentado.
