from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import saude
from app.banco import criar_engine
from app.config import Config


def criar_app(config: Config | None = None) -> FastAPI:
    engine = criar_engine((config or Config()).database_url)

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
        openapi_url="/api/openapi.json",
    )
    app.state.engine = engine
    app.include_router(saude.rotas, prefix="/api")
    return app
