from typing import Annotated

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.acesso import Acesso, exigir
from app.main import criar_app
from testes.conftest import EmpresaDeTeste


@pytest.mark.parametrize(
    ("cabecalhos", "passa"),
    [
        ({"Sec-Fetch-Site": "same-origin"}, True),
        ({"Sec-Fetch-Site": "cross-site"}, False),
        ({"Sec-Fetch-Site": "same-site"}, False),
        ({"Sec-Fetch-Site": "cross-site", "Origin": "https://testserver"}, False),
        ({"Origin": "https://testserver"}, True),
        ({"Origin": "https://malandro.com"}, False),
        ({"Origin": "null"}, False),
        ({"Origin": "https://site.exemplo"}, True),
        ({"Origin": "http://site.exemplo"}, False),
        ({"Origin": "https://malandro.com", "X-Forwarded-Host": "malandro.com"}, False),
        ({}, True),
    ],
    ids=str,
)
def test_so_aceita_envio_do_proprio_site(
    empresa: EmpresaDeTeste, cabecalhos: dict[str, str], passa: bool
) -> None:
    cliente = empresa.cliente()

    resposta = cliente.post("/api/sair", headers=cabecalhos)

    assert resposta.status_code == (204 if passa else 403)
    assert cliente.get("/api/eu", headers=cabecalhos).status_code == (401 if passa else 200)


def test_ninguem_no_caminho_guarda_as_respostas(app: FastAPI, empresa: EmpresaDeTeste) -> None:
    for caminho in ("/api/eu", "/api/historico", "/api/saude"):
        assert empresa.cliente().get(caminho).headers["cache-control"] == "no-store"


def test_nao_diz_que_deu_certo_se_o_banco_recusar_no_fim(empresa: EmpresaDeTeste) -> None:
    """A recusa acontece só ao gravar, depois de a rota já ter devolvido a resposta."""
    app = criar_app()

    @app.post("/api/recusada")
    def recusada(acesso: Annotated[Acesso, exigir()]) -> str:
        acesso.db.execute(text("create temp table t (n int unique deferrable initially deferred)"))
        acesso.db.execute(text("insert into t values (1), (1)"))
        return "deu certo"

    cliente = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    cliente.cookies = empresa.cliente().cookies

    assert cliente.post("/api/recusada").status_code == 500
