# Golden dataset (missão M2)

Referência anotada contra o PDF **com assistência de IA**, sem usar saídas do pipeline nem do modelo
avaliado. A conferência humana independente **não está confirmada**: os resultados medem concordância
com ela, não acurácia certificada. Só avaliação e testes leem esta pasta.

O teste de guardrail lê todos os `*.json` desta pasta e espera a chave `registros`, com
`codigo` e `produto` em cada item. Formato proposto para a avaliação:

```json
{
  "arquivo_sha256": "<hash do PDF conferido>",
  "data_referencia": "AAAA-MM-DD",
  "registros": [
    {
      "codigo": "...",
      "produto": "...",
      "variacao": "...",
      "preco": "0000.00 ou null",
      "tipo_preco": "regular",
      "pagina_origem": [1],
      "alerta_critico_esperado": false
    }
  ]
}
```
