"""Faz o caminho completo pela API no ar e mostra cada passo.

Uso: docker compose exec api python -m app.roteiro [endereço do site]

Usa só a API, como um visitante. As duas cópias que ele abre somem em 24 horas.
"""

import json
import secrets
import sys
import time
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

SITE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"


class Pessoa:
    """Alguém usando o sistema em um navegador só seu."""

    def __init__(self) -> None:
        self.cookie = ""

    def pedir(
        self,
        metodo: str,
        caminho: str,
        corpo: object = None,
        espera: int = 200,
        chave: str | None = None,
    ) -> Any:
        pedido = Request(  # noqa: S310 (quem roda escolhe o endereço)
            f"{SITE}/api{caminho}",
            method=metodo,
            data=None if corpo is None else json.dumps(corpo).encode(),
            headers={
                "Content-Type": "application/json",
                "Cookie": self.cookie,
                "Idempotency-Key": chave or uuid4().hex,
            },
        )
        try:
            resposta = urlopen(pedido, timeout=30)  # noqa: S310
        except HTTPError as erro:
            resposta = erro
        with resposta:
            texto = resposta.read().decode()
            if resposta.status != espera:
                raise SystemExit(
                    f"FALHOU: {metodo} {caminho} deu {resposta.status}, e não {espera}. {texto}"
                )
            if novo := resposta.headers.get("Set-Cookie"):
                self.cookie = novo.split(";")[0]
        return json.loads(texto) if texto else None


def _contar(produto: dict[str, Any]) -> str:
    """O mesmo saldo nas duas medidas, como vai aparecer na tela."""
    partes = produto["estoque"]["disponivel_em_embalagens"]
    return (
        f"{produto['estoque']['disponivel']} ({partes['embalagens']} de"
        f" {produto['unidades_por_embalagem']} e {partes['soltas']} soltas)"
    )


def _vender(ana: Pessoa, bia: Pessoa, escola: dict[str, Any], lapis: dict[str, Any]) -> Any:
    """Do rascunho ao pagamento."""

    def agir(quem: Pessoa, acao: str, pedido: Any, **mais: Any) -> Any:
        caminho = f"/pedidos/{pedido['id']}/{acao}"
        return quem.pedir("POST", caminho, {"versao": pedido["versao"]}, **mais)

    def reservado() -> int:
        return int(ana.pedir("GET", f"/produtos/{lapis['id']}")["estoque"]["reservado"])

    credito = f"/clientes/{escola['id']}/credito"
    usado_antes = bia.pedir("GET", credito)["usado"]
    item = {"produto_id": lapis["id"], "quantidade": 1, "medida": "embalagem"}
    novo = {"cliente_id": escola["id"], "itens": [item]}
    pedido = bia.pedir("POST", "/pedidos", novo, 201, chave="um-clique-so")
    repetido = bia.pedir("POST", "/pedidos", novo, 201, chave="um-clique-so")
    if repetido != pedido:
        raise SystemExit("FALHOU: o clique duplo criou outro pedido.")
    print(
        f"9. Bia fez o pedido {pedido['numero']} para {pedido['cliente']}:"
        f" {pedido['itens'][0]['quantidade']} lápis, R$ {pedido['total']}."
        " Clicou duas vezes e continuou um só."
    )

    antes = reservado()
    pedido = agir(bia, "aprovar", pedido, chave="aprovar-uma-vez")
    print(f"10. Bia aprovou. Reservado: de {antes} para {reservado()}.")

    com_desconto = bia.pedir("POST", "/pedidos", novo | {"desconto": "20"}, 201)
    com_desconto = agir(bia, "aprovar", com_desconto)
    recusa = agir(bia, "liberar", com_desconto, espera=403)
    print(
        f"11. Outro pedido, com 20% de desconto, ficou em: {com_desconto['status']}."
        f" Bia tentou liberar: {recusa['detail']}"
    )
    com_desconto = agir(ana, "liberar", com_desconto)
    com_reserva = reservado()
    agir(ana, "cancelar", com_desconto)
    print(f"12. Ana liberou e depois cancelou. Reservado: de {com_reserva} para {reservado()}.")

    pedido = agir(ana, "entregar", agir(ana, "separar", pedido))
    conta = next(
        conta
        for conta in ana.pedir("GET", f"/contas?cliente_id={escola['id']}&situacao=a_vencer")[
            "itens"
        ]
        if conta["pedido"] == pedido["numero"]
    )
    usado = bia.pedir("GET", credito)["usado"]
    print(
        f"13. Pedido entregue. Nasceu a conta de R$ {conta['valor']}, para {conta['vencimento']}."
        f" Crédito usado: de R$ {usado_antes} para R$ {usado}."
    )
    ana.pedir("POST", f"/contas/{conta['id']}/pagar")
    usado = bia.pedir("GET", credito)["usado"]
    if usado != usado_antes:
        raise SystemExit("FALHOU: o pagamento não devolveu o crédito.")
    print(f"14. A escola pagou, e o crédito usado voltou para R$ {usado}.")

    painel = ana.pedir("GET", "/painel")
    print(
        f"15. Painel: {painel['vendas']['hoje']['quantidade']} vendas hoje,"
        f" R$ {painel['vendas']['mes']['valor']} no mês,"
        f" {painel['contas']['vencidas']['quantidade']} contas vencidas e"
        f" {painel['pedidos']['aguardando_liberacao']} pedido esperando o gerente."
    )
    return pedido


def _ler_mensagem(ana: Pessoa, bia: Pessoa) -> None:
    """Da mensagem do cliente ao pedido aprovado. Sem a chave da IA, usa a leitura gravada."""
    mensagem = bia.pedir("POST", "/mensagens/exemplos", {"exemplo": "abreviada"}, 201)
    caminho = f"/mensagens/{mensagem['id']}"
    print(f'16. Bia recebeu de {mensagem["cliente"]}: "{mensagem["texto"]}"')

    desistir = time.monotonic() + 90
    while mensagem["leitura"]["status"] == "na_fila":
        if time.monotonic() > desistir:
            raise SystemExit("FALHOU: a leitura não terminou.")
        time.sleep(0.5)
        mensagem = bia.pedir("GET", caminho)
    leitura = mensagem["leitura"]
    if leitura["status"] != "pronta":
        raise SystemExit(f"FALHOU: a leitura deu {leitura['status']}. {leitura['erro']}")
    print(
        f"17. Lida por {leitura['modelo']}, {'gravada antes' if leitura['gravada'] else 'agora'}:"
    )
    respostas = []
    for item in mensagem["itens"]:
        nome = item["produto"]["nome"] if item["produto"] else "produto?"
        falta = f" Falta: {', '.join(item['duvidas'])}." if item["duvidas"] else ""
        print(f'   "{item["trecho"]}": {item["unidades"] or "?"} un. de {nome}.{falta}')
        if not item["duvidas"]:
            continue
        resposta: dict[str, Any] = {"item_id": item["id"]}
        if not item["produto"]:
            if not item["opcoes"]:
                raise SystemExit("FALHOU: não veio nenhuma opção de produto.")
            resposta["produto_id"] = item["opcoes"][0]["id"]
        if not item["quantidade"]:
            resposta["quantidade"] = 1
        if not item["medida"]:
            resposta["medida"] = "unidade"
        respostas.append(resposta)
    if not respostas:
        raise SystemExit("FALHOU: esta mensagem é vaga e não gerou nenhuma dúvida.")

    recusa = bia.pedir("POST", f"{caminho}/pedido", {}, 409)
    print(f"18. Bia tentou criar o pedido antes de responder: {recusa['detail']}")
    bia.pedir("POST", f"{caminho}/respostas", {"respostas": respostas})
    pedido = bia.pedir("POST", f"{caminho}/pedido", {}, 201, chave="mensagem-uma-vez")
    if bia.pedir("POST", f"{caminho}/pedido", {}, 201, chave="mensagem-uma-vez") != pedido:
        raise SystemExit("FALHOU: o clique duplo criou outro pedido.")
    quem, acao = bia, "aprovar"
    while pedido["status"] in ("rascunho", "aguardando_liberacao"):
        pedido = quem.pedir("POST", f"/pedidos/{pedido['id']}/{acao}", {"versao": pedido["versao"]})
        quem, acao = ana, "liberar"
    print(
        f"19. Respondeu, e a mensagem virou o pedido {pedido['numero']},"
        f" de R$ {pedido['total']}: {pedido['status']}."
    )


def main() -> None:
    senha = secrets.token_urlsafe(16)
    ana, vizinha, bia = Pessoa(), Pessoa(), Pessoa()
    eu = ana.pedir("POST", "/demonstracao", {"papel": "gerente"})
    empresa = eu["empresa"]["apelido"]
    outra = vizinha.pedir("POST", "/demonstracao", {"papel": "gerente"})["empresa"]["apelido"]
    print(f"1. Dois visitantes entraram sem cadastro, cada um na sua cópia: {empresa} e {outra}.")
    print(
        f"2. O primeiro é {eu['nome']}, {eu['papel']}. A cópia some em {eu['empresa']['vence_em']}."
    )

    nova = {"nome": "Bia", "email": "bia@exemplo.com", "papel": "vendedor", "senha": senha}
    id_da_bia = ana.pedir("POST", "/usuarios", nova, espera=201)["id"]
    entrada = {"empresa": empresa, "email": nova["email"], "senha": senha}
    eu = bia.pedir("POST", "/entrar", entrada)
    print(f"3. Bia foi criada e entrou. Pode: {', '.join(eu['permissoes'])}.")

    recusa = bia.pedir("GET", "/historico", espera=403)
    print(f"4. Bia tentou ver o histórico: {recusa['detail']}")

    produtos = bia.pedir("GET", "/produtos?busca=lapis+preto")["itens"]
    lapis = produtos[0]
    print(
        f"5. Bia buscou 'lapis preto' e achou {lapis['nome']}: R$ {lapis['preco']}."
        f" Custo: {lapis['custo'] or 'escondido para ela'}. Disponível: {_contar(lapis)}."
    )

    escola = bia.pedir("GET", "/clientes?busca=girassol")["itens"][0]
    precos = f"/clientes/{escola['id']}/precos"
    proprio = bia.pedir("GET", f"{precos}?busca=LAP-HB")["itens"][0]
    padrao = ana.pedir("DELETE", f"{precos}/{lapis['id']}")
    ana.pedir("PUT", f"{precos}/{lapis['id']}", {"preco": proprio["preco"]})
    print(
        f"6. {escola['nome']} paga R$ {proprio['preco']} no lápis."
        f" Sem o preço próprio, voltou para R$ {padrao['preco']}. Ana pôs o preço de volta."
    )

    ajustes = f"/produtos/{lapis['id']}/ajustes"
    ajuste = {"quantidade": -2, "medida": "embalagem", "motivo": "Caixas molhadas"}
    bia.pedir("POST", ajustes, ajuste, espera=403)
    ana.pedir("POST", ajustes, ajuste, espera=201)
    recusa = ana.pedir("POST", ajustes, ajuste | {"quantidade": -100}, espera=409)
    print(f"7. Ana tirou 2 caixas molhadas. Tentou tirar mais 100: {recusa['detail']}")

    lapis = ana.pedir("GET", f"/produtos/{lapis['id']}")
    movimentacoes = ana.pedir("GET", f"/produtos/{lapis['id']}/movimentacoes?limite=100")
    soma = sum(movimentacao["fisico"] for movimentacao in movimentacoes)
    if soma != lapis["estoque"]["fisico"]:
        raise SystemExit("FALHOU: a soma das movimentações não bate com o saldo.")
    print(f"   Sobrou {_contar(lapis)}, igual à soma das movimentações.")

    faltando = ana.pedir("GET", "/produtos?faltando=true")
    print(f"8. Para repor: {', '.join(produto['nome'] for produto in faltando['itens'])}.")

    pedido = _vender(ana, bia, escola, lapis)
    _ler_mensagem(ana, bia)

    if vizinha.pedir("GET", "/pedidos")["total"] != pedido["numero"] - 1:
        raise SystemExit("FALHOU: a outra cópia mudou junto.")
    vizinha.pedir("GET", f"/produtos/{lapis['id']}", espera=404)
    vizinha.pedir("GET", f"/pedidos/{pedido['id']}", espera=404)
    print("20. Na cópia do outro visitante, nada disso aconteceu.")

    mudanca = {"papel": "estoque"}
    recusa = vizinha.pedir("PATCH", f"/usuarios/{id_da_bia}", mudanca, espera=404)
    print(f"21. O outro visitante tentou mudar a Bia: {recusa['detail']}")

    ana.pedir("PATCH", f"/usuarios/{id_da_bia}", mudanca)
    ana.pedir("PATCH", f"/usuarios/{id_da_bia}", {"ativo": False})
    bia.pedir("GET", "/eu", espera=401)
    print("22. Ana mudou o perfil da Bia e depois desativou. A sessão da Bia caiu na hora.")

    vizinha.pedir("POST", "/demonstracao", {"papel": "estoque"})
    recusa = vizinha.pedir("GET", "/historico", espera=403)
    print(f"23. O outro visitante virou estoque e pediu o histórico: {recusa['detail']}")
    nova = vizinha.pedir("POST", "/demonstracao/recomecar")
    if nova["empresa"]["apelido"] == outra or nova["papel"] != "estoque":
        raise SystemExit("FALHOU: recomeçar não trocou a cópia.")
    print(f"24. Ele recomeçou e ganhou outra cópia: {nova['empresa']['apelido']}.")

    print("25. O que ficou no histórico:")
    for evento in reversed(ana.pedir("GET", "/historico")):
        quem = evento["quem"] or "Sistema"
        print(f"   {quem} {evento['acao']} {evento['alvo']}: {evento['depois']}")

    ana.pedir("POST", "/sair", espera=204)
    print("Tudo certo.")


if __name__ == "__main__":
    main()
