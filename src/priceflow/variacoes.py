"""Tipo semântico dos atributos de variação (acabamento, tecido, cor, dimensão...).

A extração entrega valores em campos (`acabamento`, `grade_tecido`, `configuracao`,
`medidas_cm`). Este módulo NÃO move valor de campo nem escolhe tipo por vocabulário de
produto. Ele só verifica se o documento sustenta o campo escolhido:

- o texto das páginas do registro traz um rótulo que nomeia o tipo (ex.: um cabeçalho de
  coluna 'Tecido' ou 'Acabamento')? -> classificação sustentada pelo documento;
- o documento rotula outro tipo, mas não o do campo usado? -> ambígua;
- o documento não rotula nenhum tipo? -> ambígua, tipo 'indefinido';
- a página não tem camada de texto? -> não verificável aqui; o tipo declarado fica registrado,
  sem afirmar ambiguidade (a conferência visual já é exigida nessas páginas);
- valor com forma de dimensão ('180 × 90') em campo que não é de medidas -> ambígua.

`configuracao` e `medidas_cm` não são conferidos por rótulo: são texto livre ou medida, e
rótulos comuns ('modelo') aparecem em nomes de empresa. Isso é limitação declarada.
Ambiguidade vira alerta de atenção na validação: o registro vai para revisão humana.
"""

import re

from priceflow.schemas import ClassificacaoAtributo, RegistroPreco, TipoDeAtributo
from priceflow.trilha import normalizar

# Palavras que NOMEIAM o tipo de uma coluna ou atributo. Não são nomes de produto nem de opção.
ROTULOS: dict[TipoDeAtributo, tuple[str, ...]] = {
    TipoDeAtributo.ACABAMENTO: ("acabamento", "acabamentos"),
    TipoDeAtributo.TECIDO: ("tecido", "tecidos", "grade", "grades", "revestimento", "revestimentos"),
    TipoDeAtributo.COR: ("cor", "cores"),
}
_DIMENSAO = re.compile(r"\d+(?:[.,]\d+)?\s*(?:x|×)\s*\d+|\d+\s*cm\b", re.I)
_CAMPO_PARA_TIPO = {
    "acabamento": TipoDeAtributo.ACABAMENTO,
    "grade_tecido": TipoDeAtributo.TECIDO,
}


def rotulos_do_texto(texto: str) -> frozenset[TipoDeAtributo]:
    """Tipos que o texto da página nomeia (palavra inteira, sem acento nem caixa)."""
    t = normalizar(texto)
    return frozenset(
        tipo
        for tipo, palavras in ROTULOS.items()
        if any(re.search(rf"\b{re.escape(p)}\b", t) for p in palavras)
    )


def classificar(
    registro: RegistroPreco, texto_das_paginas: dict[int, str]
) -> tuple[ClassificacaoAtributo, ...]:
    """Classificação dos atributos do registro. `texto_das_paginas`: número -> texto (vazio se imagem)."""
    textos = [texto_das_paginas.get(p, "") for p in registro.pagina_origem]
    tem_texto = any(textos)
    rotulados = rotulos_do_texto("\n".join(textos)) if tem_texto else frozenset()
    saida: list[ClassificacaoAtributo] = []

    def adicionar(campo, valor, tipo, base, ambigua=False, obs=None):
        saida.append(ClassificacaoAtributo(campo=campo, valor=valor, tipo=tipo, base=base, ambigua=ambigua, observacao=obs))

    for campo, tipo_declarado in (("configuracao", TipoDeAtributo.CONFIGURACAO),
                                  ("acabamento", TipoDeAtributo.ACABAMENTO),
                                  ("grade_tecido", TipoDeAtributo.TECIDO)):
        valor = getattr(registro, campo)
        if not valor:
            continue
        if _DIMENSAO.search(valor):
            adicionar(campo, valor, TipoDeAtributo.DIMENSAO, "forma_do_valor", True,
                      f"o valor parece uma dimensão, mas está em '{campo}'")  # fmt: skip
            continue
        if campo == "configuracao":
            adicionar(campo, valor, tipo_declarado, "campo_do_contrato_sem_conferencia_de_rotulo")
            continue
        if not tem_texto:
            adicionar(campo, valor, tipo_declarado, "pagina_sem_camada_de_texto",
                      obs="o rótulo do atributo não pôde ser verificado no texto; conferência visual")  # fmt: skip
            continue
        sustentado = tipo_declarado in rotulados or (
            campo == "acabamento" and TipoDeAtributo.COR in rotulados
        )  # fmt: skip
        if sustentado:
            tipo = tipo_declarado if tipo_declarado in rotulados else TipoDeAtributo.COR
            adicionar(campo, valor, tipo, "rotulo_no_documento")
        elif rotulados:
            nomes = ", ".join(sorted(t.value for t in rotulados))
            adicionar(campo, valor, TipoDeAtributo.INDEFINIDO, "rotulo_de_outro_tipo", True,
                      f"o documento rotula '{nomes}', mas não o tipo do campo '{campo}'")  # fmt: skip
        else:
            adicionar(campo, valor, TipoDeAtributo.INDEFINIDO, "sem_rotulo_no_documento", True,
                      "o documento não rotula o tipo deste atributo (acabamento, tecido, cor...): "
                      f"o valor foi mantido em '{campo}'; confirme o tipo")  # fmt: skip
    if registro.medidas_cm:
        adicionar("medidas_cm", registro.medidas_cm, TipoDeAtributo.DIMENSAO, "campo_do_contrato")
    return tuple(saida)
