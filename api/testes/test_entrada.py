from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import Response
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.acesso import COOKIE, hash_do_token
from app.entrada import TENTATIVAS
from app.modelos import Papel, Sessao, TentativaDeEntrada, Usuario
from testes.conftest import SENHA, CriarEmpresa, EmpresaDeTeste, navegador


def _entrar(app: FastAPI, alvo: EmpresaDeTeste, **mudancas: str) -> Response:
    dados = {
        "empresa": alvo.empresa.apelido,
        "email": alvo.usuarios[Papel.VENDEDOR].email,
        "senha": SENHA,
    }
    resposta: Response = navegador(app).post("/api/entrar", json=dados | mudancas)
    return resposta


def test_entra_ve_quem_e_e_sai(app: FastAPI, empresa: EmpresaDeTeste) -> None:
    cliente = navegador(app)
    vendedor = empresa.usuarios[Papel.VENDEDOR]
    resposta = cliente.post(
        "/api/entrar",
        # Espaço e maiúscula não atrapalham quem digita no celular.
        json={
            "empresa": f" {empresa.empresa.apelido.upper()} ",
            "email": vendedor.email.upper(),
            "senha": SENHA,
        },
    )

    assert resposta.status_code == 200
    eu = resposta.json()
    assert eu == cliente.get("/api/eu").json()
    assert eu["nome"] == vendedor.nome
    assert eu["papel"] == "vendedor"
    assert eu["permissoes"] == ["aprovar_pedido", "editar_pedido", "ver_clientes_e_precos"]
    assert eu["empresa"]["apelido"] == empresa.empresa.apelido

    token = cliente.cookies[COOKIE]
    assert cliente.post("/api/sair").status_code == 204
    cliente.cookies.set(COOKIE, token)
    assert cliente.get("/api/eu").status_code == 401, "Sair precisa valer no servidor também."


def test_cookie_e_protegido_e_o_banco_nao_guarda_o_token(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    resposta = _entrar(app, empresa)

    cookie = resposta.headers["set-cookie"]
    for protecao in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api"):
        assert protecao in cookie
    token = resposta.cookies[COOKIE]
    with Session(dono) as db:
        assert db.get(Sessao, hash_do_token(token))
        assert db.get(Sessao, token.encode()) is None


@pytest.mark.parametrize(
    "mudanca",
    [
        {"senha": "senha errada 123"},
        {"email": "ninguem@exemplo.com"},
        {"empresa": "empresa-que-nao-existe"},
    ],
    ids=lambda mudanca: next(iter(mudanca)),
)
def test_erro_nao_revela_o_que_estava_errado(
    app: FastAPI, empresa: EmpresaDeTeste, mudanca: dict[str, str]
) -> None:
    resposta = _entrar(app, empresa, **mudanca)

    assert resposta.status_code == 401
    assert resposta.json() == {"detail": "Empresa, e-mail ou senha incorretos."}
    assert "set-cookie" not in resposta.headers


def test_senha_de_uma_empresa_nao_entra_em_outra(
    app: FastAPI, empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    assert _entrar(app, empresa, empresa=outra.empresa.apelido).status_code == 401


def test_usuario_sem_senha_nao_entra(app: FastAPI, dono: Engine, empresa: EmpresaDeTeste) -> None:
    with Session(dono) as db, db.begin():
        db.execute(
            update(Usuario).where(Usuario.empresa_id == empresa.empresa.id).values(senha_hash=None)
        )
    for senha in ("", "senha de ninguém", SENHA):
        assert _entrar(app, empresa, senha=senha).status_code == 401


def test_limite_de_tentativas_vale_mesmo_com_varias_ao_mesmo_tempo(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    with ThreadPoolExecutor(8) as varios:
        tentativas = range(TENTATIVAS + 5)
        codigos = list(
            varios.map(lambda _: _entrar(app, empresa, senha="errada").status_code, tentativas)
        )
    assert sorted(codigos) == [401] * TENTATIVAS + [429] * 5

    assert _entrar(app, empresa).status_code == 429, "Nem a senha certa entra durante a espera."
    gerente = empresa.usuarios[Papel.GERENTE].email
    assert _entrar(app, empresa, email=gerente).status_code == 200, "Só a conta visada espera."

    with Session(dono) as db, db.begin():
        db.execute(
            update(TentativaDeEntrada).values(desde=datetime.now(UTC) - timedelta(minutes=16))
        )
    assert _entrar(app, empresa).status_code == 200


def test_acertar_zera_as_tentativas(app: FastAPI, empresa: EmpresaDeTeste) -> None:
    for _ in range(2):
        for _ in range(TENTATIVAS - 1):
            assert _entrar(app, empresa, senha="errada").status_code == 401
        assert _entrar(app, empresa).status_code == 200


def test_sessao_vencida_nao_vale(dono: Engine, empresa: EmpresaDeTeste) -> None:
    cliente = empresa.cliente()
    assert cliente.get("/api/eu").status_code == 200
    with Session(dono) as db, db.begin():
        db.execute(
            update(Sessao)
            .where(Sessao.empresa_id == empresa.empresa.id)
            .values(vence_em=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert cliente.get("/api/eu").status_code == 401


def test_empresa_vencida_nao_entra_nem_continua(app: FastAPI, nova_empresa: CriarEmpresa) -> None:
    vencida = nova_empresa(vence_em=datetime.now(UTC) - timedelta(seconds=1))
    assert vencida.cliente().get("/api/eu").status_code == 401
    assert _entrar(app, vencida).status_code == 401


def test_entrar_limpa_sessoes_vencidas(app: FastAPI, dono: Engine, empresa: EmpresaDeTeste) -> None:
    velha = hash_do_token(empresa.tokens[Papel.ESTOQUE])
    with Session(dono) as db, db.begin():
        db.execute(
            update(Sessao)
            .where(Sessao.token_hash == velha)
            .values(vence_em=datetime.now(UTC) - timedelta(days=1))
        )
    _entrar(app, empresa)
    with Session(dono) as db:
        restantes = db.scalars(
            select(Sessao.token_hash).where(Sessao.empresa_id == empresa.empresa.id)
        ).all()
    assert velha not in restantes
    assert hash_do_token(empresa.tokens[Papel.GERENTE]) in restantes
