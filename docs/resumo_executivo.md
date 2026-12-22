# PriceFlow — resumo executivo (uma página)

**Estado em 22/12/2026, versão 0.1.0:** protótipo local, escopo congelado, código em repositório público (sem licença), aplicação não implantada. Números do PDF do case são **agregados**; o gabarito foi anotado com assistência de IA e **não tem conferência humana independente**, então os percentuais medem concordância, não acurácia certificada.

**Problema.** Fornecedores enviam tabelas de preços em PDF com nome de produto herdado entre linhas e páginas, valores corrigidos por notas, promoções com prazo, descontinuações, "sob consulta" e traços. Digitar e conferir isso é lento, e um preço errado vira orçamento errado. *Hipótese não confirmada:* o gargalo é o tempo humano; a operação real da empresa não foi observada nem medida.

**Solução.** Um pipeline em que a **IA multimodal lê o PDF nativo e transcreve**; o **código converte, reconcilia, valida e decide o status**; e uma **pessoa identificada aprova**. O sistema nunca aprova sozinho, nunca preenche preço ausente (fica vazio, não zero) e guarda, por registro, o valor impresso, o reconciliado, a página, a evidência e cada decisão. Entrega uma planilha de **conferência** (todos os registros) e uma de **publicação** (só aprovados na data; `PARCIAL` se o lote não estiver completo).

**Arquitetura.** PDF → ingestão (hash, páginas) → IA via adaptador substituível → reconciliação em `Decimal` (correções, promoções, vigências) → validação em três severidades → conferência humana (interface Streamlit lado a lado com a página) → XLSX. A resposta do modelo é guardada: reprocessar não chama a API e não custa nada.

**Resultados (PDF do case, 5 páginas, uma execução).** 104 combinações (100 com preço, 2 indisponíveis, 2 sob consulta), 24 códigos, 14 famílias; cobertura 104/104 e preços numéricos 100/100 contra o gabarito; 5/5 exceções esperadas detectadas; 72 registros `consistente`, **32 pendentes** de pessoa, **0 aprovados**. Três documentos sintéticos: cobertura estrita 28/43 (65%); tabela com colunas sem rótulo 0/15 na classificação estrita, sinalizada para decisão humana em vez de adivinhada. 468 testes, nenhum chama a API real.

**Custos.** US$ 0,24 para o PDF do case (1 chamada, 95 s de API); US$ 0,42 no projeto inteiro (inclui teste de compatibilidade e os sintéticos). Valores por tabela de preços, **não conferidos na fatura**. **Tempo humano e economia: não medidos.**

**Limitações.** Nenhum documento é amostra cega (as melhorias v2 e v3 vieram depois de ver os resultados); um modelo, uma execução por documento; integral × blocos não medido (E2 não autorizado); sem login, sem ERP, sem uso concorrente; envio a API externa exige avaliação de LGPD e contrato antes de documentos reais; 1 vulnerabilidade conhecida (Pillow, sem correção publicada, caminho não usado, risco baixo).

**Próximos passos.** (1) Conferência humana independente do gabarito e medição do tempo manual × assistido. (2) Amostra cega de fornecedores reais, com autorização de dados. (3) Executar o E2 e decidir integral × blocos com evidência. (4) Piloto em modo sombra, depois operação assistida e homologação com o ERP. (5) Reexecutar o pip-audit e fixar hashes das dependências.

*Fontes:* `docs/documentacao_executiva.md`, `docs/relatorio_avaliacao.md`, `docs/auditoria_dependencias.md`, `docs/matriz_rastreabilidade.md`.
