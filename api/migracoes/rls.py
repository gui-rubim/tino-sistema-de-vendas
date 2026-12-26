from alembic import op

EMPRESA_ATUAL = "(select nullif(current_setting('app.empresa_id', true), '')::uuid)"


def separar_por_empresa(tabela: str) -> None:
    """Cada transação só enxerga e só grava linhas da empresa que ela informou."""
    op.execute(f"alter table {tabela} enable row level security")
    op.execute(
        f"create policy so_da_empresa on {tabela}"
        f" using (empresa_id = {EMPRESA_ATUAL}) with check (empresa_id = {EMPRESA_ATUAL})"
    )
