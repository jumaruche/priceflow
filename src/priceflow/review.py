"""Conferência humana: lógica de revisão, sem interface.

Regras que este módulo garante:

- Nada é aprovado por máquina. Toda função de decisão exige um responsável identificado, e
  nomes como "sistema", "ia" ou "modelo" são recusados. Os testes usam pessoas sintéticas
  explicitamente fictícias; decisões reais só nascem de uma pessoa usando estas funções.
- Alerta crítico bloqueia a aprovação, a menos que a pessoa informe a fonte que o resolve
  (documento, e-mail, confirmação do fornecedor). A fonte fica no evento. O mesmo vale para
  alerta de preço suspeito (`CODIGOS_QUE_EXIGEM_CONFIRMACAO`), mesmo que a severidade seja
  só "atenção": preço suspeito sem confirmação do fornecedor não é aprovado nem publicado.
- Aprovar exige evidência de valor comprovada. Se a evidência ainda não foi verificada
  automaticamente, a pessoa precisa declarar que a conferiu (`conferiu_evidencia`), e então
  ela passa a `confirmada_por_pessoa`.
- Cada decisão acrescenta um `EventoRevisao` ao registro e um `EventoAuditoria` ao lote. O
  histórico nunca é reescrito.
- As decisões também são gravadas, uma por linha, em `decisoes.jsonl` (só acréscimo). Como o
  pipeline é determinístico a partir da resposta salva do modelo, o lote é reconstruído e as
  decisões são reaplicadas; decisão cujo registro mudou de chave é reportada como órfã.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime

from priceflow.ingestion import DocumentoIngerido
from priceflow.schemas import (
    AcaoRevisao,
    AprovacaoLote,
    EtapaAuditoria,
    Evidencia,
    EventoRevisao,
    Lote,
    OrigemPreco,
    PapelEvidencia,
    PeriodoVigencia,
    RegistroPreco,
    Severidade,
    StatusValidacao,
    Texto,
    TIPOS_COM_VALOR,
    TipoPreco,
    VerificacaoEvidencia,
    _Contrato,
)
from priceflow.trilha import agora, evento
from priceflow.validation import RegrasValidacao, validar

_NAO_E_PESSOA = {"sistema", "ia", "ai", "modelo", "claude", "automatico", "automático", "bot", "pipeline"}
CAMPOS_EDITAVEIS = frozenset({
    "preco", "tipo_preco", "produto", "variacao", "codigo", "configuracao", "medidas_cm",
    "acabamento", "grade_tecido",
})  # fmt: skip
_ORDEM_SEVERIDADE = {Severidade.CRITICA: 0, Severidade.ATENCAO: 1, Severidade.INFORMATIVO: 2}


class ErroRevisao(Exception):
    """A decisão não pôde ser registrada."""


class AprovacaoBloqueada(ErroRevisao):
    """A aprovação foi impedida por inconsistência não resolvida."""


def _pessoa(responsavel: str) -> str:
    nome = (responsavel or "").strip()
    if not nome or nome.casefold() in _NAO_E_PESSOA:
        raise ErroRevisao("a decisão exige um responsável humano identificado")
    return nome


def _motivo(motivo: str) -> str:
    if not (motivo or "").strip():
        raise ErroRevisao("a decisão exige justificativa")
    return motivo.strip()


def _substituir(lote: Lote, novo: RegistroPreco, eventos: list) -> Lote:
    return lote.com_alteracoes(
        registros=tuple(novo if r.id_registro == novo.id_registro else r for r in lote.registros),
        auditoria=(*lote.auditoria, *eventos),
    )


def _evento_auditoria(
    r: RegistroPreco, regra: str, quando: datetime, responsavel: str, justificativa: str, *,
    posterior: StatusValidacao | None = None, **campos: Any,
) -> Any:  # fmt: skip
    return evento(
        EtapaAuditoria.REVISAO, regra, quando, id_registro=r.id_registro,
        responsavel=responsavel, justificativa=justificativa,
        estado_anterior=r.status_validacao.value,
        estado_posterior=(posterior or r.status_validacao).value, **campos,
    )  # fmt: skip


# ------------------------------------------------------------------------ consulta


def listar_pendencias(lote: Lote) -> list[RegistroPreco]:
    """Registros sem decisão, os de pior alerta primeiro."""
    def pior(r: RegistroPreco) -> int:
        return min((_ORDEM_SEVERIDADE[a.severidade] for a in r.motivo_alerta), default=3)

    abertos = [
        r for r in lote.registros
        if r.status_validacao in (StatusValidacao.PENDENTE, StatusValidacao.CONSISTENTE)
    ]  # fmt: skip
    return sorted(abertos, key=pior)


def detalhar(lote: Lote, id_registro: str, documento: DocumentoIngerido | None = None) -> dict:
    """Tudo o que a pessoa precisa para decidir: original, alertas, evidências e página."""
    r = lote.registro(id_registro)
    paginas = {}
    if documento is not None:
        for n in r.pagina_origem:
            pagina = next((p for p in documento.paginas if p.numero == n), None)
            paginas[n] = (
                pagina.texto if pagina and pagina.texto.strip()
                else "(página sem camada de texto: conferir no PDF)"
            )  # fmt: skip
    return {
        "registro": r.model_dump(mode="json"),
        "valor_original_impresso": [v.model_dump(mode="json") for v in r.valores_impressos],
        "valor_original_normalizado": None if r.preco_original is None else str(r.preco_original),
        "valor_atual": None if r.preco is None else str(r.preco),
        "alertas": [
            {"codigo": a.codigo, "severidade": a.severidade.value, "motivo": a.explicacao}
            for a in sorted(r.motivo_alerta, key=lambda a: _ORDEM_SEVERIDADE[a.severidade])
        ],
        "evidencias": [
            {"pagina": e.pagina, "papel": e.papel.value, "trecho": e.trecho,
             "verificacao": e.verificacao.value, "detalhe": e.detalhe_verificacao}
            for e in r.evidencias
        ],  # fmt: skip
        "paginas_de_origem": paginas,
        "condicoes_relacionadas": [
            c.model_dump(mode="json") for c in lote.condicoes if r.id_registro in c.registros_afetados
        ],
        "historico_de_revisao": [e.model_dump(mode="json") for e in r.revisao],
        "auditoria": [
            e.model_dump(mode="json") for e in lote.auditoria if e.id_registro == r.id_registro
        ],
    }


# ------------------------------------------------------------------------- decisões


def confirmar_evidencia(
    lote: Lote, id_registro: str, responsavel: str, motivo: str, *,
    pagina: int | None = None, trecho: str | None = None, quando: datetime | None = None,
) -> Lote:  # fmt: skip
    """A pessoa conferiu a evidência no PDF. Com `trecho`, acrescenta evidência de valor própria."""
    nome, motivo, quando = _pessoa(responsavel), _motivo(motivo), quando or agora()
    r = lote.registro(id_registro)
    if r.status_validacao in (StatusValidacao.APROVADO, StatusValidacao.REJEITADO):
        raise ErroRevisao("registro já decidido: reabra antes de alterar evidências")
    detalhe = f"conferida por {nome} em {quando:%Y-%m-%d %H:%M} UTC: {motivo}"
    eventos, novas, paginas = [], [], set(r.pagina_origem)
    if trecho:
        if pagina is None:
            raise ErroRevisao("informe a página da evidência acrescentada")
        paginas.add(pagina)
        novas = [*r.evidencias, Evidencia(
            pagina=pagina, papel=PapelEvidencia.VALOR, trecho=trecho,
            verificacao=VerificacaoEvidencia.CONFIRMADA_POR_PESSOA, detalhe_verificacao=detalhe,
        )]  # fmt: skip
        eventos.append(_evento_auditoria(r, "EVIDENCIA_ACRESCENTADA_POR_PESSOA", quando, nome, motivo,
                                         campo="evidencias", valor_novo=trecho[:300], pagina=pagina))  # fmt: skip
    else:
        for e in r.evidencias:
            if e.papel is PapelEvidencia.VALOR and not e.comprovada:
                novas.append(e.com_alteracoes(
                    verificacao=VerificacaoEvidencia.CONFIRMADA_POR_PESSOA, detalhe_verificacao=detalhe))  # fmt: skip
                eventos.append(_evento_auditoria(
                    r, "EVIDENCIA_CONFIRMADA_POR_PESSOA", quando, nome, motivo,
                    campo="evidencia.verificacao", valor_anterior=e.verificacao.value,
                    valor_novo=VerificacaoEvidencia.CONFIRMADA_POR_PESSOA.value,
                    pagina=e.pagina, evidencia=e.trecho[:300],
                ))  # fmt: skip
            else:
                novas.append(e)
        if not eventos:
            raise ErroRevisao("não há evidência de valor pendente de confirmação")
    novo = r.com_alteracoes(evidencias=tuple(novas), pagina_origem=tuple(sorted(paginas)))
    return _substituir(lote, novo, eventos)


def aprovar(
    lote: Lote, id_registro: str, responsavel: str, motivo: str, *,
    fonte: str | None = None, conferiu_evidencia: bool = False, quando: datetime | None = None,
) -> Lote:  # fmt: skip
    nome, motivo, quando = _pessoa(responsavel), _motivo(motivo), quando or agora()
    r = lote.registro(id_registro)
    if r.status_validacao in (StatusValidacao.APROVADO, StatusValidacao.REJEITADO):
        raise ErroRevisao(f"registro já está '{r.status_validacao.value}': reabra para decidir de novo")
    if r.exige_fonte_para_aprovar and not (fonte or "").strip():
        bloqueantes = ", ".join(a.codigo for a in r.alertas_que_exigem_fonte)
        raise AprovacaoBloqueada(
            f"alerta não resolvido ({bloqueantes}): informe a fonte que o resolve "
            "(por exemplo, a confirmação do fornecedor) ou rejeite"
        )
    if not any(e.papel is PapelEvidencia.VALOR for e in r.evidencias):
        raise AprovacaoBloqueada("sem evidência de valor: acrescente uma com confirmar_evidencia")
    if not any(e.papel is PapelEvidencia.VALOR and e.comprovada for e in r.evidencias):
        if not conferiu_evidencia:
            raise AprovacaoBloqueada(
                "a evidência de valor não foi verificada automaticamente: confira a página no "
                "PDF e declare conferiu_evidencia=True"
            )
        lote = confirmar_evidencia(lote, id_registro, nome, f"conferida ao aprovar: {motivo}", quando=quando)
        r = lote.registro(id_registro)
    decisao = EventoRevisao(
        acao=AcaoRevisao.APROVAR, responsavel=nome, data=quando, motivo=motivo,
        fonte=(fonte or "").strip() or None,
    )  # fmt: skip
    novo = r.com_alteracoes(status_validacao=StatusValidacao.APROVADO, revisao=(*r.revisao, decisao))
    ev = _evento_auditoria(
        r, "APROVACAO_HUMANA", quando, nome, motivo, posterior=StatusValidacao.APROVADO,
        campo="status_validacao", valor_anterior=r.status_validacao.value, valor_novo="aprovado",
        evidencia=decisao.fonte,
    )  # fmt: skip
    return _substituir(lote, novo, [ev])


def rejeitar(
    lote: Lote, id_registro: str, responsavel: str, motivo: str, *,
    fonte: str | None = None, quando: datetime | None = None,
) -> Lote:  # fmt: skip
    nome, motivo, quando = _pessoa(responsavel), _motivo(motivo), quando or agora()
    r = lote.registro(id_registro)
    if r.status_validacao in (StatusValidacao.APROVADO, StatusValidacao.REJEITADO):
        raise ErroRevisao(f"registro já está '{r.status_validacao.value}': reabra para decidir de novo")
    decisao = EventoRevisao(
        acao=AcaoRevisao.REJEITAR, responsavel=nome, data=quando, motivo=motivo,
        fonte=(fonte or "").strip() or None,
    )  # fmt: skip
    novo = r.com_alteracoes(status_validacao=StatusValidacao.REJEITADO, revisao=(*r.revisao, decisao))
    ev = _evento_auditoria(
        r, "REJEICAO_HUMANA", quando, nome, motivo, posterior=StatusValidacao.REJEITADO,
        campo="status_validacao", valor_anterior=r.status_validacao.value, valor_novo="rejeitado",
    )  # fmt: skip
    return _substituir(lote, novo, [ev])


def reabrir(
    lote: Lote, id_registro: str, responsavel: str, motivo: str, *, quando: datetime | None = None
) -> Lote:  # fmt: skip
    """Desfaz uma decisão sem apagá-la: o histórico guarda decisão e reabertura."""
    nome, motivo, quando = _pessoa(responsavel), _motivo(motivo), quando or agora()
    r = lote.registro(id_registro)
    if r.status_validacao not in (StatusValidacao.APROVADO, StatusValidacao.REJEITADO):
        raise ErroRevisao("só registros decididos podem ser reabertos")
    if lote.aprovacao is not None:
        raise ErroRevisao("o lote já foi aprovado; a aprovação do lote não pode ser desfeita aqui")
    decisao = EventoRevisao(acao=AcaoRevisao.REABRIR, responsavel=nome, data=quando, motivo=motivo)
    novo = r.com_alteracoes(status_validacao=StatusValidacao.PENDENTE, revisao=(*r.revisao, decisao))
    ev = _evento_auditoria(
        r, "REABERTURA_HUMANA", quando, nome, motivo, posterior=StatusValidacao.PENDENTE,
        campo="status_validacao", valor_anterior=r.status_validacao.value, valor_novo="pendente",
    )  # fmt: skip
    return validar(_substituir(lote, novo, [ev]), quando=quando)


def _como_texto(valor: Any) -> str | None:
    return None if valor is None else str(valor)


def editar(
    lote: Lote, id_registro: str, responsavel: str, motivo: str, fonte: str,
    alteracoes: dict[str, Any], *, quando: datetime | None = None,
    regras: RegrasValidacao | None = None,
) -> Lote:  # fmt: skip
    """Corrige campos por decisão humana. O registro volta a `pendente` e exige nova aprovação."""
    nome, motivo, quando = _pessoa(responsavel), _motivo(motivo), quando or agora()
    if not (fonte or "").strip():
        raise ErroRevisao("edição exige a fonte da informação corrigida")
    invalidos = set(alteracoes) - CAMPOS_EDITAVEIS
    if invalidos or not alteracoes:
        raise ErroRevisao(f"campos não editáveis ou edição vazia: {sorted(invalidos)}")
    r = lote.registro(id_registro)
    if r.status_validacao in (StatusValidacao.APROVADO, StatusValidacao.REJEITADO):
        raise ErroRevisao("registro já decidido: reabra antes de editar")

    novos: dict[str, Any] = dict(alteracoes)
    tipo = TipoPreco(novos["tipo_preco"]) if "tipo_preco" in novos else r.tipo_preco
    novos["tipo_preco"] = tipo
    if "preco" in novos and novos["preco"] is not None:
        novos["preco"] = Decimal(str(novos["preco"]))
    if tipo in TIPOS_COM_VALOR and novos.get("preco", r.preco) is None:
        raise ErroRevisao("tipo de preço com valor exige o preço")
    if tipo not in TIPOS_COM_VALOR:
        novos["preco"] = None
    if "preco" in alteracoes or "tipo_preco" in alteracoes:
        novos["origem_preco"] = OrigemPreco.EDITADO_POR_PESSOA if novos["preco"] is not None else None
        novos["periodos"] = (PeriodoVigencia(
            inicio=r.vigencia_inicio, fim=r.vigencia_fim, tipo_preco=tipo, preco=novos["preco"],
            regra="EDICAO_HUMANA", justificativa=f"{nome}: {motivo}",
        ),)  # fmt: skip
    antes = {c: _como_texto(getattr(r, c)) for c in alteracoes}
    depois = {c: _como_texto(novos.get(c, getattr(r, c))) for c in alteracoes}
    if antes == depois:
        raise ErroRevisao("a edição não altera nenhum valor")
    decisao = EventoRevisao(
        acao=AcaoRevisao.EDITAR, responsavel=nome, data=quando, motivo=motivo,
        fonte=fonte.strip(), antes=antes, depois=depois,
    )  # fmt: skip
    novo = r.com_alteracoes(
        **novos, status_validacao=StatusValidacao.PENDENTE, revisao=(*r.revisao, decisao)
    )
    eventos = [
        _evento_auditoria(
            r, "EDICAO_HUMANA", quando, nome, motivo, posterior=StatusValidacao.PENDENTE,
            campo=campo, valor_anterior=antes[campo], valor_novo=depois[campo],
            evidencia=decisao.fonte,
        )  # fmt: skip
        for campo in alteracoes
        if antes[campo] != depois[campo]
    ]
    return validar(_substituir(lote, novo, eventos), regras, quando)


def aprovar_em_massa(
    lote: Lote, ids: list[str], responsavel: str, motivo: str, *, quando: datetime | None = None
) -> tuple[Lote, list[tuple[str, str]]]:  # fmt: skip
    """Aprova apenas registros `consistente`, sem alerta de atenção ou crítico.

    Devolve o lote e a lista (id, motivo) dos que não foram aprovados. Precisa de pessoa.
    """
    nome, motivo = _pessoa(responsavel), _motivo(motivo)
    recusados: list[tuple[str, str]] = []
    for id_registro in ids:
        r = lote.registro(id_registro)
        if r.status_validacao is not StatusValidacao.CONSISTENTE:
            recusados.append((id_registro, f"status '{r.status_validacao.value}'"))
            continue
        lote = aprovar(lote, id_registro, nome, motivo, quando=quando)
    return lote, recusados


def aprovar_lote(
    lote: Lote, responsavel: str, observacao: str | None = None, *, quando: datetime | None = None
) -> Lote:  # fmt: skip
    nome, quando = _pessoa(responsavel), quando or agora()
    if lote.aprovacao is not None:
        raise ErroRevisao("o lote já está aprovado")
    if not lote.completo:
        raise AprovacaoBloqueada("lote incompleto: há páginas sem processamento")
    if lote.pendencias_criticas:
        raise AprovacaoBloqueada(f"{len(lote.pendencias_criticas)} registro(s) com alerta crítico pendente")
    abertos = listar_pendencias(lote)
    if abertos:
        raise AprovacaoBloqueada(f"{len(abertos)} registro(s) ainda sem decisão humana")
    novo = lote.com_alteracoes(
        aprovacao=AprovacaoLote(responsavel=nome, data=quando, observacao=observacao)
    )
    ev = evento(
        EtapaAuditoria.REVISAO, "APROVACAO_DO_LOTE", quando, responsavel=nome,
        justificativa=observacao, estado_posterior="lote_aprovado",
    )  # fmt: skip
    return novo.com_alteracoes(auditoria=(*novo.auditoria, ev))


# ------------------------------------------------------------------- persistência


class DecisaoPersistida(_Contrato):
    """Uma linha de `decisoes.jsonl`."""

    tipo: Literal["aprovar", "rejeitar", "editar", "reabrir", "confirmar_evidencia", "aprovar_lote"]
    id_registro: Texto | None = None
    chave_logica: tuple[str, ...] = ()
    responsavel: Texto
    data: AwareDatetime
    motivo: str = ""
    fonte: str | None = None
    conferiu_evidencia: bool = False
    alteracoes: dict[str, Any] | None = None
    pagina: int | None = None
    trecho: str | None = None


def aplicar_decisao(lote: Lote, d: DecisaoPersistida) -> Lote:
    if d.tipo == "aprovar_lote":
        return aprovar_lote(lote, d.responsavel, d.motivo or None, quando=d.data)
    assert d.id_registro is not None
    if d.tipo == "aprovar":
        return aprovar(lote, d.id_registro, d.responsavel, d.motivo, fonte=d.fonte,
                       conferiu_evidencia=d.conferiu_evidencia, quando=d.data)  # fmt: skip
    if d.tipo == "rejeitar":
        return rejeitar(lote, d.id_registro, d.responsavel, d.motivo, fonte=d.fonte, quando=d.data)
    if d.tipo == "reabrir":
        return reabrir(lote, d.id_registro, d.responsavel, d.motivo, quando=d.data)
    if d.tipo == "editar":
        return editar(lote, d.id_registro, d.responsavel, d.motivo, d.fonte or "",
                      d.alteracoes or {}, quando=d.data)  # fmt: skip
    return confirmar_evidencia(lote, d.id_registro, d.responsavel, d.motivo,
                               pagina=d.pagina, trecho=d.trecho, quando=d.data)  # fmt: skip


class DiarioDeDecisoes:
    """`decisoes.jsonl`: só acréscimo. Cada linha é uma decisão humana."""

    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho

    def ler(self) -> list[DecisaoPersistida]:
        if not self.caminho.is_file():
            return []
        return [
            DecisaoPersistida.model_validate_json(linha)
            for linha in self.caminho.read_text(encoding="utf-8").splitlines()
            if linha.strip()
        ]

    def registrar(self, lote: Lote, d: DecisaoPersistida) -> Lote:
        """Aplica e só então grava: decisão bloqueada nunca entra no diário."""
        if d.id_registro is not None and not d.chave_logica:
            d = d.com_alteracoes(chave_logica=lote.registro(d.id_registro).chave_logica)
        novo = aplicar_decisao(lote, d)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with self.caminho.open("a", encoding="utf-8") as arquivo:
            arquivo.write(d.model_dump_json() + "\n")
        return novo

    def reaplicar(self, lote: Lote) -> tuple[Lote, list[tuple[DecisaoPersistida, str]]]:
        """Reaplica as decisões a um lote recém-reconstruído; devolve as que não puderam ser."""
        orfas: list[tuple[DecisaoPersistida, str]] = []
        for d in self.ler():
            try:
                if d.id_registro is not None:
                    if lote.registro(d.id_registro).chave_logica != d.chave_logica:
                        orfas.append((d, "o registro mudou desde a decisão"))
                        continue
                lote = aplicar_decisao(lote, d)
            except KeyError:
                orfas.append((d, "registro inexistente"))
            except ErroRevisao as erro:
                orfas.append((d, str(erro)))
        return lote, orfas


@dataclass(frozen=True)
class ResumoRevisao:
    aprovados: int
    rejeitados: int
    abertos: int
    criticos_abertos: int


def resumo(lote: Lote) -> ResumoRevisao:
    return ResumoRevisao(
        aprovados=sum(r.status_validacao is StatusValidacao.APROVADO for r in lote.registros),
        rejeitados=sum(r.status_validacao is StatusValidacao.REJEITADO for r in lote.registros),
        abertos=len(listar_pendencias(lote)),
        criticos_abertos=len(lote.pendencias_criticas),
    )
