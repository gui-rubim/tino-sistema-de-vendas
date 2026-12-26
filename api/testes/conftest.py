import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.acesso import COOKIE, hash_do_token
from app.banco import criar_engine, informar_empresa
from app.config import Config, ConfigDoDono
from app.empresas import criar_empresa
from app.estoque import abrir_estoque
from app.exemplo import encher
from app.ia import FalhaDaIA, ItemLido, MensagemLida, Resposta
from app.main import criar_app
from app.modelos import (
    Cliente,
    Empresa,
    Papel,
    PrecoDoCliente,
    Produto,
    Sessao,
    StatusDoPedido,
    Usuario,
)
from app.preparar_banco import preparar
from app.senhas import gerar_hash

SENHA = "senha de teste 123"
SENHA_HASH = gerar_hash(SENHA)


CAMINHO = {
    StatusDoPedido.RASCUNHO: [],
    StatusDoPedido.AGUARDANDO_LIBERACAO: ["aprovar"],
    StatusDoPedido.APROVADO: ["aprovar"],
    StatusDoPedido.SEPARADO: ["aprovar", "separar"],
    StatusDoPedido.ENTREGUE: ["aprovar", "separar", "entregar"],
    StatusDoPedido.CANCELADO: ["cancelar"],
}


def nova_chave(chave: str | None = None) -> dict[str, str]:
    return {"Idempotency-Key": chave or uuid4().hex}


class LeitorFalso:
    """No lugar da IA. Devolve o que o teste combinou para cada texto, ou nenhum item."""

    def __init__(self) -> None:
        self.combinado: dict[str, MensagemLida | FalhaDaIA] = {}
        self.chamadas: list[str] = []

    def ler(self, texto: str) -> Resposta:
        self.chamadas.append(texto)
        feito = self.combinado.get(texto, lida())
        if isinstance(feito, FalhaDaIA):
            raise feito
        return Resposta(lida=feito, modelo="falso", tokens=100, duracao_ms=1)


def item(
    trecho: str,
    descricao: str,
    quantidade: float | None = None,
    unidade: str | None = None,
    preco_citado: str | None = None,
) -> ItemLido:
    return ItemLido(
        trecho=trecho,
        descricao=descricao,
        quantidade=quantidade,
        unidade=unidade,
        preco_citado=preco_citado,
    )


def lida(
    *itens: ItemLido,
    entrega: str | None = None,
    observacao: str | None = None,
    repetir: str | None = None,
) -> MensagemLida:
    return MensagemLida(itens=list(itens), entrega=entrega, observacao=observacao, repetir=repetir)


@dataclass
class EmpresaDeTeste:
    """Uma empresa com uma pessoa de cada perfil, todas já com sessão aberta.

    O produto custa 10,00 no preço padrão e 8,00 para o cliente. Tem 30 no estoque, em caixa de 12.
    O cliente tem 1.000,00 de crédito e paga em 28 dias.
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

    def agir(
        self,
        pedido: dict[str, Any],
        acao: str,
        papel: Papel = Papel.GERENTE,
        chave: str | None = None,
    ) -> Response:
        resposta: Response = self.cliente(papel).post(
            f"/api/pedidos/{pedido['id']}/{acao}",
            json={"versao": pedido["versao"]},
            headers=nova_chave(chave),
        )
        return resposta

    def rascunho(self, quantidade: int = 1, **mudanca: Any) -> dict[str, Any]:
        corpo = {
            "cliente_id": str(self.comprador.id),
            "itens": [{"produto_id": str(self.produto.id), "quantidade": quantidade}],
        }
        resposta = self.cliente().post("/api/pedidos", json=corpo | mudanca, headers=nova_chave())
        assert resposta.status_code == 201, resposta.text
        return dict(resposta.json())

    def pedido_em(self, status: StatusDoPedido, **mudanca: Any) -> dict[str, Any]:
        """Leva um pedido novo até a etapa, pelas rotas."""
        if status == StatusDoPedido.AGUARDANDO_LIBERACAO:
            mudanca = {"desconto": "50"} | mudanca
        pedido = self.rascunho(**mudanca)
        for acao in CAMINHO[status]:
            resposta = self.agir(pedido, acao)
            assert resposta.status_code == 200, resposta.text
            pedido = resposta.json()
        assert pedido["status"] == status
        return pedido

    def receber(self, texto: str, cliente_id: object = None) -> dict[str, Any]:
        """Recebe a mensagem e espera a leitura, como a tela faria."""
        corpo = {"cliente_id": str(cliente_id or self.comprador.id), "texto": texto}
        resposta = self.cliente().post("/api/mensagens", json=corpo, headers=nova_chave())
        assert resposta.status_code == 201, resposta.text
        return self.ler_agora(resposta.json()["id"])

    def ler_agora(self, mensagem_id: str) -> dict[str, Any]:
        self.app.state.trabalhador.trabalhar()
        return dict(self.cliente().get(f"/api/mensagens/{mensagem_id}").json())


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
def ia() -> LeitorFalso:
    return LeitorFalso()


def sem_limites(**mudanca: Any) -> Config:
    """Os limites atrapalhariam os outros testes. Cada um tem os testes dele."""
    muito = 1_000_000_000
    return Config(
        endereco_do_site="https://site.exemplo",
        copias_por_hora=muito,
        copias_ao_mesmo_tempo=muito,
        groq_api_key=None,
        leituras_por_dia=muito,
        leituras_por_visitante=muito,
        novas_tentativas_por_dia=muito,
        tokens_por_dia=muito,
        chamadas_por_minuto=muito,
        tokens_por_minuto=muito,
    ).model_copy(update=mudanca)


@pytest.fixture(scope="session")
def app(_banco_pronto: None, ia: LeitorFalso) -> Iterator[FastAPI]:
    app = criar_app(sem_limites(), ia)
    app.state.ia = ia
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
            cliente = Cliente(
                empresa_id=empresa.id,
                nome=f"Cliente {marca}",
                limite_de_credito=Decimal(1000),
                prazo_em_dias=28,
            )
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


@pytest.fixture
def cheia(app: FastAPI, nova_empresa: CriarEmpresa) -> EmpresaDeTeste:
    """Com os cadastros e as vendas da distribuidora inventada."""
    empresa = nova_empresa()
    with Session(app.state.engine) as db, db.begin():
        informar_empresa(db, empresa.empresa.id)
        encher(db, empresa.empresa.id)
    return empresa
