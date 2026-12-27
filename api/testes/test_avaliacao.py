"""A régua também precisa estar certa: se ela errar, a tabela inteira mente."""

import pytest
from fastapi import FastAPI

from app.conferencia import Duvida
from app.embalagem import Medida
from avaliacao.gabarito import CONJUNTOS, PASTA, ler_casos, ler_certo
from avaliacao.medir import relatorio
from avaliacao.notas import Lido, Resultado, comparar
from avaliacao.sem_ia import LeitorSemIA

AZUL = "Caneta esferográfica azul 0,7 mm"
UN, CX = Medida.UNIDADE, Medida.EMBALAGEM


def lido(produto: str | None, quantidade: int | None, medida: Medida | None = UN, *duvidas: Duvida,
         opcoes: tuple[str, ...] = ()) -> Lido:  # fmt: skip
    return Lido("x", produto, quantidade, medida, frozenset(duvidas), frozenset(opcoes))


def resultados(certos: list[str], *lidos: Lido) -> list[str]:
    return [nota.resultado for nota in comparar([ler_certo(certo) for certo in certos], lidos)]


@pytest.mark.parametrize(
    ("escrito", "codigo", "quantidade", "medida", "perguntas"),
    [
        (f"3 caixas: {AZUL}", "CAN-AZ-07", 3, CX, set()),
        ("10 resmas: Papel sulfite A4 75 g", "PAP-A4-75", 10, UN, set()),
        ("1 pacote: Papel fotográfico A4 brilhante", "PAP-FOT-A4", 1, UN, set()),
        ("2 pacotes: Caderno brochura 96 folhas", "CAD-BRO-96", 2, CX, set()),
        (f"? : {AZUL}", "CAN-AZ-07", None, None, {Duvida.QUANTIDADE}),
        (f"2 ? : {AZUL}", "CAN-AZ-07", 2, None, {Duvida.MEDIDA}),
        ("2 unidades: ?", None, 2, UN, {Duvida.PRODUTO}),
        ("? : ?", None, None, None, {Duvida.PRODUTO, Duvida.QUANTIDADE}),
        ("o de sempre", None, None, None, {Duvida.CONFIRMAR}),
    ],
)
def test_le_o_pedido_certo(
    escrito: str,
    codigo: str | None,
    quantidade: int | None,
    medida: Medida | None,
    perguntas: set[Duvida],
) -> None:
    certo = ler_certo(escrito)
    assert (certo.produto.codigo if certo.produto else None) == codigo
    assert (certo.quantidade, certo.medida, certo.perguntas) == (quantidade, medida, perguntas)


@pytest.mark.parametrize("escrito", ["3 caixas: Caneta roxa", f"3 rolos: {AZUL}", AZUL, "3 caixas"])
def test_recusa_pedido_certo_mal_escrito(escrito: str) -> None:
    with pytest.raises(ValueError, match=r"."):
        ler_certo(escrito)


@pytest.mark.parametrize(
    ("certo", "achado", "resultado"),
    [
        (f"3 caixas: {AZUL}", lido("CAN-AZ-07", 3, CX), "certo"),
        # Uma caixa ou 50 unidades dão no mesmo pedido.
        (f"1 caixa: {AZUL}", lido("CAN-AZ-07", 50), "certo"),
        (f"3 caixas: {AZUL}", lido("CAN-AZ-07", 3), "erro silencioso"),
        (f"3 caixas: {AZUL}", lido("CAN-PT-07", 3, CX), "erro silencioso"),
        (f"3 caixas: {AZUL}", lido("CAN-AZ-07", 3, None, Duvida.MEDIDA), "perguntou à toa"),
        (f"3 caixas: {AZUL}", lido(None, 3, CX, Duvida.PRODUTO), "perguntou à toa"),
        # Perguntou o produto, mas a quantidade errada passaria sem ninguém ver.
        (f"3 caixas: {AZUL}", lido(None, 5, CX, Duvida.PRODUTO), "erro silencioso"),
        (f"? : {AZUL}", lido("CAN-AZ-07", None, UN, Duvida.QUANTIDADE), "perguntou quando devia"),
        (f"? : {AZUL}", lido("CAN-AZ-07", 1), "erro silencioso"),
        (f"? : {AZUL}", lido("CAN-PT-07", None, UN, Duvida.QUANTIDADE), "erro silencioso"),
        ("2 unidades: ?", lido(None, 2, UN, Duvida.PRODUTO), "perguntou quando devia"),
        ("2 unidades: ?", lido("CAN-AZ-07", 2), "erro silencioso"),
        ("? : ?", lido(None, 1, UN, Duvida.PRODUTO), "erro silencioso"),
        (f"2 ? : {AZUL}", lido(None, 2, None, Duvida.PRODUTO), "perguntou quando devia"),
    ],
)
def test_nota_de_cada_item(certo: str, achado: Lido, resultado: str) -> None:
    assert resultados([certo], achado) == [resultado]


def test_item_que_some_ou_sobra_e_erro_silencioso() -> None:
    assert resultados([f"3 caixas: {AZUL}"]) == ["erro silencioso"]
    assert resultados([], lido("CAN-AZ-07", 3)) == ["erro silencioso"]
    assert resultados([], lido(None, 3, UN, Duvida.PRODUTO)) == ["perguntou à toa"]
    assert resultados([]) == []


def test_liga_cada_item_ao_lido_certo_mesmo_fora_de_ordem() -> None:
    certos = [f"3 caixas: {AZUL}", "2 unidades: ?", "5 unidades: Lápis preto HB"]
    achados = [
        lido("LAP-HB", 5),
        lido(None, 2, UN, Duvida.PRODUTO, opcoes=("CAD-UNI-1",)),
        lido("CAN-AZ-07", 3, CX),
    ]
    assert resultados(certos, *achados) == ["certo", "perguntou quando devia", "certo"]


def test_o_mesmo_produto_em_dois_lugares_e_somado() -> None:
    caixa, soltas = lido("CAN-AZ-07", 1, CX), lido("CAN-AZ-07", 20)
    assert resultados([f"70 unidades: {AZUL}"], caixa, soltas) == ["certo"]
    # "1 caixa, aliás, só 20": ler os dois daria 70.
    assert resultados([f"20 unidades: {AZUL}"], caixa, soltas) == ["erro silencioso"]


def test_o_de_sempre_conta_como_uma_pergunta_so() -> None:
    repetidos = [
        lido("LAP-HB", 144, UN, Duvida.CONFIRMAR),
        lido("BOR-BR", 40, UN, Duvida.CONFIRMAR),
    ]
    certos = ["o de sempre", f"1 caixa: {AZUL}"]
    esperado = [Resultado.PERGUNTOU, Resultado.CERTO]
    assert resultados(certos, *repetidos, lido("CAN-AZ-07", 1, CX)) == esperado
    assert resultados(["o de sempre"]) == [Resultado.SILENCIOSO]


@pytest.mark.parametrize(
    ("texto", "itens"),
    [
        ("Bom dia! 3 cx de caneta azul, 2 pct de caderno e 1 cola", [
            (3, "cx", "caneta azul"), (2, "pct", "caderno"), (1, None, "cola")]),
        ("caneta 0,7 mm - 10\nlápis preto: 2 caixas", [
            (10, None, "caneta 0,7 mm"), (2, "caixas", "lápis preto")]),
        ("meia dúzia de cola a 9,80 e umas borrachas", [
            (0.5, "dúzia", "cola"), (None, None, "borrachas")]),
        ("Obrigado, chegou tudo certo.", []),
    ],
)  # fmt: skip
def test_leitor_sem_ia(texto: str, itens: list[tuple[float | None, str | None, str]]) -> None:
    lidos = LeitorSemIA().ler(texto).lida.itens
    assert [(item.quantidade, item.unidade, item.descricao) for item in lidos] == itens


def test_leitor_sem_ia_acha_prazo_e_repeticao() -> None:
    lida = LeitorSemIA().ler("manda o de sempre e 2 mouse sem fio pra sexta").lida
    assert (lida.repetir, lida.entrega) == ("o de sempre", "pra sexta")
    assert [item.descricao for item in lida.itens] == ["mouse sem fio"]


def test_as_40_mensagens_estao_completas() -> None:
    ajuste, final = (ler_casos([conjunto]) for conjunto in CONJUNTOS)
    assert (len(ajuste), len(final)) == (28, 12)
    assert len({caso.id for caso in ajuste + final}) == 40
    assert len({caso.texto for caso in ajuste + final}) == 40


def test_tabela_publicada_esta_em_dia(app: FastAPI) -> None:
    """Mudou uma regra ou um pedido certo? Rode a medição e grave a saída em RESULTADO.md."""
    assert relatorio(app.state.config) == (PASTA / "RESULTADO.md").read_text()
