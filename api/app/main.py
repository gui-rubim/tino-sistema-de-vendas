from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app import (
    clientes,
    contas,
    entrada,
    estoque,
    historico,
    painel,
    pedidos,
    produtos,
    saude,
    usuarios,
)
from app.banco import criar_engine
from app.config import Config
from app.protecao import proteger


def criar_app(config: Config | None = None) -> FastAPI:
    config = config or Config()
    engine = criar_engine(config.database_url)

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="Tino",
        version="0.1.0",
        lifespan=ciclo_de_vida,
        docs_url="/api/docs",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.engine = engine
    app.state.endereco_do_site = config.endereco_do_site
    app.state.transacoes = sessionmaker(engine, expire_on_commit=False)
    app.middleware("http")(proteger)
    for modulo in (
        saude,
        entrada,
        painel,
        pedidos,
        contas,
        clientes,
        produtos,
        estoque,
        usuarios,
        historico,
    ):
        app.include_router(modulo.rotas, prefix="/api")
    return app
