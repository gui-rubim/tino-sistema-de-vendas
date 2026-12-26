"""Como cada cliente chama os produtos. O sistema aprende quando alguém responde uma dúvida."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.acesso import Acesso, exigir
from app.campos import Erro
from app.modelos import ApelidoDoProduto, Cliente, Produto
from app.permissoes import Permissao

rotas = APIRouter(
    prefix="/clientes/{cliente_id}/apelidos",
    tags=["apelidos"],
    responses={401: {"model": Erro}, 403: {"model": Erro}, 404: {"model": Erro}},
)
Edicao = Annotated[Acesso, exigir(Permissao.EDITAR_PEDIDO)]


class ApelidoVisto(BaseModel):
    id: UUID
    texto: str
    produto_id: UUID
    codigo: str
    produto: str
    criado_em: datetime


def aprender(acesso: Acesso, cliente_id: UUID, texto: str, produto: Produto) -> None:
    """Vale a última escolha."""
    apelido = insert(ApelidoDoProduto).values(
        empresa_id=acesso.empresa.id, cliente_id=cliente_id, texto=texto, produto_id=produto.id
    )
    acesso.db.execute(
        apelido.on_conflict_do_update(
            index_elements=["empresa_id", "cliente_id", "texto"],
            set_={"produto_id": produto.id, "criado_em": func.now()},
        )
    )
    acesso.registrar(
        "aprendeu", "apelido", produto.id, depois={"texto": texto, "produto": produto.nome}
    )


@rotas.get("")
def listar(cliente_id: UUID, acesso: Edicao) -> list[ApelidoVisto]:
    acesso.achar(Cliente, cliente_id, "Cliente")
    linhas = acesso.db.execute(
        select(ApelidoDoProduto, Produto)
        .join(
            Produto,
            (Produto.empresa_id == ApelidoDoProduto.empresa_id)
            & (Produto.id == ApelidoDoProduto.produto_id),
        )
        .where(ApelidoDoProduto.cliente_id == cliente_id)
        .order_by(ApelidoDoProduto.texto)
    )
    return [
        ApelidoVisto(
            id=apelido.id,
            texto=apelido.texto,
            produto_id=produto.id,
            codigo=produto.codigo,
            produto=produto.nome,
            criado_em=apelido.criado_em,
        )
        for apelido, produto in linhas
    ]


@rotas.delete("/{apelido_id}", status_code=204)
def apagar(cliente_id: UUID, apelido_id: UUID, acesso: Edicao) -> None:
    """O sistema volta a perguntar na próxima mensagem."""
    acesso.achar(Cliente, cliente_id, "Cliente")
    apelido = acesso.achar(ApelidoDoProduto, apelido_id, "Apelido")
    if apelido.cliente_id != cliente_id:
        raise HTTPException(404, "Apelido não encontrado.")
    acesso.db.delete(apelido)
    acesso.registrar("apagou", "apelido", apelido.id, antes={"texto": apelido.texto})
