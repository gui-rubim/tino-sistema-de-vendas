from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

rotas = APIRouter(tags=["saude"])


class Saude(BaseModel):
    banco: Literal["ok", "fora"]
    hora_do_banco: datetime | None
    versao: str


@rotas.get("/saude", responses={503: {"model": Saude}})
def ver_saude(request: Request, response: Response) -> Saude:
    """Diz se a API está no ar, em que versão, e se o banco responde."""
    engine: Engine = request.app.state.engine
    versao: str = request.app.state.config.versao
    try:
        with engine.connect() as conexao:
            hora = conexao.scalar(text("select now()"))
            return Saude(banco="ok", hora_do_banco=hora, versao=versao)
    except OperationalError:
        response.status_code = 503
        return Saude(banco="fora", hora_do_banco=None, versao=versao)
