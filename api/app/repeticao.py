"""Clique duplo e internet que cai no meio: repetir o pedido não repete a ação.

A tela cria uma chave quando a pessoa clica e manda a mesma em cada nova tentativa.
"""

import hashlib
from collections.abc import Callable
from typing import Annotated

from fastapi import Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.dialects.postgresql import insert

from app.acesso import Acesso
from app.modelos import ChaveUsada

Chave = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=100,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Uma por clique. Repetir a mesma devolve a primeira resposta.",
    ),
]


def uma_vez[T: BaseModel](
    acesso: Acesso,
    chave: str,
    acao: str,
    dados: BaseModel | None,
    modelo: type[T],
    fazer: Callable[[], T],
) -> T:
    """Faz a ação e guarda a resposta, na mesma transação.

    Se a mesma chave chegar duas vezes juntas, a segunda espera aqui até a primeira terminar. Se
    a primeira der erro, nada fica guardado e a pessoa pode tentar de novo com a mesma chave.
    """
    conteudo = f"{acao}\n{dados.model_dump_json() if dados else ''}"
    acao_hash = hashlib.sha256(conteudo.encode()).digest()
    dono = {"empresa_id": acesso.empresa.id, "usuario_id": acesso.usuario.id, "chave": chave}
    nova = acesso.db.scalar(
        insert(ChaveUsada)
        .values(**dono, acao_hash=acao_hash)
        .on_conflict_do_nothing()
        .returning(ChaveUsada.chave)
    )
    usada = acesso.db.get_one(ChaveUsada, tuple(dono.values()))
    if nova is None:
        if usada.acao_hash != acao_hash:
            raise HTTPException(422, "Esta chave já foi usada em outra ação.")
        return modelo.model_validate(usada.resultado)

    resultado = fazer()
    usada.resultado = resultado.model_dump(mode="json")
    return resultado
