"""As regras depois da leitura: responder as dúvidas e transformar a mensagem em rascunho."""

from datetime import date
from typing import Self
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app import vendas
from app.acesso import Acesso
from app.apelidos import aprender
from app.banco import HOJE
from app.conferencia import Duvida
from app.embalagem import MAIOR_QUANTIDADE, Medida, em_unidades
from app.leituras import leitura_atual, medida_do_produto
from app.modelos import (
    AchadoPor,
    ItemDaMensagem,
    Leitura,
    Mensagem,
    Pedido,
    Produto,
    StatusDaLeitura,
    StatusDoPedido,
)


class RespostaDoItem(BaseModel):
    """Só com o id, confirma o item como está. Cada campo enviado resolve a dúvida dele."""

    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    ignorar: bool = False
    produto_id: UUID | None = None
    quantidade: int | None = Field(None, ge=1, le=MAIOR_QUANTIDADE)
    medida: Medida | None = None

    @model_validator(mode="after")
    def _ignorar_sozinho(self) -> Self:
        if self.ignorar and (self.produto_id or self.quantidade or self.medida):
            raise ValueError("Para ignorar o item, não mande mais nada.")
        return self


class Respostas(BaseModel):
    model_config = ConfigDict(extra="forbid")

    respostas: list[RespostaDoItem] = Field(min_length=1, max_length=100)


def itens_de(acesso: Acesso, mensagem: Mensagem) -> list[ItemDaMensagem]:
    """Na ordem em que aparecem na mensagem."""
    return list(
        acesso.db.scalars(
            select(ItemDaMensagem)
            .where(ItemDaMensagem.mensagem_id == mensagem.id)
            .order_by(ItemDaMensagem.id)
        )
    )


def pedido_de(acesso: Acesso, mensagem: Mensagem) -> UUID | None:
    return acesso.db.scalar(
        select(Pedido.id).where(
            Pedido.mensagem_id == mensagem.id, Pedido.status != StatusDoPedido.CANCELADO
        )
    )


def abrir(acesso: Acesso, mensagem_id: UUID) -> tuple[Mensagem, Leitura]:
    """Trava a mensagem e recusa se ela já virou pedido ou se a IA ainda está lendo."""
    mensagem = acesso.achar(Mensagem, mensagem_id, "Mensagem", travar=True)
    if pedido_de(acesso, mensagem):
        raise HTTPException(409, "Esta mensagem já virou pedido.")
    leitura = leitura_atual(acesso.db, acesso.empresa.id, mensagem.id)
    if leitura.status == StatusDaLeitura.NA_FILA:
        raise HTTPException(409, "A leitura ainda não terminou.")
    return mensagem, leitura


def _responder(
    acesso: Acesso, mensagem: Mensagem, item: ItemDaMensagem, dada: RespostaDoItem
) -> None:
    item.respondido_por = acesso.usuario.id
    item.ignorado = dada.ignorar
    procurado = item.procurado
    if Duvida.MUDOU in item.duvidas:
        # Quem trocou a caneta preta pela azul não chama a azul de "caneta preta".
        item.procurado = ""
    if dada.ignorar:
        item.duvidas = []
        return

    duvidas = {Duvida(duvida) for duvida in item.duvidas} - {Duvida.CONFIRMAR, Duvida.MUDOU}
    if dada.produto_id:
        produto = acesso.achar(Produto, dada.produto_id, "Produto")
        if not produto.ativo:
            raise HTTPException(409, f"{produto.nome} está desativado.")
        if Duvida.PRODUTO in duvidas or produto.id != item.produto_id:
            item.achado_por = AchadoPor.PESSOA
            if item.procurado:
                aprender(acesso, mensagem.cliente_id, item.procurado, produto)
        item.produto_id = produto.id
        duvidas.discard(Duvida.PRODUTO)
        # "2 cx" pode ser caixa neste produto e não fazer sentido no outro.
        item.medida = medida_do_produto(item.trecho, procurado, item.unidade, produto)
    if dada.quantidade:
        item.quantidade = dada.quantidade
        duvidas.discard(Duvida.QUANTIDADE)
    item.medida = dada.medida or item.medida
    # O que ainda está vazio continua em dúvida, mesmo que alguém tenha confirmado.
    if item.produto_id is None:
        duvidas.add(Duvida.PRODUTO)
    if item.quantidade is None:
        duvidas.add(Duvida.QUANTIDADE)
    duvidas.discard(Duvida.MEDIDA)
    if item.produto_id and item.medida is None:
        duvidas.add(Duvida.MEDIDA)
    item.duvidas = sorted(duvidas)


def responder(acesso: Acesso, mensagem_id: UUID, dadas: Respostas) -> Mensagem:
    mensagem, _ = abrir(acesso, mensagem_id)
    itens = {item.id: item for item in itens_de(acesso, mensagem)}
    for dada in dadas.respostas:
        if dada.item_id not in itens:
            raise HTTPException(409, "Esta leitura mudou enquanto você olhava. Abra de novo.")
        _responder(acesso, mensagem, itens[dada.item_id], dada)
    acesso.registrar("respondeu", "mensagem", mensagem.id, depois={"itens": len(dadas.respostas)})
    acesso.db.flush()
    return mensagem


def criar_pedido(acesso: Acesso, mensagem_id: UUID, entrega: date | None) -> Pedido:
    mensagem, leitura = abrir(acesso, mensagem_id)
    itens = [item for item in itens_de(acesso, mensagem) if not item.ignorado]
    if em_duvida := sum(1 for item in itens if item.duvidas):
        raise HTTPException(409, f"Ainda faltam respostas em {em_duvida} dos {len(itens)} itens.")
    if not itens:
        raise HTTPException(409, "Nenhum item foi lido nesta mensagem. Monte o pedido à mão.")

    ids = {item.produto_id for item in itens if item.produto_id}
    por_embalagem = {
        id_: quantas
        for id_, quantas in acesso.db.execute(
            select(Produto.id, Produto.unidades_por_embalagem).where(Produto.id.in_(ids))
        )
    }
    # O mesmo produto em dois lugares da mensagem vira um item só, somado.
    unidades: dict[UUID, int] = {}
    for item in itens:
        assert item.produto_id and item.quantidade and item.medida  # noqa: S101 (o banco garante)
        unidades[item.produto_id] = unidades.get(item.produto_id, 0) + em_unidades(
            item.quantidade, item.medida, por_embalagem[item.produto_id]
        )
    if max(unidades.values()) > MAIOR_QUANTIDADE:
        raise HTTPException(422, "A quantidade de um dos itens é grande demais.")
    hoje = acesso.db.execute(select(HOJE)).scalar_one()
    if entrega is None and leitura.entrega and leitura.entrega >= hoje:
        entrega = leitura.entrega
    return vendas.salvar(
        acesso,
        vendas.DadosDoPedido(
            cliente_id=mensagem.cliente_id,
            itens=[
                vendas.ItemNovo(produto_id=id_, quantidade=quantas)
                for id_, quantas in unidades.items()
            ],
            entrega=entrega,
        ),
        mensagem_id=mensagem.id,
    )
