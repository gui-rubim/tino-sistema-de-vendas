from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.banco import Base


class Papel(StrEnum):
    VENDEDOR = "vendedor"
    ESTOQUE = "estoque"
    FINANCEIRO = "financeiro"
    GERENTE = "gerente"


NOVO_ID = text("uuidv7()")


class Empresa(Base):
    __tablename__ = "empresas"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    nome: Mapped[str]
    apelido: Mapped[str] = mapped_column(unique=True)
    demonstracao: Mapped[bool] = mapped_column(server_default=text("false"))
    vence_em: Mapped[datetime | None]
    criada_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        UniqueConstraint("empresa_id", "email"),
        CheckConstraint("email = lower(email)", name="email_minusculo"),
    )

    # A empresa faz parte da chave: quem aponta para um usuário precisa ser da mesma empresa.
    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    nome: Mapped[str]
    email: Mapped[str]
    senha_hash: Mapped[str | None]
    papel: Mapped[Papel] = mapped_column(
        Enum(
            Papel,
            name="papel",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=lambda papeis: [papel.value for papel in papeis],
        )
    )
    ativo: Mapped[bool] = mapped_column(server_default=text("true"))
    criado_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Sessao(Base):
    """Fica fora da separação por empresa, porque é daqui que se descobre a empresa."""

    __tablename__ = "sessoes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["empresa_id", "usuario_id"], ["usuarios.empresa_id", "usuarios.id"], ondelete="CASCADE"
        ),
        Index(None, "empresa_id", "usuario_id"),
    )

    token_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    empresa_id: Mapped[UUID]
    usuario_id: Mapped[UUID]
    vence_em: Mapped[datetime]


class TentativaDeEntrada(Base):
    __tablename__ = "tentativas_entrada"

    conta_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    quantidade: Mapped[int]
    desde: Mapped[datetime]


class Evento(Base):
    """Histórico. A API só inclui e lê: o banco recusa mudar ou apagar."""

    __tablename__ = "eventos"
    __table_args__ = (
        ForeignKeyConstraint(["empresa_id", "usuario_id"], ["usuarios.empresa_id", "usuarios.id"]),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    # Vazio quando não foi uma pessoa logada, como na criação da empresa.
    usuario_id: Mapped[UUID | None]
    acao: Mapped[str]
    alvo: Mapped[str]
    alvo_id: Mapped[UUID]
    antes: Mapped[dict[str, Any] | None]
    depois: Mapped[dict[str, Any] | None]
    criado_em: Mapped[datetime] = mapped_column(server_default=func.now())
