from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.banco import Base, informar_empresa
from app.exemplo import BRASILIA, DIAS, encher
from app.exemplo_dados import CLIENTES, PRECOS, PRODUTOS
from app.modelos import (
    Cliente,
    Conta,
    Empresa,
    Estoque,
    Movimentacao,
    Pedido,
    PrecoDoCliente,
    Produto,
    StatusDoPedido,
)
from testes.conftest import CriarEmpresa, EmpresaDeTeste, LeitorFalso, item, lida, nova_chave
from testes.test_estoque import conferir_saldos


def test_distribuidora_inventada(app: FastAPI, dono: Engine, cheia: EmpresaDeTeste) -> None:
    assert (len(PRODUTOS), len(CLIENTES)) == (30, 15)
    with Session(app.state.engine) as db:
        informar_empresa(db, cheia.empresa.id)
        quantos = [
            db.scalar(select(func.count()).select_from(tabela))
            for tabela in (Produto, Estoque, Cliente, PrecoDoCliente)
        ]
        # A empresa de teste já nasce com um de cada.
        assert quantos == [31, 31, 16, len(PRECOS) + 1]
        assert db.scalar(select(func.count()).where(Produto.preco <= Produto.custo)) == 0
        abaixo_do_custo = select(func.count()).where(
            PrecoDoCliente.produto_id == Produto.id, PrecoDoCliente.preco <= Produto.custo
        )
        assert db.scalar(abaixo_do_custo) == 0
    conferir_saldos(dono)

    faltando = cheia.cliente().get("/api/produtos", params={"faltando": True}).json()
    assert 5 <= faltando["total"] <= 10


# Uma semana inteira, em horários variados, com a virada do dia e do ano no meio.
DIAS_DA_VISITA = [
    datetime(2026, 12, 28 + dia, hora, 30, tzinfo=BRASILIA)
    if dia < 4
    else datetime(2027, 1, dia - 3, hora, 30, tzinfo=BRASILIA)
    for dia, hora in enumerate([0, 3, 7, 12, 18, 21, 23])
]


@pytest.mark.parametrize("agora", DIAS_DA_VISITA, ids=lambda agora: f"{agora:%a-%Hh}")
def test_90_dias_de_vendas_que_fazem_sentido(
    app: FastAPI, dono: Engine, nova_empresa: CriarEmpresa, agora: datetime
) -> None:
    cheia, hoje = nova_empresa(), agora.date()
    with Session(app.state.engine) as db, db.begin():
        informar_empresa(db, cheia.empresa.id)
        encher(db, cheia.empresa.id, agora)
    conferir_saldos(dono)
    with Session(app.state.engine) as db:
        informar_empresa(db, cheia.empresa.id)
        pedidos = db.scalars(select(Pedido).order_by(Pedido.numero)).all()
        contas = {conta.pedido_id: conta for conta in db.scalars(select(Conta))}
        clientes = {cliente.id: cliente for cliente in db.scalars(select(Cliente))}
        movimentacoes = db.scalars(
            select(Movimentacao)
            .where(Movimentacao.produto_id != cheia.produto.id)
            .order_by(Movimentacao.id)
        ).all()

    assert 60 <= len(pedidos) <= 120
    assert [pedido.numero for pedido in pedidos] == list(range(1, len(pedidos) + 1))
    criados = [pedido.criado_em for pedido in pedidos]
    assert criados == sorted(criados)
    assert criados[0] > agora - timedelta(days=DIAS + 5)
    assert {pedido.status for pedido in pedidos} == set(StatusDoPedido) - {"cancelado"}

    for pedido in pedidos:
        datas = [pedido.criado_em, pedido.aprovado_em, pedido.entregue_em]
        if conta := contas.get(pedido.id):
            datas.append(conta.paga_em)
            prazo = clientes[pedido.cliente_id].prazo_em_dias
            entregue = pedido.entregue_em
            assert entregue
            assert conta.vencimento == entregue.astimezone(BRASILIA).date() + timedelta(days=prazo)
        em_ordem = [data for data in datas if data]
        assert em_ordem == sorted(em_ordem)
        assert em_ordem[-1] <= agora
        assert pedido.total > 0

    # Refaz a história: em nenhuma aprovação o cliente passou do crédito.
    for pedido in pedidos:
        if quando := pedido.aprovado_em:
            usado = sum(
                outro.total
                for outro in pedidos
                if outro.cliente_id == pedido.cliente_id
                and outro.aprovado_em
                and outro.aprovado_em <= quando
                and not (
                    (conta := contas.get(outro.id)) and conta.paga_em and conta.paga_em <= quando
                )
            )
            assert usado <= clientes[pedido.cliente_id].limite_de_credito

    # O id segue a data, porque a lista de movimentações é paginada pelo id.
    da_historia = [movimentacao.criada_em for movimentacao in movimentacoes]
    assert da_historia == sorted(da_historia)
    vencidas = [c for c in contas.values() if not c.paga_em and c.vencimento < hoje]
    assert 2 <= len(vencidas) <= 12
    assert sum(1 for conta in contas.values() if conta.paga_em) > len(contas) / 2

    ultima = {clientes[pedido.cliente_id].nome: pedido.criado_em for pedido in pedidos}
    assert ultima.keys() == {nome for nome, *_ in CLIENTES}, "Todo cliente já comprou."
    parados = {nome for nome, quando in ultima.items() if quando < agora - timedelta(days=40)}
    assert parados == {"Clínica Bem-te-vi", "Imobiliária Chave na Porta"}


def test_da_para_continuar_vendendo(dono: Engine, cheia: EmpresaDeTeste) -> None:
    gerente = cheia.cliente()
    ultimo = gerente.get("/api/pedidos").json()
    assert cheia.rascunho()["numero"] == ultimo["total"] + 1
    for pedido in ultimo["itens"]:
        acao = {
            "aguardando_liberacao": "liberar",
            "rascunho": "aprovar",
            "aprovado": "separar",
            "separado": "entregar",
        }.get(pedido["status"])
        if acao:
            visto = gerente.get(f"/api/pedidos/{pedido['id']}").json()
            assert cheia.agir(visto, acao).status_code == 200
    conferir_saldos(dono)


def test_contatos_nao_existem_de_verdade() -> None:
    for _, contato, *_ in CLIENTES:
        assert contato.startswith("(00) 90000-00") or contato.endswith(".example")


def test_apagar_empresa_apaga_tudo_dela_e_so_dela(
    dono: Engine, cheia: EmpresaDeTeste, outra: EmpresaDeTeste, ia: LeitorFalso
) -> None:
    ia.combinado["2 canetas estranhas"] = lida(item("2 canetas estranhas", "caneta estranha", 2))
    tabelas = [tabela for tabela in Base.metadata.sorted_tables if "empresa_id" in tabela.c]

    def linhas(alvo: EmpresaDeTeste) -> dict[str, int]:
        with dono.connect() as conexao:
            return {
                tabela.name: conexao.scalar(
                    select(func.count())
                    .select_from(tabela)
                    .where(tabela.c.empresa_id == alvo.empresa.id)
                )
                or 0
                for tabela in tabelas
            }

    cheia.pedido_em(StatusDoPedido.APROVADO)
    mensagem = cheia.receber("2 canetas estranhas")
    resposta = {"item_id": mensagem["itens"][0]["id"], "produto_id": str(cheia.produto.id)}
    caminho = f"/api/mensagens/{mensagem['id']}/respostas"
    assert cheia.cliente().post(caminho, json={"respostas": [resposta]}).is_success
    # Mais uma, que fica na fila da IA.
    corpo = {"cliente_id": str(cheia.comprador.id), "texto": "2 canetas"}
    assert cheia.cliente().post("/api/mensagens", json=corpo, headers=nova_chave()).is_success
    da_outra = linhas(outra)
    assert all(linhas(cheia).values()), "O teste precisa de dados em todas as tabelas."

    with Session(dono) as db, db.begin():
        db.execute(delete(Empresa).where(Empresa.id == cheia.empresa.id))

    assert not any(linhas(cheia).values())
    assert linhas(outra) == da_outra
