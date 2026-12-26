from datetime import date, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.banco import HOJE
from app.modelos import Conta, Papel, StatusDoPedido
from testes.conftest import EmpresaDeTeste, nova_chave

S = StatusDoPedido


@pytest.fixture
def hoje(dono: Engine) -> date:
    with dono.connect() as conexao:
        return conexao.execute(select(HOJE)).scalar_one()


def contas(empresa: EmpresaDeTeste, **parametros: Any) -> list[dict[str, Any]]:
    return list(
        empresa.cliente(Papel.FINANCEIRO).get("/api/contas", params=parametros).json()["itens"]
    )


def vencer(dono: Engine, empresa: EmpresaDeTeste, pedido: dict[str, Any], dia: date) -> None:
    with Session(dono) as db, db.begin():
        db.execute(
            update(Conta)
            .where(Conta.empresa_id == empresa.empresa.id, Conta.pedido_id == pedido["id"])
            .values(vencimento=dia)
        )


def test_vencida_sai_da_data(dono: Engine, empresa: EmpresaDeTeste, hoje: date) -> None:
    normal, vence_hoje, atrasada = [empresa.pedido_em(S.ENTREGUE) for _ in range(3)]
    vencer(dono, empresa, vence_hoje, hoje)
    vencer(dono, empresa, atrasada, hoje - timedelta(days=3))

    vistas = [(c["pedido"], c["situacao"], c["dias_de_atraso"]) for c in contas(empresa)]

    assert vistas == [
        (atrasada["numero"], "vencida", 3),
        (vence_hoje["numero"], "a_vencer", 0),
        (normal["numero"], "a_vencer", 0),
    ]
    assert contas(empresa)[2]["vencimento"] == str(hoje + timedelta(days=28))
    assert [c["pedido"] for c in contas(empresa, situacao="vencida")] == [atrasada["numero"]]
    assert contas(empresa, busca="ninguém") == contas(empresa, situacao="paga") == []


def test_pagar_uma_vez_so(empresa: EmpresaDeTeste) -> None:
    empresa.pedido_em(S.ENTREGUE)
    (conta,) = contas(empresa)
    financeiro = empresa.cliente(Papel.FINANCEIRO)
    caminho = f"/api/contas/{conta['id']}/pagar"

    primeira = financeiro.post(caminho, headers=nova_chave("mesmo-clique"))
    segunda = financeiro.post(caminho, headers=nova_chave("mesmo-clique"))
    outro_clique = financeiro.post(caminho, headers=nova_chave())

    assert primeira.json()["situacao"] == "paga"
    assert segunda.json() == primeira.json()
    assert outro_clique.status_code == 409
    eventos = [evento["acao"] for evento in empresa.cliente().get("/api/historico").json()]
    assert eventos.count("recebeu") == 1


def test_painel_conforme_o_perfil(dono: Engine, empresa: EmpresaDeTeste, hoje: date) -> None:
    empresa.rascunho()
    empresa.pedido_em(S.AGUARDANDO_LIBERACAO)
    empresa.pedido_em(S.APROVADO)
    empresa.agir(empresa.pedido_em(S.APROVADO), "cancelar")
    empresa.pedido_em(S.ENTREGUE)
    vencer(dono, empresa, empresa.pedido_em(S.ENTREGUE), hoje - timedelta(days=1))
    empresa.cliente().patch(
        f"/api/produtos/{empresa.produto.id}", json={"estoque_de_seguranca": 100}
    )

    paineis = {papel: empresa.cliente(papel).get("/api/painel").json() for papel in Papel}

    pedidos = {"rascunho": 1, "aguardando_liberacao": 1, "aprovado": 1, "separado": 0}
    tres = {"quantidade": 3, "valor": "24.00"}
    um = {"quantidade": 1, "valor": "8.00"}
    assert paineis[Papel.GERENTE] == {
        "pedidos": pedidos,
        "faltando": 1,
        "vendas": {"hoje": tres, "mes": tres},
        "contas": {"vencidas": um, "a_vencer": um},
    }
    assert {
        papel: {parte for parte, valor in painel.items() if valor is not None}
        for papel, painel in paineis.items()
    } == {
        Papel.VENDEDOR: {"pedidos", "vendas"},
        Papel.ESTOQUE: {"pedidos", "faltando"},
        Papel.FINANCEIRO: {"pedidos", "vendas", "contas"},
        Papel.GERENTE: {"pedidos", "faltando", "vendas", "contas"},
    }
