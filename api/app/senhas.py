from collections.abc import Iterator
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends

# Argon2id com os valores mínimos recomendados pela OWASP: 19 MB e 2 passadas.
_argon2 = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
_HASH_DE_NINGUEM = _argon2.hash("senha de ninguém")


def gerar_hash(senha: str) -> str:
    return _argon2.hash(senha)


def senha_confere(senha: str, senha_hash: str | None) -> bool:
    """Sem hash, faz a mesma conta e nega: o tempo não revela se o e-mail existe."""
    try:
        _argon2.verify(senha_hash or _HASH_DE_NINGUEM, senha)
    except VerifyMismatchError:
        return False
    return senha_hash is not None


def _vaga() -> Iterator[None]:
    yield


# Cada conta de senha ocupa memória de propósito. Muitas juntas derrubariam a API.
VagaParaSenha = Annotated[None, Depends(_vaga, scope="function", max_concurrency=4)]
