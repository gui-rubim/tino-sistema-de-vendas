"""Regras que valem para todas as rotas, inclusive as que ainda não existem.

Rota nova entra aqui sozinha. Se ela precisar de algo que o teste não conhece, ele falha e avisa.
"""

from collections.abc import Iterator
from typing import Any, NamedTuple
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from sqlalchemy import Engine, text

from app.acesso import Exigir
from app.main import criar_app
from app.modelos import Papel
from app.permissoes import PERMISSOES, Permissao
from testes.conftest import EmpresaDeTeste, navegador

LIVRE = "livre"
SO_ENTRAR = "só entrar"

# O que cada rota precisa exigir. Fica separado do código de propósito: se a rota afrouxar,
# o teste quebra. Rota nova só passa depois de alguém decidir e escrever aqui.
EXIGE: dict[tuple[str, str], Permissao | str] = {
    ("GET", "/api/saude"): LIVRE,
    ("POST", "/api/entrar"): LIVRE,
    ("POST", "/api/sair"): LIVRE,
    ("GET", "/api/eu"): SO_ENTRAR,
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
}


class Rota(NamedTuple):
    metodo: str
    caminho: str
    exige: Exigir | None

    @property
    def corpo(self) -> dict[str, Any] | None:
        if self.metodo in ("GET", "DELETE"):
            return None
        assert (self.metodo, self.caminho) in CORPOS, f"Ponha em CORPOS um exemplo para {self}"
        return CORPOS[self.metodo, self.caminho]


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


def _ids_de(alvo: EmpresaDeTeste) -> dict[str, object]:
    return {
        "usuario_id": alvo.usuarios[Papel.VENDEDOR].id,
        "produto_id": alvo.produto.id,
        "cliente_id": alvo.comprador.id,
    }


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
    caminho = rota.caminho.format(**_ids_de(empresa))
    resposta = navegador(app).request(rota.metodo, caminho, json=rota.corpo)
    assert resposta.status_code == 401


@pytest.mark.parametrize("rota", COM_ENTRADA, ids=lambda rota: f"{rota.metodo} {rota.caminho}")
def test_outra_empresa_nao_e_vista_nem_mudada(
    rota: Rota, dono: Engine, empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    antes = _retrato(dono, outra)
    cliente = empresa.cliente(Papel.GERENTE)

    de_outra = cliente.request(rota.metodo, rota.caminho.format(**_ids_de(outra)), json=rota.corpo)

    if "{" in rota.caminho:
        inexistente = {campo: uuid4() for campo in _ids_de(outra)}
        nao_existe = cliente.request(
            rota.metodo, rota.caminho.format(**inexistente), json=rota.corpo
        )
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
    caminho = rota.caminho.format(**_ids_de(empresa))

    resposta = empresa.cliente(papel).request(rota.metodo, caminho, json=rota.corpo)

    if rota.exige.permissao is None or papel in TABELA[rota.exige.permissao]:
        assert resposta.is_success, resposta.text
    else:
        assert resposta.status_code == 403
