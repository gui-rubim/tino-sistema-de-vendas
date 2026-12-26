"""O saldo e as movimentações. Nenhum outro arquivo muda o saldo."""

from collections.abc import Mapping
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.acesso import Acesso, exigir
from app.banco import gravar_em_lote
from app.campos import Erro, Nome
from app.embalagem import EmEmbalagens, Medida, em_embalagens, em_unidades
from app.modelos import Estoque, Movimentacao, Pedido, Produto, TipoDeMovimentacao, Usuario
from app.permissoes import Permissao
from app.repeticao import Chave, uma_vez

rotas = APIRouter(
    prefix="/produtos/{produto_id}",
    tags=["estoque"],
    responses={401: {"model": Erro}, 403: {"model": Erro}, 404: {"model": Erro}},
)
Estoquista = Annotated[Acesso, exigir(Permissao.MOVER_ESTOQUE)]


class EstoqueVisto(BaseModel):
    """Em unidades. O disponível também vem em embalagens, para mostrar os dois."""

    fisico: int
    reservado: int
    disponivel: int
    disponivel_em_embalagens: EmEmbalagens


class MovimentacaoVista(BaseModel):
    id: UUID
    tipo: TipoDeMovimentacao
    fisico: int = Field(description="Quanto mudou no físico, em unidades.")
    reservado: int = Field(description="Quanto mudou no reservado, em unidades.")
    motivo: str
    pedido: int | None = Field(description="O número do pedido, se veio de um.")
    quem: str | None
    criada_em: datetime


def _nao_zero(quantidade: int) -> int:
    if quantidade == 0:
        raise ValueError("A quantidade não pode ser zero.")
    return quantidade


class Ajuste(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantidade: Annotated[int, AfterValidator(_nao_zero)] = Field(
        ge=-1_000_000, le=1_000_000, description="Negativa quando sai."
    )
    medida: Medida
    motivo: Nome


def ver_estoque(estoque: Estoque, produto: Produto) -> EstoqueVisto:
    disponivel = estoque.fisico - estoque.reservado
    return EstoqueVisto(
        fisico=estoque.fisico,
        reservado=estoque.reservado,
        disponivel=disponivel,
        disponivel_em_embalagens=em_embalagens(disponivel, produto.unidades_por_embalagem),
    )


def abrir_estoque(
    db: Session, produto: Produto, quantidade: int, usuario_id: UUID | None = None
) -> Estoque:
    """Todo produto nasce com saldo, nem que seja zero. O produto já precisa ter id."""
    estoque = Estoque(
        empresa_id=produto.empresa_id, produto_id=produto.id, fisico=quantidade, reservado=0
    )
    db.add(estoque)
    if quantidade:
        db.add(
            Movimentacao(
                empresa_id=produto.empresa_id,
                produto_id=produto.id,
                usuario_id=usuario_id,
                tipo=TipoDeMovimentacao.ENTRADA_INICIAL,
                fisico=quantidade,
            )
        )
    return estoque


# Quanto cada unidade movida soma em cada saldo: físico e reservado.
EFEITO = {
    TipoDeMovimentacao.AJUSTE: (1, 0),
    TipoDeMovimentacao.RESERVA: (0, 1),
    TipoDeMovimentacao.DEVOLUCAO: (0, -1),
    TipoDeMovimentacao.ENTREGA: (-1, -1),
}


class SemEstoque(Exception):
    """Quanto há disponível de cada produto que não deu."""

    def __init__(self, disponivel: dict[UUID, int]) -> None:
        self.disponivel = disponivel


def mover(
    acesso: Acesso,
    tipo: TipoDeMovimentacao,
    quantidades: Mapping[UUID, int],
    *,
    pedido_id: UUID | None = None,
    motivo: str = "",
) -> dict[UUID, Estoque]:
    """Muda o saldo de um ou mais produtos e grava as movimentações. Ou vão todos, ou nenhum.

    Os saldos ficam travados até o fim da transação, então ninguém muda entre a conferência e a
    gravação. A ordem das travas é sempre a mesma: sem isso, dois pedidos com os mesmos produtos
    em ordem trocada ficariam um esperando o outro para sempre.
    """
    saldos = acesso.db.scalars(
        select(Estoque)
        .where(Estoque.empresa_id == acesso.empresa.id, Estoque.produto_id.in_(quantidades))
        .order_by(Estoque.produto_id)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).all()

    no_fisico, no_reservado = EFEITO[tipo]
    faltou: dict[UUID, int] = {}
    movimentacoes = []
    for saldo in saldos:
        quantidade = quantidades[saldo.produto_id]
        fisico = saldo.fisico + quantidade * no_fisico
        reservado = saldo.reservado + quantidade * no_reservado
        if fisico < reservado:
            faltou[saldo.produto_id] = saldo.fisico - saldo.reservado
            continue
        saldo.fisico, saldo.reservado = fisico, reservado
        movimentacoes.append(
            Movimentacao(
                empresa_id=acesso.empresa.id,
                produto_id=saldo.produto_id,
                usuario_id=acesso.usuario.id,
                pedido_id=pedido_id,
                tipo=tipo,
                fisico=quantidade * no_fisico,
                reservado=quantidade * no_reservado,
                motivo=motivo,
            )
        )
    if faltou:
        # Quem chamou precisa desfazer a transação: uma parte dos saldos já mudou na memória.
        raise SemEstoque(faltou)
    gravar_em_lote(acesso.db, movimentacoes)
    return {saldo.produto_id: saldo for saldo in saldos}


@rotas.post("/ajustes", status_code=201, responses={409: {"model": Erro}})
def ajustar(produto_id: UUID, dados: Ajuste, acesso: Estoquista, chave: Chave) -> EstoqueVisto:
    """Para o que o sistema não viu: quebra, perda, contagem que não bateu."""

    def fazer() -> EstoqueVisto:
        produto = acesso.achar(Produto, produto_id, "Produto")
        quantidade = em_unidades(dados.quantidade, dados.medida, produto.unidades_por_embalagem)
        try:
            estoque = mover(
                acesso, TipoDeMovimentacao.AJUSTE, {produto_id: quantidade}, motivo=dados.motivo
            )[produto_id]
        except SemEstoque as erro:
            raise HTTPException(409, "Não há essa quantidade disponível para tirar.") from erro
        acesso.registrar(
            "ajustou",
            "estoque",
            produto.id,
            antes={"fisico": estoque.fisico - quantidade},
            depois={"fisico": estoque.fisico, "motivo": dados.motivo},
        )
        return ver_estoque(estoque, produto)

    return uma_vez(acesso, chave, f"ajustar {produto_id}", dados, EstoqueVisto, fazer)


@rotas.get("/movimentacoes")
def movimentacoes(
    produto_id: UUID,
    acesso: Estoquista,
    antes_de: Annotated[UUID | None, Query(description="Id da última já vista.")] = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[MovimentacaoVista]:
    """Da mais nova para a mais antiga."""
    acesso.achar(Produto, produto_id, "Produto")
    busca = (
        select(Movimentacao, Usuario.nome, Pedido.numero)
        .outerjoin(
            Usuario,
            (Usuario.empresa_id == Movimentacao.empresa_id)
            & (Usuario.id == Movimentacao.usuario_id),
        )
        .outerjoin(
            Pedido,
            (Pedido.empresa_id == Movimentacao.empresa_id) & (Pedido.id == Movimentacao.pedido_id),
        )
        .where(Movimentacao.produto_id == produto_id)
        .order_by(Movimentacao.id.desc())
        .limit(limite)
    )
    if antes_de:
        busca = busca.where(Movimentacao.id < antes_de)
    return [
        MovimentacaoVista(
            id=movimentacao.id,
            tipo=movimentacao.tipo,
            fisico=movimentacao.fisico,
            reservado=movimentacao.reservado,
            motivo=movimentacao.motivo,
            pedido=pedido,
            quem=quem,
            criada_em=movimentacao.criada_em,
        )
        for movimentacao, quem, pedido in acesso.db.execute(busca)
    ]
