# Auditoria de vulnerabilidades das dependências (pip-audit)

Escrito para: quem autoriza a publicação do projeto e precisa saber se alguma dependência traz risco conhecido.

**Data:** 22/12/2026. **Ferramenta:** pip-audit 2.10.1, instalado em um ambiente virtual separado (o `.venv` do projeto e os `requirements*.txt` **não foram alterados**). **Fonte das vulnerabilidades:** base consultada pelo pip-audit (PyPI/OSV).

## 1. O que foi consultado

| Alvo | Comando (resumo) | Pacotes analisados | Resultado |
|---|---|---|---|
| Conjunto instalado no `.venv` (sem o próprio projeto) | `pip-audit -r <pip freeze> --no-deps --disable-pip` | 58 | **1 vulnerabilidade em 1 pacote** |
| `requirements.txt` (dependências de execução fixadas) | `pip-audit -r requirements.txt --no-deps --disable-pip` | 8 | **a mesma 1 vulnerabilidade** |

Dependências diretas auditadas: pydantic 2.14.4, pydantic-settings 2.16.4, pypdf 7.4.2, openpyxl 3.1.5, anthropic 2.24.0, streamlit 1.69.0, pypdfium2 5.16.0, pillow 13.0.0. Nenhum pacote foi ignorado pela ferramenta.

**O que saiu do computador:** apenas nomes e versões de pacotes, enviados ao serviço de consulta. Nenhum arquivo do projeto, dado do case, chave ou conteúdo de `.env`.

## 2. Achado

| Campo | Valor |
|---|---|
| Pacote e versão | **pillow 13.0.0** (fixada em `requirements.txt`; dependência direta e também exigida por streamlit e reportlab) |
| Identificador | CVE-2026-137940 (alias GHSA-rr9w-vmjp-9cg9), como devolvido pela base |
| Versão corrigida | **nenhuma publicada** (a lista de correções veio vazia; 13.0.0 é a versão mais recente no índice) |
| Severidade | **não informada pela base consultada** (o pip-audit não traz pontuação CVSS). Classificação do projeto: **baixa**, pelas razões da seção 3. Isto é avaliação nossa, não pontuação oficial |
| Descrição | O módulo `ImageMath` (operações aritméticas entre imagens) não protege a divisão e o módulo inteiros contra `INT32_MIN` dividido por `-1`, o que gera uma exceção de hardware e **derruba o processo** (negação de serviço). A imagem de modo `I` com esse valor pode vir de um TIFF malformado |
| Tipo de impacto | Falha de disponibilidade (encerramento do processo). Não há, no aviso, execução de código nem vazamento de dados |

## 3. Impacto no PriceFlow

Verificado por busca no código (`src/`, `evaluation/`, `app.py`):

- **`ImageMath` não é usado** em nenhum ponto.
- O Pillow é usado só em `src/priceflow/ui/render.py` (`Image`, `ImageChops`, `ImageDraw`) sobre o **bitmap da página renderizado pelo pypdfium2** em RGB, para recorte e destaque, e em `evaluation/sinteticos/gerar.py` (`ImageDraw`, `ImageFilter`, `ImageFont`) para gerar páginas **sintéticas** próprias.
- **Nenhum TIFF** de terceiros é aberto: a entrada do sistema é o PDF, lido pela API multimodal e pelo pypdf.
- A interface escuta só em `localhost` e não é exposta na rede.

Conclusão: o caminho de código vulnerável **não é alcançado** pelo projeto. O risco residual é baixo.

## 4. Recomendação

1. **Manter a versão fixada.** Não há versão corrigida para atualizar. Reduzir para a série 12 não é recomendado: não foi verificado se ela é afetada, e a troca arriscaria o funcionamento sem ganho comprovado.
2. **Não atualizar nenhuma outra dependência em bloco.** As demais não têm achados e estão fixadas com versão exata.
3. **Reexecutar o pip-audit** quando houver nova versão do Pillow e **antes da publicação**; se sair uma correção, atualizar apenas o Pillow, rodar a suíte de testes e registrar.
4. **Não usar `ImageMath` nem abrir TIFF de origem não confiável** em evoluções futuras sem reavaliar este achado.
5. Se a política do avaliador exigir zero achados, declarar esta exceção documentada: vulnerabilidade sem correção publicada, caminho não alcançado.

## 5. Reexecução antes da publicação (22/12/2026)

O pip-audit 2.10.1 foi executado de novo, depois de remover do repositório as referências à empresa e ao processo de avaliação e imediatamente antes do primeiro push. O conjunto instalado era **idêntico** ao da primeira execução (58 pacotes; 8 diretos).

| Alvo | Pacotes | Resultado |
|---|---|---|
| Conjunto instalado | 58 | 1 vulnerabilidade, no mesmo pacote (Pillow 13.0.0), **sem versão corrigida publicada** |
| `requirements.txt` | 8 | a mesma vulnerabilidade |

Nenhuma vulnerabilidade nova apareceu e nenhuma foi corrigida. A versão 13.0.0 continua a mais recente no índice. **O projeto não está "livre de riscos"**: o resultado significa apenas que a base consultada, nesta data, lista 1 vulnerabilidade conhecida, tratada na seção 4.

## 6. Limites desta auditoria

- Cobre vulnerabilidades **conhecidas na base consultada** na data indicada; não prova ausência de falhas.
- Não audita o código do projeto em si (ver `docs/auditoria_seguranca_repositorio.md`) nem dependências de sistema operacional.
- Os pacotes não têm hash fixado (o pip-audit avisa isso): é uma melhoria possível (`pip-compile --generate-hashes`), **não feita** para não alterar o escopo.
