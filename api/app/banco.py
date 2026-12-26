from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Engine,
    MetaData,
    Numeric,
    Text,
    create_engine,
    func,
    make_url,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    # Nomes fixos para as regras do banco, para a migração conseguir alterá-las depois.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        str: Text,
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        # Dinheiro. Nunca em ponto flutuante, que erra centavos.
        Decimal: Numeric(12, 2),
    }


def criar_engine(url: str) -> Engine:
    return create_engine(
        make_url(url).set(drivername="postgresql+psycopg"),
        # O banco publicado pausa sem uso e derruba as conexões: testar antes de usar.
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )


def informar_empresa(db: Session, empresa_id: UUID) -> None:
    """Diz ao banco de qual empresa é esta transação. Sem isso, nenhuma linha aparece.

    O valor vale só até o fim da transação, então não sobra para quem usar a conexão depois.
    """
    db.execute(select(func.set_config("app.empresa_id", str(empresa_id), True)))
