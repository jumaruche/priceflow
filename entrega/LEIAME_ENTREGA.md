# Entrega do PriceFlow — índice dos arquivos finais (M7)

Escrito para: quem recebe a entrega (avaliadores técnicos) e quem autoriza a publicação.

**Estado em 23/12/2026:** **o código foi publicado** como repositório público `priceflow` (https://github.com/jumaruche/priceflow; histórico atual em https://github.com/jumaruche/priceflow/commits/main), depois da auditoria; a aplicação não foi implantada, o material de apresentação foi elaborado **separadamente** (fora deste repositório) e **nenhuma chamada paga foi feita na M7 nem na revisão documental**.

## Avisos que acompanham a entrega

1. **A planilha de conferência não é planilha de publicação e não está aprovada.** Ela tem 104 combinações: 72 `consistente`, 32 `pendente`, **0 `aprovado`**. Nenhuma pessoa decidiu sobre nenhum registro do PDF do case. `consistente` não é `aprovado`.
2. **O gabarito foi anotado com assistência de IA e não teve conferência humana independente.** As taxas são concordância com esse gabarito, não acurácia certificada.
3. **Nenhum dos quatro documentos avaliados é amostra cega** (a v2 e a v3 foram desenhadas depois de ver os resultados). Generalização para documento novo: **não medida**.
4. **Tempo humano: medição parcial; economia: projeção.** Só a conferência foi medida: 46 min (informado, uma pessoa, uma sessão, sem aprovação formal dos registros). O processo manual (98 min), a preparação e a aprovação e exportação são **estimados**, e o processo real da empresa não foi observado. A economia de [`docs/estimativa_impacto_operacional.md`](../docs/estimativa_impacto_operacional.md) (44 min por documento, 44,9%, 73,3 h por 100 documentos) é uma **projeção com hipóteses**, não um resultado observado.
5. A demonstração usa **dados inventados**, resposta **armazenada** de uma execução real e decisões **simuladas** por uma pessoa fictícia.

## 1. Arquivos finais

| Item | Caminho | No Git? | Observação |
|---|---|---|---|
| **Planilha final de conferência (104 combinações)** | `entrega/PriceFlow_Conferencia_CASE_104_combinacoes_NAO_APROVADA.xlsx` | **não** (dado do case) | abas Precos, Vigencias, Excecoes, Condicoes, Resumo; SHA-256 abaixo |
| Código-fonte | `src/priceflow/`, `app.py`, `evaluation/`, `scripts/` | sim | aplicação, interface, avaliação |
| Testes | `tests/` | sim (menos `tests/golden/*`) | 468 testes |
| README | `README.md` | sim | instalação, execução, índice da documentação |
| Relatório de avaliação (público) | `docs/relatorio_avaliacao.md` | sim | sem valores do PDF do case |
| Relatório de avaliação (completo, com valores do case) | `docs/relatorio_avaliacao_m5.md` | **não** | análise registro a registro, M5, E1, v2 e v3 |
| Material de arquitetura | `docs/arquitetura.md`, `docs/documentacao_executiva.md` | sim | decisões, fluxo, papéis da IA, das regras e da pessoa |
| Resumo executivo e projeção de impacto | `docs/resumo_executivo.md`, `docs/estimativa_impacto_operacional.md` | sim | a projeção separa o medido das hipóteses |
| Resumo das ferramentas | `docs/ferramentas.md`, `docs/dependencias_e_licencas.md` | sim | finalidade, justificativa e licença |
| Discovery | `docs/discovery.md` | sim | hipóteses separadas do confirmado |
| Matriz de rastreabilidade | `docs/matriz_rastreabilidade.md` | sim | requisito, implementação, evidência, teste, status |
| **Instruções de execução da demonstração** | `docs/roteiro_demonstracao.md` (roteiro de 5 min) e `docs/m6_interface.md` | sim | abaixo, a execução em 3 comandos |
| Documentos sintéticos e respostas armazenadas | `demo/` | sim | 3 PDFs inventados |
| Capturas de tela | `docs/m6_capturas/` | sim | modo demonstração |
| Auditoria de segurança | `docs/auditoria_seguranca_repositorio.md` | sim | antes do repositório |
| Especificação do case | `docs/especificacao.md` | **não** | contém valores esperados |

**SHA-256 da planilha de conferência do case:** `3b8dbae2dca6b2038333bfe6f03bac577e7e84dfe0bd80a6637250d05d81072f`

**Conteúdo da planilha** (conferido em 22/12/2026): 104 linhas em `Precos`, 24 códigos, 14 famílias de produto; 100 preços numéricos e 4 vazios (2 indisponíveis, 2 sob consulta; nunca zero nem texto); 99 regulares e 1 promocional; 32 pendentes, todos com alerta; nenhuma decisão humana; Resumo declara "não é planilha de publicação" e "lote aprovado por pessoa: NÃO". Gerada pelo código atual (v3) a partir da resposta bruta salva, **sem chamada à API**; o resultado é idêntico, campo a campo, à saída v3 já registrada.

**Por que 32 pendentes** (o que a pessoa precisa olhar): 22 por tipo de atributo não confirmado pelo documento (21 só por isso); 8 evidências para conferência visual (7 da página digitalizada); 1 preço atípico; 1 correção documental que exige aprovação; 2 traços lidos como indisponível; 1 valor sem centavos que exige conferência de formato. Somam 35 porque 3 registros têm dois motivos (32 registros distintos).

## 2. Executar a demonstração (sem chave de API e sem custo)

Requer Git e Python 3.12 ou 3.13 (suíte atual executada em 3.13.5; em 3.12.14 só a suíte da M3, 139 passed, em 21/12/2026):

```powershell
git clone https://github.com/jumaruche/priceflow.git
cd priceflow
py -3.13 -m venv .venv          # ou: py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pip install --no-deps -e .
.venv\Scripts\python -m streamlit run app.py
```

Na barra lateral: ligue **Modo demonstração** e digite um nome em **Responsável pela conferência**. As decisões ficam numa cópia em `outputs/_demonstracao/`; **Reiniciar demonstração** a recria. Roteiro de 5 minutos: `docs/roteiro_demonstracao.md`.

## 3. Validar a entrega em ambiente limpo

Resultado da simulação de um clone limpo em 22/12/2026 (arquivos que o Git rastrearia, em pasta nova, ambiente virtual novo, **sem** `.env`, `inputs/`, `outputs/`, `tests/golden/` ou `docs/especificacao.md`):

| Verificação | Resultado |
|---|---|
| Arquivos copiados (o que o Git rastrearia) | 127 |
| Ambiente virtual novo, Python 3.13.5, `pip install -r requirements-dev.txt` e `pip install --no-deps -e .` | instalou sem erro |
| `python -m pytest -q` | **466 passed, 2 skipped** (os 2 são os testes que exigem o gabarito, ausente de propósito; a ausência é declarada, não escondida) |
| `python -m streamlit run app.py` (porta livre, sem `.env`) | respondeu `ok` em `/_stcore/health` e `200` na página; escuta só em `localhost` |
| `python -m priceflow m4` sobre o PDF sintético de demonstração | 15 registros, 0 chamadas à API, custo adicional US$ 0 |
| `python -m evaluation sinteticos` | os 3 PDFs regenerados têm **o mesmo hash** dos de `demo/` (reprodutível byte a byte) |
| Teste dos fluxos da interface (`AppTest`: demonstração, preço suspeito, agrupada, exportação `PARCIAL`) | dentro dos 466 |

**Clone do repositório público em 23/12/2026** (commit `59521e1`, Windows, `core.autocrlf=true`): **466 passed, 2 skipped**, PDFs de `demo/` idênticos aos originais. O primeiro commit público (`1e14fc1`) falhava nesse ambiente (19 falhas, 16 erros) porque o Git convertia os PDFs de demonstração para CRLF; o `.gitattributes` corrigiu. Esse clone usou o interpretador do projeto, não um ambiente virtual novo.

**Não verificado em ambiente limpo:** extração ao vivo (exige chave e autorização), Linux/macOS (só Windows), Python 3.12 (a suíte atual só foi executada em 3.13.5; em 3.12.14 só a da M3), navegadores além do Chromium.

Para repetir, a partir do repositório público:

1. `git clone https://github.com/jumaruche/priceflow.git` e `cd priceflow`.
2. Criar o ambiente virtual e instalar (comandos da seção 2). Python 3.12 ou 3.13.
3. `python -m pytest -q`: o teste que depende do gabarito aparece como *skipped* (o gabarito não é distribuído); os demais passam sem chave de API.
4. `python -m streamlit run app.py` e seguir o roteiro com o **Modo demonstração**.
5. Opcional, com o PDF do case em `inputs/` e a resposta salva em `outputs/<hash>/` (não distribuídos): `python -m priceflow m4 inputs\pdf_do_case.pdf` reconstrói o lote sem API e sem custo.
6. **Não** executar `python -m priceflow <pdf>` sem chave e sem autorização: é a única etapa que chama a API paga (estime antes com `--estimar`).

## 4. Pendências e decisões

| # | Item | Situação em 22/12/2026 |
|---|---|---|
| 1 | Aprovar a M7 e autorizar a publicação | **Feito**: repositório público `priceflow`, depois da auditoria |
| 2 | Licença do código | **Decidido**: não adicionar neste momento (sem `LICENSE`) |
| 3 | `CLAUDE.md` e `AGENTS.md` no repositório | **Decidido**: manter, após conferência de informações sensíveis |
| 4 | `certifi` (MPL-2.0) e `pip-audit` | `pip-audit` executado (ver `docs/auditoria_dependencias.md`); `certifi` segue documentado |
| 5 | Conferir o enunciado do case (data, hora e formato de entrega, E08) | **Pendente** |
| 6 | Material de apresentação (E05) e roteiro de 20 minutos (E09) | Material **elaborado separadamente**, fora deste repositório; a aprovação final e o roteiro de 20 minutos ficam com você |
| 7 | Conferência humana independente do gabarito do case e dos sintéticos | **Pendente** |
| 8 | Cronometrar o processo manual e repetir a medição assistida (`docs/roteiro_medicao_trabalho_humano.md`) e observar o processo atual na empresa (discovery) | **Pendente**; há uma medição parcial (conferência, 46 min, informada) e a projeção de `docs/estimativa_impacto_operacional.md` |
| 9 | Testar a v3 em documento novo, repetir execuções, integral × blocos (E2) e fluxo ao vivo da interface (exigem chamadas pagas) | **Não autorizado** |
| 10 | Nome da empresa e do processo na documentação | **Decidido**: removidos dos arquivos rastreados |

## 5. Riscos

| Risco | Gravidade | Tratamento |
|---|---|---|
| A entrega ser lida como "100% de acurácia" | alta | avisos no topo de cada documento; gabarito não independente |
| A planilha de conferência ser enviada como se fosse de publicação | alta | nome do arquivo, aba Resumo e este índice dizem que **não está aprovada**; 0 aprovados |
| Fluxo ao vivo da interface nunca testado contra a API real | média | só provedor falso; exige autorização e chave; estimativa, confirmação e teto existem |
| Resultado piora ou varia em documento novo | média | **não medido**; recomendado como próximo experimento |
| Tempo extra de revisão por sinalização de atributo sem rótulo | média | 32/104 pendentes no case; tempo **não medido** |
| Vazamento de dados do case no repositório | média | auditoria da M7, testes de guardrail e varredura repetida antes do primeiro push e na revisão de 23/12/2026 |
| Dependência de um modelo e de um provedor | baixa | adaptador substituível; só um modelo testado |
| Ausência de licença; 1 vulnerabilidade conhecida em dependência | baixa | sem `LICENSE` por decisão (o código é visível, sem direito de uso concedido); pip-audit executado e documentado, sem afirmar ausência de risco |
| Roteiro de 5 minutos não ensaiado por uma pessoa | baixa | verificado nas camadas de serviço e de testes de interface; **ensaie uma vez** |
