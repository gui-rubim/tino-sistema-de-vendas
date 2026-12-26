"""Leitor de pedidos: mensagens, leituras, apelidos, fila e cota da IA

Revision ID: 9d27a4c6e1b8
Revises: e4c91b70d358
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from migracoes.rls import separar_por_empresa

revision = "9d27a4c6e1b8"
down_revision = "e4c91b70d358"
branch_labels = None
depends_on = None

INSTANTE = sa.DateTime(timezone=True)
SEPARADAS = ("mensagens", "leituras", "itens_mensagem", "apelidos_produto")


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
    # Compara palavras parecidas, para achar o produto mesmo com erro de digitação.
    op.execute("create extension if not exists pg_trgm")

    op.create_table(
        "mensagens",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("cliente_id", sa.Uuid(), nullable=False),
        sa.Column("recebida_por", sa.Uuid(), nullable=False),
        sa.Column("origem", sa.String(20), nullable=False),
        sa.Column("exemplo", sa.Text(), nullable=True),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("texto_hash", sa.LargeBinary(), nullable=False),
        sa.Column("recebida_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("origem in ('texto', 'pdf')", name=op.f("ck_mensagens_origem")),
        _da_empresa("mensagens"),
        _ligada_a("mensagens", "cliente_id", "clientes"),
        _ligada_a("mensagens", "recebida_por", "usuarios"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_mensagens")),
    )
    op.create_index(op.f("ix_mensagens_empresa_id"), "mensagens", ["empresa_id", "texto_hash"])
    op.create_table(
        "leituras",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("mensagem_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("gravada", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("modelo", sa.Text(), nullable=True),
        sa.Column("versao_do_prompt", sa.Text(), nullable=True),
        sa.Column("resultado", JSONB(), nullable=True),
        sa.Column("descartados", ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("entrega_pedida", sa.Text(), nullable=True),
        sa.Column("entrega", sa.Date(), nullable=True),
        sa.Column("observacao", sa.Text(), nullable=True),
        sa.Column("erro", sa.Text(), nullable=True),
        sa.Column("tokens", sa.Integer(), nullable=True),
        sa.Column("duracao_ms", sa.Integer(), nullable=True),
        sa.Column("criada_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.Column("terminada_em", INSTANTE, nullable=True),
        sa.CheckConstraint(
            "status in ('na_fila', 'pronta', 'falhou')", name=op.f("ck_leituras_status")
        ),
        _da_empresa("leituras"),
        _ligada_a("leituras", "mensagem_id", "mensagens"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_leituras")),
    )
    op.create_index(op.f("ix_leituras_empresa_id"), "leituras", ["empresa_id", "mensagem_id", "id"])
    op.create_table(
        "itens_mensagem",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("mensagem_id", sa.Uuid(), nullable=False),
        sa.Column("trecho", sa.Text(), nullable=False),
        sa.Column("procurado", sa.Text(), nullable=False),
        sa.Column("unidade", sa.Text(), nullable=True),
        sa.Column("preco_citado", sa.Numeric(12, 2), nullable=True),
        sa.Column("produto_id", sa.Uuid(), nullable=True),
        sa.Column("achado_por", sa.String(20), nullable=True),
        sa.Column("quantidade", sa.BigInteger(), nullable=True),
        sa.Column("medida", sa.String(20), nullable=True),
        sa.Column("opcoes", ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("duvidas", ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("ignorado", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("respondido_por", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "achado_por in ('codigo', 'apelido', 'nome', 'pedido_anterior', 'pessoa')",
            name=op.f("ck_itens_mensagem_achado_por"),
        ),
        sa.CheckConstraint(
            "medida in ('unidade', 'embalagem')", name=op.f("ck_itens_mensagem_medida")
        ),
        sa.CheckConstraint("quantidade > 0", name=op.f("ck_itens_mensagem_quantidade")),
        sa.CheckConstraint(
            "ignorado or cardinality(duvidas) > 0"
            " or (produto_id is not null and quantidade is not null and medida is not null)",
            name=op.f("ck_itens_mensagem_sem_duvida_esta_completo"),
        ),
        _da_empresa("itens_mensagem"),
        _ligada_a("itens_mensagem", "mensagem_id", "mensagens"),
        _ligada_a("itens_mensagem", "produto_id", "produtos"),
        _ligada_a("itens_mensagem", "respondido_por", "usuarios"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_itens_mensagem")),
    )
    op.create_index(
        op.f("ix_itens_mensagem_empresa_id"), "itens_mensagem", ["empresa_id", "mensagem_id"]
    )
    op.create_table(
        "apelidos_produto",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("cliente_id", sa.Uuid(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("produto_id", sa.Uuid(), nullable=False),
        sa.Column("criado_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        _da_empresa("apelidos_produto"),
        _ligada_a("apelidos_produto", "cliente_id", "clientes"),
        _ligada_a("apelidos_produto", "produto_id", "produtos"),
        sa.PrimaryKeyConstraint("empresa_id", "id", name=op.f("pk_apelidos_produto")),
        sa.UniqueConstraint(
            "empresa_id",
            "cliente_id",
            "texto",
            name=op.f("uq_apelidos_produto_empresa_id_cliente_id_texto"),
        ),
    )

    # A mesma mensagem não vira dois pedidos. Se o primeiro for cancelado, pode virar outro.
    op.add_column("pedidos", sa.Column("mensagem_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_pedidos_empresa_id_mensagem_id_mensagens"),
        "pedidos",
        "mensagens",
        ["empresa_id", "mensagem_id"],
        ["empresa_id", "id"],
    )
    op.create_index(
        "uq_pedidos_mensagem",
        "pedidos",
        ["empresa_id", "mensagem_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'cancelado'"),
    )

    op.create_table(
        "uso_ia",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("uso", sa.String(20), nullable=False),
        sa.Column("visitante", sa.LargeBinary(), nullable=True),
        sa.Column("tokens", sa.Integer(), nullable=False),
        sa.Column("reservado_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.Column("chamado_em", INSTANTE, nullable=True),
        sa.CheckConstraint("uso in ('leitor', 'folga')", name=op.f("ck_uso_ia_uso")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uso_ia")),
    )
    op.create_table(
        "fila_ia",
        sa.Column("empresa_id", sa.Uuid(), nullable=False),
        sa.Column("leitura_id", sa.Uuid(), nullable=False),
        sa.Column("uso_id", sa.Uuid(), nullable=False),
        sa.Column("tentativas", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("dono", sa.Uuid(), nullable=True),
        sa.Column("livre_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.Column("criada_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        _da_empresa("fila_ia"),
        _ligada_a("fila_ia", "leitura_id", "leituras"),
        sa.PrimaryKeyConstraint("empresa_id", "leitura_id", name=op.f("pk_fila_ia")),
    )

    for tabela in SEPARADAS:
        separar_por_empresa(tabela)

    # A mensagem não muda depois de recebida. Travar a linha exige poder mudar alguma coluna.
    op.execute("grant select, insert, update (recebida_em) on mensagens to tino_api")
    op.execute("grant select, insert, update on leituras to tino_api")
    op.execute(
        "grant select, insert, update, delete"
        " on itens_mensagem, apelidos_produto, fila_ia, uso_ia to tino_api"
    )


def downgrade() -> None:
    op.drop_index("uq_pedidos_mensagem", "pedidos")
    op.drop_column("pedidos", "mensagem_id")
    for tabela in ("fila_ia", "uso_ia", *reversed(SEPARADAS)):
        op.drop_table(tabela)
    op.execute("drop extension pg_trgm")
