from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest

from app.modelos import Papel
from testes.conftest import EmpresaDeTeste

NOVO: dict[str, Any] = {
    "nome": "Escola Girassol",
    "contato": "(00) 90000-0001",
    "limite_de_credito": "5000",
    "prazo_em_dias": 28,
    "observacao": "Entrega de manhã.\nFalar com a secretaria.",
}


def test_cadastrar_e_mudar_cliente(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()

    criado = gerente.post("/api/clientes", json=NOVO).json()
    assert criado == NOVO | {
        "id": criado["id"],
        "limite_de_credito": "5000.00",
        "ativo": True,
    }

    caminho = f"/api/clientes/{criado['id']}"
    mudado = gerente.patch(caminho, json={"observacao": "", "limite_de_credito": "100"}).json()
    assert mudado == criado | {"observacao": "", "limite_de_credito": "100.00"}
    assert empresa.cliente(Papel.VENDEDOR).get(caminho).json() == mudado
    evento, *_ = gerente.get("/api/historico").json()
    assert evento["antes"] == {
        "observacao": NOVO["observacao"],
        "limite_de_credito": "5000.00",
    }


@pytest.mark.parametrize(
    "mudanca",
    [
        {"nome": ""},
        {"limite_de_credito": "-1"},
        {"prazo_em_dias": 366},
        {"observacao": "a\x00b"},
        {"observacao": "a" * 1001},
        {"empresa_id": "x"},
    ],
    ids=lambda mudanca: next(iter(mudanca)),
)
def test_recusa_cliente_invalido(empresa: EmpresaDeTeste, mudanca: dict[str, Any]) -> None:
    assert empresa.cliente().post("/api/clientes", json=NOVO | mudanca).status_code == 422


def test_busca_e_filtro(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    gerente.post("/api/clientes", json=NOVO)
    gerente.patch(f"/api/clientes/{empresa.comprador.id}", json={"ativo": False})

    def nomes(**parametros: Any) -> list[str]:
        lista = gerente.get("/api/clientes", params=parametros).json()
        return [cliente["nome"] for cliente in lista["itens"]]

    assert (
        nomes(busca="girassól") == nomes(busca="90000-0001") == nomes(ativo=True) == [NOVO["nome"]]
    )
    assert nomes(ativo=False) == [empresa.comprador.nome]
    assert len(nomes()) == 2


def test_preco_proprio_e_volta_ao_padrao(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    precos = f"/api/clientes/{empresa.comprador.id}/precos"
    preco = f"{precos}/{empresa.produto.id}"

    def visto() -> tuple[str, str, bool]:
        (item,) = gerente.get(precos).json()["itens"]
        return item["preco"], item["preco_padrao"], item["proprio"]

    assert visto() == ("8.00", "10.00", True)
    assert gerente.put(preco, json={"preco": "7.5"}).json()["preco"] == "7.50"
    assert visto() == ("7.50", "10.00", True)

    assert gerente.delete(preco).json()["preco"] == "10.00"
    assert gerente.delete(preco).status_code == 200, "Repetir não é erro e não muda nada."
    assert visto() == ("10.00", "10.00", False)

    # Sem preço próprio, o cliente acompanha o preço padrão.
    gerente.patch(f"/api/produtos/{empresa.produto.id}", json={"preco": "11"})
    assert visto() == ("11.00", "11.00", False)

    eventos = [
        (evento["antes"]["preco"], evento["depois"]["preco"])
        for evento in gerente.get("/api/historico").json()
        if evento["alvo"] == "preco_do_cliente"
    ]
    assert eventos == [("7.50", None), ("8.00", "7.50")]


def test_preco_de_um_cliente_nao_vale_para_outro(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    novo = gerente.post("/api/clientes", json=NOVO).json()
    (item,) = gerente.get(f"/api/clientes/{novo['id']}/precos").json()["itens"]
    assert (item["preco"], item["proprio"]) == ("10.00", False)


def test_nao_mistura_cliente_e_produto_de_empresas_diferentes(
    empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    gerente = empresa.cliente()
    for cliente, produto in ((empresa, outra), (outra, empresa)):
        caminho = f"/api/clientes/{cliente.comprador.id}/precos/{produto.produto.id}"
        assert gerente.put(caminho, json={"preco": "1"}).status_code == 404
        assert gerente.delete(caminho).status_code == 404


def test_dois_precos_novos_ao_mesmo_tempo(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    preco = f"/api/clientes/{empresa.comprador.id}/precos/{empresa.produto.id}"
    for _ in range(5):
        gerente.delete(preco)
        largada = Barrier(2)

        def definir(valor: str, largada: Barrier = largada) -> int:
            cliente = empresa.cliente()
            largada.wait()
            return int(cliente.put(preco, json={"preco": valor}).status_code)

        with ThreadPoolExecutor(2) as dois:
            assert list(dois.map(definir, ["7.00", "9.00"])) == [200, 200]
