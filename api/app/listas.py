"""Busca e páginas, iguais em todas as listas."""

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, Row, Select, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.campos import TextoCurto


class Filtro(BaseModel):
    model_config = ConfigDict(extra="forbid")

    busca: TextoCurto = ""
    pagina: int = Field(1, ge=1, le=10_000)
    por_pagina: int = Field(50, ge=1, le=100)


class FiltroDeCadastro(Filtro):
    ativo: bool | None = None


class Pagina[T](BaseModel):
    itens: list[T]
    total: int


def contem(busca: str, *colunas: InstrumentedAttribute[str]) -> ColumnElement[bool]:
    """Procura o texto em qualquer uma das colunas, sem ligar para acento nem maiúscula."""
    # "%" e "_" são curingas do banco. Aqui são só letras que a pessoa digitou.
    texto = busca.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    procurado = func.unaccent(f"%{texto}%")
    return or_(*(func.unaccent(coluna).ilike(procurado, escape="\\") for coluna in colunas))


def paginar[*Colunas](
    db: Session, consulta: Select[*Colunas], filtro: Filtro
) -> tuple[list[Row[*Colunas]], int]:
    todas = consulta.order_by(None).subquery()
    total = db.scalar(select(func.count()).select_from(todas)) or 0
    inicio = (filtro.pagina - 1) * filtro.por_pagina
    return list(db.execute(consulta.limit(filtro.por_pagina).offset(inicio)).all()), total
