"""Demonstração: o que a API pode vencer, apagar e trocar

Revision ID: e4c91b70d358
Revises: 5b8e1f6ac942
"""

from alembic import op

from migracoes.rls import EMPRESA_ATUAL

revision = "e4c91b70d358"
down_revision = "5b8e1f6ac942"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Apagar uma empresa leva tudo dela. Por isso é o banco que decide quais a API alcança: só
    # demonstração vencida. E ela só consegue vencer a cópia de quem está pedindo, nunca prorrogar.
    op.execute("alter table empresas enable row level security")
    op.execute("create policy todos_veem on empresas for select using (true)")
    op.execute("create policy todos_criam on empresas for insert with check (true)")
    op.execute(
        "create policy vence_a_propria_copia on empresas for update"
        f" using (demonstracao and id = {EMPRESA_ATUAL}) with check (vence_em <= now())"
    )
    op.execute(
        "create policy apaga_copia_vencida on empresas for delete"
        " using (demonstracao and vence_em < now())"
    )
    op.execute("grant update (vence_em), delete on empresas to tino_api")

    # Trocar de perfil na demonstração.
    op.execute("grant update (usuario_id) on sessoes to tino_api")
    # Apagar as chaves antigas.
    op.execute("grant delete on chaves_repeticao to tino_api")


def downgrade() -> None:
    op.execute("revoke delete on chaves_repeticao from tino_api")
    op.execute("revoke update (usuario_id) on sessoes from tino_api")
    op.execute("revoke update (vence_em), delete on empresas from tino_api")
    for politica in (
        "apaga_copia_vencida",
        "vence_a_propria_copia",
        "todos_criam",
        "todos_veem",
    ):
        op.execute(f"drop policy {politica} on empresas")
    op.execute("alter table empresas disable row level security")
