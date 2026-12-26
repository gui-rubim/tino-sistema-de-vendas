"""Empresas, usuários, sessões e histórico

Revision ID: a1e0c4d27b10
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from migracoes.rls import separar_por_empresa

revision = "a1e0c4d27b10"
down_revision = None
branch_labels = None
depends_on = None

INSTANTE = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "empresas",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("apelido", sa.Text(), nullable=False),
        sa.Column("demonstracao", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("vence_em", INSTANTE, nullable=True),
        sa.Column("criada_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_empresas")),
        sa.UniqueConstraint("apelido", name=op.f("uq_empresas_apelido")),
    )
    op.create_table(
        "usuarios",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("senha_hash", sa.Text(), nullable=True),
        sa.Column("papel", sa.String(20), nullable=False),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("criado_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_usuarios_email_minusculo")),
        sa.CheckConstraint(
            "papel in ('vendedor', 'estoque', 'financeiro', 'gerente')",
            name=op.f("ck_usuarios_papel"),
        ),
        sa.ForeignKeyConstraint(
            ["empresa_id"],
            ["empresas.id"],
            name=op.f("fk_usuarios_empresa_id_empresas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_usuarios")),
        sa.UniqueConstraint("empresa_id", "email", name=op.f("uq_usuarios_empresa_id_email")),
    )
    op.create_table(
        "sessoes",
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("vence_em", INSTANTE, nullable=False),
        sa.ForeignKeyConstraint(
            ["empresa_id", "usuario_id"],
            ["usuarios.empresa_id", "usuarios.id"],
            name=op.f("fk_sessoes_empresa_id_usuario_id_usuarios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_sessoes")),
    )
    op.create_index(op.f("ix_sessoes_empresa_id"), "sessoes", ["empresa_id", "usuario_id"])
    op.create_table(
        "tentativas_entrada",
        sa.Column("conta_hash", sa.LargeBinary(), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False),
        sa.Column("desde", INSTANTE, nullable=False),
        sa.PrimaryKeyConstraint("conta_hash", name=op.f("pk_tentativas_entrada")),
    )
    op.create_table(
        "eventos",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=True),
        sa.Column("acao", sa.Text(), nullable=False),
        sa.Column("alvo", sa.Text(), nullable=False),
        sa.Column("alvo_id", sa.Uuid(), nullable=False),
        sa.Column("antes", JSONB(), nullable=True),
        sa.Column("depois", JSONB(), nullable=True),
        sa.Column("criado_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["empresa_id"],
            ["empresas.id"],
            name=op.f("fk_eventos_empresa_id_empresas"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["empresa_id", "usuario_id"],
            ["usuarios.empresa_id", "usuarios.id"],
            name=op.f("fk_eventos_empresa_id_usuario_id_usuarios"),
        ),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_eventos")),
    )

    separar_por_empresa("usuarios")
    separar_por_empresa("eventos")

    # O usuário da API só recebe o que usa. O histórico não pode ser mudado nem apagado.
    op.execute("grant select, insert on empresas to tino_api")
    op.execute("grant select, insert, update on usuarios to tino_api")
    op.execute("grant select, insert, delete on sessoes to tino_api")
    op.execute("grant select, insert, update, delete on tentativas_entrada to tino_api")
    op.execute("grant select, insert on eventos to tino_api")


def downgrade() -> None:
    for tabela in ("eventos", "tentativas_entrada", "sessoes", "usuarios", "empresas"):
        op.drop_table(tabela)
