"""O único lugar que converte embalagem em unidade e o contrário.

O sistema guarda tudo na unidade menor. A embalagem existe só na entrada e na tela.
"""

from enum import StrEnum

from pydantic import BaseModel

# Em um item de pedido.
MAIOR_QUANTIDADE = 1_000_000


class Medida(StrEnum):
    UNIDADE = "unidade"
    EMBALAGEM = "embalagem"


class EmEmbalagens(BaseModel):
    """27 unidades, em caixa com 12, são 2 embalagens e 3 soltas."""

    embalagens: int
    soltas: int


def em_unidades(quantidade: int, medida: Medida, por_embalagem: int) -> int:
    return quantidade * por_embalagem if medida == Medida.EMBALAGEM else quantidade


def em_embalagens(unidades: int, por_embalagem: int) -> EmEmbalagens:
    embalagens, soltas = divmod(unidades, por_embalagem)
    return EmEmbalagens(embalagens=embalagens, soltas=soltas)
