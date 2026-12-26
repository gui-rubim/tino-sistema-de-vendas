from alembic import context

from app.banco import Base, criar_engine
from app.config import Config

engine = criar_engine(Config().database_url)

with engine.connect() as conexao:
    context.configure(connection=conexao, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
