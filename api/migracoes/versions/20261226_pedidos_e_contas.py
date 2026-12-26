"""Pedidos, contas a receber e chave contra repetição

Revision ID: 5b8e1f6ac942
Revises: c7d52e90fa36
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from migracoes.rls import separar_por_empresa

revision = "5b8e1f6ac942"
down_revision = "c7d52e90fa36"
branch_labels = None
depends_on = None

INSTANTE = sa.DateTime(timezone=True)
DINHEIRO = sa.Numeric(12, 2)
NOVAS = ("contadores", "pedidos", "itens_pedido", "contas_receber", "chaves_repeticao")


def _da_empresa(tabela: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["empresa_id"],
        ["empresas.id"],
        name=op.f(f"fk_{tabela}_empresa_id_empresas"),
        ondelete="CASCADE",
    )


def _ligada_a(tabela: str, coluna: str, destino: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["empresa_id", coluna],
        [f"{destino}.empresa_id", f"{destino}.id"],
        name=op.f(f"fk_{tabela}_empresa_id_{coluna}_{destino}"),
    )


def upgrade() -> None:
    op.create_table(
        "contadores",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("pedidos", sa.Integer(), nullable=False),
        _da_empresa("contadores"),
        sa.PrimaryKeyConstraint("empresa_id", name=op.f("pk_contadores")),
    )
    op.create_table(
        "pedidos",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("cliente_id", sa.Uuid(), nullable=False),
        sa.Column("criado_por", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("entrega", sa.Date(), nullable=True),
        sa.Column("desconto", sa.Numeric(5, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("total", DINHEIRO, nullable=False),
        sa.Column(
            "motivos_da_liberacao", ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("versao", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("criado_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.Column("aprovado_em", INSTANTE, nullable=True),
        sa.Column("entregue_em", INSTANTE, nullable=True),
        sa.CheckConstraint(
            "status in ('rascunho', 'aguardando_liberacao', 'aprovado', 'separado',"
            " 'entregue', 'cancelado')",
            name=op.f("ck_pedidos_status"),
        ),
        sa.CheckConstraint("desconto between 0 and 100", name=op.f("ck_pedidos_desconto")),
        sa.CheckConstraint("total >= 0", name=op.f("ck_pedidos_total")),
        _da_empresa("pedidos"),
        _ligada_a("pedidos", "cliente_id", "clientes"),
        _ligada_a("pedidos", "criado_por", "usuarios"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_pedidos")),
        sa.UniqueConstraint("empresa_id", "numero", name=op.f("uq_pedidos_empresa_id_numero")),
    )
    op.create_index(
        op.f("ix_pedidos_empresa_id"), "pedidos", ["empresa_id", "cliente_id", "status"]
    )
    op.create_table(
        "itens_pedido",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("pedido_id", sa.Uuid(), nullable=False),
        sa.Column("produto_id", sa.Uuid(), nullable=False),
        sa.Column("quantidade", sa.BigInteger(), nullable=False),
        sa.Column("preco", DINHEIRO, nullable=False),
        sa.CheckConstraint("quantidade > 0", name=op.f("ck_itens_pedido_quantidade")),
        sa.CheckConstraint("preco > 0", name=op.f("ck_itens_pedido_preco")),
        _da_empresa("itens_pedido"),
        _ligada_a("itens_pedido", "pedido_id", "pedidos"),
        _ligada_a("itens_pedido", "produto_id", "produtos"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_itens_pedido")),
        sa.UniqueConstraint(
            "empresa_id",
            "pedido_id",
            "produto_id",
            name=op.f("uq_itens_pedido_empresa_id_pedido_id_produto_id"),
        ),
    )
    op.create_table(
        "contas_receber",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("pedido_id", sa.Uuid(), nullable=False),
        sa.Column("cliente_id", sa.Uuid(), nullable=False),
        sa.Column("valor", DINHEIRO, nullable=False),
        sa.Column("vencimento", sa.Date(), nullable=False),
        sa.Column("paga_em", INSTANTE, nullable=True),
        sa.Column("criada_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("valor > 0", name=op.f("ck_contas_receber_valor")),
        _da_empresa("contas_receber"),
        _ligada_a("contas_receber", "pedido_id", "pedidos"),
        _ligada_a("contas_receber", "cliente_id", "clientes"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_contas_receber")),
        sa.UniqueConstraint(
            "empresa_id", "pedido_id", name=op.f("uq_contas_receber_empresa_id_pedido_id")
        ),
    )
    op.create_index(
        op.f("ix_contas_receber_empresa_id"), "contas_receber", ["empresa_id", "cliente_id"]
    )
    op.create_table(
        "chaves_repeticao",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("chave", sa.Text(), nullable=False),
        sa.Column("acao_hash", sa.LargeBinary(), nullable=False),
        sa.Column("resultado", JSONB(), nullable=True),
        sa.Column("criada_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        _da_empresa("chaves_repeticao"),
        _ligada_a("chaves_repeticao", "usuario_id", "usuarios"),
        sa.PrimaryKeyConstraint(
            "empresa_id", "usuario_id", "chave", name=op.f("pk_chaves_repeticao")
        ),
    )

    # A movimentação passa a dizer quanto mudou em cada saldo, e de qual pedido veio.
    op.drop_constraint(op.f("ck_movimentacoes_quantidade"), "movimentacoes")
    op.drop_constraint(op.f("ck_movimentacoes_tipo"), "movimentacoes")
    op.alter_column("movimentacoes", "quantidade", new_column_name="fisico")
    op.add_column(
        "movimentacoes",
        sa.Column("reservado", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("movimentacoes", sa.Column("pedido_id", sa.Uuid(), nullable=True))
    op.create_check_constraint(
        op.f("ck_movimentacoes_muda_algo"), "movimentacoes", "fisico <> 0 or reservado <> 0"
    )
    op.create_check_constraint(
        op.f("ck_movimentacoes_tipo"),
        "movimentacoes",
        "tipo in ('entrada_inicial', 'ajuste', 'reserva', 'devolucao', 'entrega')",
    )
    op.create_foreign_key(
        op.f("fk_movimentacoes_empresa_id_pedido_id_pedidos"),
        "movimentacoes",
        "pedidos",
        ["empresa_id", "pedido_id"],
        ["empresa_id", "id"],
    )

    for tabela in NOVAS:
        separar_por_empresa(tabela)

    # Pedido e conta nunca são apagados. Só os itens são trocados, enquanto é rascunho.
    op.execute("grant select, insert, update on contadores, pedidos, contas_receber to tino_api")
    op.execute("grant select, insert, delete on itens_pedido to tino_api")
    op.execute("grant select, insert, update on chaves_repeticao to tino_api")


def downgrade() -> None:
    # As movimentações de pedido não existem na versão anterior.
    op.execute("delete from movimentacoes where pedido_id is not null")
    op.drop_constraint(op.f("ck_movimentacoes_tipo"), "movimentacoes")
    op.drop_constraint(op.f("ck_movimentacoes_muda_algo"), "movimentacoes")
    op.drop_column("movimentacoes", "pedido_id")
    op.drop_column("movimentacoes", "reservado")
    op.alter_column("movimentacoes", "fisico", new_column_name="quantidade")
    op.create_check_constraint(
        op.f("ck_movimentacoes_quantidade"), "movimentacoes", "quantidade <> 0"
    )
    op.create_check_constraint(
        op.f("ck_movimentacoes_tipo"), "movimentacoes", "tipo in ('entrada_inicial', 'ajuste')"
    )
    for tabela in reversed(NOVAS):
        op.drop_table(tabela)
