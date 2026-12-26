"""Quem está fazendo o pedido, de qual empresa e o que pode fazer.

Toda rota que mexe em dados recebe um `Acesso`. Ele traz a única conexão que a rota usa: uma
transação que já informou a empresa ao banco e que é gravada antes de a resposta sair.
"""

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel
from pydantic_core import to_jsonable_python
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.selectable import ForUpdateParameter

from app.banco import Base, informar_empresa
from app.modelos import Cliente, Empresa, Evento, Produto, Sessao, Usuario
from app.permissoes import PERMISSOES, Permissao

COOKIE = "tino_sessao"
# Segura a linha contra outra mudança, mas não contra quem só aponta para ela. Com a trava mais
# forte, gravar a conta de um cliente esperaria a aprovação de outro pedido dele, e vice-versa.
TRAVA: ForUpdateParameter = {"key_share": True}
# Uma visita não passa nem perto disto. Existe para um programa não encher o banco.
MUDANCAS_NA_DEMONSTRACAO = 300
EMPRESA_VALE = or_(Empresa.vence_em.is_(None), Empresa.vence_em > func.now())


@dataclass(frozen=True)
class Acesso:
    db: Session
    empresa: Empresa
    usuario: Usuario

    def pode(self, permissao: Permissao) -> bool:
        return permissao in PERMISSOES[self.usuario.papel]

    def achar[T: Base](self, modelo: type[T], id_: UUID, nome: str, *, travar: bool = False) -> T:
        """Responde 404 igual para o que não existe e para o que é de outra empresa."""
        achado = self.db.get(
            modelo,
            (self.empresa.id, id_),
            with_for_update=TRAVA if travar else None,
            populate_existing=travar,
        )
        if achado is None:
            fim = "a" if nome in ("Conta", "Mensagem") else "o"
            raise HTTPException(404, f"{nome} não encontrad{fim}.")
        return achado

    def mudar(self, alvo: Usuario | Produto | Cliente, nome: str, dados: BaseModel) -> bool:
        """Aplica só o que veio e é diferente, e grava no histórico. Falso se nada mudou."""
        depois = {
            campo: valor
            for campo, valor in dados.model_dump(exclude_none=True).items()
            if valor != getattr(alvo, campo)
        }
        if not depois:
            return False
        antes = {campo: getattr(alvo, campo) for campo in depois}
        for campo, valor in depois.items():
            setattr(alvo, campo, valor)
        self.registrar("mudou", nome, alvo.id, antes=antes, depois=depois)
        return True

    def registrar(
        self,
        acao: str,
        alvo: str,
        alvo_id: UUID,
        *,
        antes: dict[str, Any] | None = None,
        depois: dict[str, Any] | None = None,
    ) -> None:
        """Grava no histórico, na mesma transação da mudança: ou ficam os dois, ou nenhum.

        Toda mudança passa por aqui, então é aqui que a demonstração para de crescer.
        """
        if self.empresa.demonstracao:
            mudancas = self.db.scalar(select(func.count()).select_from(Evento)) or 0
            if mudancas >= MUDANCAS_NA_DEMONSTRACAO:
                raise HTTPException(
                    429, "Esta demonstração chegou ao limite de mudanças. Recomece para continuar."
                )
        self.db.add(
            Evento(
                empresa_id=self.empresa.id,
                usuario_id=self.usuario.id,
                acao=acao,
                alvo=alvo,
                alvo_id=alvo_id,
                antes=to_jsonable_python(antes),
                depois=to_jsonable_python(depois),
            )
        )


def transacoes(request: Request) -> sessionmaker[Session]:
    fabrica: sessionmaker[Session] = request.app.state.transacoes
    return fabrica


def hash_do_token(token: str) -> bytes:
    """O banco guarda só o hash: quem ler a tabela não consegue entrar com ele."""
    return hashlib.sha256(token.encode()).digest()


def ler_sessao(db: Session, token: str | None) -> Acesso | None:
    if not token:
        return None
    achado = db.execute(
        select(Sessao.usuario_id, Empresa)
        .join(Empresa, Empresa.id == Sessao.empresa_id)
        .where(Sessao.token_hash == hash_do_token(token), Sessao.vence_em > func.now())
        .where(EMPRESA_VALE)
    ).one_or_none()
    if achado is None:
        return None
    usuario_id, empresa = achado
    informar_empresa(db, empresa.id)
    usuario = db.get(Usuario, (empresa.id, usuario_id))
    if usuario is None or not usuario.ativo:
        return None
    return Acesso(db, empresa, usuario)


class Exigir:
    """Sem permissão, basta estar logado. Um teste recusa rota que não declare nenhum dos dois."""

    def __init__(self, permissao: Permissao | None = None) -> None:
        self.permissao = permissao

    def __call__(self, request: Request) -> Iterator[Acesso]:
        with transacoes(request).begin() as db:
            acesso = ler_sessao(db, request.cookies.get(COOKIE))
            if acesso is None:
                raise HTTPException(401, "Entre para continuar.")
            if self.permissao and not acesso.pode(self.permissao):
                raise HTTPException(403, "Seu perfil não pode fazer isso.")
            yield acesso


def exigir(permissao: Permissao | None = None) -> Any:
    # "function" grava antes de responder. O padrão grava depois, e a pessoa veria
    # "deu certo" mesmo quando o banco recusasse a gravação.
    return Depends(Exigir(permissao), scope="function")


Logado = Annotated[Acesso, exigir()]
