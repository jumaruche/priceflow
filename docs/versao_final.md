# Versão final e resultados dos testes

**Data do registro:** 22/12/2026, atualizado em 23/12/2026 (revisão documental final e incorporação da conferência humana de 46 min). **Versão do pacote:** `0.1.0` (`pyproject.toml`). **Escopo funcional congelado** para a entrega: depois deste registro só há revisão de documentos, nunca nova funcionalidade nem alteração de `src/`.

## 1. Identificação

| Item | Valor |
|---|---|
| Versão do pacote | 0.1.0 |
| Versão experimental da reconciliação em uso | `m5-reconciliacao-semantica-v3` (as anteriores, v1 e v2, ficam preservadas na avaliação) |
| Modelo usado nas execuções reais armazenadas | `claude-sonnet-5-5` |
| Python | **3.12 ou 3.13**; a suíte atual (468 testes) foi executada em 3.13.5. Em 3.12.14 foi executada, em 21/12/2026, apenas a suíte da etapa M3 (139 passed, 1 skipped, instalação limpa com `uv`), antes da interface e das dependências atuais; **a suíte atual não foi executada em 3.12** (o pacote declara `requires-python >=3.12`) |
| Dependências de execução (versão fixa) | pydantic 2.14.4, pydantic-settings 2.16.4, pypdf 7.4.2, openpyxl 3.1.5, anthropic 2.24.0, streamlit 1.69.0, pypdfium2 5.16.0, pillow 13.0.0 |
| Dependências de desenvolvimento | pytest 9.2.0, reportlab 5.1.3 |
| Repositório | https://github.com/jumaruche/priceflow, branch `main`, sem tag. **A lista atual de commits está no GitHub** (https://github.com/jumaruche/priceflow/commits/main); este documento não a repete para não ficar desatualizado a cada publicação, e `git log` mostra o commit que você tem. Marcos datados: em 22/12/2026, primeiro commit público (`1e14fc1`, 131 arquivos; o commit local anterior foi refeito antes do primeiro push); em 23/12/2026, correção do `.gitattributes` (`59521e1`). Os hashes das linhas de teste abaixo identificam o commit que foi validado naquela data |
| Publicação | repositório público `priceflow` no GitHub, autorizado em 22/12/2026 após a auditoria e publicado em 22 e 23/12/2026; sem arquivo de licença, sem releases, sem Pages; a aplicação **não** foi implantada |

## 2. Resultados dos testes

Executados em 22/12/2026 e, onde a data está indicada, em 23/12/2026, **sem chamar a API real** (`outputs/custos.jsonl` permaneceu com 5 linhas antes e depois).

| Ambiente | Resultado | Observação |
|---|---|---|
| Projeto de trabalho (`.venv`, com gabarito e dados locais) | **468 passed** em cerca de 47 s (22/12); **468 passed** em cerca de 56 s (23/12, depois da revisão documental, `custos.jsonl` ainda com 5 linhas) | suíte completa. Uma execução anterior em 23/12 com o disco sem espaço livre deu falhas e erros ao copiar a demonstração para a pasta temporária; foi causa do ambiente, resolvida liberando espaço, e a suíte foi repetida por inteiro |
| Cópia dos 131 arquivos rastreáveis (sem `.env`, `inputs/`, `outputs/`, `tests/golden/`, especificação) | **466 passed, 2 skipped** (seção 3) | os 2 testes que dependem do gabarito local ficam *skipped* |
| Demonstração em clone limpo | interface sobe, `/_stcore/health` responde `ok`, escuta só em `localhost`; reprocessar a resposta armazenada de um documento sintético: 15 registros, 0 chamadas à API, US$ 0 | verificado na etapa M7 |
| PDFs sintéticos regenerados (`python -m evaluation sinteticos`) | mesmos hashes dos PDFs de `demo/` | determinismo |
| **Clone anônimo do repositório público**, commit `59521e1`, Windows com `core.autocrlf=true` (23/12/2026) | **466 passed, 2 skipped** em cerca de 59 s; os 3 PDFs de `demo/` ficaram **idênticos byte a byte** aos originais | usou o interpretador do projeto, não um ambiente virtual novo (disco insuficiente) |
| Clone anônimo do primeiro commit público `1e14fc1`, mesmas condições | **19 falhas e 16 erros** | o Git for Windows converteu os 3 PDFs de `demo/` (texto ASCII) para CRLF, o que mudou o hash e quebrou o modo demonstração; corrigido pelo `.gitattributes` do `59521e1` |

Os testes cobrem os requisitos R01 a R21 (a matriz está em `docs/matriz_rastreabilidade.md`), os guardrails de segurança (sem chave, sem dado do case, interface só local) e a interface com `AppTest`. **A extração ao vivo pela interface foi testada apenas com provedor falso.**

## 3. Clone limpo dos arquivos rastreáveis

Arquivos candidatos a rastreamento copiados para uma pasta nova e `pytest` executado nela:

**466 passed, 2 skipped** em cerca de 52 s, executado em 22/12/2026 sobre a cópia exata dos 131 arquivos que o Git rastreará (sem `.env`, `inputs/`, `outputs/` e gabarito), usando o interpretador do projeto com o `src/` da cópia. Os 2 *skipped* são os testes que exigem o gabarito local (`tests/unit/test_guardrails.py`, mensagem "verificação NÃO executada"). A instalação em ambiente virtual **novo** (`pip install -r requirements-dev.txt`) foi validada na etapa anterior da M7, com o mesmo resultado de 466 passed e 2 skipped; ela não foi repetida agora porque os testes e o código não mudaram depois dela.

## 4. Resultados do sistema (agregados do PDF do case, v3)

| Medida | Valor |
|---|---|
| Combinações | 104 (100 com preço, 2 indisponíveis, 2 sob consulta); 24 códigos; 14 famílias |
| Cobertura estrita contra o gabarito | 104/104 |
| Registros `consistente` / `pendente` / `aprovado` | 72 / 32 / **0** (`consistente` não é `aprovado`: nenhuma pessoa decidiu sobre registros do case) |
| Custo da execução do case | US$ 0,240648 (1 chamada; por tabela de preços, não é a fatura) |
| Custo acumulado do projeto | US$ 0,416232 (5 registros em `outputs/custos.jsonl`) |
| Latência de API do case | 95,33 s (espera da máquina; não é tempo humano) |
| Conferência humana | 46 min (informado por uma pessoa, uma sessão; **não** é aprovação formal: 0 `aprovado`; escopo da sessão não registrado) |

O gabarito foi anotado com assistência de IA e **não tem conferência humana independente**: os números medem concordância, não acurácia certificada, e os quatro documentos avaliados não são amostras cegas.

## 5. Dependências: vulnerabilidades

`pip-audit` 2.10.1 em 22/12/2026: 1 achado (Pillow 13.0.0, sem versão corrigida publicada, caminho de código não usado pelo projeto, risco baixo). Detalhes e recomendação: `docs/auditoria_dependencias.md`. Nenhuma dependência foi atualizada.

## 6. O que **não foi medido**

Tempo do processo manual e das etapas assistidas além da conferência (a conferência levou 46 min, informada, uma pessoa); economia (a [estimativa de impacto operacional](estimativa_impacto_operacional.md) é uma **projeção** com hipóteses, não um resultado); desempenho em documentos novos (sem amostra cega); variância entre execuções; integral × blocos (E2 não autorizado); desempenho com a API na interface ao vivo; custo conforme a fatura; comportamento com documento adversarial; a suíte atual em Python 3.12.
