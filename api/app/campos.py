"""Tipos de campo que se repetem nos pedidos à API."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, StringConstraints


def _sem_caractere_de_controle(texto: str) -> str:
    # O PostgreSQL não aceita o caractere nulo, e os outros só atrapalham a tela.
    if any(ord(letra) < 32 or ord(letra) == 127 for letra in texto):
        raise ValueError("Tem um caractere que não é permitido.")
    return texto


_Limpo = AfterValidator(_sem_caractere_de_controle)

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
SenhaNova = Annotated[str, StringConstraints(min_length=10, max_length=128)]


class Erro(BaseModel):
    detail: str
