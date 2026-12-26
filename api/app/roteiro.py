"""Faz o caminho completo pela API no ar e mostra cada passo.

Uso: docker compose exec api python -m app.roteiro

As empresas criadas aqui são de demonstração e vencem em uma hora.
"""

import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from app.banco import criar_engine
from app.config import Config
from app.empresas import criar_empresa
from app.exemplo import encher
from app.senhas import gerar_hash

API = "http://127.0.0.1:8000/api"


class Pessoa:
    """Alguém usando o sistema em um navegador só seu."""

    def __init__(self) -> None:
        self.cookie = ""

    def pedir(self, metodo: str, caminho: str, corpo: object = None, espera: int = 200) -> Any:
        pedido = Request(  # noqa: S310 (o endereço é fixo)
            API + caminho,
            method=metodo,
            data=None if corpo is None else json.dumps(corpo).encode(),
            headers={"Content-Type": "application/json", "Cookie": self.cookie},
        )
        try:
            resposta = urlopen(pedido, timeout=15)  # noqa: S310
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


def _empresa(nome: str, senha: str, *, com_exemplos: bool = False) -> str:
    apelido = f"roteiro-{secrets.token_hex(4)}"
    with Session(criar_engine(Config().database_url)) as db, db.begin():
        empresa, _ = criar_empresa(
            db,
            nome=nome,
            apelido=apelido,
            gerente="Ana",
            email="ana@exemplo.com",
            senha_hash=gerar_hash(senha),
            vence_em=datetime.now(UTC) + timedelta(hours=1),
        )
        if com_exemplos:
            encher(db, empresa.id)
    return apelido


def _contar(produto: dict[str, Any]) -> str:
    """O mesmo saldo nas duas medidas, como vai aparecer na tela."""
    partes = produto["estoque"]["disponivel_em_embalagens"]
    return (
        f"{produto['estoque']['disponivel']} ({partes['embalagens']} de"
        f" {produto['unidades_por_embalagem']} e {partes['soltas']} soltas)"
    )


def main() -> None:
    senha = secrets.token_urlsafe(16)
    empresa = _empresa("Distribuidora A", senha, com_exemplos=True)
    vizinha = _empresa("Distribuidora B", senha)
    print(f"1. Duas empresas criadas: {empresa} e {vizinha}.")

    ana, gerente_vizinha, bia = Pessoa(), Pessoa(), Pessoa()
    entrada = {"email": "ana@exemplo.com", "senha": senha}
    eu = ana.pedir("POST", "/entrar", entrada | {"empresa": empresa})
    gerente_vizinha.pedir("POST", "/entrar", entrada | {"empresa": vizinha})
    print(f"2. {eu['nome']} entrou como {eu['papel']}.")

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
    movimentacoes = ana.pedir("GET", f"/produtos/{lapis['id']}/movimentacoes")
    soma = sum(movimentacao["quantidade"] for movimentacao in movimentacoes)
    if soma != lapis["estoque"]["fisico"]:
        raise SystemExit("FALHOU: a soma das movimentações não bate com o saldo.")
    print(f"   Sobrou {_contar(lapis)}, igual à soma das movimentações.")

    faltando = ana.pedir("GET", "/produtos?faltando=true")
    print(f"8. Para repor: {', '.join(produto['nome'] for produto in faltando['itens'])}.")

    if gerente_vizinha.pedir("GET", "/produtos")["total"]:
        raise SystemExit("FALHOU: a outra empresa viu os produtos.")
    gerente_vizinha.pedir("GET", f"/produtos/{lapis['id']}", espera=404)
    print("9. Para a gerente da outra empresa, nenhum desses produtos existe.")

    mudanca = {"papel": "estoque"}
    recusa = gerente_vizinha.pedir("PATCH", f"/usuarios/{id_da_bia}", mudanca, espera=404)
    print(f"10. A gerente da outra empresa tentou mudar a Bia: {recusa['detail']}")

    ana.pedir("PATCH", f"/usuarios/{id_da_bia}", mudanca)
    ana.pedir("PATCH", f"/usuarios/{id_da_bia}", {"ativo": False})
    bia.pedir("GET", "/eu", espera=401)
    print("11. Ana mudou o perfil da Bia e depois desativou. A sessão da Bia caiu na hora.")

    print("12. O que ficou no histórico:")
    for evento in reversed(ana.pedir("GET", "/historico")):
        quem = evento["quem"] or "Sistema"
        print(f"   {quem} {evento['acao']} {evento['alvo']}: {evento['depois']}")

    ana.pedir("POST", "/sair", espera=204)
    print("Tudo certo.")


if __name__ == "__main__":
    main()
