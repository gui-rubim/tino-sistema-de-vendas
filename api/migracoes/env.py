from alembic import context

import app.modelos  # noqa: F401 (registra as tabelas em Base)
from app.banco import Base, criar_engine
from app.config import ConfigDoDono

engine = criar_engine(ConfigDoDono().database_url_dono)

with engine.connect() as conexao:
    context.configure(connection=conexao, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
