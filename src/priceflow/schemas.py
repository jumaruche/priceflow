"""Contratos de dados do PriceFlow (especificação, seção 5).

Há duas camadas, separadas de propósito:

1. **Extração** (`ExtracaoBloco` e filhos): o que o modelo de IA devolve. É transcrição.
   Preços vêm como o texto impresso; o modelo não converte, não calcula e não decide status.
   Um bloco é o documento inteiro ou um trecho de páginas: o contrato é o mesmo.
2. **Domínio** (`RegistroPreco`, `Lote`): o que o código produz a partir da extração.
   Valores em `Decimal`, alertas, evidências e trilha de revisão.

Os modelos são imutáveis. Para alterar um registro use `com_alteracoes`, que revalida
todas as invariantes. Não use `model_copy(update=...)`, que não valida nada.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Any, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

# --------------------------------------------------------------------------- tipos base

_DINHEIRO_CANONICO = re.compile(r"-?\d{1,12}(\.\d{1,2})?")
_CENTAVO = Decimal("0.01")


def _validar_dinheiro(valor: Any) -> Decimal:
    """Aceita Decimal, int (em reais) ou texto canônico ('1234.50').

    Float é recusado para não introduzir erro binário. Texto com mais de duas casas é
    recusado porque costuma ser separador de milhar lido como decimal.
    """
    if isinstance(valor, (bool, float)):
        raise ValueError("valor monetário não aceita float nem bool")
    if isinstance(valor, str):
        if not _DINHEIRO_CANONICO.fullmatch(valor):
            raise ValueError(f"texto monetário fora do formato canônico: {valor!r}")
        valor = Decimal(valor)
    elif isinstance(valor, int):
        valor = Decimal(valor)
    if not isinstance(valor, Decimal) or not valor.is_finite():
        raise ValueError("valor monetário inválido")
    if valor.as_tuple().exponent < -2:
        raise ValueError(f"valor monetário com mais de duas casas decimais: {valor}")
    try:
        return valor.quantize(_CENTAVO)
    except InvalidOperation as erro:
        raise ValueError("valor monetário fora do intervalo suportado") from erro


Dinheiro = Annotated[Decimal, BeforeValidator(_validar_dinheiro)]
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
NumeroPagina = Annotated[int, Field(ge=1)]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class _Contrato(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    def com_alteracoes(self, **alteracoes: Any) -> Self:
        """Devolve uma cópia alterada e revalidada."""
        return type(self).model_validate({**dict(self), **alteracoes})


# ----------------------------------------------------------------------- enumerações


class TipoPreco(StrEnum):
    REGULAR = "regular"
    PROMOCIONAL = "promocional"
    SOB_CONSULTA = "sob_consulta"
    INDISPONIVEL = "indisponivel"
    SEM_VALOR_INFORMADO = "sem_valor_informado"


TIPOS_COM_VALOR = frozenset({TipoPreco.REGULAR, TipoPreco.PROMOCIONAL})


class OrigemPreco(StrEnum):
    EXPLICITO = "explicito"
    CORRIGIDO_DOCUMENTALMENTE = "corrigido_documentalmente"
    DERIVADO = "derivado"
    EDITADO_POR_PESSOA = "editado_por_pessoa"


class StatusValidacao(StrEnum):
    CONSISTENTE = "consistente"
    PENDENTE = "pendente"
    APROVADO = "aprovado"
    REJEITADO = "rejeitado"


class Severidade(StrEnum):
    INFORMATIVO = "informativo"
    ATENCAO = "atencao"
    CRITICA = "critica"


class VerificacaoEvidencia(StrEnum):
    """Quem comprovou a evidência. Só os dois últimos estados contam como verificação."""

    INDICADA_PELA_IA = "indicada_pela_ia"
    CONFERENCIA_VISUAL_NECESSARIA = "conferencia_visual_necessaria"
    VERIFICADA_AUTOMATICAMENTE = "verificada_automaticamente"
    CONFIRMADA_POR_PESSOA = "confirmada_por_pessoa"


class EtapaAuditoria(StrEnum):
    RECONCILIACAO = "reconciliacao"
    VALIDACAO = "validacao"
    VERIFICACAO_EVIDENCIA = "verificacao_evidencia"
    REVISAO = "revisao"


class SituacaoCondicao(StrEnum):
    NAO_AVALIADA = "nao_avaliada"
    APLICADA = "aplicada"
    NAO_APLICADA = "nao_aplicada"
    INFORMATIVA = "informativa"


class PapelEvidencia(StrEnum):
    VALOR = "valor"
    CORRECAO = "correcao"
    VIGENCIA = "vigencia"
    CONTEXTO = "contexto"
    CONDICAO = "condicao"


class TipoNota(StrEnum):
    CORRECAO = "correcao"
    PROMOCAO = "promocao"
    DESCONTINUACAO = "descontinuacao"
    VIGENCIA = "vigencia"
    CONDICAO_COMERCIAL = "condicao_comercial"
    LEGENDA = "legenda"
    OBSERVACAO = "observacao"


class TipoPagina(StrEnum):
    TEXTUAL = "textual"
    IMAGEM = "imagem"
    MISTA = "mista"


class StatusPagina(StrEnum):
    PROCESSADA = "processada"
    FALHA = "falha"


class SituacaoPagina(StrEnum):
    COM_ITENS = "com_itens"
    SEM_ITENS = "sem_itens"
    ILEGIVEL = "ilegivel"


class AcaoRevisao(StrEnum):
    APROVAR = "aprovar"
    REJEITAR = "rejeitar"
    EDITAR = "editar"
    REABRIR = "reabrir"


# ------------------------------------------------------- camada 1: saída do modelo
# Todos os campos são obrigatórios e nenhum é anulável: texto vazio ou lista vazia significa
# "não impresso". Assim o schema não usa tipos união nem restrições numéricas, que os
# provedores limitam na saída estruturada. O código converte "" em None.
# `pagina` é a posição no arquivo enviado (a primeira é 1); o código valida e converte para a
# página do documento.


class PaginaDeclarada(_Contrato):
    """Declaração do modelo sobre cada página recebida. Não prova cobertura."""

    pagina: int
    situacao: SituacaoPagina
    observacao: str


class TrechoExtraido(_Contrato):
    pagina: int
    trecho: str = Field(description="Texto copiado literalmente do documento.")
    papel: PapelEvidencia


class PrecoImpresso(_Contrato):
    texto: str = Field(description="Conteúdo da célula exatamente como impresso, sem converter.")
    riscado: bool
    rotulo: str = Field(description="Rótulo impresso que qualifica este valor.")


class ItemExtraido(_Contrato):
    """Uma combinação explícita de produto e variação, como aparece no documento."""

    pagina: int
    codigo: str
    produto: str
    produto_inferido_do_contexto: bool = Field(
        description="True quando o nome não está impresso junto ao item e foi herdado."
    )
    configuracao: str
    medidas_cm: str = Field(description="Dimensões como impressas.")
    acabamento: str
    grade_tecido: str
    precos: tuple[PrecoImpresso, ...] = Field(
        description="Todos os valores impressos para o item; lista vazia se não houver."
    )
    evidencias: tuple[TrechoExtraido, ...]


class NotaExtraida(_Contrato):
    """Nota, condição, correção ou legenda que afeta itens ou o documento."""

    pagina: int
    tipo: TipoNota
    texto: str = Field(description="Texto literal da nota.")
    codigos_referidos: tuple[str, ...]
    atributos_referidos: str = Field(
        description="Variação, grade ou acabamento a que a nota se restringe."
    )
    valor_anterior_texto: str
    valor_novo_texto: str
    datas_texto: tuple[str, ...]


class CabecalhoExtraido(_Contrato):
    fornecedor: str
    tabela_versao: str
    versao_substituida: str
    vigencia_texto: str
    moeda_texto: str


class ExtracaoBloco(_Contrato):
    """Resposta do modelo para o arquivo enviado (documento inteiro ou bloco)."""

    paginas: tuple[PaginaDeclarada, ...]
    cabecalho: CabecalhoExtraido
    itens: tuple[ItemExtraido, ...]
    notas: tuple[NotaExtraida, ...]
    contexto_para_proximo_bloco: str = Field(
        description="Produto ou seção ainda aberta no fim da última página."
    )


# ------------------------------------------------------------- camada 2: domínio


class Evidencia(_Contrato):
    pagina: NumeroPagina
    papel: PapelEvidencia
    trecho: Texto
    verificacao: VerificacaoEvidencia = VerificacaoEvidencia.INDICADA_PELA_IA
    detalhe_verificacao: Texto | None = None

    @property
    def comprovada(self) -> bool:
        return self.verificacao in (
            VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE,
            VerificacaoEvidencia.CONFIRMADA_POR_PESSOA,
        )


class Alerta(_Contrato):
    codigo: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]*$")]
    explicacao: Texto
    severidade: Severidade


class PeriodoVigencia(_Contrato):
    """Intervalo de datas (inclusive) em que um preço vale. `None` = sem limite."""

    inicio: date | None = None
    fim: date | None = None
    tipo_preco: TipoPreco
    preco: Dinheiro | None = None
    regra: Texto | None = None
    justificativa: Texto | None = None
    evidencias: tuple[Evidencia, ...] = ()

    @model_validator(mode="after")
    def _coerente(self) -> Self:
        if self.inicio and self.fim and self.fim < self.inicio:
            raise ValueError("fim de vigência anterior ao início")
        if (self.tipo_preco in TIPOS_COM_VALOR) != (self.preco is not None):
            raise ValueError("preço e tipo_preco incompatíveis no período")
        return self


class EventoRevisao(_Contrato):
    """Decisão humana. Eventos são acrescentados, nunca reescritos."""

    acao: AcaoRevisao
    responsavel: Texto
    data: AwareDatetime
    motivo: Texto
    fonte: Texto | None = None
    antes: dict[str, Any] | None = None
    depois: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _edicao_auditavel(self) -> Self:
        if self.acao is AcaoRevisao.EDITAR and (
            self.antes is None or self.depois is None or self.fonte is None
        ):
            raise ValueError("edição exige antes, depois e fonte")
        return self


class EventoAuditoria(_Contrato):
    """Fato registrado pelo sistema ou por uma pessoa. A trilha só cresce."""

    quando: AwareDatetime
    etapa: EtapaAuditoria
    id_registro: Texto | None = None
    regra: Texto
    campo: Texto | None = None
    valor_anterior: str | None = None
    valor_novo: str | None = None
    estado_anterior: str | None = None
    estado_posterior: str | None = None
    pagina: NumeroPagina | None = None
    evidencia: str | None = None
    responsavel: Texto = "sistema"
    justificativa: str | None = None


def _normalizar(valor: str | None) -> str:
    return " ".join(valor.split()).casefold() if valor else ""


class ValorImpresso(_Contrato):
    """Valor como impresso no documento, antes de qualquer conversão."""

    texto: str
    riscado: bool = False
    rotulo: Texto | None = None


# Alertas de preço suspeito. Enquanto não houver a fonte que o resolve (confirmação do
# fornecedor, documento), o registro não pode ser aprovado nem publicado, seja qual for a
# severidade atribuída ao alerta. Não é lista de produtos: são códigos de regra.
CODIGOS_QUE_EXIGEM_CONFIRMACAO = frozenset(
    {"PRECO_ATIPICO", "PRECO_ATIPICO_POUCA_REFERENCIA", "PROMOCAO_NAO_MENOR"}
)


class MarcaDeNota(_Contrato):
    """Marca de nota comercial (*, †, ¹...) impressa colada a um atributo da variação.

    O atributo normalizado do registro não contém a marca; o texto impresso original fica
    aqui. `id_condicao` liga a marca à nota que a explica, só quando há uma única nota da
    mesma página que começa por essa marca; senão fica vazio (a ligação não é adivinhada).
    """

    atributo: Texto
    texto_impresso: Texto
    marca: Texto
    id_condicao: Texto | None = None


class TipoDeAtributo(StrEnum):
    """Tipo semântico de um atributo de variação. `indefinido`: o documento não permite saber."""

    ACABAMENTO = "acabamento"
    TECIDO = "tecido"
    COR = "cor"
    DIMENSAO = "dimensao"
    CONFIGURACAO = "configuracao"
    OUTRO = "outro"
    INDEFINIDO = "indefinido"


class ClassificacaoAtributo(_Contrato):
    """Como o tipo de um atributo da variação foi determinado (ou por que não foi).

    `campo` e `valor` são o que a extração entregou; nada é movido de campo. `ambigua`
    significa que o documento não informa o tipo (ou o contradiz) e que uma pessoa deve
    confirmar a classificação. `base` diz de onde veio a conclusão.
    """

    campo: Texto
    valor: Texto
    tipo: TipoDeAtributo
    base: Texto
    ambigua: bool = False
    observacao: Texto | None = None


class RegistroPreco(_Contrato):
    """Uma combinação explícita de código e variação (linha da aba Precos).

    Vigências (cinco coisas diferentes, nenhuma substitui a outra):
    - `vigencia_da_tabela_*`: validade do documento inteiro (cabeçalho ou nota de vigência).
    - `vigencia_da_promocao_*`: período da promoção aplicada, se houve.
    - `data_de_descontinuacao`: data que a nota de descontinuação informa; o último dia de
      venda da variação fica em `vigencia_da_variacao_fim`.
    Os três primeiros campos abaixo continuam como na v2:
    - `vigencia_inicio`/`vigencia_fim`: intervalo coberto pelos `periodos` (do começo do
      primeiro ao fim do último). É o campo original da M4.
    - `vigencia_do_preco_*`: período em que o `preco` em vigor na data de referência vale
      (promoção, preço regular, correção), sem o efeito de a variação sair de linha.
    - `vigencia_da_variacao_*`: período em que a variação pode ser pedida (início da tabela;
      fim só quando uma nota de descontinuação o informa).
    """

    id_registro: Texto
    arquivo_id: Sha256
    fornecedor: Texto | None = None
    tabela_versao: Texto | None = None
    codigo: Texto | None = None
    produto: Texto
    configuracao: Texto | None = None
    medidas_cm: Texto | None = None
    variacao: str
    acabamento: Texto | None = None
    grade_tecido: Texto | None = None
    valores_impressos: tuple[ValorImpresso, ...] = ()
    preco_original: Dinheiro | None = None
    preco: Dinheiro | None = None
    moeda: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None
    tipo_preco: TipoPreco
    origem_preco: OrigemPreco | None = None
    vigencia_inicio: date | None = None
    vigencia_fim: date | None = None
    vigencia_do_preco_inicio: date | None = None
    vigencia_do_preco_fim: date | None = None
    vigencia_da_variacao_inicio: date | None = None
    vigencia_da_variacao_fim: date | None = None
    vigencia_da_tabela_inicio: date | None = None
    vigencia_da_tabela_fim: date | None = None
    vigencia_da_promocao_inicio: date | None = None
    vigencia_da_promocao_fim: date | None = None
    data_de_descontinuacao: date | None = None
    classificacao_da_variacao: tuple[ClassificacaoAtributo, ...] = ()
    marcas_de_nota: tuple[MarcaDeNota, ...] = ()
    periodos: tuple[PeriodoVigencia, ...] = ()
    status_validacao: StatusValidacao = StatusValidacao.PENDENTE
    motivo_alerta: tuple[Alerta, ...] = ()
    pagina_origem: Annotated[tuple[NumeroPagina, ...], Field(min_length=1)]
    evidencias: tuple[Evidencia, ...] = ()
    revisao: tuple[EventoRevisao, ...] = ()

    @property
    def tem_alerta_critico(self) -> bool:
        return any(a.severidade is Severidade.CRITICA for a in self.motivo_alerta)

    @property
    def alertas_que_exigem_fonte(self) -> tuple[Alerta, ...]:
        """Alertas críticos e alertas de preço suspeito: só se aprova com a fonte que resolve."""
        return tuple(
            a for a in self.motivo_alerta
            if a.severidade is Severidade.CRITICA or a.codigo in CODIGOS_QUE_EXIGEM_CONFIRMACAO
        )  # fmt: skip

    @property
    def exige_fonte_para_aprovar(self) -> bool:
        return bool(self.alertas_que_exigem_fonte)

    @property
    def chave_logica(self) -> tuple[str, ...]:
        """fornecedor + versão + código (ou produto, se não houver código) + variação."""
        return tuple(
            _normalizar(parte)
            for parte in (
                self.fornecedor,
                self.tabela_versao,
                self.codigo or self.produto,
                self.configuracao,
                self.medidas_cm,
                self.acabamento,
                self.grade_tecido,
                self.variacao,
            )
        )

    @model_validator(mode="after")
    def _invariantes(self) -> Self:
        if self.tipo_preco in TIPOS_COM_VALOR:
            if self.preco is None or self.origem_preco is None:
                raise ValueError("preço regular ou promocional exige preco e origem_preco")
        elif self.preco is not None or self.origem_preco is not None:
            raise ValueError(f"tipo_preco '{self.tipo_preco}' não admite preco nem origem_preco")

        if self.origem_preco is OrigemPreco.EDITADO_POR_PESSOA and not any(
            e.acao is AcaoRevisao.EDITAR for e in self.revisao
        ):
            raise ValueError("preço editado por pessoa exige evento de revisão 'editar'")

        if self.origem_preco is OrigemPreco.CORRIGIDO_DOCUMENTALMENTE:
            if self.preco_original is None or self.preco_original == self.preco:
                raise ValueError("correção exige preco_original diferente de preco")
            if not any(e.papel is PapelEvidencia.CORRECAO for e in self.evidencias):
                raise ValueError("correção exige evidência da correção")

        if self.vigencia_inicio and self.vigencia_fim and self.vigencia_fim < self.vigencia_inicio:
            raise ValueError("fim de vigência anterior ao início")
        for nome in ("vigencia_do_preco", "vigencia_da_variacao", "vigencia_da_tabela", "vigencia_da_promocao"):
            ini, fim = getattr(self, f"{nome}_inicio"), getattr(self, f"{nome}_fim")
            if ini and fim and fim < ini:
                raise ValueError(f"fim de {nome.replace('_', ' ')} anterior ao início")

        if any(e.pagina not in self.pagina_origem for e in self.evidencias):
            raise ValueError("evidência aponta para página fora de pagina_origem")

        self._validar_status()
        return self

    def _validar_status(self) -> None:
        status = self.status_validacao
        if status in (StatusValidacao.CONSISTENTE, StatusValidacao.APROVADO):
            if not self.evidencias:
                raise ValueError(f"registro '{status}' exige evidência")
        if status is StatusValidacao.CONSISTENTE and not any(
            e.papel is PapelEvidencia.VALOR
            and e.verificacao is VerificacaoEvidencia.VERIFICADA_AUTOMATICAMENTE
            for e in self.evidencias
        ):
            raise ValueError(
                "registro 'consistente' exige evidência de valor verificada automaticamente"
            )
        if status is StatusValidacao.APROVADO and not any(
            e.papel is PapelEvidencia.VALOR and e.comprovada for e in self.evidencias
        ):
            raise ValueError("registro 'aprovado' exige evidência de valor verificada ou confirmada")
        if status is StatusValidacao.CONSISTENTE and self.tem_alerta_critico:
            raise ValueError("registro com alerta crítico não pode ser 'consistente'")

        decisao = {
            StatusValidacao.APROVADO: AcaoRevisao.APROVAR,
            StatusValidacao.REJEITADO: AcaoRevisao.REJEITAR,
        }.get(status)
        if decisao is None:
            return
        if not self.revisao or self.revisao[-1].acao is not decisao:
            raise ValueError(f"status '{status}' exige evento de revisão '{decisao}' por último")
        if status is StatusValidacao.APROVADO and self.exige_fonte_para_aprovar:
            if self.revisao[-1].fonte is None:
                raise ValueError(
                    "aprovar registro com alerta crítico ou de preço suspeito exige a fonte da decisão"
                )


# ------------------------------------------------------------- documento e lote


class DocumentoMeta(_Contrato):
    arquivo_id: Sha256
    nome_arquivo: Texto
    total_paginas: NumeroPagina
    fornecedor: Texto | None = None
    tabela_versao: Texto | None = None
    versao_substituida: Texto | None = None
    vigencia_inicio: date | None = None
    vigencia_fim: date | None = None

    @model_validator(mode="after")
    def _vigencia_coerente(self) -> Self:
        if self.vigencia_inicio and self.vigencia_fim and self.vigencia_fim < self.vigencia_inicio:
            raise ValueError("fim da vigência da tabela anterior ao início")
        return self


class CondicaoComercial(_Contrato):
    """Nota do documento. Os campos tipados são o que o motor comercial consome."""

    id_condicao: Texto | None = None
    tipo: Texto
    texto_original: Texto
    parametros: dict[str, str] = Field(default_factory=dict)
    paginas: Annotated[tuple[NumeroPagina, ...], Field(min_length=1)]
    codigos_referidos: tuple[Texto, ...] = ()
    atributos_referidos: Texto | None = None
    valor_anterior_texto: Texto | None = None
    valor_novo_texto: Texto | None = None
    datas: tuple[date, ...] = ()
    situacao: SituacaoCondicao = SituacaoCondicao.NAO_AVALIADA
    registros_afetados: tuple[Texto, ...] = ()
    motivo_situacao: Texto | None = None


class ResultadoPagina(_Contrato):
    pagina: NumeroPagina
    tipo: TipoPagina
    status: StatusPagina
    erro: Texto | None = None

    @model_validator(mode="after")
    def _falha_explicada(self) -> Self:
        if (self.status is StatusPagina.FALHA) != (self.erro is not None):
            raise ValueError("'erro' deve ser informado se, e somente se, a página falhou")
        return self


class ResumoExecucao(_Contrato):
    """Métricas medidas. `None` significa 'não medido', nunca zero."""

    iniciada_em: AwareDatetime
    provedor: Texto
    modelo: Texto
    estrategia: Texto | None = None
    duracao_s: float | None = None
    chamadas: int | None = None
    tokens_entrada: int | None = None
    tokens_saida: int | None = None
    custo_usd: Decimal | None = None


class AprovacaoLote(_Contrato):
    responsavel: Texto
    data: AwareDatetime
    observacao: Texto | None = None


class Lote(_Contrato):
    documento: DocumentoMeta
    data_referencia: date
    registros: tuple[RegistroPreco, ...] = ()
    condicoes: tuple[CondicaoComercial, ...] = ()
    paginas: tuple[ResultadoPagina, ...] = ()
    execucao: ResumoExecucao | None = None
    aprovacao: AprovacaoLote | None = None
    alertas_documento: tuple[Alerta, ...] = ()
    auditoria: tuple[EventoAuditoria, ...] = ()

    def registro(self, id_registro: str) -> RegistroPreco:
        for r in self.registros:
            if r.id_registro == id_registro:
                return r
        raise KeyError(id_registro)

    @property
    def completo(self) -> bool:
        """Todas as páginas do documento foram processadas com sucesso."""
        processadas = {p.pagina for p in self.paginas if p.status is StatusPagina.PROCESSADA}
        return processadas == set(range(1, self.documento.total_paginas + 1))

    @property
    def pendencias_criticas(self) -> tuple[RegistroPreco, ...]:
        return tuple(
            r
            for r in self.registros
            if r.status_validacao is StatusValidacao.PENDENTE and r.tem_alerta_critico
        )

    @model_validator(mode="after")
    def _invariantes(self) -> Self:
        total = self.documento.total_paginas
        numeros = [p.pagina for p in self.paginas]
        if len(numeros) != len(set(numeros)) or any(n > total for n in numeros):
            raise ValueError("relatório de páginas repetido ou fora do documento")
        ids = [r.id_registro for r in self.registros]
        if len(ids) != len(set(ids)):
            raise ValueError("id_registro repetido")
        for registro in self.registros:
            if registro.arquivo_id != self.documento.arquivo_id:
                raise ValueError("registro pertence a outro arquivo")
            if any(n > total for n in registro.pagina_origem):
                raise ValueError("registro aponta para página inexistente")
        if self.aprovacao is not None:
            if not self.completo or self.pendencias_criticas:
                raise ValueError("lote incompleto ou com pendências críticas não pode ser aprovado")
            if any(
                r.status_validacao not in (StatusValidacao.APROVADO, StatusValidacao.REJEITADO)
                for r in self.registros
            ):
                raise ValueError("lote só é aprovado quando todo registro tem decisão humana")
        return self
