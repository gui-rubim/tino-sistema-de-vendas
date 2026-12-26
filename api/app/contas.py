"""Contas a receber. A situação sai das datas: gravada, ela ficaria velha à meia-noite."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select

from app.acesso import Acesso, exigir
from app.banco import HOJE
from app.campos import Erro
from app.listas import Filtro, Pagina, contem, paginar
from app.modelos import Cliente, Conta, Pedido
from app.permissoes import Permissao
from app.repeticao import Chave, uma_vez

rotas = APIRouter(
    prefix="/contas",
    tags=["contas a receber"],
    responses={401: {"model": Erro}, 403: {"model": Erro}},
)
Financeiro = Annotated[Acesso, exigir(Permissao.CONTAS_E_COBRANCA)]


class Situacao(StrEnum):
    A_VENCER = "a_vencer"
    VENCIDA = "vencida"
    PAGA = "paga"


# Quem vence hoje ainda não está vencida.
situacao_agora = case(
    (Conta.paga_em.is_not(None), Situacao.PAGA.value),
    (Conta.vencimento < HOJE, Situacao.VENCIDA.value),
    else_=Situacao.A_VENCER.value,
)


class ContaVista(BaseModel):
    id: UUID
    pedido_id: UUID
    pedido: int = Field(description="O número do pedido.")
    cliente_id: UUID
    cliente: str
    valor: Decimal
    vencimento: date
    situacao: Situacao
    dias_de_atraso: int
    paga_em: datetime | None


class FiltroDeContas(Filtro):
    situacao: Situacao | None = None
    cliente_id: UUID | None = None


CONSULTA = (
    select(Conta, Pedido.numero, Cliente.nome, situacao_agora, HOJE)
    .join(Pedido, (Pedido.empresa_id == Conta.empresa_id) & (Pedido.id == Conta.pedido_id))
    .join(Cliente, (Cliente.empresa_id == Conta.empresa_id) & (Cliente.id == Conta.cliente_id))
)


def _ver(conta: Conta, numero: int, cliente: str, situacao: str, hoje: date) -> ContaVista:
    vencida = situacao == Situacao.VENCIDA
    return ContaVista(
        id=conta.id,
        pedido_id=conta.pedido_id,
        pedido=numero,
        cliente_id=conta.cliente_id,
        cliente=cliente,
        valor=conta.valor,
        vencimento=conta.vencimento,
        situacao=Situacao(situacao),
        dias_de_atraso=(hoje - conta.vencimento).days if vencida else 0,
        paga_em=conta.paga_em,
    )


@rotas.get("")
def listar(filtro: Annotated[FiltroDeContas, Query()], acesso: Financeiro) -> Pagina[ContaVista]:
    """Quem vence primeiro aparece primeiro. A busca é pelo cliente."""
    consulta = CONSULTA.order_by(Conta.vencimento, Conta.id)
    if filtro.busca:
        consulta = consulta.where(contem(filtro.busca, Cliente.nome))
    if filtro.situacao:
        consulta = consulta.where(situacao_agora == filtro.situacao.value)
    if filtro.cliente_id:
        consulta = consulta.where(Conta.cliente_id == filtro.cliente_id)
    linhas, total = paginar(acesso.db, consulta, filtro)
    return Pagina(itens=[_ver(*linha) for linha in linhas], total=total)


@rotas.post("/{conta_id}/pagar", responses={404: {"model": Erro}, 409: {"model": Erro}})
def pagar(conta_id: UUID, acesso: Financeiro, chave: Chave) -> ContaVista:
    """Registra que o cliente pagou. Libera o crédito dele."""

    def fazer() -> ContaVista:
        conta = acesso.achar(Conta, conta_id, "Conta", travar=True)
        if conta.paga_em:
            raise HTTPException(409, "Esta conta já foi paga.")
        conta.paga_em = acesso.db.scalar(select(func.now()))
        acesso.registrar("recebeu", "conta", conta.id, depois={"valor": conta.valor})
        acesso.db.flush()
        return _ver(*acesso.db.execute(CONSULTA.where(Conta.id == conta_id)).one())

    return uma_vez(acesso, chave, f"pagar {conta_id}", None, ContaVista, fazer)
