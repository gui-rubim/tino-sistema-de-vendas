from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config import Config
from app.main import criar_app


def test_responde_com_a_hora_do_banco() -> None:
    with TestClient(criar_app()) as cliente:
        resposta = cliente.get("/api/saude")

    assert resposta.status_code == 200
    assert resposta.json()["banco"] == "ok"
    assert resposta.json()["hora_do_banco"]


def test_avisa_quando_o_banco_esta_fora() -> None:
    sem_banco = Config(database_url="postgresql://ninguem@127.0.0.1:1/nada")

    with TestClient(criar_app(sem_banco)) as cliente:
        resposta = cliente.get("/api/saude")

    assert resposta.status_code == 503
    assert resposta.json() == {"banco": "fora", "hora_do_banco": None, "versao": "local"}


def test_reconecta_depois_que_o_banco_derruba_a_conexao(dono: Engine) -> None:
    app = criar_app()
    with TestClient(app) as cliente:
        assert cliente.get("/api/saude").status_code == 200
        with dono.connect() as outra:
            outra.exec_driver_sql(
                "select pg_terminate_backend(pid) from pg_stat_activity"
                " where datname = current_database() and pid <> pg_backend_pid()"
            )
        assert cliente.get("/api/saude").status_code == 200
