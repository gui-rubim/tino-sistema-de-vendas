from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.acesso import Acesso, exigir
from app.campos import Erro
from app.modelos import Evento, Usuario
from app.permissoes import Permissao

rotas = APIRouter(
    prefix="/historico",
    tags=["historico"],
    responses={401: {"model": Erro}, 403: {"model": Erro}},
)


class EventoVisto(BaseModel):
    id: UUID
    quem: str | None
    acao: str
    alvo: str
    alvo_id: UUID
    antes: dict[str, Any] | None
    depois: dict[str, Any] | None
    criado_em: datetime


@rotas.get("")
def listar(
    acesso: Annotated[Acesso, exigir(Permissao.HISTORICO_E_USUARIOS)],
    antes_de: Annotated[UUID | None, Query(description="Id do último evento já visto.")] = None,
    alvo_id: Annotated[UUID | None, Query(description="Só o que aconteceu com ele.")] = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[EventoVisto]:
    """Do mais novo para o mais antigo. Os ids seguem a ordem de criação."""
    busca = (
        select(Evento, Usuario.nome)
        .outerjoin(
            Usuario,
            (Usuario.empresa_id == Evento.empresa_id) & (Usuario.id == Evento.usuario_id),
        )
        .order_by(Evento.id.desc())
        .limit(limite)
    )
    if antes_de:
        busca = busca.where(Evento.id < antes_de)
    if alvo_id:
        busca = busca.where(Evento.alvo_id == alvo_id)
    return [
        EventoVisto(
            id=evento.id,
            quem=quem,
            acao=evento.acao,
            alvo=evento.alvo,
            alvo_id=evento.alvo_id,
            antes=evento.antes,
            depois=evento.depois,
            criado_em=evento.criado_em,
        )
        for evento, quem in acesso.db.execute(busca)
    ]
