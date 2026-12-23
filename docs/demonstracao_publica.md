# Demonstração pública do PriceFlow

Versão hospedada para experimentar o protótipo **sem instalar Python, sem clonar o repositório e sem chave de API**.
Ela existe só na branch `deploy-publico` e usa o ponto de entrada [`app_publico.py`](../app_publico.py). A versão
local completa (`app.py`, com extração ao vivo e chave própria) continua intacta na `main`.

## O que dá para fazer

- Escolher um dos três documentos **sintéticos (inventados)** e reprocessar a resposta de IA **já armazenada** com o
  pipeline real (validação, regras comerciais, alertas, vigências, status).
- Ver o painel operacional, o PDF ao lado dos registros extraídos, a evidência de cada valor, os alertas e as vigências.
- Aprovar, rejeitar e editar registros (use um nome fictício, por exemplo "Pessoa Fictícia de Teste").
- Ver o bloqueio de aprovação de **preço suspeito sem a fonte** que o resolve.
- Gerar e baixar a planilha XLSX de conferência (e a de publicação, quando as condições valem).
- Reiniciar a demonstração.

## O que é diferente da versão local

| Tema | Versão pública | Versão local (`app.py`) |
| --- | --- | --- |
| Modo | Sempre demonstração, sem como sair | Escolha na barra lateral |
| Extração ao vivo | **Desativada no servidor** | Com chave própria, estimativa e confirmação do gasto |
| Envio de PDF | **Desativado no servidor** (não há campo de envio) | Disponível |
| Chave de API | **Nenhuma** no ambiente; a configuração pública ignora `.env` e variáveis de chave | Só no `.env` local |
| Respostas de IA | **Geradas anteriormente** e armazenadas em `demo/` | Chamada à API, ou resposta salva |
| Dados e decisões | Pasta temporária **exclusiva da sessão** do visitante | `outputs/` |
| Persistência | Nenhuma: tudo some ao fechar a página | Em disco |

## Limitações (declaradas)

- Só os três documentos sintéticos da pasta `demo/`; **não processa nenhum outro PDF**.
- As respostas de IA são pré-gravadas. A demonstração **não mede** a qualidade nem o custo de uma nova extração.
- As decisões são de teste, não persistem e não têm valor de aprovação real. Não há login nem identidade verificada.
- A planilha baixada é marcada como demonstração e não deve ser usada como publicação real.
- A hospedagem gratuita pode "dormir" por inatividade (a primeira abertura depois disso demora) e tem limites de recursos.
- Uma sessão abandonada é apagada; pastas antigas são limpas quando um novo visitante entra (reserva: 6 horas).
- Não envie dados reais, confidenciais ou pessoais.

## Isolamento entre visitantes

Cada sessão do navegador cria sua própria pasta temporária (`sessao_<aleatório>`, dentro do diretório temporário do
servidor) e copia para ela os três documentos de demonstração. Decisões, resposta reprocessada e planilhas ficam ali.
"Reiniciar demonstração" recria **apenas** a pasta da própria sessão. A pasta é apagada quando a sessão termina.

## Travas de segurança

- `app_publico.py` ativa o modo público no processo do servidor (`PRICEFLOW_MODO_PUBLICO`). As funções de envio de PDF,
  estimativa e extração ao vivo recusam a chamada **no servidor**, mesmo que a tela fosse contornada.
- Nenhuma chave de API é configurada na hospedagem (nada em *Secrets*). A configuração pública é criada sem `.env`.
- A proteção do Streamlit (XSRF e CORS) permanece ligada. A configuração da hospedagem não fixa `server.address`; a
  `main` mantém `address = "localhost"` para a versão local, e um teste de guardrail confere as duas situações.
- Nenhum PDF do case, gabarito, planilha privada ou log real entra na branch.

## Dependências e versão do Python

Usa o `requirements.txt` da raiz (versões fixas). Python **3.13** é a versão em que a suíte completa foi executada
localmente; a validação em Linux roda a suíte em **3.12 e 3.13** (workflow `validacao-linux`). Escolha 3.13 nas
configurações avançadas da hospedagem.

## Como publicar (Streamlit Community Cloud)

1. Entrar em <https://share.streamlit.io> com a conta do GitHub dona do repositório.
2. *Create app* → repositório `jumaruche/priceflow`, branch `deploy-publico`, arquivo principal `app_publico.py`.
3. *Advanced settings*: Python 3.13; **não** adicionar nenhum *Secret*.
4. Opcional: escolher um subdomínio disponível (por exemplo `priceflow`).

## Como executar localmente a versão pública

```
python -m streamlit run app_publico.py
```
