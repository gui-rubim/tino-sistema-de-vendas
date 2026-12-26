from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.acesso import Acesso, Logado, exigir
from app.campos import Codigo, Dinheiro, Erro, Nome, NomeDaMedida, Preco
from app.estoque import EstoqueVisto, abrir_estoque, ver_estoque
from app.listas import FiltroDeCadastro, Pagina, contem, paginar
from app.modelos import Estoque, Produto
from app.permissoes import Permissao

rotas = APIRouter(
    prefix="/produtos",
    tags=["produtos"],
    responses={401: {"model": Erro}, 403: {"model": Erro}},
)
Cadastro = Annotated[Acesso, exigir(Permissao.EDITAR_CADASTROS)]

FALTANDO = Estoque.fisico - Estoque.reservado < Produto.estoque_de_seguranca

PorEmbalagem = Annotated[int, Field(ge=1, le=1_000)]
Unidades = Annotated[int, Field(ge=0, le=1_000_000_000)]


class ProdutoVisto(BaseModel):
    id: UUID
    codigo: str
    nome: str
    unidade: str
    embalagem: str
    unidades_por_embalagem: int
    preco: Decimal | None = Field(description="Vazio para quem não pode ver preços.")
    custo: Decimal | None = Field(description="Vazio para quem não pode comprar.")
    estoque_de_seguranca: int
    ativo: bool
    estoque: EstoqueVisto


class ProdutoNovo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codigo: Codigo
    nome: Nome
    unidade: NomeDaMedida = "unidade"
    embalagem: NomeDaMedida = "caixa"
    unidades_por_embalagem: PorEmbalagem = 1
    preco: Preco
    custo: Dinheiro
    estoque_de_seguranca: Unidades = 0
    estoque_inicial: Unidades = 0


class ProdutoMudado(BaseModel):
    """Só muda o que for enviado. O saldo não está aqui: ele só muda por movimentação."""

    model_config = ConfigDict(extra="forbid")

    codigo: Codigo | None = None
    nome: Nome | None = None
    unidade: NomeDaMedida | None = None
    embalagem: NomeDaMedida | None = None
    unidades_por_embalagem: PorEmbalagem | None = None
    preco: Preco | None = None
    custo: Dinheiro | None = None
    estoque_de_seguranca: Unidades | None = None
    ativo: bool | None = None


class FiltroDeProdutos(FiltroDeCadastro):
    faltando: bool = Field(False, description="Só os que estão abaixo do estoque de segurança.")


def _ver(produto: Produto, estoque: Estoque, acesso: Acesso) -> ProdutoVisto:
    return ProdutoVisto(
        id=produto.id,
        codigo=produto.codigo,
        nome=produto.nome,
        unidade=produto.unidade,
        embalagem=produto.embalagem,
        unidades_por_embalagem=produto.unidades_por_embalagem,
        preco=produto.preco if acesso.pode(Permissao.VER_CLIENTES_E_PRECOS) else None,
        custo=produto.custo if acesso.pode(Permissao.COMPRAR) else None,
        estoque_de_seguranca=produto.estoque_de_seguranca,
        ativo=produto.ativo,
        estoque=ver_estoque(estoque, produto),
    )


@rotas.get("")
def listar(filtro: Annotated[FiltroDeProdutos, Query()], acesso: Logado) -> Pagina[ProdutoVisto]:
    consulta = (
        select(Produto, Estoque)
        .join(
            Estoque,
            (Estoque.empresa_id == Produto.empresa_id) & (Estoque.produto_id == Produto.id),
        )
        .order_by(Produto.nome, Produto.id)
    )
    if filtro.busca:
        consulta = consulta.where(contem(filtro.busca, Produto.nome, Produto.codigo))
    if filtro.ativo is not None:
        consulta = consulta.where(Produto.ativo == filtro.ativo)
    if filtro.faltando:
        consulta = consulta.where(FALTANDO)
    linhas, total = paginar(acesso.db, consulta, filtro)
    return Pagina(
        itens=[_ver(produto, estoque, acesso) for produto, estoque in linhas], total=total
    )


@rotas.get("/{produto_id}", responses={404: {"model": Erro}})
def ver(produto_id: UUID, acesso: Logado) -> ProdutoVisto:
    produto = acesso.achar(Produto, produto_id, "Produto")
    return _ver(produto, acesso.achar(Estoque, produto_id, "Produto"), acesso)


@rotas.post("", status_code=201, responses={409: {"model": Erro}})
def criar(dados: ProdutoNovo, acesso: Cadastro) -> ProdutoVisto:
    produto = Produto(empresa_id=acesso.empresa.id, **dados.model_dump(exclude={"estoque_inicial"}))
    acesso.db.add(produto)
    _gravar(acesso)
    estoque = abrir_estoque(acesso.db, produto, dados.estoque_inicial, acesso.usuario.id)
    acesso.registrar("criou", "produto", produto.id, depois=dados.model_dump())
    return _ver(produto, estoque, acesso)


@rotas.patch("/{produto_id}", responses={404: {"model": Erro}, 409: {"model": Erro}})
def mudar(produto_id: UUID, dados: ProdutoMudado, acesso: Cadastro) -> ProdutoVisto:
    produto = acesso.achar(Produto, produto_id, "Produto", travar=True)
    acesso.mudar(produto, "produto", dados)
    _gravar(acesso)
    return _ver(produto, acesso.achar(Estoque, produto_id, "Produto"), acesso)


def _gravar(acesso: Acesso) -> None:
    try:
        acesso.db.flush()
    except IntegrityError as erro:
        raise HTTPException(409, "Já existe um produto com este código.") from erro
