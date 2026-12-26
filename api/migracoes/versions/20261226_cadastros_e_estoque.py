"""Produtos, estoque, clientes e preços por cliente

Revision ID: c7d52e90fa36
Revises: a1e0c4d27b10
"""

import sqlalchemy as sa
from alembic import op

from migracoes.rls import separar_por_empresa

revision = "c7d52e90fa36"
down_revision = "a1e0c4d27b10"
branch_labels = None
depends_on = None

INSTANTE = sa.DateTime(timezone=True)
DINHEIRO = sa.Numeric(12, 2)


def _da_empresa(tabela: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["empresa_id"],
        ["empresas.id"],
        name=op.f(f"fk_{tabela}_empresa_id_empresas"),
        ondelete="CASCADE",
    )


def _ligada_a(tabela: str, coluna: str, destino: str) -> sa.ForeignKeyConstraint:
    """Com a empresa na chave, uma linha não consegue apontar para outra empresa."""
    return sa.ForeignKeyConstraint(
        ["empresa_id", coluna],
        [f"{destino}.empresa_id", f"{destino}.id"],
        name=op.f(f"fk_{tabela}_empresa_id_{coluna}_{destino}"),
    )


def upgrade() -> None:
    # Para "lapis" achar "lápis".
    op.execute("create extension if not exists unaccent")

    op.create_table(
        "produtos",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("codigo", sa.Text(), nullable=False),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("unidade", sa.Text(), nullable=False),
        sa.Column("embalagem", sa.Text(), nullable=False),
        sa.Column("unidades_por_embalagem", sa.Integer(), nullable=False),
        sa.Column("preco", DINHEIRO, nullable=False),
        sa.Column("custo", DINHEIRO, nullable=False),
        sa.Column(
            "estoque_de_seguranca", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("criado_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("codigo = upper(codigo)", name=op.f("ck_produtos_codigo_maiusculo")),
        sa.CheckConstraint(
            "unidades_por_embalagem >= 1", name=op.f("ck_produtos_unidades_por_embalagem")
        ),
        sa.CheckConstraint("preco > 0", name=op.f("ck_produtos_preco")),
        sa.CheckConstraint("custo >= 0", name=op.f("ck_produtos_custo")),
        sa.CheckConstraint(
            "estoque_de_seguranca >= 0", name=op.f("ck_produtos_estoque_de_seguranca")
        ),
        _da_empresa("produtos"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_produtos")),
        sa.UniqueConstraint("empresa_id", "codigo", name=op.f("uq_produtos_empresa_id_codigo")),
    )
    op.create_table(
        "estoque",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("produto_id", sa.Uuid(), nullable=False),
        sa.Column("fisico", sa.BigInteger(), nullable=False),
        sa.Column("reservado", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("fisico >= 0", name=op.f("ck_estoque_fisico")),
        sa.CheckConstraint("reservado between 0 and fisico", name=op.f("ck_estoque_reservado")),
        _da_empresa("estoque"),
        _ligada_a("estoque", "produto_id", "produtos"),
        sa.PrimaryKeyConstraint("empresa_id", "produto_id", name=op.f("pk_estoque")),
    )
    op.create_table(
        "movimentacoes",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("produto_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=True),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("quantidade", sa.BigInteger(), nullable=False),
        sa.Column("motivo", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("criada_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "tipo in ('entrada_inicial', 'ajuste')", name=op.f("ck_movimentacoes_tipo")
        ),
        sa.CheckConstraint("quantidade <> 0", name=op.f("ck_movimentacoes_quantidade")),
        sa.CheckConstraint(
            "tipo <> 'ajuste' or motivo <> ''", name=op.f("ck_movimentacoes_ajuste_tem_motivo")
        ),
        _da_empresa("movimentacoes"),
        _ligada_a("movimentacoes", "produto_id", "produtos"),
        _ligada_a("movimentacoes", "usuario_id", "usuarios"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_movimentacoes")),
    )
    op.create_index(
        op.f("ix_movimentacoes_empresa_id"), "movimentacoes", ["empresa_id", "produto_id", "id"]
    )
    op.create_table(
        "clientes",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("contato", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("limite_de_credito", DINHEIRO, server_default=sa.text("0"), nullable=False),
        sa.Column("prazo_em_dias", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("observacao", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("criado_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("limite_de_credito >= 0", name=op.f("ck_clientes_limite_de_credito")),
        sa.CheckConstraint(
            "prazo_em_dias between 0 and 365", name=op.f("ck_clientes_prazo_em_dias")
        ),
        _da_empresa("clientes"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_clientes")),
    )
    op.create_table(
        "precos_cliente",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("cliente_id", sa.Uuid(), nullable=False),
        sa.Column("produto_id", sa.Uuid(), nullable=False),
        sa.Column("preco", DINHEIRO, nullable=False),
        sa.CheckConstraint("preco > 0", name=op.f("ck_precos_cliente_preco")),
        _da_empresa("precos_cliente"),
        _ligada_a("precos_cliente", "cliente_id", "clientes"),
        _ligada_a("precos_cliente", "produto_id", "produtos"),
        sa.PrimaryKeyConstraint(
            "empresa_id", "cliente_id", "produto_id", name=op.f("pk_precos_cliente")
        ),
    )

    for tabela in ("produtos", "estoque", "movimentacoes", "clientes", "precos_cliente"):
        separar_por_empresa(tabela)

    # Produto e cliente são desativados, nunca apagados. Movimentação não muda depois de gravada.
    op.execute("grant select, insert, update on produtos, estoque, clientes to tino_api")
    op.execute("grant select, insert on movimentacoes to tino_api")
    op.execute("grant select, insert, update, delete on precos_cliente to tino_api")


def downgrade() -> None:
    for tabela in ("precos_cliente", "clientes", "movimentacoes", "estoque", "produtos"):
        op.drop_table(tabela)
