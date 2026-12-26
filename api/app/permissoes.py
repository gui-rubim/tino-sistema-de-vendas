from enum import StrEnum

from app.modelos import Papel


class Permissao(StrEnum):
    VER_CLIENTES_E_PRECOS = "ver_clientes_e_precos"
    EDITAR_PEDIDO = "editar_pedido"
    APROVAR_PEDIDO = "aprovar_pedido"
    LIBERAR_PEDIDO = "liberar_pedido"
    MOVER_ESTOQUE = "mover_estoque"
    COMPRAR = "comprar"
    CONTAS_E_COBRANCA = "contas_e_cobranca"
    HISTORICO_E_USUARIOS = "historico_e_usuarios"
    EDITAR_CADASTROS = "editar_cadastros"


PERMISSOES: dict[Papel, frozenset[Permissao]] = {
    Papel.VENDEDOR: frozenset(
        {Permissao.VER_CLIENTES_E_PRECOS, Permissao.EDITAR_PEDIDO, Permissao.APROVAR_PEDIDO}
    ),
    Papel.ESTOQUE: frozenset({Permissao.MOVER_ESTOQUE, Permissao.COMPRAR}),
    Papel.FINANCEIRO: frozenset({Permissao.VER_CLIENTES_E_PRECOS, Permissao.CONTAS_E_COBRANCA}),
    Papel.GERENTE: frozenset(Permissao),
}
