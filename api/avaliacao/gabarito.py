"""As mensagens inventadas e o pedido certo de cada uma, como uma pessoa atenta entenderia.

`ajuste.toml` serve para melhorar o leitor. Cada prova fica guardada e é medida uma vez só: um
leitor ajustado olhando para a prova sempre parece melhor do que é. Depois de usada para corrigir o
leitor, ela vira mais uma de ajuste, e a próxima medida honesta precisa de uma prova nova.
"""

import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app import exemplo_dados as dados
from app.conferencia import Duvida, palavras, singular
from app.embalagem import Medida, em_unidades

PASTA = Path(__file__).parent
PROVAS = ("prova-1", "prova-2")
CONJUNTOS = ("ajuste", *PROVAS)
# Todas chegaram nesta terça-feira. As datas de entrega do gabarito contam daqui.
RECEBIDAS_EM = datetime(2026, 12, 8, 10, tzinfo=ZoneInfo("America/Sao_Paulo"))
O_DE_SEMPRE = "o de sempre"


@dataclass(frozen=True)
class Produto:
    codigo: str
    nome: str
    unidade: str
    embalagem: str
    por_embalagem: int


PRODUTOS = {
    str(linha[1]): Produto(
        str(linha[0]), str(linha[1]), str(linha[2]), str(linha[3]), int(linha[4])
    )
    for linha in dados.PRODUTOS
}
POR_CODIGO = {produto.codigo: produto for produto in PRODUTOS.values()}


@dataclass(frozen=True)
class Certo:
    """Um item do pedido. O que está vazio é o que o leitor precisa perguntar."""

    escrito: str
    produto: Produto | None = None
    quantidade: int | None = None
    medida: Medida | None = None
    sempre: bool = False

    @property
    def unidades(self) -> int | None:
        if not (self.produto and self.quantidade and self.medida):
            return None
        return em_unidades(self.quantidade, self.medida, self.produto.por_embalagem)

    @property
    def perguntas(self) -> set[Duvida]:
        if self.sempre:
            return {Duvida.CONFIRMAR}
        vazios = {
            Duvida.PRODUTO: self.produto,
            Duvida.QUANTIDADE: self.quantidade,
            Duvida.MEDIDA: self.medida,
        }
        # Quem não disse quantas também não disse em que medida. É uma pergunta só.
        if self.quantidade is None:
            del vazios[Duvida.MEDIDA]
        return {duvida for duvida, valor in vazios.items() if valor is None}


@dataclass(frozen=True)
class Caso:
    id: str
    tipo: str
    cliente: str
    texto: str
    certos: tuple[Certo, ...]
    # Uma data, "?" quando o prazo não dá uma data certa, ou vazio quando não há prazo.
    entrega: str | None


def _palavra(texto: str) -> str:
    return " ".join(singular(palavra) for palavra in palavras(texto))


def ler_certo(escrito: str) -> Certo:
    """Entende "3 caixas: Lápis preto HB", com `?` no lugar do que precisa ser perguntado."""
    if escrito.strip() == O_DE_SEMPRE:
        return Certo(escrito, sempre=True)
    achado = re.fullmatch(r"\s*(\d+|\?)\s*([^:?\d]*|\?)\s*:\s*(.+?)\s*", escrito)
    if not achado:
        raise ValueError(f"Não entendi o item: {escrito}")
    quantas, contou, nome = achado[1], achado[2].strip(), achado[3]
    produto = None
    if nome != "?":
        if nome not in PRODUTOS:
            raise ValueError(f"Produto que não está no catálogo: {escrito}")
        produto = PRODUTOS[nome]
    medida = None
    if contou not in ("", "?"):
        unidades = {"unidade"} | ({_palavra(produto.unidade)} if produto else set())
        if _palavra(contou) in unidades:
            medida = Medida.UNIDADE
        elif produto is None or _palavra(contou) == _palavra(produto.embalagem):
            medida = Medida.EMBALAGEM
        else:
            raise ValueError(f"Este produto não é vendido assim: {escrito}")
    return Certo(escrito, produto, None if quantas == "?" else int(quantas), medida)


def _somar(certos: Iterable[Certo]) -> tuple[Certo, ...]:
    """Junta o mesmo produto pedido em dois lugares, como o sistema faz ao criar o pedido."""
    somados: list[Certo] = []
    for certo in certos:
        for i, outro in enumerate(somados):
            if certo.unidades and outro.unidades and outro.produto == certo.produto:
                somados[i] = Certo(
                    f"{outro.escrito} + {certo.escrito}",
                    certo.produto,
                    outro.unidades + certo.unidades,
                    Medida.UNIDADE,
                )
                break
        else:
            somados.append(certo)
    return tuple(somados)


def ler_casos(conjuntos: Iterable[str]) -> list[Caso]:
    clientes = {cliente[0] for cliente in dados.CLIENTES}
    casos = []
    for conjunto in conjuntos:
        for escrita in tomllib.loads((PASTA / f"{conjunto}.toml").read_text())["mensagem"]:
            if escrita["cliente"] not in clientes:
                raise ValueError(f"Cliente que não existe: {escrita['cliente']}")
            casos.append(
                Caso(
                    id=escrita["id"],
                    tipo=escrita["tipo"],
                    cliente=escrita["cliente"],
                    texto=escrita["texto"].strip(),
                    certos=_somar(ler_certo(item) for item in escrita["certo"]),
                    entrega=escrita.get("entrega"),
                )
            )
    return casos
