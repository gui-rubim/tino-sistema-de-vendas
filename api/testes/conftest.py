import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Protocol

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.acesso import COOKIE, hash_do_token
from app.banco import criar_engine, informar_empresa
from app.config import Config, ConfigDoDono
from app.empresas import criar_empresa
from app.estoque import abrir_estoque
from app.main import criar_app
from app.modelos import Cliente, Empresa, Papel, PrecoDoCliente, Produto, Sessao, Usuario
from app.preparar_banco import preparar
from app.senhas import gerar_hash

SENHA = "senha de teste 123"
SENHA_HASH = gerar_hash(SENHA)


@dataclass
class EmpresaDeTeste:
    """Uma empresa com uma pessoa de cada perfil, todas já com sessão aberta.

    O produto custa 10,00 no preço padrão e 8,00 para o cliente. Tem 30 no estoque, em caixa de 12.
    """

    app: FastAPI
    empresa: Empresa
    usuarios: dict[Papel, Usuario]
    tokens: dict[Papel, str]
    produto: Produto
    comprador: Cliente

    def cliente(self, papel: Papel = Papel.GERENTE) -> TestClient:
        cliente = navegador(self.app)
        cliente.cookies.set(COOKIE, self.tokens[papel])
        return cliente


class CriarEmpresa(Protocol):
    def __call__(self, *, vence_em: datetime | None = None) -> EmpresaDeTeste: ...


def navegador(app: FastAPI) -> TestClient:
    # Com https, porque o cookie da sessão só viaja em conexão segura.
    return TestClient(app, base_url="https://testserver")


@pytest.fixture(scope="session", autouse=True)
def _banco_pronto() -> None:
    preparar(ConfigDoDono())


@pytest.fixture(scope="session")
def dono(_banco_pronto: None) -> Iterator[Engine]:
    """Acesso que passa por cima da separação, para conferir o que a API não mostra."""
    engine = criar_engine(ConfigDoDono().database_url_dono)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def app(_banco_pronto: None) -> Iterator[FastAPI]:
    app = criar_app(Config(endereco_do_site="https://site.exemplo"))
    yield app
    app.state.engine.dispose()


@pytest.fixture
def nova_empresa(app: FastAPI) -> CriarEmpresa:
    def criar(*, vence_em: datetime | None = None) -> EmpresaDeTeste:
        marca = secrets.token_hex(6)
        with Session(app.state.engine, expire_on_commit=False) as db, db.begin():
            empresa, gerente = criar_empresa(
                db,
                nome=f"Empresa {marca}",
                apelido=marca,
                gerente=f"gerente {marca}",
                email=f"gerente@{marca}.com",
                senha_hash=SENHA_HASH,
                vence_em=vence_em,
            )
            informar_empresa(db, empresa.id)
            usuarios = {Papel.GERENTE: gerente}
            for papel in set(Papel) - {Papel.GERENTE}:
                usuarios[papel] = Usuario(
                    empresa_id=empresa.id,
                    nome=f"{papel} {marca}",
                    email=f"{papel}@{marca}.com",
                    senha_hash=SENHA_HASH,
                    papel=papel,
                )
            produto = Produto(
                empresa_id=empresa.id,
                codigo=marca.upper(),
                nome=f"Caneta {marca}",
                unidade="unidade",
                embalagem="caixa",
                unidades_por_embalagem=12,
                preco=Decimal("10.00"),
                custo=Decimal("6.00"),
                estoque_de_seguranca=0,
            )
            cliente = Cliente(empresa_id=empresa.id, nome=f"Cliente {marca}")
            db.add_all([*usuarios.values(), produto, cliente])
            db.flush()
            abrir_estoque(db, produto, 30)
            db.add(
                PrecoDoCliente(
                    empresa_id=empresa.id,
                    cliente_id=cliente.id,
                    produto_id=produto.id,
                    preco=Decimal("8.00"),
                )
            )
            tokens = {papel: secrets.token_urlsafe(16) for papel in Papel}
            db.add_all(
                Sessao(
                    token_hash=hash_do_token(tokens[papel]),
                    empresa_id=empresa.id,
                    usuario_id=usuario.id,
                    vence_em=datetime.now(UTC) + timedelta(hours=1),
                )
                for papel, usuario in usuarios.items()
            )
        return EmpresaDeTeste(app, empresa, usuarios, tokens, produto, cliente)

    return criar


@pytest.fixture
def empresa(nova_empresa: CriarEmpresa) -> EmpresaDeTeste:
    return nova_empresa()


@pytest.fixture
def outra(nova_empresa: CriarEmpresa) -> EmpresaDeTeste:
    return nova_empresa()
