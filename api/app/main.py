from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app import (
    apelidos,
    clientes,
    contas,
    demonstracao,
    entrada,
    estoque,
    historico,
    mensagens,
    painel,
    pedidos,
    produtos,
    saude,
    usuarios,
)
from app.banco import criar_engine
from app.config import Config
from app.fila import Trabalhador
from app.ia import Leitor, criar_leitor
from app.protecao import proteger

# O maior pedido, com 100 itens, não chega a 20 mil bytes.
MAIOR_CORPO = 64 * 1024


def criar_app(config: Config | None = None, leitor: Leitor | None = None) -> FastAPI:
    config = config or Config()
    engine = criar_engine(config.database_url)
    transacoes = sessionmaker(engine, expire_on_commit=False)
    leitor = leitor or criar_leitor(config)
    trabalhador = Trabalhador(transacoes, config, leitor) if leitor else None

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        if trabalhador:
            trabalhador.comecar()
        yield
        if trabalhador:
            trabalhador.parar()
        engine.dispose()

    app = FastAPI(
        title="Tino",
        version="0.1.0",
        lifespan=ciclo_de_vida,
        docs_url="/api/docs",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        openapi_url="/api/openapi.json",
        max_body_size=MAIOR_CORPO,
    )
    app.state.engine = engine
    app.state.config = config
    app.state.transacoes = transacoes
    # Vazio quando a leitura com IA está desligada.
    app.state.trabalhador = trabalhador
    app.middleware("http")(proteger)
    for modulo in (
        saude,
        demonstracao,
        entrada,
        painel,
        mensagens,
        pedidos,
        contas,
        clientes,
        apelidos,
        produtos,
        estoque,
        usuarios,
        historico,
    ):
        app.include_router(modulo.rotas, prefix="/api")
    return app
