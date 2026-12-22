"""Camada de interface (M6).

Regra do projeto: a interface só orquestra e mostra. Conversão, regras comerciais, validação,
decisão de status, revisão e exportação ficam nos módulos de domínio (`pipeline`, `review`,
`commercial`, `validation`, `export`). Aqui moram:

- `servico`: funções puras (sem Streamlit) que montam o que a tela mostra e encaminham as
  decisões para `review`; é a parte coberta por testes automatizados;
- `formatos`: rótulos e formatação pt-BR;
- `render`: imagem da página do PDF (único módulo que importa pypdfium2);
- `telas` e `tema`: Streamlit (únicos módulos que importam streamlit).
"""
