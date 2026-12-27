from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.modelos import Papel, Usuario
from testes.conftest import EmpresaDeTeste, navegador

NOVA = {"nome": "Bia", "email": "bia@exemplo.com", "papel": "estoque", "senha": "senha da bia 1"}


def test_gerente_cria_e_a_pessoa_entra(app: FastAPI, empresa: EmpresaDeTeste) -> None:
    resposta = empresa.cliente().post("/api/usuarios", json=NOVA)

    assert resposta.status_code == 201
    assert "senha" not in resposta.text
    entrada = {
        "empresa": empresa.empresa.apelido,
        "email": NOVA["email"],
        "senha": NOVA["senha"],
    }
    assert navegador(app).post("/api/entrar", json=entrada).json()["papel"] == "estoque"


def test_email_so_repete_em_empresas_diferentes(
    empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    assert empresa.cliente().post("/api/usuarios", json=NOVA).status_code == 201
    assert empresa.cliente().post("/api/usuarios", json=NOVA).status_code == 409
    assert outra.cliente().post("/api/usuarios", json=NOVA).status_code == 201


@pytest.mark.parametrize(
    "mudanca",
    [
        {"nome": "  "},
        {"nome": "a\x00b"},
        {"nome": "a" * 121},
        {"email": "sem-arroba"},
        {"papel": "dono"},
        {"senha": "curta"},
        {"senha": "a" * 129},
    ],
    ids=str,
)
def test_recusa_dado_invalido(empresa: EmpresaDeTeste, mudanca: dict[str, str]) -> None:
    assert empresa.cliente().post("/api/usuarios", json=NOVA | mudanca).status_code == 422


def test_mudar_perfil_vale_na_hora(empresa: EmpresaDeTeste) -> None:
    vendedor = empresa.cliente(Papel.VENDEDOR)
    caminho = f"/api/usuarios/{empresa.usuarios[Papel.VENDEDOR].id}"
    assert vendedor.get("/api/usuarios").status_code == 403

    assert empresa.cliente().patch(caminho, json={"papel": "gerente"}).status_code == 200

    assert vendedor.get("/api/usuarios").status_code == 200


def test_desativar_encerra_as_sessoes(app: FastAPI, dono: Engine, empresa: EmpresaDeTeste) -> None:
    vendedor = empresa.cliente(Papel.VENDEDOR)
    caminho = f"/api/usuarios/{empresa.usuarios[Papel.VENDEDOR].id}"

    assert empresa.cliente().patch(caminho, json={"ativo": False}).json()["ativo"] is False
    assert vendedor.get("/api/eu").status_code == 401

    empresa.cliente().patch(caminho, json={"ativo": True})
    assert vendedor.get("/api/eu").status_code == 401, "Reativar não devolve a sessão antiga."
    assert empresa.cliente(Papel.ESTOQUE).get("/api/eu").status_code == 200


@pytest.mark.parametrize("mudanca", [{"ativo": False}, {"papel": "vendedor"}], ids=str)
def test_empresa_nao_fica_sem_gerente(empresa: EmpresaDeTeste, mudanca: dict[str, object]) -> None:
    gerente = empresa.cliente()
    caminho = f"/api/usuarios/{empresa.usuarios[Papel.GERENTE].id}"

    assert gerente.patch(caminho, json=mudanca).status_code == 409

    assert gerente.get("/api/eu").json()["papel"] == "gerente"
    assert [evento["acao"] for evento in gerente.get("/api/historico").json()] == ["criou"]


def test_dois_gerentes_se_tirando_ao_mesmo_tempo(dono: Engine, empresa: EmpresaDeTeste) -> None:
    ana, bia = empresa.usuarios[Papel.GERENTE], empresa.usuarios[Papel.VENDEDOR]
    for _ in range(5):
        with Session(dono) as db, db.begin():
            for pessoa in db.scalars(select(Usuario).where(Usuario.id.in_([ana.id, bia.id]))):
                pessoa.papel = Papel.GERENTE
        largada = Barrier(2)

        def tirar(quem: Papel, alvo: Usuario, largada: Barrier = largada) -> int:
            cliente = empresa.cliente(quem)
            largada.wait()
            mudanca = {"papel": "financeiro"}
            return int(cliente.patch(f"/api/usuarios/{alvo.id}", json=mudanca).status_code)

        with ThreadPoolExecutor(2) as dois:
            codigos = {
                dois.submit(tirar, Papel.GERENTE, bia).result,
                dois.submit(tirar, Papel.VENDEDOR, ana).result,
            }
            resultado = sorted(codigo() for codigo in codigos)

        # Quem perde a corrida descobre na hora ou já nem é mais gerente.
        assert resultado in ([200, 403], [200, 409])


def test_historico_diz_quem_mudou_o_que(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    vendedor = empresa.usuarios[Papel.VENDEDOR]
    caminho = f"/api/usuarios/{vendedor.id}"
    gerente.patch(caminho, json={"papel": "estoque", "nome": vendedor.nome})
    gerente.patch(caminho, json={"papel": "estoque"})  # Nada muda, nada é registrado.
    gerente.post("/api/usuarios", json=NOVA)

    criou, mudou, empresa_criada = gerente.get("/api/historico").json()

    assert mudou["quem"] == empresa.usuarios[Papel.GERENTE].nome
    assert (mudou["acao"], mudou["alvo"], mudou["alvo_id"]) == (
        "mudou",
        "usuario",
        str(vendedor.id),
    )
    assert (mudou["antes"], mudou["depois"]) == ({"papel": "vendedor"}, {"papel": "estoque"})
    assert criou["depois"] == {campo: NOVA[campo] for campo in ("nome", "email", "papel")}
    assert empresa_criada["quem"] is None


def test_historico_vem_em_paginas(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    caminho = f"/api/usuarios/{empresa.usuarios[Papel.VENDEDOR].id}"
    for numero in range(4):
        gerente.patch(caminho, json={"nome": f"Nome {numero}"})

    todos = gerente.get("/api/historico").json()
    primeira = gerente.get("/api/historico", params={"limite": 2}).json()
    segunda = gerente.get(
        "/api/historico", params={"limite": 10, "antes_de": primeira[-1]["id"]}
    ).json()

    assert len(todos) == 5
    assert primeira + segunda == todos
    assert gerente.get("/api/historico", params={"limite": 101}).status_code == 422


def test_historico_de_uma_coisa_so(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    vendedor, estoque = empresa.usuarios[Papel.VENDEDOR], empresa.usuarios[Papel.ESTOQUE]
    for usuario in (vendedor, estoque):
        gerente.patch(f"/api/usuarios/{usuario.id}", json={"nome": "Outro nome"})

    eventos = gerente.get("/api/historico", params={"alvo_id": str(vendedor.id)}).json()

    assert [(evento["acao"], evento["alvo_id"]) for evento in eventos] == [
        ("mudou", str(vendedor.id))
    ]
