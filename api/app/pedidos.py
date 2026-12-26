from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Text, cast, or_, select

from app import vendas
from app.acesso import Acesso, Logado, exigir
from app.campos import Erro
from app.embalagem import EmEmbalagens, em_embalagens
from app.listas import Filtro, Pagina, contem, paginar
from app.modelos import Cliente, ItemDoPedido, Pedido, Produto, StatusDoPedido, Usuario
from app.permissoes import Permissao
from app.repeticao import Chave, uma_vez

rotas = APIRouter(
    prefix="/pedidos",
    tags=["pedidos"],
    responses={401: {"model": Erro}, 403: {"model": Erro}},
)
Edicao = Annotated[Acesso, exigir(Permissao.EDITAR_PEDIDO)]
Aprovacao = Annotated[Acesso, exigir(Permissao.APROVAR_PEDIDO)]
Liberacao = Annotated[Acesso, exigir(Permissao.LIBERAR_PEDIDO)]
Expedicao = Annotated[Acesso, exigir(Permissao.MOVER_ESTOQUE)]
PODE_FALHAR: dict[int | str, dict[str, Any]] = {404: {"model": Erro}, 409: {"model": Erro}}


class PedidoNaLista(BaseModel):
    id: UUID
    numero: int
    cliente_id: UUID
    cliente: str
    status: StatusDoPedido
    total: Decimal | None = Field(description="Vazio para quem não pode ver preços.")
    entrega: date | None
    criado_em: datetime


class ItemVisto(BaseModel):
    produto_id: UUID
    codigo: str
    nome: str
    unidade: str
    embalagem: str
    quantidade: int = Field(description="Em unidades.")
    em_embalagens: EmEmbalagens
    preco: Decimal | None
    total: Decimal | None


class PedidoVisto(PedidoNaLista):
    itens: list[ItemVisto]
    desconto: Decimal | None = Field(description="Em porcentagem.")
    subtotal: Decimal | None
    motivos_da_liberacao: list[str]
    versao: int = Field(description="Mande de volta em cada ação.")
    quem_criou: str | None
    mensagem_id: UUID | None = Field(description="Vazio quando foi montado à mão.")
    aprovado_em: datetime | None
    entregue_em: datetime | None


class PedidoMudado(vendas.DadosDoPedido):
    versao: int


class Versao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    versao: int


class FiltroDePedidos(Filtro):
    status: StatusDoPedido | None = None
    cliente_id: UUID | None = None


def _na_lista(pedido: Pedido, cliente: str, acesso: Acesso) -> PedidoNaLista:
    return PedidoNaLista(
        id=pedido.id,
        numero=pedido.numero,
        cliente_id=pedido.cliente_id,
        cliente=cliente,
        status=pedido.status,
        total=pedido.total if acesso.pode(Permissao.VER_CLIENTES_E_PRECOS) else None,
        entrega=pedido.entrega,
        criado_em=pedido.criado_em,
    )


def ver_pedido(pedido: Pedido, acesso: Acesso) -> PedidoVisto:
    ve_precos = acesso.pode(Permissao.VER_CLIENTES_E_PRECOS)
    cliente = acesso.achar(Cliente, pedido.cliente_id, "Cliente")
    criador = (
        acesso.achar(Usuario, pedido.criado_por, "Usuário").nome if pedido.criado_por else None
    )
    linhas = acesso.db.execute(
        select(ItemDoPedido, Produto)
        .join(
            Produto,
            (Produto.empresa_id == ItemDoPedido.empresa_id)
            & (Produto.id == ItemDoPedido.produto_id),
        )
        .where(ItemDoPedido.pedido_id == pedido.id)
        .order_by(Produto.nome, Produto.id)
    ).all()
    subtotal, _ = vendas.somar(((item.quantidade, item.preco) for item, _ in linhas), Decimal(0))
    return PedidoVisto(
        **_na_lista(pedido, cliente.nome, acesso).model_dump(),
        itens=[
            ItemVisto(
                produto_id=produto.id,
                codigo=produto.codigo,
                nome=produto.nome,
                unidade=produto.unidade,
                embalagem=produto.embalagem,
                quantidade=item.quantidade,
                em_embalagens=em_embalagens(item.quantidade, produto.unidades_por_embalagem),
                preco=item.preco if ve_precos else None,
                total=item.quantidade * item.preco if ve_precos else None,
            )
            for item, produto in linhas
        ],
        desconto=pedido.desconto if ve_precos else None,
        subtotal=subtotal if ve_precos else None,
        motivos_da_liberacao=pedido.motivos_da_liberacao,
        versao=pedido.versao,
        quem_criou=criador,
        mensagem_id=pedido.mensagem_id,
        aprovado_em=pedido.aprovado_em,
        entregue_em=pedido.entregue_em,
    )


@rotas.get("")
def listar(filtro: Annotated[FiltroDePedidos, Query()], acesso: Logado) -> Pagina[PedidoNaLista]:
    """Do mais novo para o mais antigo. A busca é por número ou cliente."""
    consulta = (
        select(Pedido, Cliente.nome)
        .join(
            Cliente, (Cliente.empresa_id == Pedido.empresa_id) & (Cliente.id == Pedido.cliente_id)
        )
        .order_by(Pedido.numero.desc())
    )
    if filtro.busca:
        consulta = consulta.where(
            or_(cast(Pedido.numero, Text) == filtro.busca, contem(filtro.busca, Cliente.nome))
        )
    if filtro.status:
        consulta = consulta.where(Pedido.status == filtro.status)
    if filtro.cliente_id:
        consulta = consulta.where(Pedido.cliente_id == filtro.cliente_id)
    linhas, total = paginar(acesso.db, consulta, filtro)
    return Pagina(itens=[_na_lista(pedido, nome, acesso) for pedido, nome in linhas], total=total)


@rotas.get("/{pedido_id}", responses={404: {"model": Erro}})
def ver(pedido_id: UUID, acesso: Logado) -> PedidoVisto:
    return ver_pedido(acesso.achar(Pedido, pedido_id, "Pedido"), acesso)


@rotas.post("", status_code=201, responses=PODE_FALHAR)
def criar(dados: vendas.DadosDoPedido, acesso: Edicao, chave: Chave) -> PedidoVisto:
    return uma_vez(
        acesso,
        chave,
        "criar pedido",
        dados,
        PedidoVisto,
        lambda: ver_pedido(vendas.salvar(acesso, dados), acesso),
    )


@rotas.put("/{pedido_id}", responses=PODE_FALHAR)
def editar(pedido_id: UUID, dados: PedidoMudado, acesso: Edicao) -> PedidoVisto:
    """Troca o rascunho inteiro e atualiza todos os preços para os de agora."""
    return ver_pedido(vendas.salvar(acesso, dados, pedido_id, dados.versao), acesso)


def _agir(
    acao: Callable[[Acesso, UUID, int], Pedido],
    acesso: Acesso,
    pedido_id: UUID,
    dados: Versao,
    chave: str,
) -> PedidoVisto:
    return uma_vez(
        acesso,
        chave,
        f"{acao.__name__} {pedido_id}",
        dados,
        PedidoVisto,
        lambda: ver_pedido(acao(acesso, pedido_id, dados.versao), acesso),
    )


@rotas.post("/{pedido_id}/aprovar", responses=PODE_FALHAR)
def aprovar(pedido_id: UUID, dados: Versao, acesso: Aprovacao, chave: Chave) -> PedidoVisto:
    """Reserva o estoque. Se passar do crédito ou do desconto, fica esperando o gerente."""
    return _agir(vendas.aprovar, acesso, pedido_id, dados, chave)


@rotas.post("/{pedido_id}/liberar", responses=PODE_FALHAR)
def liberar(pedido_id: UUID, dados: Versao, acesso: Liberacao, chave: Chave) -> PedidoVisto:
    return _agir(vendas.liberar, acesso, pedido_id, dados, chave)


@rotas.post("/{pedido_id}/separar", responses=PODE_FALHAR)
def separar(pedido_id: UUID, dados: Versao, acesso: Expedicao, chave: Chave) -> PedidoVisto:
    return _agir(vendas.separar, acesso, pedido_id, dados, chave)


@rotas.post("/{pedido_id}/entregar", responses=PODE_FALHAR)
def entregar(pedido_id: UUID, dados: Versao, acesso: Expedicao, chave: Chave) -> PedidoVisto:
    """Baixa o estoque e cria a conta a receber."""
    return _agir(vendas.entregar, acesso, pedido_id, dados, chave)


@rotas.post("/{pedido_id}/cancelar", responses=PODE_FALHAR)
def cancelar(pedido_id: UUID, dados: Versao, acesso: Edicao, chave: Chave) -> PedidoVisto:
    """Vale até antes da entrega. Devolve a reserva."""
    return _agir(vendas.cancelar, acesso, pedido_id, dados, chave)
