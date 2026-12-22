# Versão final e resultados dos testes

**Data do registro:** 22/12/2026. **Versão do pacote:** `0.1.0` (`pyproject.toml`). **Escopo funcional congelado** para a entrega: depois deste registro só há revisão de documentos, nunca nova funcionalidade nem alteração de `src/`.

## 1. Identificação

| Item | Valor |
|---|---|
| Versão do pacote | 0.1.0 |
| Versão experimental da reconciliação em uso | `m5-reconciliacao-semantica-v3` (as anteriores, v1 e v2, ficam preservadas na avaliação) |
| Modelo usado nas execuções reais armazenadas | `claude-sonnet-5-5` |
| Python usado nos testes | 3.13.5 (o projeto exige 3.12 ou superior) |
| Dependências de execução (versão fixa) | pydantic 2.14.4, pydantic-settings 2.16.4, pypdf 7.4.2, openpyxl 3.1.5, anthropic 2.24.0, streamlit 1.69.0, pypdfium2 5.16.0, pillow 13.0.0 |
| Dependências de desenvolvimento | pytest 9.2.0, reportlab 5.1.3 |
| Repositório | Git, branch `main`, **um único commit** (histórico reescrito antes do primeiro push); sem tag. O hash do commit é o que `git log -1` mostra (um documento não consegue conter o hash do próprio commit) |
| Publicação | repositório público `priceflow` no GitHub, autorizado em 22/12/2026 após a auditoria; a aplicação **não** foi implantada |

## 2. Resultados dos testes

Todos executados em 22/12/2026, **sem chamar a API real** (`outputs/custos.jsonl` permaneceu com 5 linhas antes e depois).

| Ambiente | Resultado | Observação |
|---|---|---|
| Projeto de trabalho (`.venv`, com gabarito e dados locais) | **468 passed** em cerca de 47 s | suíte completa |
| Cópia dos 131 arquivos rastreáveis (sem `.env`, `inputs/`, `outputs/`, `tests/golden/`, especificação) | **466 passed, 2 skipped** (seção 3) | os 2 testes que dependem do gabarito local ficam *skipped* |
| Demonstração em clone limpo | interface sobe, `/_stcore/health` responde `ok`, escuta só em `localhost`; reprocessar a resposta armazenada de um documento sintético: 15 registros, 0 chamadas à API, US$ 0 | verificado na etapa M7 |
| PDFs sintéticos regenerados (`python -m evaluation sinteticos`) | mesmos hashes dos PDFs de `demo/` | determinismo |

Os testes cobrem os requisitos R01 a R21 (a matriz está em `docs/matriz_rastreabilidade.md`), os guardrails de segurança (sem chave, sem dado do case, interface só local) e a interface com `AppTest`. **A extração ao vivo pela interface foi testada apenas com provedor falso.**

## 3. Clone limpo dos arquivos rastreáveis

Arquivos candidatos a rastreamento copiados para uma pasta nova e `pytest` executado nela:

**466 passed, 2 skipped** em cerca de 52 s, executado em 22/12/2026 sobre a cópia exata dos 131 arquivos que o Git rastreará (sem `.env`, `inputs/`, `outputs/` e gabarito), usando o interpretador do projeto com o `src/` da cópia. Os 2 *skipped* são os testes que exigem o gabarito local (`tests/unit/test_guardrails.py`, mensagem "verificação NÃO executada"). A instalação em ambiente virtual **novo** (`pip install -r requirements-dev.txt`) foi validada na etapa anterior da M7, com o mesmo resultado de 466 passed e 2 skipped; ela não foi repetida agora porque os testes e o código não mudaram depois dela.

## 4. Resultados do sistema (agregados do PDF do case, v3)

| Medida | Valor |
|---|---|
| Combinações | 104 (100 com preço, 2 indisponíveis, 2 sob consulta); 24 códigos; 14 famílias |
| Cobertura estrita contra o gabarito | 104/104 |
| Registros `consistente` / pendentes / aprovados | 72 / 32 / **0** |
| Custo da execução do case | US$ 0,240648 (1 chamada; por tabela de preços, não é a fatura) |
| Custo acumulado do projeto | US$ 0,416232 (5 registros em `outputs/custos.jsonl`) |
| Latência de API do case | 95,33 s |

O gabarito foi anotado com assistência de IA e **não tem conferência humana independente**: os números medem concordância, não acurácia certificada, e os quatro documentos avaliados não são amostras cegas.

## 5. Dependências: vulnerabilidades

`pip-audit` 2.10.1 em 22/12/2026: 1 achado (Pillow 13.0.0, sem versão corrigida publicada, caminho de código não usado pelo projeto, risco baixo). Detalhes e recomendação: `docs/auditoria_dependencias.md`. Nenhuma dependência foi atualizada.

## 6. O que **não foi medido**

Tempo de trabalho humano manual e assistido; economia; desempenho em documentos novos (sem amostra cega); variância entre execuções; integral × blocos (E2 não autorizado); desempenho com a API na interface ao vivo; custo conforme a fatura; comportamento com documento adversarial.
