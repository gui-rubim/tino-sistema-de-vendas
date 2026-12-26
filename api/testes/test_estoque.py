from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, delete, text, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.banco import informar_empresa
from app.embalagem import Medida, em_embalagens, em_unidades
from app.modelos import Estoque, Movimentacao, Papel
from testes.conftest import EmpresaDeTeste

SALDO_QUE_NAO_BATE = text("""
    select e.produto_id, e.fisico, coalesce(sum(m.quantidade), 0)
    from estoque e left join movimentacoes m using (empresa_id, produto_id)
    group by e.empresa_id, e.produto_id
    having e.fisico <> coalesce(sum(m.quantidade), 0)
""")
PRODUTO_SEM_SALDO = text(
    "select from produtos p where not exists (select from estoque e"
    " where (e.empresa_id, e.produto_id) = (p.empresa_id, p.id))"
)


def conferir_saldos(dono: Engine) -> None:
    """Todos os produtos de todas as empresas do banco, e não só os deste teste."""
    with dono.connect() as conexao:
        assert conexao.execute(SALDO_QUE_NAO_BATE).all() == []
        assert conexao.execute(PRODUTO_SEM_SALDO).all() == []


def ajustar(empresa: EmpresaDeTeste, quantidade: int, **mudanca: Any) -> Any:
    corpo = {"quantidade": quantidade, "medida": "unidade", "motivo": "Contagem"} | mudanca
    return empresa.cliente(Papel.ESTOQUE).post(
        f"/api/produtos/{empresa.produto.id}/ajustes", json=corpo
    )


@pytest.mark.parametrize(
    ("unidades", "por_embalagem", "embalagens", "soltas"),
    [(0, 12, 0, 0), (11, 12, 0, 11), (12, 12, 1, 0), (27, 12, 2, 3), (5, 1, 5, 0)],
)
def test_conversao_vai_e_volta(
    unidades: int, por_embalagem: int, embalagens: int, soltas: int
) -> None:
    visto = em_embalagens(unidades, por_embalagem)
    assert (visto.embalagens, visto.soltas) == (embalagens, soltas)
    volta = em_unidades(embalagens, Medida.EMBALAGEM, por_embalagem)
    assert volta + em_unidades(soltas, Medida.UNIDADE, por_embalagem) == unidades


def test_ajuste_muda_o_saldo_e_guarda_a_movimentacao(dono: Engine, empresa: EmpresaDeTeste) -> None:
    resposta = ajustar(empresa, -2, medida="embalagem", motivo="Caixas molhadas")

    assert resposta.status_code == 201
    assert resposta.json() == {
        "fisico": 6,
        "reservado": 0,
        "disponivel": 6,
        "disponivel_em_embalagens": {"embalagens": 0, "soltas": 6},
    }
    ajuste, inicial = (
        empresa.cliente(Papel.ESTOQUE)
        .get(f"/api/produtos/{empresa.produto.id}/movimentacoes")
        .json()
    )
    assert (ajuste["tipo"], ajuste["quantidade"]) == ("ajuste", -24)
    assert (ajuste["motivo"], ajuste["quem"]) == (
        "Caixas molhadas",
        empresa.usuarios[Papel.ESTOQUE].nome,
    )
    assert (inicial["tipo"], inicial["quantidade"], inicial["quem"]) == (
        "entrada_inicial",
        30,
        None,
    )
    evento = empresa.cliente().get("/api/historico").json()[0]
    assert (evento["acao"], evento["antes"]) == ("ajustou", {"fisico": 30})
    assert evento["depois"] == {"fisico": 6, "motivo": "Caixas molhadas"}
    conferir_saldos(dono)


def test_nao_tira_mais_do_que_tem_nem_o_que_esta_reservado(
    dono: Engine, empresa: EmpresaDeTeste
) -> None:
    assert ajustar(empresa, -31).status_code == 409
    assert ajustar(empresa, -3, medida="embalagem").status_code == 409

    with Session(dono) as db, db.begin():
        db.execute(
            update(Estoque).where(Estoque.produto_id == empresa.produto.id).values(reservado=20)
        )
    assert ajustar(empresa, -11).status_code == 409
    resposta = ajustar(empresa, -10)
    assert (resposta.json()["fisico"], resposta.json()["disponivel"]) == (20, 0)

    acoes = [evento["acao"] for evento in empresa.cliente().get("/api/historico").json()]
    assert acoes.count("ajustou") == 1, "Ajuste recusado não pode aparecer no histórico."
    conferir_saldos(dono)


@pytest.mark.parametrize(
    "mudanca",
    [
        {"quantidade": 0},
        {"quantidade": 1.5},
        {"quantidade": 1_000_001},
        {"motivo": " "},
        {"medida": "caixa"},
        {"fisico": 10},
    ],
    ids=str,
)
def test_recusa_ajuste_invalido(empresa: EmpresaDeTeste, mudanca: dict[str, Any]) -> None:
    assert ajustar(empresa, **({"quantidade": 1} | mudanca)).status_code == 422


def test_muita_gente_tirando_ao_mesmo_tempo(dono: Engine, empresa: EmpresaDeTeste) -> None:
    pessoas = 20
    assert ajustar(empresa, -22).json()["disponivel"] == 8
    largada = Barrier(pessoas)

    def tirar(_: int) -> int:
        largada.wait()
        return int(ajustar(empresa, -1).status_code)

    with ThreadPoolExecutor(pessoas) as todas:
        codigos = list(todas.map(tirar, range(pessoas)))

    assert sorted(codigos) == [201] * 8 + [409] * 12
    visto = empresa.cliente().get(f"/api/produtos/{empresa.produto.id}").json()
    assert visto["estoque"]["fisico"] == 0
    conferir_saldos(dono)


@pytest.mark.parametrize(
    "valores", [{"fisico": -1}, {"reservado": -1}, {"reservado": 31}, {"fisico": 5}], ids=str
)
def test_banco_recusa_saldo_impossivel(
    app: FastAPI, empresa: EmpresaDeTeste, valores: dict[str, int]
) -> None:
    """Direto no banco, como faria um código com erro. O reservado já é 10 aqui."""
    with Session(app.state.engine) as db:
        informar_empresa(db, empresa.empresa.id)
        db.execute(update(Estoque).values(reservado=10))
        with pytest.raises(IntegrityError, match="ck_estoque_"):
            db.execute(update(Estoque).values(**valores))


def test_movimentacao_nao_pode_ser_mudada_nem_apagada(
    app: FastAPI, empresa: EmpresaDeTeste
) -> None:
    for comando in (update(Movimentacao).values(quantidade=1), delete(Movimentacao)):
        with Session(app.state.engine) as db:
            informar_empresa(db, empresa.empresa.id)
            with pytest.raises(ProgrammingError, match="permission denied"):
                db.execute(comando)


def test_movimentacoes_vem_em_paginas(empresa: EmpresaDeTeste) -> None:
    for _ in range(3):
        ajustar(empresa, 1)
    cliente = empresa.cliente(Papel.ESTOQUE)
    caminho = f"/api/produtos/{empresa.produto.id}/movimentacoes"

    todas = cliente.get(caminho).json()
    primeira = cliente.get(caminho, params={"limite": 2}).json()
    segunda = cliente.get(caminho, params={"antes_de": primeira[-1]["id"]}).json()

    assert len(todas) == 4
    assert primeira + segunda == todas
