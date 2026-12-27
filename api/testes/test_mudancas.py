"""O cliente pediu e depois mudou de ideia. Deixar passar é pior do que perguntar à toa."""

import pytest

from app.mudancas import mudancas

AZUL = ("2 caixas de caneta azul", "caneta azul")
PRETA = ("3 caixas de caneta preta", "caneta preta")
LAPIS = ("5 caixas de lápis preto", "lapis preto")
PASTA = ("1 caixa de pasta suspensa", "pasta suspensa")
MOUSE = ("6 mouses sem fio", "mouse sem fio")
COLA = ("12 cola bastão 40 g", "cola bastao 40")
Item = tuple[str, str]


def _mexidos(depois: str, *itens: Item, soltos: tuple[Item, ...] = ()) -> set[int]:
    texto = ", ".join(trecho for trecho, _ in itens) + depois
    return set(mudancas(texto, [*itens, *soltos]))


@pytest.mark.parametrize(
    ("depois", "itens", "esperados"),
    [
        # Cita o produto de novo, com qualquer verbo.
        (". a pasta pode tirar, achei aqui", (AZUL, PASTA), {1}),
        ("\ncancela o lápis", (AZUL, LAPIS, PASTA), {1}),
        (". risca o lápis da lista", (AZUL, LAPIS), {1}),
        (". o lapis fica pra próxima", (AZUL, LAPIS), {1}),
        (". sem o lápis dessa vez", (AZUL, LAPIS), {1}),
        (". lápis eu tenho", (AZUL, LAPIS), {1}),
        (" ah nao a pasta nao precisa mais ta", (AZUL, PASTA), {1}),
        (". tira a preta", (AZUL, PRETA), {1}),
        (". tira a caneta preta", (AZUL, PRETA), {1}),
        (". tira as canetas", (AZUL, PRETA), {0, 1}),
        (". tira o lápis e a caneta preta", (AZUL, PRETA, LAPIS), {1, 2}),
        (". Troca a caneta azul por preta", (AZUL, PASTA), {0}),
        # Não diz o produto.
        (". não, pode tirar", (AZUL, LAPIS), {0, 1}),
        ("\ncancela tudo", (AZUL, LAPIS), {0, 1}),
        ("\ncancela tudo, até a entrega", (AZUL, LAPIS), {0, 1}),
        (". não vou precisar de nada disso não", (AZUL, LAPIS), {0, 1}),
        (". na verdade são 30", (AZUL, LAPIS), {1}),
        (". aliás, 5 caixas", (AZUL,), {0}),
        # Conversa que não muda nada.
        (". não precisa entregar hoje", (AZUL, LAPIS), set()),
        (". não esquece de mandar o boleto", (AZUL, LAPIS), set()),
        (". pode cancelar o boleto antigo", (AZUL, LAPIS), set()),
        (". vou retirar aí amanhã", (AZUL, LAPIS), set()),
        (". vocês já têm agenda 2027?", (AZUL, LAPIS), set()),
        (". queria tirar uma dúvida: vende grampeador?", (AZUL, LAPIS), set()),
        (". aliás, quando chega o papel fotográfico?", (AZUL, LAPIS), set()),
        (". entrega no lugar de sempre", (AZUL, LAPIS), set()),
        (". ah esqueci, manda também 3 borrachas", (AZUL, LAPIS), set()),
        # Palavras parecidas ou pequenas não citam o produto.
        (". é pra Escola do bairro, na rua 40", (COLA,), set()),
        (". sem pressa, com nota", (MOUSE,), set()),
        (". precisa ser até sexta", (PRETA,), set()),
    ],
)
def test_em_quais_itens_o_cliente_mexeu(
    depois: str, itens: tuple[Item, ...], esperados: set[int]
) -> None:
    assert _mexidos(depois, *itens) == esperados


def test_so_olha_para_o_que_foi_pedido_antes() -> None:
    assert mudancas("cancela o pedido de ontem e manda 2 caixas de caneta azul", [AZUL]) == {}
    assert mudancas("ainda tem caneta azul? quero 2 caixas de caneta azul", [AZUL]) == {}


def test_o_mesmo_item_pedido_duas_vezes_nao_e_mudanca() -> None:
    assert _mexidos("", AZUL, AZUL) == set()
    assert _mexidos(". tira a caneta", AZUL, AZUL) == {0, 1}


def test_outra_quantidade_sem_dizer_de_que() -> None:
    # A de mesma quantidade: "10 caixas de papel... opa, 10 resmas, caixa não".
    unidades = ("2 unidades", "")
    assert _mexidos(". opa, 2 unidades, caixa não", AZUL, LAPIS, soltos=(unidades,)) == {0}
    assert _mexidos(". opa, 3 caixas", AZUL, LAPIS, soltos=(("3 caixas", ""),)) == {1}
    # "Da mesma" soma, e não corrige.
    da_mesma = ("20 avulsas da mesma", "")
    assert _mexidos(" e mais 20 avulsas da mesma", AZUL, soltos=(da_mesma,)) == set()


def test_mudanca_no_que_a_ia_pulou_nao_marca_os_outros() -> None:
    """O toner já vira pergunta por ter sido pulado."""
    assert _mexidos("\n2 toners\nainda temos toner, pode desconsiderar", AZUL, LAPIS) == set()


def test_diz_se_ha_numero_e_produto_novo_por_perto() -> None:
    def da_azul(depois: str) -> tuple[bool, tuple[str, ...]]:
        achada = mudancas(AZUL[0] + depois, [AZUL])[0]
        return achada.quantidade, achada.novas

    assert da_azul(". em vez da caneta azul manda vermelha") == (False, ("vermelha",))
    assert da_azul(". na verdade, 30") == (True, ())
    assert da_azul(". a caneta azul é pra um rapaz daqui") == (False, ())
    assert da_azul(". tira a caneta azul e põe na conta da loja") == (False, ())
