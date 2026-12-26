"""A conversa com a Groq, com respostas montadas aqui. Nenhum teste usa a internet."""

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.ia import FORMATO, VERSAO_DO_PROMPT, FalhaDaIA, LeitorGroq, criar_leitor
from testes.conftest import sem_limites

MENSAGEM = "2 canetas para o Seu Zé"
CERTA = {
    "itens": [
        {
            "trecho": "2 canetas",
            "descricao": "caneta",
            "quantidade": 2,
            "unidade": None,
            "preco_citado": None,
        }
    ],
    "entrega": None,
    "observacao": None,
    "repetir": None,
}


def _leitor(responder: Callable[[httpx.Request], httpx.Response]) -> LeitorGroq:
    leitor = LeitorGroq("gsk_chave_de_mentira", "openai/gpt-oss-120b")
    leitor._modelo.http_client = httpx.Client(transport=httpx.MockTransport(responder))
    return leitor


def _resposta(conteudo: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "1",
            "object": "chat.completion",
            "created": 1,
            "model": "openai/gpt-oss-120b",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": conteudo},
                }
            ],
            "usage": {"prompt_tokens": 600, "completion_tokens": 200, "total_tokens": 800},
        },
    )


def test_pedido_para_a_groq() -> None:
    pedidos: list[dict[str, Any]] = []

    def responder(pedido: httpx.Request) -> httpx.Response:
        assert pedido.url.host == "api.groq.com"
        pedidos.append(json.loads(pedido.content))
        return _resposta(json.dumps(CERTA))

    resposta = _leitor(responder).ler(MENSAGEM)

    assert resposta.lida.model_dump() == CERTA
    assert (resposta.tokens, resposta.modelo) == (800, "openai/gpt-oss-120b")
    (pedido,) = pedidos
    assert pedido["messages"][1] == {"role": "user", "content": MENSAGEM}
    # A mensagem nunca entra nas instruções, e a leitura não tem ferramentas.
    assert "Seu Zé" not in pedido["messages"][0]["content"]
    assert not pedido.get("tools")
    assert pedido["temperature"] == 0
    assert pedido["response_format"] == FORMATO


def test_formato_garantido_pela_groq() -> None:
    """O modo estrito exige todos os campos e nenhum a mais, em todos os níveis."""
    assert FORMATO["json_schema"]["strict"] is True
    esquema = FORMATO["json_schema"]["schema"]
    for parte in (esquema, *esquema["$defs"].values()):
        assert parte["additionalProperties"] is False
        assert set(parte["required"]) == set(parte["properties"])
    campos = {*esquema["properties"], *esquema["$defs"]["ItemLido"]["properties"]}
    assert not campos & {"desconto", "produto_id", "codigo", "preco", "total", "status"}
    assert len(VERSAO_DO_PROMPT) == 8


def _erro(status: int, **cabecalhos: str) -> httpx.Response:
    # O corpo do erro traz a mensagem do cliente, como a Groq às vezes faz.
    corpo = {"error": {"message": f"falhou em {MENSAGEM}", "failed_generation": MENSAGEM}}
    return httpx.Response(status, json=corpo, headers=cabecalhos)


def _lancar(erro: Exception) -> httpx.Response:
    raise erro


@pytest.mark.parametrize(
    ("responder", "motivo", "esperar"),
    [
        (lambda _: _erro(429, **{"retry-after": "7"}), "cota", 8),
        (lambda _: _erro(429), "cota", 60),
        (lambda _: _erro(500), "fora_do_ar", 5),
        (lambda _: _erro(503), "fora_do_ar", 5),
        (lambda _: _lancar(httpx.ReadTimeout("demorou")), "fora_do_ar", 5),
        (lambda _: _lancar(httpx.ConnectError("sem internet")), "fora_do_ar", 5),
        # A resposta não coube, e a Groq devolve 400.
        (lambda _: _erro(400), "ilegivel", None),
        (lambda _: _erro(401), "recusada", None),
        (lambda _: _erro(413), "recusada", None),
        (lambda _: _resposta('{"itens": [{"trecho": "2 can'), "ilegivel", None),
        (lambda _: _resposta(""), "ilegivel", None),
        (lambda _: _resposta(json.dumps(CERTA | {"desconto": 90})), "ilegivel", None),
    ],
    ids=[
        "429 com espera",
        "429 sem espera",
        "500",
        "503",
        "demorou",
        "sem internet",
        "400",
        "chave errada",
        "grande demais",
        "cortada",
        "vazia",
        "campo a mais",
    ],
)
def test_erros_viram_motivo_e_nao_vazam_a_mensagem(
    responder: Callable[[httpx.Request], httpx.Response],
    motivo: str,
    esperar: int | None,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    pedidos = 0

    def contar(pedido: httpx.Request) -> httpx.Response:
        nonlocal pedidos
        pedidos += 1
        return responder(pedido)

    with caplog.at_level(logging.INFO), pytest.raises(FalhaDaIA) as falha:
        _leitor(contar).ler(MENSAGEM)

    assert (falha.value.motivo, falha.value.esperar) == (motivo, esperar)
    # Quem decide repetir é a fila. Uma repetição escondida gastaria a cota sem contar.
    assert pedidos == 1
    escrito = caplog.text + "".join(capfd.readouterr())
    assert "Seu Zé" not in escrito
    assert "gsk_" not in escrito


def test_chave_nao_aparece_na_configuracao() -> None:
    config = sem_limites()
    assert criar_leitor(config) is None
    assert "gsk_" not in repr(type(config)(database_url="x", groq_api_key="gsk_segredo"))
