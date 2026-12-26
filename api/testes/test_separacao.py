"""A separação entre empresas, conferida direto no banco e sem passar pelas rotas."""

import pytest
from alembic import command
from fastapi import FastAPI
from sqlalchemy import Engine, create_engine, delete, func, select, text, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.banco import informar_empresa
from app.modelos import Evento, Papel, Sessao, Usuario
from app.preparar_banco import ALEMBIC, PODERES_DEMAIS, USUARIO_DA_API
from testes.conftest import EmpresaDeTeste

# A empresa é descoberta pela sessão, então a sessão precisa ser lida antes da separação. E a fila
# da IA atende todas as empresas: por isso só guarda identificadores.
FORA_DA_SEPARACAO = {"sessoes", "fila_ia"}


def test_toda_tabela_com_empresa_tem_separacao_ligada(dono: Engine) -> None:
    """Lê do próprio banco, para pegar tabela nova que alguém esqueceu."""
    with dono.connect() as conexao:
        linhas = conexao.execute(
            text("""
                select c.relname, c.relrowsecurity and exists (
                    select from pg_policy p where p.polrelid = c.oid and p.polcmd = '*'
                )
                from pg_class c join pg_attribute a on a.attrelid = c.oid
                where c.relnamespace = 'public'::regnamespace and c.relkind in ('r', 'p')
                    and a.attname = 'empresa_id' and not a.attisdropped
            """)
        )
        tabelas: dict[str, bool] = {nome: separada for nome, separada in linhas}

    assert {"usuarios", "eventos"} <= tabelas.keys()
    assert {nome for nome, separada in tabelas.items() if not separada} == FORA_DA_SEPARACAO


def test_usuario_da_api_nao_passa_por_cima_da_separacao(dono: Engine, app: FastAPI) -> None:
    with app.state.engine.connect() as conexao:
        assert conexao.scalar(text("select current_user")) == USUARIO_DA_API
    with dono.connect() as conexao:
        poderes = conexao.exec_driver_sql(PODERES_DEMAIS, (USUARIO_DA_API,)).scalar()
    assert poderes is False


def test_modelos_batem_com_as_migracoes() -> None:
    command.check(ALEMBIC)


def test_sem_informar_a_empresa_nada_aparece(app: FastAPI, empresa: EmpresaDeTeste) -> None:
    with Session(app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(Usuario)) == 0
        assert db.scalar(select(func.count()).select_from(Evento)) == 0


def test_busca_sem_filtro_so_traz_a_propria_empresa(
    app: FastAPI, empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    with Session(app.state.engine) as db:
        informar_empresa(db, empresa.empresa.id)
        assert set(db.scalars(select(Usuario.empresa_id))) == {empresa.empresa.id}
        assert db.get(Usuario, (outra.empresa.id, outra.usuarios[Papel.GERENTE].id)) is None


def test_mudanca_sem_filtro_nao_alcanca_outra_empresa(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    with Session(app.state.engine) as db, db.begin():
        informar_empresa(db, empresa.empresa.id)
        db.execute(update(Usuario).values(nome="mudado"))

    with Session(dono) as db:
        nomes = select(Usuario.nome).distinct()
        assert set(db.scalars(nomes.where(Usuario.empresa_id == empresa.empresa.id))) == {"mudado"}
        assert "mudado" not in set(db.scalars(nomes.where(Usuario.empresa_id == outra.empresa.id)))


def test_nao_grava_nem_move_linha_para_outra_empresa(
    app: FastAPI, empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    with Session(app.state.engine) as db:
        informar_empresa(db, empresa.empresa.id)
        db.add(Usuario(empresa_id=outra.empresa.id, nome="x", email="x@x.x", papel=Papel.GERENTE))
        with pytest.raises(ProgrammingError, match="row-level security"):
            db.flush()

    with Session(app.state.engine) as db:
        informar_empresa(db, empresa.empresa.id)
        with pytest.raises(ProgrammingError, match="row-level security"):
            db.execute(update(Usuario).values(empresa_id=outra.empresa.id))


def test_ligacao_com_outra_empresa_e_recusada(
    app: FastAPI, empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    with Session(app.state.engine) as db:
        db.add(
            Sessao(
                token_hash=b"x",
                empresa_id=empresa.empresa.id,
                usuario_id=outra.usuarios[Papel.GERENTE].id,
                vence_em=func.now(),
            )
        )
        with pytest.raises(IntegrityError, match="fk_sessoes_empresa_id_usuario_id_usuarios"):
            db.flush()


@pytest.mark.parametrize("terminar", ["commit", "rollback"])
def test_mesma_conexao_nao_leva_acesso_de_uma_empresa_para_outra(
    app: FastAPI, empresa: EmpresaDeTeste, outra: EmpresaDeTeste, terminar: str
) -> None:
    uma_conexao = create_engine(app.state.engine.url, pool_size=1, max_overflow=0)
    conexoes = set()
    for atual in (empresa, outra):
        with Session(uma_conexao) as db:
            conexoes.add(db.scalar(select(func.pg_backend_pid())))
            assert db.scalar(select(func.count()).select_from(Usuario)) == 0
            informar_empresa(db, atual.empresa.id)
            assert set(db.scalars(select(Usuario.empresa_id))) == {atual.empresa.id}
            getattr(db, terminar)()
            assert db.scalar(select(func.count()).select_from(Usuario)) == 0
    uma_conexao.dispose()

    assert len(conexoes) == 1


def test_historico_nao_pode_ser_mudado_nem_apagado(app: FastAPI, empresa: EmpresaDeTeste) -> None:
    for comando in (update(Evento).values(acao="x"), delete(Evento), text("truncate eventos")):
        with Session(app.state.engine) as db:
            informar_empresa(db, empresa.empresa.id)
            with pytest.raises(ProgrammingError, match="permission denied"):
                db.execute(comando)
