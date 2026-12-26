"""As regras do pedido, do rascunho à entrega.

As travas são sempre na ordem pedido, cliente, estoque. Mudar a ordem em um lugar só faz duas
pessoas ficarem esperando uma pela outra.
"""

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Self
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.acesso import Acesso
from app.banco import HOJE, gravar_em_lote
from app.campos import Porcentagem
from app.embalagem import MAIOR_QUANTIDADE, Medida, em_unidades
from app.estoque import SemEstoque, mover
from app.modelos import (
    Cliente,
    Conta,
    Contador,
    ItemDoPedido,
    Pedido,
    PrecoDoCliente,
    Produto,
    StatusDoPedido,
    TipoDeMovimentacao,
)

# Acima disso, em porcentagem, só com o gerente.
DESCONTO_LIVRE = Decimal(10)
MAIOR_TOTAL = Decimal("9999999999.99")

_S = StatusDoPedido
# De onde cada ação pode sair. O que não está aqui não existe.
SAI_DE = {
    "editar": {_S.RASCUNHO},
    "aprovar": {_S.RASCUNHO},
    "liberar": {_S.AGUARDANDO_LIBERACAO},
    "separar": {_S.APROVADO},
    "entregar": {_S.SEPARADO},
    "cancelar": {_S.RASCUNHO, _S.AGUARDANDO_LIBERACAO, _S.APROVADO, _S.SEPARADO},
}
COM_RESERVA = (_S.APROVADO, _S.SEPARADO)


class ItemNovo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    produto_id: UUID
    quantidade: int = Field(ge=1, le=MAIOR_QUANTIDADE)
    medida: Medida = Medida.UNIDADE


class DadosDoPedido(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cliente_id: UUID
    itens: list[ItemNovo] = Field(min_length=1, max_length=100)
    desconto: Porcentagem = Decimal("0.00")
    entrega: date | None = None

    @model_validator(mode="after")
    def _sem_produto_repetido(self) -> Self:
        if len({item.produto_id for item in self.itens}) < len(self.itens):
            raise ValueError("O mesmo produto aparece duas vezes.")
        return self


def somar(itens: Iterable[tuple[int, Decimal]], desconto: Decimal) -> tuple[Decimal, Decimal]:
    """O subtotal e o total. O arredondamento é um só, no fim."""
    subtotal = sum((quantidade * preco for quantidade, preco in itens), Decimal(0))
    total = subtotal * (100 - desconto) / 100
    return subtotal, total.quantize(Decimal("0.01"), ROUND_HALF_UP)


def motivos_para_liberar(
    usado: Decimal, limite: Decimal, total: Decimal, desconto: Decimal
) -> list[str]:
    """Vazio quando o vendedor pode aprovar sozinho."""
    motivos = []
    if usado + total > limite:
        motivos.append("credito")
    if desconto > DESCONTO_LIVRE:
        motivos.append("desconto")
    return motivos


def vencimento(entregue: date, prazo_em_dias: int) -> date:
    return entregue + timedelta(days=prazo_em_dias)


def credito_usado(db: Session, cliente: Cliente) -> Decimal:
    """Contas abertas mais pedidos aprovados que ainda não foram entregues.

    É uma busca só de propósito: em duas, um pedido entregue no meio sumiria da conta.
    """
    contas = select(func.coalesce(func.sum(Conta.valor), 0)).where(
        Conta.empresa_id == cliente.empresa_id,
        Conta.cliente_id == cliente.id,
        Conta.paga_em.is_(None),
    )
    pedidos = select(func.coalesce(func.sum(Pedido.total), 0)).where(
        Pedido.empresa_id == cliente.empresa_id,
        Pedido.cliente_id == cliente.id,
        Pedido.status.in_(COM_RESERVA),
    )
    return db.execute(select(contas.scalar_subquery() + pedidos.scalar_subquery())).scalar_one()


def _proximo_numero(acesso: Acesso) -> int:
    return acesso.db.execute(
        insert(Contador)
        .values(empresa_id=acesso.empresa.id, pedidos=1)
        .on_conflict_do_update(
            index_elements=[Contador.empresa_id], set_={"pedidos": Contador.pedidos + 1}
        )
        .returning(Contador.pedidos)
    ).scalar_one()


def _cliente_ativo(acesso: Acesso, cliente_id: UUID, *, travar: bool = False) -> Cliente:
    cliente = acesso.achar(Cliente, cliente_id, "Cliente", travar=travar)
    if not cliente.ativo:
        raise HTTPException(409, f"{cliente.nome} está desativado.")
    return cliente


def _precos(acesso: Acesso, dados: DadosDoPedido) -> dict[UUID, tuple[Produto, Decimal]]:
    """Cada produto com o preço que vale para o cliente."""
    achados = {
        produto.id: (produto, proprio or produto.preco)
        for produto, proprio in acesso.db.execute(
            select(Produto, PrecoDoCliente.preco)
            .outerjoin(
                PrecoDoCliente,
                (PrecoDoCliente.empresa_id == Produto.empresa_id)
                & (PrecoDoCliente.produto_id == Produto.id)
                & (PrecoDoCliente.cliente_id == dados.cliente_id),
            )
            .where(Produto.id.in_([item.produto_id for item in dados.itens]))
        )
    }
    if len(achados) < len(dados.itens):
        raise HTTPException(404, "Produto não encontrado.")
    _recusar_desativados(produto for produto, _ in achados.values())
    return achados


def _recusar_desativados(produtos: Iterable[Produto]) -> None:
    if fora := sorted(produto.nome for produto in produtos if not produto.ativo):
        raise HTTPException(409, f"Desativado: {', '.join(fora)}.")


def _abrir(acesso: Acesso, pedido_id: UUID, versao: int, acao: str) -> Pedido:
    """Trava o pedido e confere se a pessoa via a versão atual e se a ação existe nesta etapa."""
    pedido = acesso.achar(Pedido, pedido_id, "Pedido", travar=True)
    if pedido.versao != versao:
        raise HTTPException(409, "Este pedido mudou enquanto você olhava. Abra de novo.")
    if pedido.status not in SAI_DE[acao]:
        etapa = pedido.status.replace("_", " ")
        raise HTTPException(409, f"Não dá para {acao} um pedido que está em: {etapa}.")
    return pedido


def salvar(
    acesso: Acesso,
    dados: DadosDoPedido,
    pedido_id: UUID | None = None,
    versao: int = 0,
    mensagem_id: UUID | None = None,
) -> Pedido:
    """Cria ou troca o rascunho inteiro, com os preços de agora."""
    if pedido_id:
        pedido = _abrir(acesso, pedido_id, versao, "editar")
    else:
        pedido = Pedido(
            empresa_id=acesso.empresa.id,
            criado_por=acesso.usuario.id,
            mensagem_id=mensagem_id,
            versao=0,
        )
    _cliente_ativo(acesso, dados.cliente_id)
    precos = _precos(acesso, dados)

    itens = [
        ItemDoPedido(
            empresa_id=acesso.empresa.id,
            produto_id=item.produto_id,
            quantidade=em_unidades(
                item.quantidade, item.medida, precos[item.produto_id][0].unidades_por_embalagem
            ),
            preco=precos[item.produto_id][1],
        )
        for item in dados.itens
    ]
    _, total = somar(((item.quantidade, item.preco) for item in itens), dados.desconto)
    if total > MAIOR_TOTAL:
        raise HTTPException(422, "O total do pedido é grande demais.")

    antes = {"total": pedido.total, "desconto": pedido.desconto} if pedido_id else None
    pedido.cliente_id = dados.cliente_id
    pedido.status = _S.RASCUNHO
    pedido.desconto = dados.desconto
    pedido.entrega = dados.entrega
    pedido.total = total
    pedido.versao += 1
    if pedido_id:
        acesso.db.execute(delete(ItemDoPedido).where(ItemDoPedido.pedido_id == pedido_id))
    else:
        pedido.numero = _proximo_numero(acesso)
        acesso.db.add(pedido)
    acesso.db.flush()
    for item in itens:
        item.pedido_id = pedido.id
    gravar_em_lote(acesso.db, itens)
    acesso.registrar(
        "mudou" if pedido_id else "criou",
        "pedido",
        pedido.id,
        antes=antes,
        depois={"numero": pedido.numero, "total": total, "desconto": dados.desconto},
    )
    return pedido


def _passar_para(
    acesso: Acesso, pedido: Pedido, novo: StatusDoPedido, fez: str, **mais: object
) -> Pedido:
    antes = pedido.status
    pedido.status = novo
    pedido.versao += 1
    acesso.registrar(
        fez,
        "pedido",
        pedido.id,
        antes={"status": antes},
        depois={"numero": pedido.numero, "status": novo} | mais,
    )
    return pedido


def _quantidades(acesso: Acesso, pedido: Pedido) -> dict[UUID, int]:
    linhas = acesso.db.execute(
        select(ItemDoPedido.produto_id, ItemDoPedido.quantidade).where(
            ItemDoPedido.pedido_id == pedido.id
        )
    )
    return {produto_id: quantidade for produto_id, quantidade in linhas}


def _reservar(acesso: Acesso, pedido: Pedido) -> None:
    quantidades = _quantidades(acesso, pedido)
    produtos = {
        produto.id: produto
        for produto in acesso.db.scalars(select(Produto).where(Produto.id.in_(quantidades)))
    }
    _recusar_desativados(produtos.values())
    try:
        mover(acesso, TipoDeMovimentacao.RESERVA, quantidades, pedido_id=pedido.id)
    except SemEstoque as erro:
        faltou = sorted(
            f"{produtos[id_].nome} (tem {tem}, precisa de {quantidades[id_]})"
            for id_, tem in erro.disponivel.items()
        )
        raise HTTPException(409, f"Falta estoque: {'; '.join(faltou)}.") from erro
    pedido.aprovado_em = acesso.db.scalar(select(func.now()))


def aprovar(acesso: Acesso, pedido_id: UUID, versao: int) -> Pedido:
    """Reserva o estoque, ou manda para o gerente se passar do crédito ou do desconto."""
    pedido = _abrir(acesso, pedido_id, versao, "aprovar")
    if pedido.total <= 0:
        raise HTTPException(409, "O total do pedido precisa ser maior que zero.")
    # Com o cliente travado, outro pedido dele só é conferido depois que este terminar.
    cliente = _cliente_ativo(acesso, pedido.cliente_id, travar=True)

    motivos = motivos_para_liberar(
        credito_usado(acesso.db, cliente), cliente.limite_de_credito, pedido.total, pedido.desconto
    )
    if motivos:
        pedido.motivos_da_liberacao = motivos
        return _passar_para(
            acesso, pedido, _S.AGUARDANDO_LIBERACAO, "pediu_liberacao", motivos=motivos
        )
    _reservar(acesso, pedido)
    return _passar_para(acesso, pedido, _S.APROVADO, "aprovou")


def liberar(acesso: Acesso, pedido_id: UUID, versao: int) -> Pedido:
    """O gerente aceita passar do limite. O estoque só é reservado agora."""
    pedido = _abrir(acesso, pedido_id, versao, "liberar")
    _cliente_ativo(acesso, pedido.cliente_id, travar=True)
    _reservar(acesso, pedido)
    return _passar_para(acesso, pedido, _S.APROVADO, "liberou")


def separar(acesso: Acesso, pedido_id: UUID, versao: int) -> Pedido:
    pedido = _abrir(acesso, pedido_id, versao, "separar")
    return _passar_para(acesso, pedido, _S.SEPARADO, "separou")


def entregar(acesso: Acesso, pedido_id: UUID, versao: int) -> Pedido:
    """Baixa o estoque e cria a conta a receber."""
    pedido = _abrir(acesso, pedido_id, versao, "entregar")
    quantidades = _quantidades(acesso, pedido)
    mover(acesso, TipoDeMovimentacao.ENTREGA, quantidades, pedido_id=pedido.id)
    cliente = acesso.achar(Cliente, pedido.cliente_id, "Cliente")
    agora, hoje = acesso.db.execute(select(func.now(), HOJE)).one()
    pedido.entregue_em = agora
    acesso.db.add(
        Conta(
            empresa_id=acesso.empresa.id,
            pedido_id=pedido.id,
            cliente_id=cliente.id,
            valor=pedido.total,
            vencimento=vencimento(hoje, cliente.prazo_em_dias),
        )
    )
    return _passar_para(acesso, pedido, _S.ENTREGUE, "entregou")


def cancelar(acesso: Acesso, pedido_id: UUID, versao: int) -> Pedido:
    pedido = _abrir(acesso, pedido_id, versao, "cancelar")
    if pedido.status in COM_RESERVA:
        quantidades = _quantidades(acesso, pedido)
        mover(acesso, TipoDeMovimentacao.DEVOLUCAO, quantidades, pedido_id=pedido.id)
    return _passar_para(acesso, pedido, _S.CANCELADO, "cancelou")
