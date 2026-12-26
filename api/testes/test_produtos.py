from typing import Any

import pytest

from app.modelos import Papel
from testes.conftest import EmpresaDeTeste

NOVO: dict[str, Any] = {
    "codigo": "lap-hb",
    "nome": "Lápis preto HB",
    "unidades_por_embalagem": 144,
    "preco": "0.95",
    "custo": "0.41",
    "estoque_de_seguranca": 300,
    "estoque_inicial": 290,
}


def test_gerente_cadastra_e_o_estoque_ja_nasce(empresa: EmpresaDeTeste) -> None:
    resposta = empresa.cliente().post("/api/produtos", json=NOVO)

    assert resposta.status_code == 201
    visto = resposta.json()
    assert (visto["codigo"], visto["preco"], visto["custo"]) == ("LAP-HB", "0.95", "0.41")
    assert visto["estoque"]["disponivel_em_embalagens"] == {"embalagens": 2, "soltas": 2}
    assert empresa.cliente().get(f"/api/produtos/{visto['id']}").json() == visto
    movimentacoes = empresa.cliente().get(f"/api/produtos/{visto['id']}/movimentacoes").json()
    assert [(m["quantidade"], m["quem"]) for m in movimentacoes] == [
        (290, empresa.usuarios[Papel.GERENTE].nome)
    ]


@pytest.mark.parametrize(
    ("papel", "ve_preco", "ve_custo"),
    [
        (Papel.VENDEDOR, True, False),
        (Papel.ESTOQUE, False, True),
        (Papel.FINANCEIRO, True, False),
        (Papel.GERENTE, True, True),
    ],
)
def test_preco_e_custo_so_para_quem_pode(
    empresa: EmpresaDeTeste, papel: Papel, ve_preco: bool, ve_custo: bool
) -> None:
    cliente = empresa.cliente(papel)
    um = cliente.get(f"/api/produtos/{empresa.produto.id}").json()
    (da_lista,) = cliente.get("/api/produtos").json()["itens"]

    for visto in (um, da_lista):
        assert visto["preco"] == ("10.00" if ve_preco else None)
        assert visto["custo"] == ("6.00" if ve_custo else None)


def test_codigo_so_repete_em_empresas_diferentes(
    empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    gerente = empresa.cliente()
    assert gerente.post("/api/produtos", json=NOVO).status_code == 201
    assert gerente.post("/api/produtos", json=NOVO | {"codigo": "LAP-HB"}).status_code == 409
    mudanca = {"codigo": "lap-hb"}
    caminho = f"/api/produtos/{empresa.produto.id}"
    assert gerente.patch(caminho, json=mudanca).status_code == 409
    assert outra.cliente().post("/api/produtos", json=NOVO).status_code == 201


@pytest.mark.parametrize(
    "mudanca",
    [
        {"codigo": ""},
        {"codigo": "A B"},
        {"nome": " "},
        {"preco": "0"},
        {"preco": "-1"},
        {"preco": "1.999"},
        {"preco": "NaN"},
        {"preco": "10000000000"},
        {"custo": "-0.01"},
        {"unidades_por_embalagem": 0},
        {"estoque_inicial": -1},
        {"fisico": 10},
    ],
    ids=str,
)
def test_recusa_produto_invalido(empresa: EmpresaDeTeste, mudanca: dict[str, Any]) -> None:
    assert empresa.cliente().post("/api/produtos", json=NOVO | mudanca).status_code == 422


def test_mudar_guarda_so_o_que_mudou(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    caminho = f"/api/produtos/{empresa.produto.id}"

    assert gerente.patch(caminho, json={"preco": "12.5", "custo": "6"}).json()["preco"] == "12.50"
    gerente.patch(caminho, json={"preco": 12.50})  # Nada muda, nada é registrado.
    assert gerente.patch(caminho, json={"estoque": 99}).status_code == 422

    evento, *_ = gerente.get("/api/historico").json()
    assert (evento["antes"], evento["depois"]) == ({"preco": "10.00"}, {"preco": "12.50"})
    assert len(gerente.get("/api/historico").json()) == 2


@pytest.mark.parametrize(
    ("busca", "acha"),
    [
        ("lapis", True),
        ("LÁPIS", True),
        ("hb", True),
        ("lap-", True),
        ("caneta azul", False),
        ("%", False),
        ("_", False),
        ("\\", False),
    ],
)
def test_busca_por_nome_ou_codigo(empresa: EmpresaDeTeste, busca: str, acha: bool) -> None:
    gerente = empresa.cliente()
    gerente.post("/api/produtos", json=NOVO)

    achados = gerente.get("/api/produtos", params={"busca": busca}).json()

    assert ["LAP-HB"] * acha == [produto["codigo"] for produto in achados["itens"]]
    assert achados["total"] == acha


def test_filtros_e_paginas(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    for numero in range(4):
        gerente.post(
            "/api/produtos",
            json=NOVO | {"codigo": f"P{numero}", "nome": f"Pasta {numero}", "estoque_inicial": 300},
        )
    gerente.post("/api/produtos", json=NOVO)
    gerente.patch(f"/api/produtos/{empresa.produto.id}", json={"ativo": False})

    def codigos(**parametros: Any) -> tuple[list[str], int]:
        lista = gerente.get("/api/produtos", params=parametros).json()
        return [produto["codigo"] for produto in lista["itens"]], lista["total"]

    assert codigos(faltando=True) == (["LAP-HB"], 1)
    assert codigos(ativo=False) == ([empresa.produto.codigo], 1)
    assert codigos(ativo=True, por_pagina=2) == (["LAP-HB", "P0"], 5)
    assert codigos(ativo=True, por_pagina=2, pagina=3) == (["P3"], 5)
    assert codigos(pagina=9) == ([], 6)
    assert gerente.get("/api/produtos", params={"por_pagina": 101}).status_code == 422
    assert gerente.get("/api/produtos", params={"empresa_id": "x"}).status_code == 422
