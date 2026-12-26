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
from app.modelos import Estoque, Movimentacao, Papel, StatusDoPedido
from testes.conftest import EmpresaDeTeste, nova_chave

# Cada busca acha o que está errado. O certo é todas virem vazias.
ERROS = {
    "saldo diferente da soma das movimentações": """
        select e.produto_id from estoque e
        left join movimentacoes m using (empresa_id, produto_id)
        group by e.empresa_id, e.produto_id
        having (e.fisico, e.reservado)
            <> (coalesce(sum(m.fisico), 0), coalesce(sum(m.reservado), 0))""",
    "produto sem saldo": """
        select id from produtos p where not exists (
            select from estoque e where (e.empresa_id, e.produto_id) = (p.empresa_id, p.id))""",
    "reservado diferente dos pedidos aprovados e separados": """
        select e.produto_id from estoque e
        left join (itens_pedido i join pedidos p on (p.empresa_id, p.id)
            = (i.empresa_id, i.pedido_id) and p.status in ('aprovado', 'separado'))
            on (i.empresa_id, i.produto_id) = (e.empresa_id, e.produto_id)
        group by e.empresa_id, e.produto_id
        having e.reservado <> coalesce(sum(i.quantidade), 0)""",
    "pedido entregue sem conta certa, ou conta sem entrega": """
        select p.id from pedidos p
        left join contas_receber c on (c.empresa_id, c.pedido_id) = (p.empresa_id, p.id)
        where (p.status = 'entregue') <> (c.id is not null)
            or c.valor <> p.total or c.cliente_id <> p.cliente_id""",
    "total diferente dos itens": """
        select p.id from pedidos p join itens_pedido i
            on (i.empresa_id, i.pedido_id) = (p.empresa_id, p.id)
        group by p.empresa_id, p.id
        having p.total <> round(sum(i.quantidade * i.preco) * (100 - p.desconto) / 100, 2)""",
}


def conferir_saldos(dono: Engine) -> None:
    """Todas as empresas do banco, e não só as deste teste."""
    with dono.connect() as conexao:
        for erro, busca in ERROS.items():
            assert conexao.execute(text(busca)).all() == [], erro


def ajustar(
    empresa: EmpresaDeTeste, quantidade: int, chave: str | None = None, **mudanca: Any
) -> Any:
    corpo = {"quantidade": quantidade, "medida": "unidade", "motivo": "Contagem"} | mudanca
    return empresa.cliente(Papel.ESTOQUE).post(
        f"/api/produtos/{empresa.produto.id}/ajustes", json=corpo, headers=nova_chave(chave)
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
    assert (ajuste["tipo"], ajuste["fisico"]) == ("ajuste", -24)
    assert (ajuste["motivo"], ajuste["quem"]) == (
        "Caixas molhadas",
        empresa.usuarios[Papel.ESTOQUE].nome,
    )
    assert (inicial["tipo"], inicial["fisico"], inicial["quem"]) == (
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

    empresa.pedido_em(StatusDoPedido.APROVADO, quantidade=20)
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
    quantidade = mudanca.pop("quantidade", 1)
    assert ajustar(empresa, quantidade, **mudanca).status_code == 422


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
    for comando in (update(Movimentacao).values(fisico=1), delete(Movimentacao)):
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


def test_clique_duplo_ajusta_uma_vez_so(dono: Engine, empresa: EmpresaDeTeste) -> None:
    primeira = ajustar(empresa, -5, chave="mesmo-clique")
    segunda = ajustar(empresa, -5, chave="mesmo-clique")

    assert primeira.json()["fisico"] == 25
    assert (segunda.status_code, segunda.json()) == (201, primeira.json())
    assert ajustar(empresa, -5).json()["fisico"] == 20, "Outro clique é outra ação."
    conferir_saldos(dono)
