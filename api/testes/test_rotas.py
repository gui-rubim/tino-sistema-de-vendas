"""Regras que valem para todas as rotas, inclusive as que ainda não existem.

Rota nova entra aqui sozinha. Se ela precisar de algo que o teste não conhece, ele falha e avisa.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, text

from app import mensagens
from app.acesso import Exigir
from app.exemplo_dados import MENSAGENS
from app.main import criar_app
from app.modelos import Papel, StatusDoPedido
from app.permissoes import PERMISSOES, Permissao
from testes.conftest import (
    CriarEmpresa,
    EmpresaDeTeste,
    LeitorFalso,
    item,
    lida,
    navegador,
    nova_chave,
)

PDF = (Path(mensagens.__file__).parent / "exemplos" / "lista-de-compras.pdf").read_bytes()
LIVRE = "livre"
SO_ENTRAR = "só entrar"

# O que cada rota precisa exigir. Fica separado do código de propósito: se a rota afrouxar,
# o teste quebra. Rota nova só passa depois de alguém decidir e escrever aqui.
EXIGE: dict[tuple[str, str], Permissao | str] = {
    ("GET", "/api/saude"): LIVRE,
    ("POST", "/api/entrar"): LIVRE,
    ("POST", "/api/sair"): LIVRE,
    ("GET", "/api/eu"): SO_ENTRAR,
    # Abre a cópia do visitante. Recomeçar só vale em demonstração (test_demonstracao.py).
    ("POST", "/api/demonstracao"): LIVRE,
    ("POST", "/api/demonstracao/recomecar"): SO_ENTRAR,
    ("GET", "/api/usuarios"): Permissao.HISTORICO_E_USUARIOS,
    ("POST", "/api/usuarios"): Permissao.HISTORICO_E_USUARIOS,
    ("PATCH", "/api/usuarios/{usuario_id}"): Permissao.HISTORICO_E_USUARIOS,
    ("GET", "/api/historico"): Permissao.HISTORICO_E_USUARIOS,
    # Todo mundo vê os produtos, mas preço e custo só aparecem para quem pode (test_produtos.py).
    ("GET", "/api/produtos"): SO_ENTRAR,
    ("GET", "/api/produtos/{produto_id}"): SO_ENTRAR,
    ("POST", "/api/produtos"): Permissao.EDITAR_CADASTROS,
    ("PATCH", "/api/produtos/{produto_id}"): Permissao.EDITAR_CADASTROS,
    ("POST", "/api/produtos/{produto_id}/ajustes"): Permissao.MOVER_ESTOQUE,
    ("GET", "/api/produtos/{produto_id}/movimentacoes"): Permissao.MOVER_ESTOQUE,
    ("GET", "/api/clientes"): Permissao.VER_CLIENTES_E_PRECOS,
    ("GET", "/api/clientes/{cliente_id}"): Permissao.VER_CLIENTES_E_PRECOS,
    ("POST", "/api/clientes"): Permissao.EDITAR_CADASTROS,
    ("PATCH", "/api/clientes/{cliente_id}"): Permissao.EDITAR_CADASTROS,
    ("GET", "/api/clientes/{cliente_id}/precos"): Permissao.VER_CLIENTES_E_PRECOS,
    ("PUT", "/api/clientes/{cliente_id}/precos/{produto_id}"): Permissao.EDITAR_CADASTROS,
    ("DELETE", "/api/clientes/{cliente_id}/precos/{produto_id}"): Permissao.EDITAR_CADASTROS,
    ("GET", "/api/clientes/{cliente_id}/credito"): Permissao.VER_CLIENTES_E_PRECOS,
    # O estoque precisa ver o pedido para separar, mas sem os valores (test_pedidos.py).
    ("GET", "/api/pedidos"): SO_ENTRAR,
    ("GET", "/api/pedidos/{pedido_id}"): SO_ENTRAR,
    ("POST", "/api/pedidos"): Permissao.EDITAR_PEDIDO,
    ("PUT", "/api/pedidos/{pedido_id}"): Permissao.EDITAR_PEDIDO,
    ("POST", "/api/pedidos/{pedido_id}/aprovar"): Permissao.APROVAR_PEDIDO,
    ("POST", "/api/pedidos/{pedido_id}/liberar"): Permissao.LIBERAR_PEDIDO,
    ("POST", "/api/pedidos/{pedido_id}/separar"): Permissao.MOVER_ESTOQUE,
    ("POST", "/api/pedidos/{pedido_id}/entregar"): Permissao.MOVER_ESTOQUE,
    ("POST", "/api/pedidos/{pedido_id}/cancelar"): Permissao.EDITAR_PEDIDO,
    ("GET", "/api/mensagens"): Permissao.EDITAR_PEDIDO,
    ("POST", "/api/mensagens"): Permissao.EDITAR_PEDIDO,
    ("POST", "/api/mensagens/pdf"): Permissao.EDITAR_PEDIDO,
    ("GET", "/api/mensagens/exemplos"): Permissao.EDITAR_PEDIDO,
    ("POST", "/api/mensagens/exemplos"): Permissao.EDITAR_PEDIDO,
    ("GET", "/api/mensagens/{mensagem_id}"): Permissao.EDITAR_PEDIDO,
    ("POST", "/api/mensagens/{mensagem_id}/ler"): Permissao.EDITAR_PEDIDO,
    ("POST", "/api/mensagens/{mensagem_id}/respostas"): Permissao.EDITAR_PEDIDO,
    ("POST", "/api/mensagens/{mensagem_id}/pedido"): Permissao.EDITAR_PEDIDO,
    ("GET", "/api/clientes/{cliente_id}/apelidos"): Permissao.EDITAR_PEDIDO,
    ("DELETE", "/api/clientes/{cliente_id}/apelidos/{apelido_id}"): Permissao.EDITAR_PEDIDO,
    ("GET", "/api/contas"): Permissao.CONTAS_E_COBRANCA,
    ("POST", "/api/contas/{conta_id}/pagar"): Permissao.CONTAS_E_COBRANCA,
    # Cada parte do painel só vem para quem pode (test_contas.py).
    ("GET", "/api/painel"): SO_ENTRAR,
}

# Em que etapa o pedido precisa estar para a rota funcionar. Nas outras, tanto faz.
ETAPA = {
    "/api/pedidos/{pedido_id}/liberar": StatusDoPedido.AGUARDANDO_LIBERACAO,
    "/api/pedidos/{pedido_id}/separar": StatusDoPedido.APROVADO,
    "/api/pedidos/{pedido_id}/entregar": StatusDoPedido.SEPARADO,
    "/api/contas/{conta_id}/pagar": StatusDoPedido.ENTREGUE,
}

# Corpo válido de cada rota que recebe um.
CORPOS: dict[tuple[str, str], dict[str, Any]] = {
    ("POST", "/api/usuarios"): {
        "nome": "Nova",
        "email": "nova@exemplo.com",
        "papel": "vendedor",
        "senha": "uma senha bem grande",
    },
    ("PATCH", "/api/usuarios/{usuario_id}"): {"nome": "Mudado"},
    ("POST", "/api/produtos"): {"codigo": "NOVO", "nome": "Novo", "preco": "2.00", "custo": "1.00"},
    ("PATCH", "/api/produtos/{produto_id}"): {"nome": "Mudado"},
    ("POST", "/api/produtos/{produto_id}/ajustes"): {
        "quantidade": -1,
        "medida": "unidade",
        "motivo": "Quebrou",
    },
    ("POST", "/api/clientes"): {"nome": "Novo"},
    ("PATCH", "/api/clientes/{cliente_id}"): {"nome": "Mudado"},
    ("PUT", "/api/clientes/{cliente_id}/precos/{produto_id}"): {"preco": "7.00"},
    ("POST", "/api/contas/{conta_id}/pagar"): {},
    ("POST", "/api/demonstracao/recomecar"): {},
    ("POST", "/api/mensagens/exemplos"): {"exemplo": "de-sempre"},
    ("POST", "/api/mensagens/{mensagem_id}/ler"): {},
    ("POST", "/api/mensagens/{mensagem_id}/pedido"): {},
}


class Rota(NamedTuple):
    metodo: str
    caminho: str
    exige: Exigir | None

    def corpo(self, alvo: "Alvo") -> dict[str, Any] | None:
        if self.metodo in ("GET", "DELETE"):
            return None
        if self.caminho.startswith("/api/pedidos"):
            return alvo.corpo_do_pedido(self)
        if self.caminho in alvo.corpos:
            return alvo.corpos[self.caminho]
        assert (self.metodo, self.caminho) in CORPOS, f"Ponha em CORPOS um exemplo para {self}"
        return CORPOS[self.metodo, self.caminho]


class Alvo:
    """Os ids da empresa que a rota vai receber, com um pedido na etapa certa."""

    def __init__(self, empresa: EmpresaDeTeste, rota: Rota) -> None:
        self.empresa = empresa
        self.pedido = empresa.pedido_em(ETAPA.get(rota.caminho, StatusDoPedido.RASCUNHO))
        self.ids: dict[str, object] = {
            "usuario_id": empresa.usuarios[Papel.VENDEDOR].id,
            "produto_id": empresa.produto.id,
            "cliente_id": empresa.comprador.id,
            "pedido_id": self.pedido["id"],
        }
        if "{conta_id}" in rota.caminho:
            (conta,) = empresa.cliente().get("/api/contas").json()["itens"]
            self.ids["conta_id"] = conta["id"]

        de_quem = {"cliente_id": str(empresa.comprador.id)}
        self.corpos: dict[str, dict[str, Any]] = {
            "/api/mensagens": de_quem | {"texto": "2 canetas"},
            "/api/mensagens/pdf": de_quem,
        }
        if rota.caminho == "/api/mensagens/exemplos":
            empresa.cliente().post("/api/clientes", json={"nome": MENSAGENS["de-sempre"].cliente})
        if "{mensagem_id}" in rota.caminho or "{apelido_id}" in rota.caminho:
            self._receber_mensagem(empresa)

    def _receber_mensagem(self, empresa: EmpresaDeTeste) -> None:
        """Uma mensagem lida e sem dúvida, e um apelido aprendido em outra."""
        ia: LeitorFalso = empresa.app.state.ia
        vago, certo = "quero aquele negocinho", f"2 {empresa.produto.codigo}"
        ia.combinado[vago] = lida(item(vago, "aquele negocinho"))
        ia.combinado[certo] = lida(item(certo, "caneta", 2))
        mensagem = empresa.receber(vago)
        resposta = {
            "item_id": mensagem["itens"][0]["id"],
            "produto_id": str(empresa.produto.id),
            "quantidade": 1,
        }
        caminho = f"/api/mensagens/{mensagem['id']}/respostas"
        assert empresa.cliente().post(caminho, json={"respostas": [resposta]}).is_success
        apelidos = empresa.cliente().get(f"/api/clientes/{empresa.comprador.id}/apelidos").json()
        self.ids["apelido_id"] = apelidos[0]["id"]

        mensagem = empresa.receber(certo)
        self.ids["mensagem_id"] = mensagem["id"]
        self.corpos["/api/mensagens/{mensagem_id}/respostas"] = {
            "respostas": [{"item_id": mensagem["itens"][0]["id"], "quantidade": 3}]
        }

    def corpo_do_pedido(self, rota: Rota) -> dict[str, Any]:
        pedido = {
            "cliente_id": str(self.empresa.comprador.id),
            "itens": [{"produto_id": str(self.empresa.produto.id), "quantidade": 2}],
        }
        versao = {"versao": self.pedido["versao"]}
        if rota.metodo == "PUT":
            return pedido | versao
        return pedido if rota.caminho == "/api/pedidos" else versao


def _rotas() -> Iterator[Rota]:
    for rota in iter_route_contexts(criar_app().routes):
        if not getattr(rota, "dependant", None):
            continue  # Documentação e contrato, que não têm dados.
        exige = [d.call for d in rota.dependant.dependencies if isinstance(d.call, Exigir)]
        for metodo in rota.methods or ():
            assert rota.path
            yield Rota(metodo, rota.path, exige[0] if exige else None)


ROTAS = sorted(_rotas(), key=lambda rota: rota[:2])
COM_ENTRADA = [rota for rota in ROTAS if rota.exige]


@pytest.fixture
def empresa(rota: Rota, nova_empresa: CriarEmpresa) -> EmpresaDeTeste:
    """Uma empresa de verdade, menos para as rotas que só existem na demonstração."""
    demonstracao = rota.caminho.startswith("/api/demonstracao")
    return nova_empresa(vence_em=datetime.now(UTC) + timedelta(hours=1) if demonstracao else None)


def _chamar(cliente: TestClient, rota: Rota, ids: dict[str, Any], corpo: Any) -> Response:
    caminho = rota.caminho.format(**ids)
    if rota.caminho.endswith("/pdf"):
        cabecalho = {"Content-Type": "application/pdf"} | nova_chave()
        resposta: Response = cliente.post(caminho, params=corpo, content=PDF, headers=cabecalho)
    else:
        resposta = cliente.request(rota.metodo, caminho, json=corpo, headers=nova_chave())
    return resposta


def _retrato(dono: Engine, alvo: EmpresaDeTeste) -> dict[str, list[str]]:
    """Tudo o que a empresa tem, em todas as tabelas."""
    with dono.connect() as conexao:
        tabelas = conexao.scalars(
            text("select table_name from information_schema.columns where column_name='empresa_id'")
        ).all()
        return {
            tabela: list(
                conexao.scalars(
                    text(f"select t::text from {tabela} t where empresa_id = :id order by 1"),  # noqa: S608
                    {"id": alvo.empresa.id},
                )
            )
            for tabela in tabelas
        }


def test_toda_rota_exige_o_que_foi_combinado() -> None:
    declarado = {
        (rota.metodo, rota.caminho): (rota.exige.permissao or SO_ENTRAR) if rota.exige else LIVRE
        for rota in ROTAS
    }
    assert declarado == EXIGE


@pytest.mark.parametrize("rota", COM_ENTRADA, ids=lambda rota: f"{rota.metodo} {rota.caminho}")
def test_sem_entrar_nao_passa(rota: Rota, app: FastAPI, empresa: EmpresaDeTeste) -> None:
    alvo = Alvo(empresa, rota)
    resposta = _chamar(navegador(app), rota, alvo.ids, rota.corpo(alvo))
    assert resposta.status_code == 401


@pytest.mark.parametrize("rota", COM_ENTRADA, ids=lambda rota: f"{rota.metodo} {rota.caminho}")
def test_outra_empresa_nao_e_vista_nem_mudada(
    rota: Rota, dono: Engine, empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    alheio = Alvo(outra, rota)
    # O corpo é o da própria empresa: aqui só o endereço aponta para a outra.
    corpo = rota.corpo(Alvo(empresa, rota))
    antes = _retrato(dono, outra)
    cliente = empresa.cliente(Papel.GERENTE)

    de_outra = _chamar(cliente, rota, alheio.ids, corpo)

    if "{" in rota.caminho:
        nao_existe = _chamar(cliente, rota, {campo: uuid4() for campo in alheio.ids}, corpo)
        assert de_outra.status_code == nao_existe.status_code == 404
        assert de_outra.json() == nao_existe.json()
    else:
        assert de_outra.is_success
    assert outra.empresa.apelido not in de_outra.text
    assert str(outra.empresa.id) not in de_outra.text
    assert _retrato(dono, outra) == antes


# A tabela da seção 6 do plano, escrita de novo de propósito: mudar um lado só quebra o teste.
TABELA = {
    Permissao.VER_CLIENTES_E_PRECOS: {Papel.VENDEDOR, Papel.FINANCEIRO, Papel.GERENTE},
    Permissao.EDITAR_PEDIDO: {Papel.VENDEDOR, Papel.GERENTE},
    Permissao.APROVAR_PEDIDO: {Papel.VENDEDOR, Papel.GERENTE},
    Permissao.LIBERAR_PEDIDO: {Papel.GERENTE},
    Permissao.MOVER_ESTOQUE: {Papel.ESTOQUE, Papel.GERENTE},
    Permissao.COMPRAR: {Papel.ESTOQUE, Papel.GERENTE},
    Permissao.CONTAS_E_COBRANCA: {Papel.FINANCEIRO, Papel.GERENTE},
    Permissao.HISTORICO_E_USUARIOS: {Papel.GERENTE},
    Permissao.EDITAR_CADASTROS: {Papel.GERENTE},
}


def test_permissoes_seguem_a_tabela() -> None:
    assert {
        permissao: {papel for papel in Papel if permissao in PERMISSOES[papel]}
        for permissao in Permissao
    } == TABELA


@pytest.mark.parametrize("papel", Papel)
@pytest.mark.parametrize("rota", COM_ENTRADA, ids=lambda rota: f"{rota.metodo} {rota.caminho}")
def test_cada_perfil_so_usa_o_que_pode(rota: Rota, papel: Papel, empresa: EmpresaDeTeste) -> None:
    assert rota.exige
    alvo = Alvo(empresa, rota)

    resposta = _chamar(empresa.cliente(papel), rota, alvo.ids, rota.corpo(alvo))

    if rota.exige.permissao is None or papel in TABELA[rota.exige.permissao]:
        assert resposta.is_success, resposta.text
    else:
        assert resposta.status_code == 403
