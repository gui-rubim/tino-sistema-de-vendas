"""O saldo e as movimentações. Nenhum outro arquivo muda o saldo."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.acesso import Acesso, exigir
from app.campos import Erro, Nome
from app.embalagem import EmEmbalagens, Medida, em_embalagens, em_unidades
from app.modelos import Estoque, Movimentacao, Produto, TipoDeMovimentacao, Usuario
from app.permissoes import Permissao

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
    quantidade: int
    motivo: str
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
                quantidade=quantidade,
            )
        )
    return estoque


def ajustar_estoque(
    db: Session, produto: Produto, quantidade: int, motivo: str, usuario_id: UUID
) -> Estoque | None:
    """Muda o saldo e grava a movimentação. Vazio, e sem mudar nada, se não houver disponível.

    Quem confere e soma é o banco, em um comando só. Ler o saldo aqui e gravar depois deixaria
    duas pessoas tirarem a mesma unidade.
    """
    estoque = db.scalar(
        update(Estoque)
        .where(
            Estoque.empresa_id == produto.empresa_id,
            Estoque.produto_id == produto.id,
            Estoque.fisico + quantidade >= Estoque.reservado,
        )
        .values(fisico=Estoque.fisico + quantidade)
        .returning(Estoque)
        .execution_options(populate_existing=True)
    )
    if estoque:
        db.add(
            Movimentacao(
                empresa_id=produto.empresa_id,
                produto_id=produto.id,
                usuario_id=usuario_id,
                tipo=TipoDeMovimentacao.AJUSTE,
                quantidade=quantidade,
                motivo=motivo,
            )
        )
    return estoque


@rotas.post("/ajustes", status_code=201, responses={409: {"model": Erro}})
def ajustar(produto_id: UUID, dados: Ajuste, acesso: Estoquista) -> EstoqueVisto:
    """Para o que o sistema não viu: quebra, perda, contagem que não bateu."""
    produto = acesso.achar(Produto, produto_id, "Produto")
    quantidade = em_unidades(dados.quantidade, dados.medida, produto.unidades_por_embalagem)
    estoque = ajustar_estoque(acesso.db, produto, quantidade, dados.motivo, acesso.usuario.id)
    if estoque is None:
        raise HTTPException(409, "Não há essa quantidade disponível para tirar.")
    acesso.registrar(
        "ajustou",
        "estoque",
        produto.id,
        antes={"fisico": estoque.fisico - quantidade},
        depois={"fisico": estoque.fisico, "motivo": dados.motivo},
    )
    return ver_estoque(estoque, produto)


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
        select(Movimentacao, Usuario.nome)
        .outerjoin(
            Usuario,
            (Usuario.empresa_id == Movimentacao.empresa_id)
            & (Usuario.id == Movimentacao.usuario_id),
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
            quantidade=movimentacao.quantidade,
            motivo=movimentacao.motivo,
            quem=quem,
            criada_em=movimentacao.criada_em,
        )
        for movimentacao, quem in acesso.db.execute(busca)
    ]
