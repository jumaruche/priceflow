# Avaliação (missão M5)

Código que compara a saída armazenada do pipeline com o gabarito. Fica fora de `src/`: a aplicação
não o importa nem tem como consultar o gabarito (teste de guardrail). Não faz chamada de rede.

```powershell
.venv\Scripts\python -m evaluation avaliar      # M3 (bruta) e M4 (reconciliada) contra o gabarito
.venv\Scripts\python -m evaluation sinteticos   # regenera os 3 documentos sintéticos e seus gabaritos
.venv\Scripts\python -m evaluation e1           # reavalia o case + S1–S3 (v1 e v2) e gera o relatório consolidado (sem API)
```

`avaliar` também grava, sem sobrescrever os arquivos originais, `resultados_case_reavaliado.json`,
`divergencias_case_reavaliado.xlsx` e `relatorio_case_reavaliado.md`. `e1` grava
`outputs/e1_generalizacao/` e `docs/relatorio_avaliacao_m5.md` (o relatório do case anterior ao E1 está em
`docs/relatorio_avaliacao_m5_case_v1.md`). Nenhum dos comandos chama a API.

Saídas de `avaliar`, em `outputs/<hash>/m5/`: `resultados_m5.json`, `divergencias_m5.xlsx`,
`relatorio_avaliacao_m5.md` (cópia em `docs/`). A avaliação lê só o instantâneo congelado em
`outputs/<hash>/m5/baseline/` (`registro.congelar_saidas`), nunca reprocessa o documento.

| Módulo | Função |
|---|---|
| `registro.py` | instantâneo imutável das saídas, versões de código, prompt, modelo e configuração |
| `gabarito.py` | leitura e autoverificação do gabarito (e dos sintéticos, mesmo formato) |
| `saidas.py` | adaptadores da resposta bruta (M3) e do lote (M4) |
| `comparacao.py` | pareamento por chave e métricas com numerador e denominador |
| `casos.py` | casos críticos, matriz de exceções e vigências |
| `condicoes.py` | condições comerciais (checagem textual, proxy) |
| `indicadores.py` | latência, custo e taxas operacionais, só do que foi medido |
| `divergencias.py` | análise de erros: causa provável, impacto, mitigação |
| `bloqueio.py` | tentativa simulada, em memória, de aprovar preço suspeito sem fonte |
| `relatorio.py` | Markdown e planilha gerados dos resultados |
| `versoes.py` | reprocessa a mesma resposta bruta com o código novo (`processar_m4`, nunca a API) em `m5/versoes/<rótulo>/` |
| `e1.py` | avalia o case e os sintéticos nas versões v1 (política de bloqueio) e v2 (normalização semântica) |
| `consolidado.py` | relatório Markdown consolidado (case + E1) |
| `sinteticos/` | documentos sintéticos de generalização (dados inventados) e gabaritos por construção |

O gabarito do case foi anotado com assistência de IA; a conferência humana independente não foi
confirmada. Os números medem concordância, não acurácia certificada.

Critérios de comparação: estrito (texto igual), tolerante (ignora marca de nota no fim do texto) e um pareamento
**diagnóstico** (código + texto da opção, sem exigir o campo), criado depois do primeiro resultado e que não
substitui as métricas principais. Os critérios refinados depois da primeira avaliação estão declarados na seção 7.3
do relatório. A versão v2 (`m5-normalizacao-semantica-v2`) foi desenhada depois de ver o gabarito: não é evidência cega.
