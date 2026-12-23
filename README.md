# PriceFlow

Protótipo que transforma tabelas de preços de fornecedores (PDF) em dados estruturados e
rastreáveis, com conferência humana e exportação para XLSX.

A leitura do PDF é feita por uma API de IA multimodal; o Python valida, normaliza, aplica as
regras de negócio e exporta. Detalhes em [docs/arquitetura.md](docs/arquitetura.md).

## Para o avaliador: demonstração sem chave de API e sem custo

Não é preciso `.env`, chave de API, o PDF do case nem acesso à internet depois da instalação. A
demonstração usa **três documentos inventados** (pasta `demo/`) e a **resposta real, já armazenada,**
que o modelo deu a eles. Nada é enviado a serviço externo e nada é cobrado.

Requisitos: **Git** e **Python 3.12 ou 3.13**. A suíte completa (468 testes) foi executada em Python 3.13.5. Em Python 3.12.14 só se executou a suíte da etapa M3 (139 testes passaram, 1 *skipped*, em instalação limpa com `uv`, em 21/12/2026), anterior à interface e às demais dependências atuais: **a suíte atual não foi executada em 3.12**. Versões mais novas não foram testadas.

Windows (PowerShell):

```powershell
git clone https://github.com/jumaruche/priceflow.git
cd priceflow
py -3.13 -m venv .venv          # ou: py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pip install --no-deps -e .
.venv\Scripts\python -m streamlit run app.py
```

Linux/macOS (comandos equivalentes; **não testados** nestes sistemas):

```bash
git clone https://github.com/jumaruche/priceflow.git
cd priceflow
python3 -m venv .venv           # com Python 3.12 ou 3.13
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m streamlit run app.py
```

Abra o endereço mostrado (normalmente `http://localhost:8501`; a interface **não tem login** e escuta
só no seu computador). Depois:

1. Na barra lateral, ligue **Modo demonstração**.
2. Em **Responsável pela conferência**, digite um nome fictício (por exemplo, `Pessoa Fictícia de Teste`). Sem nome, o sistema não aceita decisões.
3. Em **Importação**, abra um dos três documentos e percorra Painel, Conferência, Tabela consolidada e Exportação.
4. Experimente aprovar o preço suspeito do documento 1 **sem fonte**: o sistema recusa. Roteiro completo de cerca de 5 minutos: [docs/roteiro_demonstracao.md](docs/roteiro_demonstracao.md). Capturas de tela: [docs/m6_capturas/](docs/m6_capturas/).

As decisões feitas na demonstração ficam numa **cópia** (`outputs/_demonstracao/`); os originais de `demo/`
nunca mudam. O botão **Reiniciar demonstração** descarta a cópia. Para conferir que tudo funciona, rode
`python -m pytest` (468 testes, nenhum chama a API real; dois testes que dependem do gabarito
local ficam *skipped* num clone limpo, e o resultado registrado está em [docs/versao_final.md](docs/versao_final.md)).

**O que a demonstração não prova:** a leitura da IA vem de uma execução anterior, e não de um
processamento feito agora; os documentos são inventados; e as aprovações são de uma pessoa fictícia.
O PDF do case não acompanha o repositório.

## Estado da versão (0.1.0)

Escopo funcional **congelado** para a entrega. Código publicado como repositório público; **nenhuma implantação** da aplicação foi feita. Nenhum registro do PDF do case foi
aprovado por pessoa. A avaliação (`python -m evaluation avaliar`) mede **concordância** com um gabarito
anotado com assistência de IA, sem conferência humana independente confirmada: não é acurácia certificada,
e os quatro documentos avaliados já não são amostras cegas. Do trabalho humano há **uma única medição parcial**: a conferência levou **46 minutos** (tempo informado por uma pessoa, uma sessão, sem aprovação formal dos registros). O processo manual e as demais etapas **não foram cronometrados**; a economia projetada em [docs/estimativa_impacto_operacional.md](docs/estimativa_impacto_operacional.md) (44 min por documento, 44,9%) é uma **projeção com hipóteses**, não um resultado observado.
A interface só orquestra o pipeline; ver [docs/m6_interface.md](docs/m6_interface.md).

| Parte | Estado |
|---|---|
| Contratos de dados (Pydantic) | pronto |
| Ingestão (pypdf) e provedor Anthropic com PDF nativo | pronto |
| Extração, estratégia "documento" | pronta e executada na API real (case e 3 documentos sintéticos) |
| Estratégia "blocos" | implementada, testada só com provedor falso; comparação integral × blocos **não medida** |
| Conversão, regras comerciais, vigências, verificação de evidências, alertas em três severidades | pronto (M4, versão v3) |
| Conferência humana (lógica, linha de comando e interface), auditoria, diário de decisões | pronto |
| XLSX de conferência e de publicação (parcial ou integral) | pronto |
| Avaliação contra o gabarito, casos críticos, indicadores | pronto (local, sem API) |
| Generalização (E1): 3 documentos sintéticos | executado uma vez (teto US$ 0,50); E2 **não autorizado** |
| Interface web (Streamlit) com modo demonstração | pronta, testada com `AppTest`; extração ao vivo na interface só testada com provedor falso |
| Documentação executiva, discovery, matriz de rastreabilidade, roteiro | pronta; **sem entrevistas nem medições reais** |
| Auditoria de dependências (pip-audit) | feita: 1 achado de risco baixo, sem correção publicada ([docs/auditoria_dependencias.md](docs/auditoria_dependencias.md)) |
| Material de apresentação | elaborado **separadamente**, fora deste repositório; o mapa de fontes e capturas está em [docs/apresentacao/INSUMOS.md](docs/apresentacao/INSUMOS.md) |

## Configuração (uso completo)

Requer Python 3.12 ou 3.13. Faça antes a instalação da seção acima (clone, `cd priceflow`, ambiente virtual e dependências). Aqui se acrescenta o `.env`, necessário só para extração com a API real (`.env` nunca é versionado):

```powershell
Copy-Item .env.example .env     # Windows (PowerShell)
```

```bash
cp .env.example .env            # Linux/macOS
```

Os testes não precisam de `.env` nem de chave de API:

```powershell
.venv\Scripts\python -m pytest
```

Sem o golden dataset em `tests/golden/`, dois testes ficam marcados como *skipped*.

### Interface (M6)

```powershell
.venv\Scripts\python -m streamlit run app.py
```

A interface **não tem login**. Localmente, rode com `--server.address localhost --server.maxUploadSize 25` (a configuração do repositório é a da hospedagem pública). Sem chave de API: ative **Modo demonstração** na barra lateral (três execuções armazenadas de
documentos inventados, trabalhadas numa cópia em `outputs/_demonstracao/`). Informe o nome em
"Responsável pela conferência" para decidir. Extração ao vivo exige `.env`, estimativa de custo e
confirmação. Dependências e licenças: [docs/dependencias_e_licencas.md](docs/dependencias_e_licencas.md).

### Demonstração pública e leitura paga (Streamlit Community Cloud)

`app_publico.py` é o ponto de entrada da hospedagem. Por padrão é **só demonstração**: três documentos inventados, sem chave e sem
envio de PDF. A leitura paga pública é opt-in e só existe quando quem administra liga os **Secrets** do painel (modelo em
`.streamlit/secrets.toml.example`; o arquivo real é ignorado pelo Git e **a chave nunca vai para o repositório**):

- `PRICEFLOW_LEITURA_PUBLICA = "1"`, `PRICEFLOW_AI_PROVIDER`, `PRICEFLOW_AI_MODEL` e `PRICEFLOW_AI_API_KEY` (mais `PRICEFLOW_AI_WORKSPACE_ID`, se a chave não for restrita a um workspace);
- `PRICEFLOW_CODIGO_DE_ACESSO` (recomendado): sem ele qualquer visitante pode gastar o crédito;
- limites no servidor: estimativa e confirmação antes de cada leitura, até 5 MB e 30 páginas por PDF, 2 leituras por visita, teto
  por visita (`PRICEFLOW_MAX_CUSTO_USD`, padrão US$ 1,00) e teto global desde que o app subiu (`PRICEFLOW_TETO_GLOBAL_PUBLICO_USD`,
  padrão US$ 5,00). Esses padrões foram escolhidos sem medição e podem ser mudados nos Secrets.
- Quando o crédito da conta do provedor acaba, a chamada é recusada pelo provedor e a tela avisa; os exemplos continuam funcionando.
  O teto global fica na memória do servidor e recomeça quando o app reinicia: **o limite real é o saldo da conta do provedor**.
- O PDF enviado vai ao provedor de IA e fica numa pasta temporária da visita, apagada ao final da sessão.

### Executar (linha de comando)

Preencha o `.env` (provedor, modelo e chave; veja `.env.example`) e coloque o PDF em `inputs/`.

```powershell
# conta os tokens e mostra o pior caso de custo, sem gerar nada
.venv\Scripts\python -m priceflow inputs\arquivo.pdf --estimar

# processa; a resposta do modelo fica salva e reprocessar não paga de novo (--forcar ignora)
.venv\Scripts\python -m priceflow inputs\arquivo.pdf
```

Saída em `outputs/<início do hash do PDF>/`: a resposta bruta do modelo e, em `m4/`,
`lote_m4.json`, `priceflow_conferencia_m4.xlsx`, `auditoria.jsonl`, `metricas_m4.json` e
`decisoes.jsonl` (decisões humanas, só acréscimo). O gasto de cada chamada fica em
`outputs/custos.jsonl`, e `PRICEFLOW_MAX_CUSTO_USD` é o teto acumulado: uma chamada que o
ultrapassaria no pior caso não é feita. O custo é calculado por tabela de preços, não é a fatura.

### M4: reprocessar e conferir (local, sem API, sem custo)

```powershell
# reconstrói tudo a partir da resposta salva e reaplica as decisões humanas gravadas
.venv\Scripts\python -m priceflow m4 inputs\arquivo.pdf

# conferência humana: a decisão exige --responsavel (pessoa) e --motivo
.venv\Scripts\python -m priceflow revisar inputs\arquivo.pdf listar
.venv\Scripts\python -m priceflow revisar inputs\arquivo.pdf ver r0001
.venv\Scripts\python -m priceflow revisar inputs\arquivo.pdf aprovar r0001 --responsavel "Nome" --motivo "conferido" [--fonte "..."] [--conferiu-evidencia]
.venv\Scripts\python -m priceflow revisar inputs\arquivo.pdf editar r0001 --responsavel "Nome" --motivo "..." --fonte "..." --campo preco=1234.50

# planilha de publicação numa data (recusada antes do início da vigência)
.venv\Scripts\python -m priceflow publicar inputs\arquivo.pdf --data 2027-01-10
```

A planilha de conferência (todos os registros) nunca deve ser publicada. A de publicação só
leva registros aprovados e aplicáveis na data, e se chama `PARCIAL` enquanto o lote não for
aprovado por inteiro. A resposta original do modelo e os arquivos da M3 não são alterados.

### M5: avaliação (local, sem API)

```powershell
.venv\Scripts\python -m evaluation avaliar      # resultados_m5.json, divergencias_m5.xlsx, relatorio em docs/
.venv\Scripts\python -m evaluation sinteticos   # regenera os documentos sintéticos
.venv\Scripts\python -m evaluation e1           # reavalia case + S1–S3 (v1 e v2) e gera o relatório consolidado
```

O E1 (generalização) foi executado uma vez, com teto de US$ 0,50 da etapa. A versão experimental
`m5-normalizacao-semantica-v2` separa marcas de nota dos atributos e distingue vigência do preço de vigência da variação;
foi desenhada depois de ver os resultados, então não é evidência cega. A versão `m5-reconciliacao-semantica-v3` (reprocessamento local, sem API; `python -m evaluation reprocessar --versao v3`) guarda o fim da vigência da tabela e separa tabela, preço, promoção, variação e descontinuação, sinaliza atributos de variação sem rótulo no documento, verifica preços com pouca referência e mantém promoções conservadoras; os quatro documentos já não são amostras cegas. O roteiro de medição do trabalho humano
(experimento controlado, a ser executado por uma pessoa) é `docs/roteiro_medicao_trabalho_humano.md`.

O relatório (`docs/relatorio_avaliacao_m5.md`) reproduz valores do PDF do case e está no `.gitignore`.

### Arquivo de entrada

O PDF de exemplo **não é distribuído** neste repositório. Coloque sua cópia em `inputs/`
(pasta ignorada pelo Git, assim como qualquer `*.pdf`).

## Licença e segurança

- **Licença do código:** este repositório **ainda não tem arquivo `LICENSE`**. O código é visível, mas nenhum direito de uso, cópia, modificação ou distribuição é concedido além do que a lei já permite. As licenças das **dependências** estão em [docs/dependencias_e_licencas.md](docs/dependencias_e_licencas.md).
- **Dados e segredos:** o repositório não contém chave de API, o PDF do case, o gabarito, planilhas reais nem logs. Use sempre um `.env` local, nunca versionado.
- **Exposição:** a interface **não tem autenticação** e escuta só em `localhost`. **Não a exponha à internet** sem antes acrescentar autenticação e rever a política de dados.
- **Dependências:** há 1 vulnerabilidade conhecida, de risco baixo para este uso e sem correção publicada ([docs/auditoria_dependencias.md](docs/auditoria_dependencias.md)). Isso não equivale a afirmar que o projeto está livre de riscos.

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/documentacao_executiva.md](docs/documentacao_executiva.md) | problema, arquitetura, papéis da IA, das regras e da pessoa, resultados, falhas, limitações |
| [docs/matriz_rastreabilidade.md](docs/matriz_rastreabilidade.md) | requisito → implementação → evidência → teste → status |
| [docs/discovery.md](docs/discovery.md) | hipóteses (separadas do confirmado), stakeholders, entrevistas, SIPOC, AS-IS/TO-BE, baseline, implantação |
| [docs/arquitetura.md](docs/arquitetura.md) | decisões, fluxo, módulos, M3 a M5 |
| [docs/relatorio_avaliacao.md](docs/relatorio_avaliacao.md) | resultados e falhas, **sem** valores do PDF do case |
| [docs/ferramentas.md](docs/ferramentas.md) · [docs/dependencias_e_licencas.md](docs/dependencias_e_licencas.md) | ferramentas, licenças |
| [docs/m6_interface.md](docs/m6_interface.md) · [docs/roteiro_demonstracao.md](docs/roteiro_demonstracao.md) | interface; roteiro de demonstração de 5 min |
| [docs/resumo_executivo.md](docs/resumo_executivo.md) | resumo executivo: problema, papéis da IA, das regras e da pessoa, resultados medidos, economia projetada, limitações, critérios de piloto e próximos passos até o ERP |
| [docs/estimativa_impacto_operacional.md](docs/estimativa_impacto_operacional.md) | **projeção** de economia de tempo e custo, atualizada com a conferência humana de 46 min (medido, informado); estimado separado do medido, sensibilidade e fórmula de benefício líquido |
| [docs/auditoria_seguranca_repositorio.md](docs/auditoria_seguranca_repositorio.md) · [docs/auditoria_dependencias.md](docs/auditoria_dependencias.md) | auditoria antes do repositório; vulnerabilidades das dependências (pip-audit) |
| [docs/versao_final.md](docs/versao_final.md) | versão, resultados dos testes e estado do repositório |
| [docs/apresentacao/INSUMOS.md](docs/apresentacao/INSUMOS.md) | mapa de documentos e capturas para a apresentação |
| [entrega/LEIAME_ENTREGA.md](entrega/LEIAME_ENTREGA.md) | índice dos arquivos finais, pendências, riscos e validação em ambiente limpo |

A planilha de conferência do PDF do case (104 combinações) é um dado do case: fica fora do Git (`entrega/*.xlsx`). Ela **não está aprovada** para publicação comercial.

## Ferramentas

| Ferramenta | Finalidade | Por quê |
|---|---|---|
| Python | pipeline | ecossistema de PDF, dados e IA |
| Pydantic | contratos e validação da resposta da IA | falha explícita em vez de dado malformado |
| pypdf | validar, contar, dividir e ler o texto do PDF | licença permissiva (BSD-3-Clause) |
| OpenPyXL | geração do XLSX | controle de células numéricas e vazias |
| Pytest | testes | padrão do ecossistema |
| reportlab e Pillow | PDFs sintéticos nos testes | licenças permissivas |
| API multimodal com PDF nativo | leitura de texto, tabelas, imagem e riscado | Anthropic inicialmente; substituível por adaptador |
| Anthropic SDK | chamadas à API | único módulo que o importa é o adaptador |

## Estrutura

```
src/priceflow/   aplicação
tests/unit/      testes unitários
tests/integration/
tests/golden/    gabarito anotado com assistência de IA (só avaliação; não versionado)
evaluation/      cálculo de métricas, separado da aplicação
scripts/         teste de compatibilidade com a API real (1 chamada paga)
inputs/          PDFs de entrada (não versionados)
outputs/         planilhas e logs (não versionados)
docs/            especificação, arquitetura, plano, discovery, avaliação
```
