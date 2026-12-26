import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.banco import Base, informar_empresa
from app.exemplo import CLIENTES, PRECOS, PRODUTOS, encher
from app.modelos import Cliente, Empresa, Estoque, PrecoDoCliente, Produto
from testes.conftest import CriarEmpresa, EmpresaDeTeste
from testes.test_estoque import conferir_saldos


@pytest.fixture
def cheia(app: FastAPI, nova_empresa: CriarEmpresa) -> EmpresaDeTeste:
    empresa = nova_empresa()
    with Session(app.state.engine) as db, db.begin():
        informar_empresa(db, empresa.empresa.id)
        encher(db, empresa.empresa.id)
    return empresa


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
    assert faltando["total"] == 5


def test_contatos_nao_existem_de_verdade() -> None:
    for _, contato, *_ in CLIENTES:
        assert contato.startswith("(00) 90000-00") or contato.endswith(".example")


def test_apagar_empresa_apaga_tudo_dela_e_so_dela(
    dono: Engine, cheia: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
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

    da_outra = linhas(outra)
    assert all(linhas(cheia).values()), "O teste precisa de dados em todas as tabelas."

    with Session(dono) as db, db.begin():
        db.execute(delete(Empresa).where(Empresa.id == cheia.empresa.id))

    assert not any(linhas(cheia).values())
    assert linhas(outra) == da_outra
