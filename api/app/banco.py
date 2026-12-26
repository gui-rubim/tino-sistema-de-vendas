from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Date,
    DateTime,
    Engine,
    MetaData,
    Numeric,
    Text,
    cast,
    create_engine,
    func,
    insert,
    make_url,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Session

# O dia de quem usa o sistema. Em UTC, depois das 21h já seria amanhã.
HOJE = cast(func.timezone("America/Sao_Paulo", func.now()), Date)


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
        # Um erro do banco vai para o registro, e os valores seriam dados de clientes.
        hide_parameters=True,
    )


def informar_empresa(db: Session, empresa_id: UUID) -> None:
    """Diz ao banco de qual empresa é esta transação. Sem isso, nenhuma linha aparece.

    O valor vale só até o fim da transação, então não sobra para quem usar a conexão depois.
    """
    db.execute(select(func.set_config("app.empresa_id", str(empresa_id), True)))


def gravar_em_lote(db: Session, linhas: Sequence[Base]) -> None:
    """Grava várias linhas da mesma tabela em uma ida só ao banco.

    Com `db.add_all` seria uma ida por linha, para trazer de volta o id que o banco criou. Aqui o
    id não volta: serve para linhas que ninguém vai usar em seguida. Todas precisam ter os mesmos
    campos preenchidos.
    """
    if linhas:
        campos = [
            {campo: valor for campo, valor in vars(linha).items() if not campo.startswith("_")}
            for linha in linhas
        ]
        db.execute(insert(type(linhas[0])), campos)
