# Resumo das ferramentas (E07)

Escrito para: avaliadores técnicos que querem saber o que foi usado, para quê e por quê.

Versões fixas em `requirements.txt` e `requirements-dev.txt`. Licenças lidas nos metadados dos pacotes instalados em 22/12/2026; análise completa das dependências transitivas em `docs/dependencias_e_licencas.md`.

> Nenhuma dependência AGPL, GPL ou LGPL foi encontrada nos metadados. A exceção a observar é o `certifi` (MPL-2.0, copyleft fraco, sem modificação), que já acompanha o SDK da IA.

## No produto

| Ferramenta | Versão | Licença | Finalidade | Por que esta e não outra |
|---|---|---|---|---|
| **Python** | 3.12 ou 3.13 (suíte atual executada em 3.13.5; em 3.12.14 só a suíte da M3, 139 passed, em 21/12/2026) | PSF | linguagem do pipeline | ecossistema de PDF, dados e IA |
| **API de IA multimodal com PDF nativo** (modelo `claude-sonnet-5-5`, via SDK `anthropic`) | SDK 2.24.0 (Apache-2.0) | serviço pago | lê texto, tabelas, imagem e riscado e transcreve com evidência | evita um extrator por layout; o provedor é trocável por adaptador (só o adaptador importa o SDK). Um modelo só foi testado |
| **Pydantic** e **pydantic-settings** | 2.14.4 e 2.16.4 | MIT | contratos imutáveis, validação da resposta do modelo, configuração por `.env` | falha explícita em vez de dado malformado |
| **pypdf** | 7.4.2 | BSD-3-Clause | validar o arquivo, contar páginas, ler o texto para verificar evidências, dividir em blocos | substituiu o PyMuPDF (AGPL) |
| **OpenPyXL** | 3.1.5 | MIT | gerar o XLSX (preço numérico ou vazio, abas, filtros) | controle fino de tipos de célula; protege contra fórmula injetada |
| **Streamlit** | 1.69.0 | Apache-2.0 | interface web local | pedido na especificação; simples e suficiente |
| **pypdfium2** | 5.16.0 | BSD-3-Clause e Apache-2.0 (mais as licenças do PDFium) | desenhar a página do PDF e destacar a evidência | permissiva; só o módulo de renderização o importa |
| **Pillow** | 13.0.0 | MIT-CMU | recortar e converter a imagem da página | exigida pela interface |
| **Decimal** (biblioteca padrão) | — | PSF | dinheiro exato | `float` não é aceito para valores monetários |

## Em testes e avaliação

| Ferramenta | Finalidade |
|---|---|
| **pytest** 9.2.0 (MIT) | 468 testes, nenhum chama a API |
| **reportlab** 5.1.3 (BSD) | gerar PDFs sintéticos nos testes e nos documentos de generalização |
| `streamlit.testing` (AppTest) | testar a interface sem navegador |
| pacote `evaluation/` | calcular métricas contra o gabarito; é o **único** código que lê `tests/golden/`, e `src/` nunca o importa (teste de guardrail) |

## No processo de desenvolvimento

| Ferramenta | Uso | Observação |
|---|---|---|
| **Git** e **GitHub** | repositório público `jumaruche/priceflow` (https://github.com/jumaruche/priceflow), branch `main`, sem licença e sem implantação; histórico atual em https://github.com/jumaruche/priceflow/commits/main | a publicação foi autorizada em 22/12/2026, depois da auditoria; qualquer outra publicação ou release exige nova autorização |
| **Assistente de IA (Claude Code)** | apoio à implementação, aos testes, à documentação e à **anotação do gabarito** | por isso o gabarito **não** é referência independente; a conferência humana ainda é pendente |
| **Playwright** (só para capturas de tela, fora das dependências) | verificação visual manual da interface | não faz parte do produto |
| **GitHub CLI** (`gh`) | criar o repositório público e conferir o acesso anônimo | fora das dependências do projeto |

## Consideradas e não adotadas

| Ferramenta | Motivo |
|---|---|
| **PyMuPDF** | licença AGPL-3.0 ou comercial: exigiria avaliação jurídica |
| **pdfplumber / OCR local** | caminho convencional possível em produção; não implementado (não houve aprovação para um segundo motor) |
| **SQLite** | o MVP local usa arquivos de acréscimo; banco só se houver uso concorrente |
| **n8n / ERP** | prioridade P2 da especificação: fica no desenho de implantação |
| **RAG / MCP** | o enunciado não exige |
