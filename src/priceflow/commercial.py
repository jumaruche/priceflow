"""Regras comerciais genéricas: correções documentais, promoções, vigências e descontinuação.

Entrada: o `Lote` da conversão (`reconciliation.reconciliar`). Saída: o mesmo lote com preços,
períodos de vigência, alertas, condições avaliadas e trilha de auditoria. Nada aqui conhece
produto, código ou valor de um fornecedor: as regras só comparam o que a nota diz com o que
está impresso nos registros.

Precedência, da mais forte para a mais fraca:
1. correção expressamente documentada em nota (aplicada só se identifica UM registro e o
   valor impresso confere com o "valor anterior" da nota);
2. promoção dentro do seu período documentado;
3. valor impresso.

Vigências (v3). Cinco conceitos distintos, nenhum substitui o outro:
- vigência da TABELA: validade do documento (cabeçalho; nota de vigência só completa/confirma);
- vigência da PROMOÇÃO: período documentado da promoção aplicada;
- vigência do PREÇO: período do preço em vigor (regular, promocional ou corrigido);
- vigência da VARIAÇÃO: da data da tabela até o último dia de venda (descontinuação);
- DATA DE DESCONTINUAÇÃO: a data que a nota informa (o último dia de venda é derivado dela).
`PRECEDENCIA_DE_VIGENCIA` registra a ordem em que limitam o preço. Um preço só é publicável
quando TODAS as condições aplicáveis valem na data (`impedimentos_de_vigencia`).

Princípio: o que a nota não permite aplicar sem adivinhar NÃO é aplicado. O registro mantém o
valor impresso, ganha alerta e fica para a revisão humana. Valores originais ficam preservados
(`preco_original`, `valores_impressos`) e cada alteração gera evento de auditoria.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from priceflow.normalization import extrair_periodo_de_vigencia, interpretar_preco
from priceflow.schemas import (
    Alerta,
    CondicaoComercial,
    EtapaAuditoria,
    Evidencia,
    EventoAuditoria,
    Lote,
    OrigemPreco,
    PapelEvidencia,
    PeriodoVigencia,
    RegistroPreco,
    Severidade,
    SituacaoCondicao,
    TipoPreco,
    TIPOS_COM_VALOR,
)
from priceflow.trilha import (
    agora,
    alerta,
    evento,
    eventos_de_alertas,
    normalizar,
    tokens,
    trocar_alertas,
)

_ETAPA = EtapaAuditoria.RECONCILIACAO
_UM_DIA = timedelta(days=1)
_TRECHO_MAX = 600

# Alertas cuja existência depende de decisões desta etapa.
CODIGOS_COMERCIAIS = frozenset({
    "PRECO_CORRIGIDO", "CORRECAO_AMBIGUA", "CORRECAO_DIVERGE_DO_IMPRESSO",
    "CORRECAO_CONFLITANTE", "CORRECAO_NAO_APLICADA", "PROMOCAO_APLICADA",
    "PROMOCAO_SEM_PERIODO", "PROMOCAO_NAO_APLICADA", "PROMOCAO_DIVERGE_DO_IMPRESSO",
    "PROMOCAO_MULTIPLOS_REGISTROS", "PROMOCAO_CONFLITANTE", "PROMOCAO_SEM_PRECO_POSTERIOR",
    "PROMOCAO_E_CORRECAO_CONFLITANTES", "DESCONTINUACAO_PROGRAMADA",
    "DESCONTINUACAO_CONFLITANTE", "DESCONTINUACAO_DATA_AMBIGUA", "ALTERACAO_DATADA_NAO_APLICADA",
    "VALOR_RISCADO_EXPLICADO", "PRODUTO_DIVERGENTE_ENTRE_PAGINAS", "HERANCA_DE_PRODUTO_SUSPEITA",
})  # fmt: skip
PRECEDENCIA_DE_VIGENCIA = (
    "1. Tabela: nenhum preço vale antes do início nem depois do fim da vigência da tabela.",
    "2. Variação: nenhum preço vale depois do último dia de venda da variação (descontinuação).",
    "3. Promoção: dentro dos limites 1 e 2, o preço promocional vale só no período documentado "
    "da promoção; fora dele vale o preço regular, se a nota o informa.",
    "4. Preço: o período resultante (campo `periodos`) é o que decide o preço publicável na data. "
    "Fim da tabela e fim da variação encurtam o último período; nunca o estendem.",
    "5. Sem data documentada não há limite inventado: a ausência fica como ausência (null).",
)
_PALAVRAS_GENERICAS = frozenset(
    {"de", "da", "do", "e", "para", "com", "grade", "tecido", "revestimento", "acabamento",
     "configuracao", "modelo", "versao"}
)  # fmt: skip


class ErroRegrasComerciais(Exception):
    """O lote não está no estado esperado para aplicar as regras."""


@dataclass
class _Promocao:
    condicao: CondicaoComercial
    inicio: date | None
    fim: date | None
    preco_promocional: Decimal
    preco_regular: Decimal | None


@dataclass
class _Trab:
    """Estado de um registro enquanto as regras são aplicadas."""

    r: RegistroPreco
    alertas: list[Alerta]
    evidencias: list[Evidencia]
    paginas: set[int]
    preco: Decimal | None
    tipo: TipoPreco
    original: Decimal | None
    origem: OrigemPreco | None
    promocao: _Promocao | None = None
    fim_descontinuacao: date | None = None
    data_descontinuacao: date | None = None
    eventos: list[EventoAuditoria] = field(default_factory=list)


def _valor(texto: str | None) -> Decimal | None:
    if not texto:
        return None
    tipo, valor, reconhecido = interpretar_preco(texto)
    return valor if reconhecido and tipo is TipoPreco.REGULAR else None


def _riscados(r: RegistroPreco) -> set[Decimal]:
    return {v for x in r.valores_impressos if x.riscado if (v := _valor(x.texto)) is not None}


def _trecho(texto: str) -> str:
    return texto.strip()[:_TRECHO_MAX]


def _cue(texto: str) -> str:
    t = f" {normalizar(texto)} "
    if any(f" {k} " in t for k in ("a partir de", "a partir do", "desde")):
        return "a_partir"
    if any(f" {k} " in t for k in ("apos", "depois de")):
        return "apos"
    if " ate " in t:
        return "ate"
    return "nenhum"


def _periodo_da_nota(c: CondicaoComercial) -> tuple[date | None, date | None] | None:
    """(início, fim) inclusivos que a nota documenta, ou None se não der para saber."""
    if not c.datas:
        return None
    if len(c.datas) >= 2:
        return min(c.datas), max(c.datas)
    dia, cue = c.datas[0], _cue(c.texto_original)
    if cue == "a_partir":
        return dia, None
    if cue == "apos":
        return dia + _UM_DIA, None
    if cue == "ate":
        return None, dia
    return None


def _atributos(r: RegistroPreco) -> frozenset[str]:
    return tokens(" ".join(filter(None, (
        r.configuracao, r.medidas_cm, r.acabamento, r.grade_tecido, r.variacao, r.produto
    ))))  # fmt: skip


def _candidatos(c: CondicaoComercial, registros: list[RegistroPreco]) -> list[RegistroPreco]:
    codigos = {normalizar(x) for x in c.codigos_referidos}
    achados = [r for r in registros if r.codigo and normalizar(r.codigo) in codigos]
    exigidos = tokens(c.atributos_referidos) - _PALAVRAS_GENERICAS
    if exigidos:
        achados = [r for r in achados if exigidos <= _atributos(r)]
    return achados


class _Motor:
    def __init__(self, lote: Lote, quando: datetime) -> None:
        self.lote, self.quando = lote, quando
        self.t: dict[str, _Trab] = {}
        self.situacao: dict[str, tuple[SituacaoCondicao, list[str], str]] = {}
        self.alertas_doc: list[Alerta] = list(lote.alertas_documento)
        self.eventos_doc: list[EventoAuditoria] = []
        self.vigencia_inicio = lote.documento.vigencia_inicio
        self.vigencia_fim = lote.documento.vigencia_fim
        for r in lote.registros:
            self.t[r.id_registro] = _Trab(
                r=r,
                alertas=list(trocar_alertas(r.motivo_alerta, CODIGOS_COMERCIAIS, [])),
                evidencias=list(r.evidencias),
                paginas=set(r.pagina_origem),
                preco=r.preco,
                tipo=r.tipo_preco,
                original=r.preco_original,
                origem=r.origem_preco,
            )

    # ----------------------------------------------------------------- utilidades

    def _alertar(self, r: RegistroPreco, codigo: str, texto: str, sev: Severidade) -> None:
        self.t[r.id_registro].alertas.append(alerta(codigo, texto, sev))

    def _decidir(
        self, c: CondicaoComercial, sit: SituacaoCondicao, afetados: list[RegistroPreco], motivo: str
    ) -> None:
        self.situacao[c.id_condicao or ""] = (sit, [r.id_registro for r in afetados], motivo)
        if sit is SituacaoCondicao.NAO_APLICADA:
            self.eventos_doc.append(
                evento(
                    _ETAPA, f"CONDICAO_NAO_APLICADA_{c.tipo.upper()}", self.quando,
                    campo="condicao", valor_anterior=c.id_condicao, pagina=c.paginas[0],
                    evidencia=_trecho(c.texto_original), justificativa=motivo,
                )  # fmt: skip
            )

    def _sem_alvo(self, c: CondicaoComercial, cands: list[RegistroPreco]) -> bool:
        """Trata nota sem código ou sem registro correspondente. True se tratou."""
        if not c.codigos_referidos:
            self.alertas_doc.append(alerta(
                "NOTA_SEM_CODIGO",
                f"nota de {c.tipo} (p{c.paginas[0]}) não cita código: não foi associada a "
                "nenhum registro",
                Severidade.ATENCAO,
            ))  # fmt: skip
            self._decidir(c, SituacaoCondicao.NAO_APLICADA, [], "a nota não cita código")
            return True
        if not cands:
            self.alertas_doc.append(alerta(
                "NOTA_SEM_REGISTRO_CORRESPONDENTE",
                f"nota de {c.tipo} (p{c.paginas[0]}) cita {', '.join(c.codigos_referidos)}"
                + (f" ({c.atributos_referidos})" if c.atributos_referidos else "")
                + ", mas nenhum registro corresponde",
                Severidade.ATENCAO,
            ))  # fmt: skip
            self._decidir(c, SituacaoCondicao.NAO_APLICADA, [], "nenhum registro corresponde")
            return True
        return False

    def _condicoes(self, tipo: str, *, datadas: bool | None = None) -> list[CondicaoComercial]:
        return [
            c for c in self.lote.condicoes
            if c.tipo == tipo and (datadas is None or bool(c.datas) == datadas)
        ]  # fmt: skip

    # ---------------------------------------------------------------- correções

    def correcoes(self) -> None:
        registros = list(self.lote.registros)
        candidatas: dict[str, list[tuple[CondicaoComercial, Decimal]]] = defaultdict(list)
        for c in self._condicoes("correcao", datadas=False):
            cands = _candidatos(c, registros)
            if self._sem_alvo(c, cands):
                continue
            novo, antigo = _valor(c.valor_novo_texto), _valor(c.valor_anterior_texto)
            if novo is None or antigo is None:
                for r in cands:
                    self._alertar(r, "CORRECAO_NAO_APLICADA",
                        f"nota de correção (p{c.paginas[0]}) sem valor anterior ou novo "
                        "reconhecível: não aplicada", Severidade.ATENCAO)  # fmt: skip
                self._decidir(c, SituacaoCondicao.NAO_APLICADA, cands, "valores da nota não reconhecidos")
                continue
            iguais = [r for r in cands if self.t[r.id_registro].preco == antigo]
            if not iguais:
                for r in cands:
                    self._alertar(r, "CORRECAO_DIVERGE_DO_IMPRESSO",
                        f"a nota (p{c.paginas[0]}) diz que o valor impresso é {antigo}, mas o "
                        f"impresso é {self.t[r.id_registro].preco}: correção NÃO aplicada",
                        Severidade.CRITICA)  # fmt: skip
                self._decidir(c, SituacaoCondicao.NAO_APLICADA, cands, "valor anterior não confere")
                continue
            if len(iguais) > 1:
                for r in iguais:
                    self._alertar(r, "CORRECAO_AMBIGUA",
                        f"a nota (p{c.paginas[0]}) poderia se aplicar a {len(iguais)} registros: "
                        "correção NÃO aplicada", Severidade.CRITICA)  # fmt: skip
                self._decidir(c, SituacaoCondicao.NAO_APLICADA, iguais, "mais de um registro compatível")
                continue
            if novo == antigo:
                self._decidir(c, SituacaoCondicao.INFORMATIVA, iguais, "valor novo igual ao impresso")
                continue
            candidatas[iguais[0].id_registro].append((c, novo))

        for id_registro, lista in candidatas.items():
            r = self.lote.registro(id_registro)
            if len(lista) > 1:
                self._alertar(r, "CORRECAO_CONFLITANTE",
                    f"{len(lista)} notas corrigem este registro: nenhuma foi aplicada",
                    Severidade.CRITICA)  # fmt: skip
                for c, _ in lista:
                    self._decidir(c, SituacaoCondicao.NAO_APLICADA, [r], "correções conflitantes")
                continue
            c, novo = lista[0]
            t = self.t[id_registro]
            anterior = t.preco
            t.preco, t.origem, t.original = novo, OrigemPreco.CORRIGIDO_DOCUMENTALMENTE, anterior
            t.evidencias.append(
                Evidencia(pagina=c.paginas[0], papel=PapelEvidencia.CORRECAO, trecho=_trecho(c.texto_original))
            )
            t.paginas.add(c.paginas[0])
            self._alertar(r, "PRECO_CORRIGIDO",
                f"valor impresso {anterior} substituído por {novo} conforme nota da página "
                f"{c.paginas[0]}; correção exige aprovação humana", Severidade.ATENCAO)  # fmt: skip
            t.eventos.append(
                evento(
                    _ETAPA, "CORRECAO_DOCUMENTAL", self.quando, id_registro=id_registro,
                    campo="preco", valor_anterior=str(anterior), valor_novo=str(novo),
                    pagina=c.paginas[0], evidencia=_trecho(c.texto_original),
                    justificativa=f"nota {c.id_condicao}: código, atributos e valor anterior conferem",
                )  # fmt: skip
            )
            self._decidir(c, SituacaoCondicao.APLICADA, [r], "identifica um único registro e o valor anterior confere")

    # ---------------------------------------------------------------- promoções

    def promocoes(self) -> None:
        registros = list(self.lote.registros)
        achadas: dict[str, list[_Promocao]] = defaultdict(list)
        for c in self._condicoes("promocao"):
            cands = _candidatos(c, registros)
            if self._sem_alvo(c, cands):
                continue
            periodo = _periodo_da_nota(c)
            novo, regular = _valor(c.valor_novo_texto), _valor(c.valor_anterior_texto)
            if periodo is None:
                for r in cands:
                    self._alertar(r, "PROMOCAO_SEM_PERIODO",
                        f"promoção (p{c.paginas[0]}) sem período documentado reconhecível: o "
                        "preço impresso foi mantido", Severidade.ATENCAO)  # fmt: skip
                self._decidir(c, SituacaoCondicao.NAO_APLICADA, cands, "período não documentado")
                continue
            if novo is None:
                for r in cands:
                    self._alertar(r, "PROMOCAO_NAO_APLICADA",
                        f"promoção (p{c.paginas[0]}) sem valor promocional reconhecível",
                        Severidade.ATENCAO)  # fmt: skip
                self._decidir(c, SituacaoCondicao.NAO_APLICADA, cands, "valor promocional não reconhecido")
                continue
            alvo = []
            for r in cands:
                t = self.t[r.id_registro]
                if t.origem is OrigemPreco.CORRIGIDO_DOCUMENTALMENTE:
                    self._alertar(r, "PROMOCAO_E_CORRECAO_CONFLITANTES",
                        "o registro tem correção e promoção documentadas: a promoção não foi "
                        "aplicada", Severidade.CRITICA)  # fmt: skip
                elif t.preco != novo or t.tipo not in TIPOS_COM_VALOR:
                    self._alertar(r, "PROMOCAO_DIVERGE_DO_IMPRESSO",
                        f"a nota (p{c.paginas[0]}) informa promoção a {novo}, mas o valor "
                        f"impresso vigente é {t.preco}: promoção NÃO aplicada", Severidade.CRITICA)  # fmt: skip
                elif regular is not None and (riscados := _riscados(r)) and regular not in riscados:
                    self._alertar(r, "PROMOCAO_DIVERGE_DO_IMPRESSO",
                        f"o valor regular da nota ({regular}) não confere com o valor riscado "
                        "impresso: promoção NÃO aplicada", Severidade.CRITICA)  # fmt: skip
                else:
                    alvo.append(r)
            if len(alvo) > 1:
                # v3: sem identificar UMA variação (produto, variação, valor e período) não se aplica
                for r in alvo:
                    self._alertar(r, "PROMOCAO_MULTIPLOS_REGISTROS",
                        f"a promoção da p{c.paginas[0]} serviria a {len(alvo)} registros pelo código "
                        "e valor, e a nota não identifica a variação: promoção NÃO aplicada",
                        Severidade.CRITICA)  # fmt: skip
                self._decidir(c, SituacaoCondicao.NAO_APLICADA, alvo, "a nota não identifica uma única variação")
                continue
            for r in alvo:
                achadas[r.id_registro].append(_Promocao(c, periodo[0], periodo[1], novo, regular))
            self._decidir(
                c,
                SituacaoCondicao.APLICADA if alvo else SituacaoCondicao.NAO_APLICADA,
                alvo or cands,
                "valor promocional confere com o impresso e o período está documentado"
                if alvo else "valor promocional não confere com o impresso",
            )  # fmt: skip
        for id_registro, lista in achadas.items():
            r = self.lote.registro(id_registro)
            if len(lista) > 1:
                self._alertar(r, "PROMOCAO_CONFLITANTE",
                    "mais de uma promoção documentada para o registro: nenhuma aplicada",
                    Severidade.CRITICA)  # fmt: skip
                for p in lista:
                    self._decidir(p.condicao, SituacaoCondicao.NAO_APLICADA, [r], "promoções conflitantes")
                continue
            self._aplicar_promocao(r, lista[0])

    def _aplicar_promocao(self, r: RegistroPreco, p: _Promocao) -> None:
        t, c = self.t[r.id_registro], p.condicao
        t.promocao = p
        t.tipo = TipoPreco.PROMOCIONAL
        t.alertas = [a for a in t.alertas if a.codigo != "VALOR_RISCADO"]
        if _riscados(r):
            t.alertas.append(alerta("VALOR_RISCADO_EXPLICADO",
                f"valor riscado impresso corresponde ao preço regular da promoção (p{c.paginas[0]})",
                Severidade.INFORMATIVO))  # fmt: skip
        t.alertas.append(alerta("PROMOCAO_APLICADA",
            f"promoção a {p.preco_promocional} "
            f"{_descrever(p.inicio, p.fim)} (nota da p{c.paginas[0]})", Severidade.INFORMATIVO))  # fmt: skip
        if p.fim is not None and p.preco_regular is None:
            t.alertas.append(alerta("PROMOCAO_SEM_PRECO_POSTERIOR",
                "a nota não informa o preço regular após a promoção: o período seguinte ficou "
                "sem preço", Severidade.ATENCAO))  # fmt: skip
        t.evidencias.append(
            Evidencia(pagina=c.paginas[0], papel=PapelEvidencia.VIGENCIA, trecho=_trecho(c.texto_original))
        )
        t.paginas.add(c.paginas[0])
        t.eventos.append(
            evento(
                _ETAPA, "PROMOCAO_NO_PERIODO", self.quando, id_registro=r.id_registro,
                campo="periodos", valor_novo=f"promoção a {p.preco_promocional} {_descrever(p.inicio, p.fim)}",
                pagina=c.paginas[0], evidencia=_trecho(c.texto_original),
                justificativa=f"nota {c.id_condicao}: valor promocional confere com o impresso",
            )  # fmt: skip
        )

    # ------------------------------------------------- alterações datadas (corrobora)

    def alteracoes_datadas(self) -> None:
        registros = list(self.lote.registros)
        for c in self._condicoes("correcao", datadas=True):
            cands = _candidatos(c, registros)
            if self._sem_alvo(c, cands):
                continue
            novo = _valor(c.valor_novo_texto)
            retornos = [
                r for r in cands
                if (p := self.t[r.id_registro].promocao) is not None
                and novo is not None and p.preco_regular == novo and p.fim is not None
                and any(d in (p.fim, p.fim + _UM_DIA) for d in c.datas)
            ]  # fmt: skip
            if retornos:
                self._decidir(
                    c, SituacaoCondicao.APLICADA, retornos,
                    "confirma o retorno ao preço regular ao fim da promoção; nenhum preço alterado",
                )  # fmt: skip
                continue
            for r in cands:
                self._alertar(r, "ALTERACAO_DATADA_NAO_APLICADA",
                    f"nota datada de correção (p{c.paginas[0]}) sem promoção correspondente: "
                    "não aplicada, para não inventar um reajuste", Severidade.ATENCAO)  # fmt: skip
            self._decidir(c, SituacaoCondicao.NAO_APLICADA, cands, "alteração datada sem regra segura de aplicação")

    # ------------------------------------------------------------ descontinuação

    def descontinuacoes(self) -> None:
        registros = list(self.lote.registros)
        achadas: dict[str, list[tuple[CondicaoComercial, date]]] = defaultdict(list)
        for c in self._condicoes("descontinuacao"):
            cands = _candidatos(c, registros)
            if self._sem_alvo(c, cands):
                continue
            if not c.datas:
                for r in cands:
                    self._alertar(r, "DESCONTINUACAO_DATA_AMBIGUA",
                        f"descontinuação (p{c.paginas[0]}) sem data reconhecível: não aplicada",
                        Severidade.ATENCAO)  # fmt: skip
                self._decidir(c, SituacaoCondicao.NAO_APLICADA, cands, "sem data")
                continue
            cue = _cue(c.texto_original)
            ultimo = max(c.datas)
            fim = ultimo - _UM_DIA if cue == "a_partir" and len(c.datas) == 1 else ultimo
            if cue == "nenhum":
                for r in cands:
                    self._alertar(r, "DESCONTINUACAO_DATA_AMBIGUA",
                        f"a nota (p{c.paginas[0]}) não diz se {ultimo:%d/%m/%Y} é o último dia: "
                        "considerado inclusivo; confirme", Severidade.ATENCAO)  # fmt: skip
            for r in cands:
                achadas[r.id_registro].append((c, fim))
            self._decidir(c, SituacaoCondicao.APLICADA, cands, f"fim de vigência em {fim:%d/%m/%Y}")
        for id_registro, lista in achadas.items():
            r, t = self.lote.registro(id_registro), self.t[id_registro]
            if len({fim for _, fim in lista}) > 1:
                self._alertar(r, "DESCONTINUACAO_CONFLITANTE",
                    "notas de descontinuação com datas diferentes: nenhuma aplicada",
                    Severidade.CRITICA)  # fmt: skip
                for c, _ in lista:
                    self._decidir(c, SituacaoCondicao.NAO_APLICADA, [r], "datas conflitantes")
                continue
            c, fim = lista[0]
            t.fim_descontinuacao = fim
            t.data_descontinuacao = max(c.datas)
            t.alertas.append(alerta("DESCONTINUACAO_PROGRAMADA",
                f"sai de linha: último dia de vigência {fim:%d/%m/%Y} (nota da p{c.paginas[0]})",
                Severidade.INFORMATIVO))  # fmt: skip
            t.evidencias.append(
                Evidencia(pagina=c.paginas[0], papel=PapelEvidencia.VIGENCIA, trecho=_trecho(c.texto_original))
            )
            t.paginas.add(c.paginas[0])
            t.eventos.append(
                evento(
                    _ETAPA, "DESCONTINUACAO_PROGRAMADA", self.quando, id_registro=id_registro,
                    campo="vigencia_fim", valor_anterior=None, valor_novo=fim.isoformat(),
                    pagina=c.paginas[0], evidencia=_trecho(c.texto_original),
                    justificativa=f"nota {c.id_condicao}",
                )  # fmt: skip
            )

    # ------------------------------------------------------------ outras notas

    def vigencia_do_documento(self) -> None:
        for c in self._condicoes("vigencia"):
            if not c.datas:
                self._decidir(c, SituacaoCondicao.INFORMATIVA, [], "sem data reconhecível")
                continue
            periodo = extrair_periodo_de_vigencia(c.texto_original)
            if periodo.fim is not None:
                if self.vigencia_fim is None:
                    self.vigencia_fim = periodo.fim
                    self.eventos_doc.append(evento(
                        _ETAPA, "VIGENCIA_DA_TABELA_FIM", self.quando, campo="vigencia_fim",
                        valor_novo=periodo.fim.isoformat(), pagina=c.paginas[0],
                        evidencia=_trecho(c.texto_original),
                    ))  # fmt: skip
                elif periodo.fim != self.vigencia_fim:
                    self.alertas_doc.append(alerta("VIGENCIA_DIVERGENTE",
                        f"nota (p{c.paginas[0]}) indica fim da vigência em {periodo.fim:%d/%m/%Y}; o "
                        f"cabeçalho indica {self.vigencia_fim:%d/%m/%Y}", Severidade.ATENCAO))  # fmt: skip
            inicio = min(c.datas)
            if self.vigencia_inicio is None:
                self.vigencia_inicio = inicio
                self._decidir(c, SituacaoCondicao.APLICADA, [], "início de vigência do documento")
                self.eventos_doc.append(evento(
                    _ETAPA, "VIGENCIA_DO_DOCUMENTO", self.quando, campo="vigencia_inicio",
                    valor_novo=inicio.isoformat(), pagina=c.paginas[0],
                    evidencia=_trecho(c.texto_original),
                ))  # fmt: skip
            elif inicio == self.vigencia_inicio:
                self._decidir(c, SituacaoCondicao.APLICADA, [], "confirma o início de vigência do cabeçalho")
            else:
                self.alertas_doc.append(alerta("VIGENCIA_DIVERGENTE",
                    f"nota (p{c.paginas[0]}) indica vigência em {inicio:%d/%m/%Y}; o cabeçalho "
                    f"indica {self.vigencia_inicio:%d/%m/%Y}", Severidade.ATENCAO))  # fmt: skip
                self._decidir(c, SituacaoCondicao.NAO_APLICADA, [], "diverge do cabeçalho")

    def outras_notas(self) -> None:
        for c in self.lote.condicoes:
            if (c.id_condicao or "") not in self.situacao:
                self._decidir(c, SituacaoCondicao.INFORMATIVA, [], "condição registrada; não altera preço")

    # -------------------------------------------------------------- continuidade

    def continuidade(self) -> None:
        por_codigo: dict[str, dict[str, list[RegistroPreco]]] = defaultdict(lambda: defaultdict(list))
        for r in self.lote.registros:
            if r.codigo:
                por_codigo[normalizar(r.codigo)][normalizar(r.produto)].append(r)
        for nomes in por_codigo.values():
            if len(nomes) > 1:
                for grupo in nomes.values():
                    for r in grupo:
                        self._alertar(r, "PRODUTO_DIVERGENTE_ENTRE_PAGINAS",
                            "o mesmo código aparece com nomes de produto diferentes "
                            f"({'; '.join(sorted(nomes))}); confira a continuidade",
                            Severidade.ATENCAO)  # fmt: skip
        # nome herdado do contexto cuja família de código nunca aparece com esse nome impresso
        impressos: dict[str, set[str]] = defaultdict(set)
        for r in self.lote.registros:
            if r.codigo and not any(a.codigo == "PRODUTO_HERDADO" for a in r.motivo_alerta):
                impressos[normalizar(r.produto)].add(_familia(r.codigo))
        for r in self.lote.registros:
            herdado = any(a.codigo == "PRODUTO_HERDADO" for a in r.motivo_alerta)
            familias = impressos.get(normalizar(r.produto))
            if herdado and r.codigo and familias and _familia(r.codigo) not in familias:
                self._alertar(r, "HERANCA_DE_PRODUTO_SUSPEITA",
                    f"o nome '{r.produto}' foi herdado do contexto, mas o código {r.codigo} "
                    "não pertence à família de código desse produto; heurística, confira",
                    Severidade.ATENCAO)  # fmt: skip

    # --------------------------------------------------------------- resultado

    def periodos(self, t: _Trab, aplicar_descontinuacao: bool = True) -> list[PeriodoVigencia]:
        base = self.vigencia_inicio
        p = t.promocao
        if p is None:
            lista = [PeriodoVigencia(
                inicio=base, fim=None, tipo_preco=t.tipo, preco=t.preco,
                regra="CORRECAO_DOCUMENTAL" if t.origem is OrigemPreco.CORRIGIDO_DOCUMENTALMENTE else "VIGENCIA_DO_DOCUMENTO",
                justificativa="preço impresso" if t.origem is not OrigemPreco.CORRIGIDO_DOCUMENTALMENTE
                else f"corrigido de {t.original} para {t.preco} por nota do documento",
            )]  # fmt: skip
        else:
            lista = []
            inicio = p.inicio if p.inicio is not None else base
            if p.inicio is not None and (base is None or p.inicio > base):
                lista.append(self._regular(base, p.inicio - _UM_DIA, p.preco_regular, "ANTES_DA_PROMOCAO"))
            lista.append(PeriodoVigencia(
                inicio=inicio, fim=p.fim, tipo_preco=TipoPreco.PROMOCIONAL, preco=p.preco_promocional,
                regra="PROMOCAO_NO_PERIODO",
                justificativa=f"nota {p.condicao.id_condicao} (p{p.condicao.paginas[0]})",
            ))  # fmt: skip
            if p.fim is not None:
                lista.append(self._regular(p.fim + _UM_DIA, None, p.preco_regular, "APOS_A_PROMOCAO"))
        limites = [self.vigencia_fim]
        if aplicar_descontinuacao:
            limites.append(t.fim_descontinuacao)
        limites = [x for x in limites if x is not None]
        if limites:
            fim = min(limites)
            lista = [x for x in lista if x.inicio is None or x.inicio <= fim]
            if lista:
                ultimo = lista[-1]
                if ultimo.fim is None or ultimo.fim > fim:
                    lista[-1] = PeriodoVigencia(**{**dict(ultimo), "fim": fim})
        return lista

    def _regular(self, inicio: date | None, fim: date | None, preco: Decimal | None, regra: str) -> PeriodoVigencia:
        return PeriodoVigencia(
            inicio=inicio, fim=fim,
            tipo_preco=TipoPreco.REGULAR if preco is not None else TipoPreco.SEM_VALOR_INFORMADO,
            preco=preco, regra=regra,
            justificativa="preço regular documentado na nota da promoção" if preco is not None
            else "a nota não informa o preço regular",
        )  # fmt: skip

    def finalizar(self) -> Lote:
        registros, auditoria = [], list(self.eventos_doc)
        ref = self.lote.data_referencia
        for r in self.lote.registros:
            t = self.t[r.id_registro]
            periodos = self.periodos(t)
            vigente = aplicavel_em_periodos(periodos, ref) or (periodos[0] if periodos else None)
            # vigência do preço: o mesmo cálculo sem o corte da descontinuação, que vale para a variação
            so_preco = self.periodos(t, aplicar_descontinuacao=False)
            do_preco = aplicavel_em_periodos(so_preco, ref) or (so_preco[0] if so_preco else None)
            preco = vigente.preco if vigente else t.preco
            tipo = vigente.tipo_preco if vigente else t.tipo
            origem = (t.origem or OrigemPreco.EXPLICITO) if preco is not None else None
            novo = r.com_alteracoes(
                preco=preco, preco_original=t.original, tipo_preco=tipo, origem_preco=origem,
                periodos=tuple(periodos),
                vigencia_inicio=periodos[0].inicio if periodos else self.vigencia_inicio,
                vigencia_fim=periodos[-1].fim if periodos else None,
                vigencia_do_preco_inicio=do_preco.inicio if do_preco else None,
                vigencia_do_preco_fim=do_preco.fim if do_preco else None,
                vigencia_da_variacao_inicio=self.vigencia_inicio,
                vigencia_da_variacao_fim=t.fim_descontinuacao,
                vigencia_da_tabela_inicio=self.vigencia_inicio,
                vigencia_da_tabela_fim=self.vigencia_fim,
                vigencia_da_promocao_inicio=t.promocao.inicio if t.promocao else None,
                vigencia_da_promocao_fim=t.promocao.fim if t.promocao else None,
                data_de_descontinuacao=t.data_descontinuacao,
                motivo_alerta=tuple(t.alertas), evidencias=tuple(t.evidencias),
                pagina_origem=tuple(sorted(t.paginas)),
            )  # fmt: skip
            registros.append(novo)
            auditoria += t.eventos
            auditoria += eventos_de_alertas(
                _ETAPA, self.quando, r.id_registro,
                [a for a in r.motivo_alerta if a.codigo in CODIGOS_COMERCIAIS],
                [a for a in novo.motivo_alerta if a.codigo in CODIGOS_COMERCIAIS],
            )  # fmt: skip
        condicoes = []
        for c in self.lote.condicoes:
            sit, afetados, motivo = self.situacao[c.id_condicao or ""]
            condicoes.append(c.com_alteracoes(
                situacao=sit, registros_afetados=tuple(afetados), motivo_situacao=motivo
            ))  # fmt: skip
        documento = self.lote.documento
        if documento.vigencia_inicio is None and self.vigencia_inicio is not None:
            documento = documento.com_alteracoes(vigencia_inicio=self.vigencia_inicio)
        if documento.vigencia_fim is None and self.vigencia_fim is not None:
            documento = documento.com_alteracoes(vigencia_fim=self.vigencia_fim)
        return self.lote.com_alteracoes(
            documento=documento,
            registros=tuple(registros),
            condicoes=tuple(condicoes),
            alertas_documento=tuple(_sem_repeticao(self.alertas_doc)),
            auditoria=(*self.lote.auditoria, *auditoria),
        )  # fmt: skip


def _sem_repeticao(alertas: list[Alerta]) -> list[Alerta]:
    vistos, unicos = set(), []
    for a in alertas:
        if (a.codigo, a.explicacao) not in vistos:
            vistos.add((a.codigo, a.explicacao))
            unicos.append(a)
    return unicos


def _familia(codigo: str) -> str:
    """Prefixo alfabético do código ("AB-12" e "AB-07" são da mesma família)."""
    letras = "".join(c for c in codigo if c.isalpha())
    return normalizar(letras)


def _descrever(inicio: date | None, fim: date | None) -> str:
    if inicio and fim:
        return f"de {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}"
    if fim:
        return f"até {fim:%d/%m/%Y}"
    if inicio:
        return f"a partir de {inicio:%d/%m/%Y}"
    return "sem período"


def aplicavel_em_periodos(periodos, data: date) -> PeriodoVigencia | None:
    for p in periodos:
        if (p.inicio is None or p.inicio <= data) and (p.fim is None or data <= p.fim):
            return p
    return None


def impedimentos_de_vigencia(registro: RegistroPreco, data: date) -> list[str]:
    """Condições temporais que NÃO valem na data. Lista vazia = o preço pode ser publicado na data.

    Segue `PRECEDENCIA_DE_VIGENCIA`: tabela, variação e período do preço (que inclui a promoção).
    """
    falhas: list[str] = []
    ini, fim = registro.vigencia_da_tabela_inicio, registro.vigencia_da_tabela_fim
    if ini is not None and data < ini:
        falhas.append(f"antes do início da vigência da tabela ({ini:%d/%m/%Y})")
    if fim is not None and data > fim:
        falhas.append(f"depois do fim da vigência da tabela ({fim:%d/%m/%Y})")
    ultimo_dia = registro.vigencia_da_variacao_fim
    if ultimo_dia is not None and data > ultimo_dia:
        falhas.append(f"variação descontinuada (último dia {ultimo_dia:%d/%m/%Y})")
    if not falhas and aplicavel_em(registro, data) is None:
        falhas.append("nenhum período de preço vale nesta data")
    return falhas


def aplicavel_em(registro: RegistroPreco, data: date) -> PeriodoVigencia | None:
    """Período do registro que vale na data, ou None (antes do início, depois do fim)."""
    return aplicavel_em_periodos(registro.periodos, data)


def aplicar_regras_comerciais(lote: Lote, quando: datetime | None = None) -> Lote:
    """Aplica correções, promoções, vigências e descontinuação. Rode uma vez por lote."""
    if any(
        c.situacao in (SituacaoCondicao.APLICADA, SituacaoCondicao.NAO_APLICADA)
        for c in lote.condicoes
    ):
        raise ErroRegrasComerciais("as regras comerciais já foram aplicadas a este lote")
    motor = _Motor(lote, quando or agora())
    motor.vigencia_do_documento()
    motor.correcoes()
    motor.promocoes()
    motor.alteracoes_datadas()
    motor.descontinuacoes()
    motor.outras_notas()
    motor.continuidade()
    return motor.finalizar()
