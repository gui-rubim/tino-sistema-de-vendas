from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.acesso import Acesso
from app.banco import informar_empresa
from app.estoque import mover
from app.modelos import Cliente, Estoque, Papel, StatusDoPedido, TipoDeMovimentacao
from testes.conftest import EmpresaDeTeste, nova_chave
from testes.test_estoque import conferir_saldos

S = StatusDoPedido


def saldo(empresa: EmpresaDeTeste, produto_id: object = None) -> tuple[int, int]:
    produto = empresa.cliente().get(f"/api/produtos/{produto_id or empresa.produto.id}").json()
    return produto["estoque"]["fisico"], produto["estoque"]["reservado"]


def credito_usado(empresa: EmpresaDeTeste) -> str:
    credito = empresa.cliente().get(f"/api/clientes/{empresa.comprador.id}/credito").json()
    return str(credito["usado"])


def novo_produto(empresa: EmpresaDeTeste, codigo: str, estoque: int = 1000) -> str:
    corpo = {
        "codigo": codigo,
        "nome": f"Produto {codigo}",
        "preco": "1.00",
        "custo": "0.50",
        "estoque_inicial": estoque,
    }
    return str(empresa.cliente().post("/api/produtos", json=corpo).json()["id"])


def item(produto_id: object, quantidade: int = 1, medida: str = "unidade") -> dict[str, Any]:
    return {"produto_id": str(produto_id), "quantidade": quantidade, "medida": medida}


def ao_mesmo_tempo(quantos: int, fazer: Any) -> list[Any]:
    largada = Barrier(quantos)

    def correr(numero: int) -> Any:
        largada.wait()
        return fazer(numero)

    with ThreadPoolExecutor(quantos) as todos:
        return list(todos.map(correr, range(quantos)))


def test_do_rascunho_ao_pagamento(dono: Engine, empresa: EmpresaDeTeste) -> None:
    pedido = empresa.rascunho(
        itens=[item(empresa.produto.id, 1, "embalagem")], desconto="10", entrega="2027-01-05"
    )
    assert (pedido["numero"], pedido["status"], pedido["versao"]) == (1, "rascunho", 1)
    assert (pedido["subtotal"], pedido["total"]) == ("96.00", "86.40")
    assert pedido["itens"][0]["quantidade"] == 12
    assert pedido["itens"][0]["em_embalagens"] == {"embalagens": 1, "soltas": 0}
    assert pedido["entrega"] == "2027-01-05"
    assert (saldo(empresa), credito_usado(empresa)) == ((30, 0), "0.00")

    pedido = empresa.agir(pedido, "aprovar", Papel.VENDEDOR).json()
    assert pedido["status"] == "aprovado"
    assert (saldo(empresa), credito_usado(empresa)) == ((30, 12), "86.40")

    pedido = empresa.agir(pedido, "separar", Papel.ESTOQUE).json()
    assert (saldo(empresa), credito_usado(empresa)) == ((30, 12), "86.40")

    pedido = empresa.agir(pedido, "entregar", Papel.ESTOQUE).json()
    assert (pedido["status"], pedido["versao"]) == ("entregue", 4)
    assert (saldo(empresa), credito_usado(empresa)) == ((18, 0), "86.40")

    financeiro = empresa.cliente(Papel.FINANCEIRO)
    (conta,) = financeiro.get("/api/contas").json()["itens"]
    assert (conta["valor"], conta["pedido"], conta["situacao"]) == ("86.40", 1, "a_vencer")
    pago = financeiro.post(f"/api/contas/{conta['id']}/pagar", headers=nova_chave()).json()
    assert pago["situacao"] == "paga"
    assert credito_usado(empresa) == "0.00"

    acoes = [evento["acao"] for evento in empresa.cliente().get("/api/historico").json()]
    assert acoes == ["recebeu", "entregou", "separou", "aprovou", "criou", "criou"]
    movimentacoes = (
        empresa.cliente().get(f"/api/produtos/{empresa.produto.id}/movimentacoes").json()
    )
    assert [(m["tipo"], m["fisico"], m["reservado"], m["pedido"]) for m in movimentacoes] == [
        ("entrega", -12, -12, 1),
        ("reserva", 0, 12, 1),
        ("entrada_inicial", 30, 0, None),
    ]
    conferir_saldos(dono)


@pytest.mark.parametrize(
    ("mudanca", "motivos"),
    [
        ({"desconto": "10"}, []),
        ({"desconto": "10.01"}, ["desconto"]),
        ({"quantidade": 10}, []),
        ({"quantidade": 11}, ["credito"]),
        ({"quantidade": 13, "desconto": "20"}, ["credito", "desconto"]),
    ],
    ids=str,
)
def test_passou_do_limite_espera_o_gerente(
    dono: Engine, empresa: EmpresaDeTeste, mudanca: dict[str, Any], motivos: list[str]
) -> None:
    """O crédito é de 80,00 aqui: dez unidades de 8,00 usam tudo e ainda passam."""
    empresa.cliente().patch(
        f"/api/clientes/{empresa.comprador.id}", json={"limite_de_credito": "80"}
    )
    pedido = empresa.agir(empresa.rascunho(**mudanca), "aprovar", Papel.VENDEDOR).json()

    assert pedido["motivos_da_liberacao"] == motivos
    if not motivos:
        assert pedido["status"] == "aprovado"
        return
    assert pedido["status"] == "aguardando_liberacao"
    assert (saldo(empresa), credito_usado(empresa)) == ((30, 0), "0.00")
    evento = empresa.cliente().get("/api/historico").json()[0]
    assert (evento["acao"], evento["depois"]["motivos"]) == ("pediu_liberacao", motivos)

    assert empresa.agir(pedido, "liberar", Papel.VENDEDOR).status_code == 403
    assert empresa.agir(pedido, "liberar").json()["status"] == "aprovado"
    assert saldo(empresa) == (30, mudanca.get("quantidade", 1))
    conferir_saldos(dono)


ACOES = {
    "aprovar": {S.RASCUNHO},
    "liberar": {S.AGUARDANDO_LIBERACAO},
    "separar": {S.APROVADO},
    "entregar": {S.SEPARADO},
    "cancelar": {S.RASCUNHO, S.AGUARDANDO_LIBERACAO, S.APROVADO, S.SEPARADO},
}


@pytest.mark.parametrize("status", S)
def test_so_existem_as_mudancas_combinadas(
    dono: Engine, empresa: EmpresaDeTeste, status: StatusDoPedido
) -> None:
    for acao, sai_de in ACOES.items():
        pedido = empresa.pedido_em(status)
        esperado = 200 if status in sai_de else 409
        assert empresa.agir(pedido, acao).status_code == esperado, acao
    editar = {"versao": pedido["versao"], "cliente_id": pedido["cliente_id"]}
    editar["itens"] = [item(empresa.produto.id)]
    pedido = empresa.pedido_em(status)
    resposta = empresa.cliente().put(
        f"/api/pedidos/{pedido['id']}", json=editar | {"versao": pedido["versao"]}
    )
    assert resposta.status_code == (200 if status == S.RASCUNHO else 409)
    conferir_saldos(dono)


@pytest.mark.parametrize("status", [S.RASCUNHO, S.AGUARDANDO_LIBERACAO, S.APROVADO, S.SEPARADO])
def test_cancelar_devolve_a_reserva(
    dono: Engine, empresa: EmpresaDeTeste, status: StatusDoPedido
) -> None:
    pedido = empresa.pedido_em(status, quantidade=5)
    assert empresa.agir(pedido, "cancelar", Papel.VENDEDOR).json()["status"] == "cancelado"
    assert (saldo(empresa), credito_usado(empresa)) == ((30, 0), "0.00")
    conferir_saldos(dono)


def test_faltou_um_item_nada_e_reservado(dono: Engine, empresa: EmpresaDeTeste) -> None:
    pouco, muito = novo_produto(empresa, "POUCO", 3), novo_produto(empresa, "MUITO")
    pedido = empresa.rascunho(itens=[item(muito, 5), item(pouco, 4), item(empresa.produto.id, 31)])

    resposta = empresa.agir(pedido, "aprovar")

    assert resposta.status_code == 409
    assert "Produto POUCO (tem 3, precisa de 4)" in resposta.json()["detail"]
    assert "(tem 30, precisa de 31)" in resposta.json()["detail"]
    assert "MUITO" not in resposta.json()["detail"]
    assert saldo(empresa) == (30, 0)
    assert saldo(empresa, muito) == (1000, 0)
    visto = empresa.cliente().get(f"/api/pedidos/{pedido['id']}").json()
    assert visto == pedido
    conferir_saldos(dono)


def test_tela_velha_nao_sobrescreve(empresa: EmpresaDeTeste) -> None:
    velho = empresa.rascunho()
    caminho = f"/api/pedidos/{velho['id']}"
    corpo = {"cliente_id": velho["cliente_id"], "itens": [item(empresa.produto.id, 3)]}

    novo = empresa.cliente().put(caminho, json=corpo | {"versao": 1}).json()
    assert (novo["versao"], novo["total"]) == (2, "24.00")

    assert empresa.cliente().put(caminho, json=corpo | {"versao": 1}).status_code == 409
    assert empresa.agir(velho, "aprovar").status_code == 409
    assert empresa.agir(novo, "aprovar").status_code == 200


def test_pedido_guarda_o_preco_do_momento(empresa: EmpresaDeTeste) -> None:
    pedido = empresa.rascunho()
    preco = f"/api/clientes/{empresa.comprador.id}/precos/{empresa.produto.id}"
    empresa.cliente().put(preco, json={"preco": "9.00"})

    caminho = f"/api/pedidos/{pedido['id']}"
    assert empresa.cliente().get(caminho).json()["total"] == "8.00"
    corpo = {"cliente_id": pedido["cliente_id"], "itens": [item(empresa.produto.id)], "versao": 1}
    editado = empresa.cliente().put(caminho, json=corpo).json()
    assert editado["total"] == "9.00", "Salvar o rascunho de novo atualiza os preços."

    empresa.agir(editado, "aprovar")
    empresa.cliente().put(preco, json={"preco": "1.00"})
    assert empresa.cliente().get(caminho).json()["total"] == "9.00"


def test_centavo_arredonda_uma_vez_so(empresa: EmpresaDeTeste) -> None:
    a, b = novo_produto(empresa, "A"), novo_produto(empresa, "B")
    for produto in (a, b):
        empresa.cliente().patch(f"/api/produtos/{produto}", json={"preco": "0.05"})
    # Cada linha daria 0,045. Arredondar por linha somaria 0,10 em vez de 0,09.
    assert empresa.rascunho(itens=[item(a), item(b)], desconto="10")["total"] == "0.09"


def test_total_zero_e_total_grande_demais(empresa: EmpresaDeTeste) -> None:
    assert empresa.agir(empresa.rascunho(desconto="100"), "aprovar").status_code == 409

    empresa.cliente().patch(f"/api/produtos/{empresa.produto.id}", json={"preco": "9999999999.99"})
    empresa.cliente().delete(f"/api/clientes/{empresa.comprador.id}/precos/{empresa.produto.id}")
    corpo = {
        "cliente_id": str(empresa.comprador.id),
        "itens": [item(empresa.produto.id, 1_000_000)],
    }
    resposta = empresa.cliente().post("/api/pedidos", json=corpo, headers=nova_chave())
    assert resposta.status_code == 422


@pytest.mark.parametrize(
    "mudanca",
    [
        {"itens": []},
        {"itens": [{"produto_id": "x", "quantidade": 1}]},
        {"desconto": "-1"},
        {"desconto": "101"},
        {"desconto": "1.001"},
        {"entrega": "amanhã"},
        {"total": "1"},
        {"preco": "1"},
    ],
    ids=str,
)
def test_recusa_pedido_invalido(empresa: EmpresaDeTeste, mudanca: dict[str, Any]) -> None:
    corpo = {"cliente_id": str(empresa.comprador.id), "itens": [item(empresa.produto.id)]}
    enviar = empresa.cliente().post
    assert enviar("/api/pedidos", json=corpo | mudanca, headers=nova_chave()).status_code == 422
    for itens in ([item(empresa.produto.id)] * 2, [item(empresa.produto.id, 0)]):
        resposta = enviar("/api/pedidos", json=corpo | {"itens": itens}, headers=nova_chave())
        assert resposta.status_code == 422


def test_cliente_e_produto_desativados(empresa: EmpresaDeTeste) -> None:
    gerente = empresa.cliente()
    for caminho in (
        f"/api/clientes/{empresa.comprador.id}",
        f"/api/produtos/{empresa.produto.id}",
    ):
        pedido = empresa.rascunho()
        gerente.patch(caminho, json={"ativo": False})
        corpo = {"cliente_id": pedido["cliente_id"], "itens": [item(empresa.produto.id)]}
        resposta = gerente.post("/api/pedidos", json=corpo, headers=nova_chave())
        assert resposta.status_code == 409
        assert empresa.agir(pedido, "aprovar").status_code == 409
        gerente.patch(caminho, json={"ativo": True})
        assert empresa.agir(pedido, "aprovar").status_code == 200


def test_nao_usa_cliente_nem_produto_de_outra_empresa(
    empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    for cliente, produto in ((empresa, outra), (outra, empresa)):
        corpo = {
            "cliente_id": str(cliente.comprador.id),
            "itens": [item(produto.produto.id)],
        }
        resposta = empresa.cliente().post("/api/pedidos", json=corpo, headers=nova_chave())
        assert resposta.status_code == 404


def test_estoque_ve_o_pedido_sem_os_valores(empresa: EmpresaDeTeste) -> None:
    pedido = empresa.pedido_em(S.APROVADO)
    estoquista = empresa.cliente(Papel.ESTOQUE)
    visto = estoquista.get(f"/api/pedidos/{pedido['id']}").json()
    (na_lista,) = estoquista.get("/api/pedidos").json()["itens"]
    separado = empresa.agir(pedido, "separar", Papel.ESTOQUE).json()

    for resposta in (visto, separado):
        assert [resposta[campo] for campo in ("total", "subtotal", "desconto")] == [None] * 3
        assert (resposta["itens"][0]["preco"], resposta["itens"][0]["total"]) == (None, None)
        assert resposta["itens"][0]["quantidade"] == 1
    assert na_lista["total"] is None


def test_lista_com_busca_e_filtro(empresa: EmpresaDeTeste) -> None:
    caminho = f"/api/clientes/{empresa.comprador.id}"
    empresa.cliente().patch(caminho, json={"nome": "Papelaria São João"})
    empresa.rascunho()
    empresa.pedido_em(S.APROVADO)
    empresa.pedido_em(S.CANCELADO)

    def numeros(**parametros: Any) -> list[int]:
        lista = empresa.cliente().get("/api/pedidos", params=parametros).json()
        return [pedido["numero"] for pedido in lista["itens"]]

    assert numeros() == [3, 2, 1]
    assert numeros(busca="2") == [2]
    assert numeros(busca="SAO JOAO") == [3, 2, 1]
    assert numeros(status="cancelado") == [3]
    assert numeros(cliente_id=str(empresa.comprador.id), por_pagina=1, pagina=2) == [2]
    assert numeros(busca="9" * 100) == []


# --- várias pessoas ao mesmo tempo


def test_50_aprovacoes_nao_vendem_mais_do_que_existe(dono: Engine, empresa: EmpresaDeTeste) -> None:
    pedidos = [empresa.rascunho() for _ in range(50)]

    codigos = ao_mesmo_tempo(50, lambda n: empresa.agir(pedidos[n], "aprovar").status_code)

    assert Counter(codigos) == {200: 30, 409: 20}
    assert saldo(empresa) == (30, 30)
    conferir_saldos(dono)


def test_50_aprovacoes_nao_passam_do_credito(dono: Engine, empresa: EmpresaDeTeste) -> None:
    empresa.cliente().patch(
        f"/api/clientes/{empresa.comprador.id}", json={"limite_de_credito": "100"}
    )
    pedidos = [empresa.rascunho() for _ in range(50)]

    vistos = ao_mesmo_tempo(50, lambda n: empresa.agir(pedidos[n], "aprovar").json()["status"])

    # Cabem 12 pedidos de 8,00 em 100,00. O resto espera o gerente.
    assert Counter(vistos) == {"aprovado": 12, "aguardando_liberacao": 38}
    assert credito_usado(empresa) == "96.00"
    conferir_saldos(dono)


def test_produtos_em_ordem_trocada_nao_travam(dono: Engine, empresa: EmpresaDeTeste) -> None:
    a, b = novo_produto(empresa, "A"), novo_produto(empresa, "B")
    ordens = ([item(a), item(b)], [item(b), item(a)])
    pedidos = [empresa.rascunho(itens=ordens[n % 2]) for n in range(20)]

    codigos = ao_mesmo_tempo(20, lambda n: empresa.agir(pedidos[n], "aprovar").status_code)

    assert codigos == [200] * 20
    assert saldo(empresa, a) == saldo(empresa, b) == (1000, 20)
    conferir_saldos(dono)


def test_a_ordem_das_travas_nao_depende_de_quem_chama(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    """Direto na função: pela rota, o banco costuma devolver os itens já em ordem, por acaso."""
    produtos = [UUID(novo_produto(empresa, codigo)) for codigo in "ABCDEF"]

    def ajustar(numero: int) -> None:
        ordem = produtos if numero % 2 else produtos[::-1]
        for _ in range(5):
            with Session(app.state.engine) as db, db.begin():
                informar_empresa(db, empresa.empresa.id)
                acesso = Acesso(db, empresa.empresa, empresa.usuarios[Papel.GERENTE])
                mover(acesso, TipoDeMovimentacao.AJUSTE, dict.fromkeys(ordem, 1), motivo="Teste")

    ao_mesmo_tempo(10, ajustar)

    assert {saldo(empresa, produto) for produto in produtos} == {(1050, 0)}
    conferir_saldos(dono)


def test_aprovar_entregar_e_cancelar_juntos_nao_travam(
    dono: Engine, empresa: EmpresaDeTeste
) -> None:
    """Mesmo cliente e mesmo produto: a entrega grava a conta dele enquanto outro é aprovado."""
    produto = [item(novo_produto(empresa, "A"))]
    pedidos = [
        (acao, empresa.pedido_em(status, itens=produto))
        for _ in range(7)
        for acao, status in (
            ("aprovar", S.RASCUNHO),
            ("entregar", S.SEPARADO),
            ("cancelar", S.APROVADO),
        )
    ]

    codigos = ao_mesmo_tempo(
        len(pedidos), lambda n: empresa.agir(pedidos[n][1], pedidos[n][0]).status_code
    )

    assert codigos == [200] * len(pedidos)
    conferir_saldos(dono)


def test_numeros_nao_repetem_nem_pulam(empresa: EmpresaDeTeste, outra: EmpresaDeTeste) -> None:
    numeros = ao_mesmo_tempo(10, lambda _: empresa.rascunho()["numero"])
    assert sorted(numeros) == list(range(1, 11))
    assert outra.rascunho()["numero"] == 1, "Cada empresa tem a própria contagem."


# --- chave contra repetição


def test_clique_duplo_nao_repete(dono: Engine, empresa: EmpresaDeTeste) -> None:
    pedido = empresa.rascunho()

    respostas = ao_mesmo_tempo(5, lambda _: empresa.agir(pedido, "aprovar", chave="mesmo-clique"))

    assert {resposta.status_code for resposta in respostas} == {200}
    assert len({resposta.text for resposta in respostas}) == 1
    assert respostas[0].json()["versao"] == 2
    assert saldo(empresa) == (30, 1)

    corpo = {"cliente_id": pedido["cliente_id"], "itens": [item(empresa.produto.id)]}
    criados = ao_mesmo_tempo(
        5,
        lambda _: (
            empresa.cliente()
            .post("/api/pedidos", json=corpo, headers=nova_chave("criar-uma-vez"))
            .json()["numero"]
        ),
    )
    assert criados == [2] * 5
    conferir_saldos(dono)


def test_chave_nao_serve_para_outra_acao_nem_outra_pessoa(empresa: EmpresaDeTeste) -> None:
    um, outro = empresa.rascunho(), empresa.rascunho()
    assert empresa.agir(um, "aprovar", chave="chave-usada").status_code == 200
    assert empresa.agir(outro, "aprovar", chave="chave-usada").status_code == 422
    assert empresa.agir(um, "cancelar", chave="chave-usada").status_code == 422
    # Para outra pessoa a chave é nova, então o pedido é conferido de verdade.
    assert empresa.agir(um, "aprovar", Papel.VENDEDOR, chave="chave-usada").status_code == 409


def test_erro_nao_gasta_a_chave(empresa: EmpresaDeTeste) -> None:
    pedido = empresa.rascunho(31)
    assert empresa.agir(pedido, "aprovar", chave="tentar-de-novo").status_code == 409
    corpo = {"quantidade": 5, "medida": "unidade", "motivo": "Contagem"}
    empresa.cliente().post(
        f"/api/produtos/{empresa.produto.id}/ajustes", json=corpo, headers=nova_chave()
    )
    assert empresa.agir(pedido, "aprovar", chave="tentar-de-novo").status_code == 200


def test_acao_sem_chave_e_recusada(empresa: EmpresaDeTeste) -> None:
    pedido = empresa.rascunho()
    caminho = f"/api/pedidos/{pedido['id']}/aprovar"
    for cabecalhos in ({}, {"Idempotency-Key": "curta"}, {"Idempotency-Key": "com espaço aqui"}):
        resposta = empresa.cliente().post(
            caminho,
            json={"versao": 1},
            headers=[(nome, valor.encode()) for nome, valor in cabecalhos.items()],
        )
        assert resposta.status_code == 422


def test_banco_segura_se_o_codigo_errar(app: FastAPI, empresa: EmpresaDeTeste) -> None:
    empresa.pedido_em(S.APROVADO, quantidade=10)
    for comando in (
        update(Estoque).values(fisico=9),
        update(Estoque).values(reservado=-1),
        update(Cliente).values(limite_de_credito=-1),
    ):
        with Session(app.state.engine) as db:
            informar_empresa(db, empresa.empresa.id)
            with pytest.raises(IntegrityError, match="ck_"):
                db.execute(comando)
