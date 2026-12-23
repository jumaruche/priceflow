# Próximas etapas

Sequência sugerida para o prazo de três dias. A data e hora exatas de entrega ainda precisam
ser confirmadas.

| Dia | Missão | Entrega | Gate |
|---|---|---|---|
| 1 | M2 — golden dataset | arquivo presente em `tests/golden/` | contagens e cenários críticos anotados; conferência humana independente **não confirmada** |
| 1 | M3 — ingestão e extração (**concluída e aprovada**) | adaptador do provedor, estratégia "documento", primeiro XLSX | todas as páginas processadas; guardrail anti-hardcode executado |
| 2 | M4 — validação e revisão (**concluída e aprovada**) | reconciliação, vigências, alertas, decisões auditadas, exportação de conferência e de publicação | exceção não confirmada continua pendente; crítico não é aprovado sem fonte |
| 2 | M5 — avaliação (**aprovada; E1 executado**) | avaliação das saídas armazenadas contra o gabarito, indicadores, casos críticos; E1 com 3 sintéticos (US$ 0,1541) e versão v2 de normalização; comparação integral × blocos (E2) **planejada** (`plano_experimentos_m5.md`), não executada | decisão registrada com denominadores e falhas |
| 3 | M6 — interface e material | Streamlit simples, documentação, apresentação | só após o gate P0 |
| 3 | M7 — entrega | execução limpa em ambiente novo, ensaio, envio | quatro entregáveis conferidos |

**Linha de corte se o tempo apertar:** interface (M6) vira revisão por planilha ou linha de
comando e, se preciso, a comparação com "blocos" é reduzida a 1 página por bloco no PDF do
case. Extração, exceções, XLSX e avaliação não são cortados.

**Primeira chamada de M3:** confirmar PDF com saída estruturada, leitura da página
digitalizada e do texto riscado, antes de construir o restante.

## Antes de começar a M3

Concluído: PDF em `inputs/`, provedor e chave no `.env`, gabarito presente.
Nenhuma decisão humana foi tomada no PDF do case: a conferência humana está implementada e testada, não executada.
A M6 (interface) foi implementada após a aprovação da v3 (ver `m6_interface.md`); aprovada. E2 não autorizado. Chamadas pagas adicionais (sintéticos, integral × blocos)
esperam aprovação: ver `plano_experimentos_m5.md`.
