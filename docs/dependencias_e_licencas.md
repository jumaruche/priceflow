# Dependências da interface (M6) e licenças

Autorizadas pelo responsável: **Streamlit** e **pypdfium2**. **Pillow** entra como dependência
exigida pelo Streamlit/pypdfium2 para tratar a imagem da página. Versões fixas em
`requirements.txt`. Licenças lidas nos metadados dos pacotes instalados (campos `License` e
classificadores); não foi feita análise jurídica.

## Dependências diretas novas

| Pacote | Versão | Licença | Uso |
|---|---|---|---|
| streamlit | 1.69.0 | Apache-2.0 | aplicação web (`app.py`, `src/priceflow/ui/telas.py`, `tema.py`) |
| pypdfium2 | 5.16.0 | BSD-3-Clause e Apache-2.0, mais as licenças do PDFium embutido | renderiza a página do PDF e destaca a evidência (`ui/render.py`) |
| pillow | 13.0.0 | MIT-CMU | recorte e conversão da imagem da página |

## Dependências transitivas trazidas pelo Streamlit (conferidas)

| Pacote | Licença | Pacote | Licença |
|---|---|---|---|
| altair | BSD-3-Clause | numpy | BSD-3-Clause, 0BSD, MIT, Zlib, CC0 |
| anyio | MIT | packaging | Apache-2.0 ou BSD-2-Clause |
| attrs | MIT | pandas 3.1.2 | BSD-3-Clause |
| certifi | **MPL-2.0** | protobuf | BSD-3-Clause |
| charset-normalizer | MIT | pyarrow 26.0.1 | Apache-2.0 |
| click | BSD-3-Clause | pydeck | Apache-2.0 |
| h11 | MIT | python-dateutil | BSD-3-Clause |
| idna | BSD-3-Clause | python-multipart | Apache-2.0 |
| itsdangerous | BSD-3-Clause | referencing | MIT |
| Jinja2 | BSD-3-Clause | requests | Apache-2.0 |
| jsonschema | MIT | rpds-py | MIT |
| MarkupSafe | BSD-3-Clause | starlette | BSD-3-Clause |
| narwhals | MIT | typing_extensions | PSF-2.0 |
| tzdata | Apache-2.0 | urllib3 | MIT |
| uvicorn | BSD-3-Clause | watchdog | Apache-2.0 |
| websockets | BSD-3-Clause | | |

## Fonte (redesign B)

- **Plus Jakarta Sans** (arquivo `static/PlusJakartaSans-latin.woff2`, subconjunto latino, variável 400–800), baixada do
  Google Fonts e servida pelo próprio app. Licença indicada pelo Google Fonts: SIL Open Font License 1.1 (permite uso e
  redistribuição junto do aplicativo). **Não foi lida no arquivo**: o texto da licença deve ser conferido e incluído antes de
  qualquer redistribuição. Não é GPL/AGPL; fica registrada para a decisão do responsável.

## Pontos de atenção

- **Nenhuma dependência AGPL, GPL ou LGPL** foi encontrada nos metadados de todas as
  distribuições instaladas (varredura por texto de licença e classificadores).
- **certifi (MPL-2.0)** é copyleft fraco, no nível do arquivo. É usado sem modificação e já
  vinha com `anthropic`/`httpx`/`requests`; não foi introduzido pela M6. Exige aprovação? A
  regra do projeto é só para AGPL/GPL; o registro fica aqui para decisão do responsável.
- **pypdfium2** distribui o PDFium com licenças de terceiros próprias (arquivos em
  `dist-info`). A única menção a GPL encontrada é o texto da *GCC runtime library exception*
  em `BUILD_LICENSES/cibw_musl/`, parte da compilação Linux/musl, que não é a roda do Windows
  usada aqui. Em outra plataforma, repita a conferência.
- pypdfium2 não é thread-safe: `ui/render.py` usa um bloqueio global.
- Isolamento de importação (testado em `tests/unit/test_guardrails.py`): `streamlit` só em
  `ui/telas.py` e `ui/tema.py`; `pypdfium2` só em `ui/render.py`; `pypdf` só em
  `ingestion.py`; `ui/servico.py` e `ui/formatos.py` não importam nenhum deles.
- Para conferir novamente: `pip list --format=freeze` e `pip show <pacote>` (campos
  `License`/`Classifier`).
