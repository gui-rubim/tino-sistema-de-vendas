"""Os números do dia. Cada parte só vem para quem pode ver."""

from decimal import Decimal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, Date, cast, func, select

from app.acesso import Acesso, Logado
from app.banco import HOJE
from app.campos import Erro, Reais
from app.contas import Situacao, situacao_agora
from app.modelos import Conta, Estoque, Pedido, Produto, StatusDoPedido
from app.permissoes import Permissao
from app.produtos import FALTANDO

rotas = APIRouter(prefix="/painel", tags=["painel"], responses={401: {"model": Erro}})


class Soma(BaseModel):
    quantidade: int
    valor: Reais


class Vendas(BaseModel):
    """Pedidos aprovados, sem os cancelados."""

    hoje: Soma
    mes: Soma


class Contas(BaseModel):
    vencidas: Soma
    a_vencer: Soma


class Painel(BaseModel):
    pedidos: dict[StatusDoPedido, int] = Field(description="Os que ainda não terminaram.")
    faltando: int | None = Field(description="Produtos abaixo do estoque de segurança.")
    vendas: Vendas | None
    contas: Contas | None


EM_ANDAMENTO = [
    StatusDoPedido.RASCUNHO,
    StatusDoPedido.AGUARDANDO_LIBERACAO,
    StatusDoPedido.APROVADO,
    StatusDoPedido.SEPARADO,
]
DIA_DA_VENDA = cast(func.timezone("America/Sao_Paulo", Pedido.aprovado_em), Date)


def _somar(acesso: Acesso, valor: ColumnElement[Decimal], *condicoes: ColumnElement[bool]) -> Soma:
    quantidade, total = acesso.db.execute(
        select(func.count(), func.coalesce(func.sum(valor), 0)).where(*condicoes)
    ).one()
    return Soma(quantidade=quantidade, valor=total)


def _vendas(acesso: Acesso) -> Vendas:
    valem = Pedido.status != StatusDoPedido.CANCELADO
    total = Pedido.total.expression
    return Vendas(
        hoje=_somar(acesso, total, valem, DIA_DA_VENDA == HOJE),
        mes=_somar(acesso, total, valem, func.date_trunc("month", HOJE) <= DIA_DA_VENDA),
    )


def _contas(acesso: Acesso) -> Contas:
    valor = Conta.valor.expression
    return Contas(
        vencidas=_somar(acesso, valor, situacao_agora == Situacao.VENCIDA.value),
        a_vencer=_somar(acesso, valor, situacao_agora == Situacao.A_VENCER.value),
    )


@rotas.get("")
def ver(acesso: Logado) -> Painel:
    por_etapa = {
        status: quantos
        for status, quantos in acesso.db.execute(
            select(Pedido.status, func.count())
            .where(Pedido.status.in_(EM_ANDAMENTO))
            .group_by(Pedido.status)
        )
    }
    faltando = None
    if acesso.pode(Permissao.MOVER_ESTOQUE):
        faltando = acesso.db.scalar(
            select(func.count())
            .select_from(Produto)
            .join(
                Estoque,
                (Estoque.empresa_id == Produto.empresa_id) & (Estoque.produto_id == Produto.id),
            )
            .where(FALTANDO, Produto.ativo)
        )
    return Painel(
        pedidos={status: por_etapa.get(status, 0) for status in EM_ANDAMENTO},
        faltando=faltando,
        vendas=_vendas(acesso) if acesso.pode(Permissao.VER_CLIENTES_E_PRECOS) else None,
        contas=_contas(acesso) if acesso.pode(Permissao.CONTAS_E_COBRANCA) else None,
    )
