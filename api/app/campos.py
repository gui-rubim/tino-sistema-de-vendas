"""Tipos de campo que se repetem nos pedidos à API."""

from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints


def _sem_caractere_de_controle(texto: str) -> str:
    # O PostgreSQL não aceita o caractere nulo, e os outros só atrapalham a tela.
    if any(ord(letra) < 32 or ord(letra) == 127 for letra in texto):
        raise ValueError("Tem um caractere que não é permitido.")
    return texto


def _com_linhas(texto: str) -> str:
    _sem_caractere_de_controle(texto.translate({ord(letra): " " for letra in "\r\n\t"}))
    return texto


def _com_centavos(valor: Decimal) -> Decimal:
    return valor.quantize(Decimal("0.01"))


_Limpo = AfterValidator(_sem_caractere_de_controle)
_Centavos = AfterValidator(_com_centavos)

Nome = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), _Limpo
]
Apelido = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=40,
        # As maiúsculas são aceitas aqui porque a conferência vem antes de virar minúscula.
        pattern=r"^[a-zA-Z0-9]+(-[a-zA-Z0-9]+)*$",
    ),
]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
    _Limpo,
]
Codigo = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        max_length=30,
        pattern=r"^[a-zA-Z0-9]+([-./][a-zA-Z0-9]+)*$",
    ),
]
NomeDaMedida = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=20),
    _Limpo,
]
TextoCurto = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120), _Limpo]
TextoLongo = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=1000), AfterValidator(_com_linhas)
]
Dinheiro = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2), _Centavos]
Porcentagem = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2), _Centavos]
# Só para mostrar: uma soma vazia vem do banco como "0", e a tela espera "0.00".
Reais = Annotated[Decimal, _Centavos]
Preco = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2), _Centavos]
SenhaNova = Annotated[str, StringConstraints(min_length=10, max_length=128)]


class Erro(BaseModel):
    detail: str
