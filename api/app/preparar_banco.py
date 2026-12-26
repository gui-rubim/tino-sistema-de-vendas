"""Prepara o banco antes de a API subir: cria o usuário dela e aplica as migrações.

Uso: python -m app.preparar_banco
"""

from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config as ConfigDoAlembic
from psycopg import sql
from sqlalchemy import make_url

from app.config import ConfigDoDono

USUARIO_DA_API = "tino_api"
ALEMBIC = ConfigDoAlembic(Path(__file__).parent.parent / "alembic.ini")

PODERES_DEMAIS = """
    select rolsuper or rolbypassrls or rolcreaterole or rolcreatedb
        or exists (select from pg_auth_members where member = pg_roles.oid)
        or exists (select from pg_class where relowner = pg_roles.oid)
    from pg_roles where rolname = %s
"""


def preparar(config: ConfigDoDono) -> None:
    api = make_url(config.database_url)
    if api.username != USUARIO_DA_API or not api.password:
        raise SystemExit(f"DATABASE_URL precisa ter o usuário {USUARIO_DA_API} e uma senha.")

    with psycopg.connect(config.database_url_dono, connect_timeout=5) as dono:
        existe = dono.execute("select from pg_roles where rolname = %s", [USUARIO_DA_API])
        comando = "alter role {} login password {}"
        if existe.fetchone() is None:
            comando = "create role {} login password {}"
        dono.execute(
            sql.SQL(comando).format(sql.Identifier(USUARIO_DA_API), sql.Literal(api.password))
        )

    command.upgrade(ALEMBIC, "head")

    # Com qualquer um destes poderes, a separação entre empresas deixaria de valer.
    with psycopg.connect(config.database_url_dono, connect_timeout=5) as dono:
        if dono.execute(PODERES_DEMAIS, [USUARIO_DA_API]).fetchone() != (False,):
            raise SystemExit(f"O usuário {USUARIO_DA_API} tem poderes demais no banco.")


if __name__ == "__main__":
    preparar(ConfigDoDono())
