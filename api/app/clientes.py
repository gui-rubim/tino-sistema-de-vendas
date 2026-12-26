from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.acesso import Acesso, exigir
from app.campos import Dinheiro, Erro, Nome, Preco, Reais, TextoCurto, TextoLongo
from app.listas import FiltroDeCadastro, Pagina, contem, paginar
from app.modelos import Cliente, PrecoDoCliente, Produto
from app.permissoes import Permissao
from app.vendas import credito_usado

rotas = APIRouter(
    prefix="/clientes",
    tags=["clientes"],
    responses={401: {"model": Erro}, 403: {"model": Erro}},
)
Leitura = Annotated[Acesso, exigir(Permissao.VER_CLIENTES_E_PRECOS)]
Cadastro = Annotated[Acesso, exigir(Permissao.EDITAR_CADASTROS)]

Dias = Annotated[int, Field(ge=0, le=365)]


class ClienteVisto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nome: str
    contato: str
    limite_de_credito: Decimal
    prazo_em_dias: int
    observacao: str
    ativo: bool


class ClienteNovo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: Nome
    contato: TextoCurto = ""
    limite_de_credito: Dinheiro = Decimal(0)
    prazo_em_dias: Dias = 0
    observacao: TextoLongo = ""


class ClienteMudado(BaseModel):
    """Só muda o que for enviado."""

    model_config = ConfigDict(extra="forbid")

    nome: Nome | None = None
    contato: TextoCurto | None = None
    limite_de_credito: Dinheiro | None = None
    prazo_em_dias: Dias | None = None
    observacao: TextoLongo | None = None
    ativo: bool | None = None


class Credito(BaseModel):
    limite: Reais
    usado: Reais = Field(description="Contas abertas mais pedidos aprovados e não entregues.")
    disponivel: Reais = Field(description="Negativo se o gerente liberou acima do limite.")


class PrecoVisto(BaseModel):
    produto_id: UUID
    codigo: str
    nome: str
    preco: Decimal = Field(description="O que vale para este cliente.")
    preco_padrao: Decimal
    proprio: bool = Field(description="Se o cliente tem um preço só dele.")


class PrecoNovo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preco: Preco


@rotas.get("")
def listar(filtro: Annotated[FiltroDeCadastro, Query()], acesso: Leitura) -> Pagina[ClienteVisto]:
    consulta = select(Cliente).order_by(Cliente.nome, Cliente.id)
    if filtro.busca:
        consulta = consulta.where(contem(filtro.busca, Cliente.nome, Cliente.contato))
    if filtro.ativo is not None:
        consulta = consulta.where(Cliente.ativo == filtro.ativo)
    linhas, total = paginar(acesso.db, consulta, filtro)
    return Pagina(
        itens=[ClienteVisto.model_validate(cliente) for (cliente,) in linhas], total=total
    )


@rotas.get("/{cliente_id}", responses={404: {"model": Erro}})
def ver(cliente_id: UUID, acesso: Leitura) -> ClienteVisto:
    return ClienteVisto.model_validate(acesso.achar(Cliente, cliente_id, "Cliente"))


@rotas.post("", status_code=201)
def criar(dados: ClienteNovo, acesso: Cadastro) -> ClienteVisto:
    cliente = Cliente(empresa_id=acesso.empresa.id, **dados.model_dump())
    acesso.db.add(cliente)
    acesso.db.flush()
    acesso.registrar("criou", "cliente", cliente.id, depois=dados.model_dump())
    return ClienteVisto.model_validate(cliente)


@rotas.patch("/{cliente_id}", responses={404: {"model": Erro}})
def mudar(cliente_id: UUID, dados: ClienteMudado, acesso: Cadastro) -> ClienteVisto:
    cliente = acesso.achar(Cliente, cliente_id, "Cliente", travar=True)
    acesso.mudar(cliente, "cliente", dados)
    return ClienteVisto.model_validate(cliente)


@rotas.get("/{cliente_id}/credito", responses={404: {"model": Erro}})
def ver_credito(cliente_id: UUID, acesso: Leitura) -> Credito:
    cliente = acesso.achar(Cliente, cliente_id, "Cliente")
    usado = credito_usado(acesso.db, cliente)
    return Credito(
        limite=cliente.limite_de_credito,
        usado=usado,
        disponivel=cliente.limite_de_credito - usado,
    )


def _ver_preco(produto: Produto, proprio: Decimal | None) -> PrecoVisto:
    return PrecoVisto(
        produto_id=produto.id,
        codigo=produto.codigo,
        nome=produto.nome,
        preco=produto.preco if proprio is None else proprio,
        preco_padrao=produto.preco,
        proprio=proprio is not None,
    )


@rotas.get("/{cliente_id}/precos", responses={404: {"model": Erro}})
def listar_precos(
    cliente_id: UUID, filtro: Annotated[FiltroDeCadastro, Query()], acesso: Leitura
) -> Pagina[PrecoVisto]:
    """Todos os produtos, cada um com o preço que vale para este cliente."""
    acesso.achar(Cliente, cliente_id, "Cliente")
    consulta = (
        select(Produto, PrecoDoCliente.preco)
        .outerjoin(
            PrecoDoCliente,
            (PrecoDoCliente.empresa_id == Produto.empresa_id)
            & (PrecoDoCliente.produto_id == Produto.id)
            & (PrecoDoCliente.cliente_id == cliente_id),
        )
        .order_by(Produto.nome, Produto.id)
    )
    if filtro.busca:
        consulta = consulta.where(contem(filtro.busca, Produto.nome, Produto.codigo))
    if filtro.ativo is not None:
        consulta = consulta.where(Produto.ativo == filtro.ativo)
    linhas, total = paginar(acesso.db, consulta, filtro)
    return Pagina(itens=[_ver_preco(produto, proprio) for produto, proprio in linhas], total=total)


def _trocar_preco(
    acesso: Acesso, cliente_id: UUID, produto_id: UUID, novo: Decimal | None
) -> PrecoVisto:
    # O cliente fica travado para duas trocas ao mesmo tempo entrarem uma depois da outra.
    acesso.achar(Cliente, cliente_id, "Cliente", travar=True)
    produto = acesso.achar(Produto, produto_id, "Produto")
    atual = acesso.db.get(PrecoDoCliente, (acesso.empresa.id, cliente_id, produto_id))
    antes = atual.preco if atual else None
    if novo == antes:
        return _ver_preco(produto, antes)

    if atual is None:
        acesso.db.add(
            PrecoDoCliente(
                empresa_id=acesso.empresa.id,
                cliente_id=cliente_id,
                produto_id=produto_id,
                preco=novo,
            )
        )
    elif novo is None:
        acesso.db.delete(atual)
    else:
        atual.preco = novo
    acesso.registrar(
        "mudou",
        "preco_do_cliente",
        cliente_id,
        antes={"produto": produto.codigo, "preco": antes},
        depois={"produto": produto.codigo, "preco": novo},
    )
    return _ver_preco(produto, novo)


@rotas.put("/{cliente_id}/precos/{produto_id}", responses={404: {"model": Erro}})
def definir_preco(
    cliente_id: UUID, produto_id: UUID, dados: PrecoNovo, acesso: Cadastro
) -> PrecoVisto:
    return _trocar_preco(acesso, cliente_id, produto_id, dados.preco)


@rotas.delete("/{cliente_id}/precos/{produto_id}", responses={404: {"model": Erro}})
def voltar_ao_padrao(cliente_id: UUID, produto_id: UUID, acesso: Cadastro) -> PrecoVisto:
    """Tira o preço próprio. O cliente volta a pagar o preço padrão."""
    return _trocar_preco(acesso, cliente_id, produto_id, None)
