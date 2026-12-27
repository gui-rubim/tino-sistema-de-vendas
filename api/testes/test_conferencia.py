"""O código contra a IA: o que ela inventa, esquece ou confunde precisa virar dúvida."""

from datetime import date
from decimal import Decimal

import pytest

from app.conferencia import (
    conferir_medida,
    conferir_quantidade,
    em_inteiros,
    nao_lidas,
    para_procurar,
    preco,
    quantas_vezes,
    quantidades,
    tirar_medida,
)
from app.embalagem import Medida
from app.prazos import data_pedida

MENSAGEM = "Oi! Me vê 2 cx de caneta AZUL, meia dúzia de cola bastão\ne 10 resmas de papel A4 75g."


@pytest.mark.parametrize(
    "trecho",
    [
        "2 cx de caneta AZUL",
        "2 cx de caneta azul",
        "meia duzia de cola bastao",
        "cola bastão e 10 resmas",
        "papel A4 75 g",
    ],
)
def test_trecho_copiado_e_aceito(trecho: str) -> None:
    assert quantas_vezes(trecho, MENSAGEM) == 1


@pytest.mark.parametrize("trecho", ["3 cx de caneta azul", "toner preto", "ola", "", "...", "💥"])
def test_trecho_inventado_nao_existe(trecho: str) -> None:
    assert quantas_vezes(trecho, MENSAGEM) == 0


@pytest.mark.parametrize(
    ("trecho", "esperadas"),
    [
        ("2 cx de caneta azul", {2}),
        ("2cx caneta", {2}),
        ("10x caneta azul", {10}),
        ("meia dúzia de cola", {6}),
        ("uma dúzia de lápis", {12}),
        ("uma dúzia e meia de lápis", {18}),
        ("duas dúzias de lápis", {24}),
        ("3 dz de lápis", {36}),
        ("dúzia de lápis", {12}),
        ("um cento de clipes", {100}),
        ("vinte e cinco cadernos", {25}),
        ("cento e vinte e cinco pastas", {125}),
        ("1.000 envelopes", {1000}),
        ("meia caixa de grampo", {Decimal("0.5")}),
        ("uma caixa de lápis", {1}),
        ("caneta 0,7 mm", set()),
        ("papel A4 75g", set()),
        ("5 caderno 10 matérias", {5}),
        ("5 cadernos de 96 folhas", {5}),
        ("grampo 26/6, 3 caixinhas", {3}),
        ("2 toner modelo 15", {2}),
        ("10 resmas a R$ 26,50", {10}),
        ("10 resmas por 26 reais", {10}),
        ("2 envelopes 10x15", {2}),
        ("um pen drive 32GB", {1}),
        ("4 toner 85A", {4}),
        ("lápis de cor 24 x 12", {24, 12}),
        ("uma caixa e meia de cola", {Decimal("1.5")}),
        ("2 caixas e meia dúzia de cola", {2, 6}),
        ("10 pen drives de 32 giga", {10}),
        ("caderno 96f, 3", {3}),
        ("3x caneta azul", {3}),
        ("caneta 1,5v", set()),
        ("uns lápis pretos", set()),
        ("10 ou 15 canetas", {10, 15}),
        ("2 caixas com 50 canetas", {2, 50}),
        ("2 caixas de uma caneta boa", {2}),
    ],
)
def test_numeros_que_podem_ser_quantidade(trecho: str, esperadas: set[int]) -> None:
    assert quantidades(trecho) == esperadas


@pytest.mark.parametrize(
    ("trecho", "descricao", "valor", "unidade", "conferido"),
    [
        ("2 cx de caneta azul", "caneta azul", "2", "cx", ("2", "cx", True)),
        ("meia dúzia de cola", "cola", "0.5", "dúzia", ("6", None, True)),
        ("meia dúzia de cola", "cola", "6", None, ("6", None, True)),
        ("meia dúzia de cola", "cola", "1", "meia dúzia", ("6", None, True)),
        ("2 dúzias de lápis", "lápis", "2", "dúzias", ("24", None, True)),
        ("2 toner 15", "toner 15", "2", None, ("2", None, True)),
        ("2 canetas", "2 canetas", "2", None, ("2", None, True)),
        ("1cx lapis hb", "lápis hb", "1", "cx", ("1", "cx", True)),
        ("2 caixas de lápis", "lápis", "2", "caixa", ("2", "caixa", True)),
        ("lápis x 12", "lápis", "12", "x", ("12", None, True)),
        # O número por extenso que faz parte do nome não é outra quantidade.
        ("duas caixas de papel de noventa gramas", "papel de noventa gramas", "2", "caixas",
         ("2", "caixas", True)),
        ("três caixinhas de grampo vinte e seis por seis", "grampo vinte e seis por seis", "3",
         "caixinhas", ("3", "caixinhas", True)),
        ("lápis de cor 24 x 12", "lápis de cor 24", "12", None, ("12", None, True)),
        ("5pct de caderno", "caderno", "5", "pct", ("5", "pct", True)),
        ("papel a 26,50, 10 resmas", "papel", "10", "resmas", ("10", "resmas", True)),
        # Daqui para baixo, tudo é dúvida.
        ("2 dúzias de lápis", "lápis", "2", None, ("2", None, False)),
        ("2 cx de caneta", "caneta", "20", "cx", ("20", "cx", False)),
        ("uns lápis", "lápis", None, None, (None, None, False)),
        ("10 ou 15 canetas", "canetas", "10", None, ("10", None, False)),
        ("papel 75g", "papel", "75", None, ("75", None, False)),
        ("0 canetas", "canetas", "0", None, (None, None, False)),
        ("9999999 canetas", "canetas", "9999999", None, (None, None, False)),
        ("2 canetas", "canetas", "-2", None, (None, None, False)),
        # A IA disse uma unidade que o cliente não escreveu.
        ("2 canetas", "canetas", "2", "caixas", ("2", None, True)),
    ],
)  # fmt: skip
def test_quantidade_precisa_estar_no_trecho(
    trecho: str,
    descricao: str,
    valor: str | None,
    unidade: str | None,
    conferido: tuple[str | None, str | None, bool],
) -> None:
    lida = conferir_quantidade(trecho, descricao, Decimal(valor) if valor else None, unidade)

    numero = Decimal(conferido[0]) if conferido[0] else None
    assert (lida.valor, lida.unidade, lida.certa) == (numero, *conferido[1:])


def test_preco_inteiro_nao_e_confundido_com_quantidade() -> None:
    lida = conferir_quantidade("10 resmas, a 26 tá?", "papel", Decimal(10), "resmas", "26")
    assert lida.certa


@pytest.mark.parametrize(
    ("trecho", "unidade", "medida"),
    [
        ("2 cx de caneta", "cx", Medida.EMBALAGEM),
        ("2 caixas de caneta", "caixas", Medida.EMBALAGEM),
        ("2 caixa fechada de caneta", "caixa fechada", Medida.EMBALAGEM),
        ("2 canetas", None, Medida.UNIDADE),
        ("2 un caneta", "un", Medida.UNIDADE),
        ("2 canetas", "canetas", Medida.UNIDADE),
        # O produto é vendido em caixa: "pacote" pode ser qualquer coisa.
        ("2 pacotes de caneta", "pacotes", None),
        # A IA esqueceu a unidade que está escrita.
        ("2 cx de caneta", None, None),
        ("2cx de caneta", None, None),
    ],
)
def test_medida(trecho: str, unidade: str | None, medida: Medida | None) -> None:
    lida = conferir_medida(trecho, "caneta", unidade, "unidade", "caixa", "Caneta azul 0,7 mm")
    assert lida == medida


def test_medida_com_nomes_parecidos_ou_iguais() -> None:
    grampo = ("caixinha", "caixa", "Grampo 26/6")
    assert conferir_medida("3 caixinhas", "", "caixinhas", *grampo) == Medida.UNIDADE
    assert conferir_medida("3 cxinhas", "", "cxinhas", *grampo) == Medida.UNIDADE
    assert conferir_medida("3 caixas", "", "caixas", *grampo) == Medida.EMBALAGEM
    # Vendido em pacote e guardado em pacotes de pacotes: não dá para saber qual.
    assert conferir_medida("3 pct", "", "pct", "pacote", "pacote", "Papel foto") is None
    # Aqui "caixa" é o nome do produto, e não a unidade.
    caixa = ("unidade", "pacote", "Caixa organizadora")
    assert conferir_medida("3 caixas organizadoras", "caixa organizadora", None, *caixa)
    # Vendida em caixa e com caixa no nome: "2 caixas de som" pode ser 2 ou 2 caixas cheias.
    som = ("unidade", "caixa", "Caixa de som USB")
    assert conferir_medida("2 caixas de som", "som", "caixas", *som) is None


@pytest.mark.parametrize(
    ("descricao", "unidade", "esperado"),
    [
        ("caixa de mouse com fio", None, ("mouse com fio", "caixa")),
        ("cx. de caneta", "cx", ("caneta", "cx")),
        ("resmas de A4 75g", "resmas", ("A4 75g", "resmas")),
        ("caixa daquele mouse", None, ("mouse", "caixa")),
        ("caderno de 10 matérias", None, ("caderno de 10 matérias", None)),
        ("caixa organizadora", None, ("caixa organizadora", None)),
        ("resma A4 75g", "resmas", ("A4 75g", "resmas")),
    ],
)
def test_tira_a_medida_da_descricao(
    descricao: str, unidade: str | None, esperado: tuple[str, str | None]
) -> None:
    assert tirar_medida(descricao, unidade) == esperado


@pytest.mark.parametrize(
    ("descricao", "trecho", "esperadas"),
    [
        ("papel A4 90 g", "papel A4 de noventa gramas", ["papel", "a4", "90"]),
        ("pen drive 32 GB", "pen drive de 32 giga", ["pen", "drive", "32", "gb"]),
        ("caderno 10 matérias", "cadreno 10 mat", ["caderno", "10", "materia"]),
        ("lápis de cor vinte e quatro", "lápis de cor de vinte e quatro", ["lapis", "cor", "24"]),
        # A IA não pode trocar nem esquecer a medida que o cliente escreveu.
        ("pen drive 32 GB", "pen drive de 64gb", ["pen", "drive", "gb", "64"]),
        ("papel A4", "10 resmas de papel A4 90g", ["papel", "a4", "90"]),
    ],
)
def test_palavras_para_procurar(descricao: str, trecho: str, esperadas: list[str]) -> None:
    assert para_procurar(descricao, trecho) == esperadas


def test_acha_o_que_a_ia_pulou() -> None:
    texto = "oi! 2 cx de caneta azul\n1 cx marca txt\nPedido 4417, nota no nome da loja"
    lidos = ["2 cx de caneta azul"]
    assert nao_lidas(texto, lidos) == [
        ("1 cx marca txt", "1 cx marca txt"),
        ("Pedido 4417", "pedido 4417"),
    ]
    assert nao_lidas(texto, [*lidos, "1 CX MARCA TXT", "pedido 4417"]) == []
    # Sobrar um "e mais" ou um "por favor" não é item pulado.
    assert nao_lidas("me vê 2 canetas e mais nada, por favor", ["2 canetas"]) == []


def test_quantidade_quebrada_vira_unidades_quando_da() -> None:
    assert em_inteiros(Decimal("0.5"), Medida.EMBALAGEM, 12) == (6, Medida.UNIDADE)
    assert em_inteiros(Decimal("1.5"), Medida.EMBALAGEM, 12) == (18, Medida.UNIDADE)
    assert em_inteiros(Decimal("2.0"), Medida.EMBALAGEM, 12) == (2, Medida.EMBALAGEM)
    assert em_inteiros(Decimal("0.5"), Medida.EMBALAGEM, 5) is None
    assert em_inteiros(Decimal("0.5"), Medida.UNIDADE, 12) is None


@pytest.mark.parametrize(
    ("descricao", "trecho", "esperadas"),
    [
        ("canetas azuis", "2 canetas azuis", "caneta azul"),
        ("caderno univer 10 matérias", "5 cad univ 10 mat", "caderno univer 10 materia"),
        ("caneta preta", "2 kneta pt", "caneta preta"),
        ("papel A4 75g", "papel a4 75 g", "papel a4 75"),
        ("lápis preto", "uns lapis pretos", "lapis preto"),
        # A IA completou com o que o cliente não disse.
        ("caneta preta", "2 canetas", "caneta"),
        ("toner preto modelo 15", "2 toner", "toner"),
        ("papel A4 90 g", "papel a4 75g", "papel a4 75"),
        ("fita adesiva", "3 durex", ""),
        ("aquele pretinho pequeno", "3 daquele pretinho pequeno", "pretinho pequeno"),
    ],
)  # fmt: skip
def test_so_procura_com_o_que_o_cliente_disse(descricao: str, trecho: str, esperadas: str) -> None:
    assert " ".join(para_procurar(descricao, trecho)) == esperadas


@pytest.mark.parametrize(
    ("texto", "valor"),
    [
        ("R$ 26,50", "26.50"),
        ("26,50", "26.50"),
        ("1.234,5", "1234.50"),
        ("1.200", "1200.00"),
        ("26.50", "26.50"),
        ("30 reais", "30.00"),
        ("entre 20 e 30", None),
        ("caro", None),
        ("0", None),
        (None, None),
    ],
)
def test_preco_citado(texto: str | None, valor: str | None) -> None:
    assert preco(texto) == (Decimal(valor) if valor else None)


@pytest.mark.parametrize(
    ("texto", "data"),
    [
        ("hoje", date(2026, 12, 23)),
        ("amanhã cedo", date(2026, 12, 24)),
        ("depois de amanhã", date(2026, 12, 25)),
        ("até sexta", date(2026, 12, 25)),
        ("segunda-feira de manhã", date(2026, 12, 28)),
        ("dia 30", date(2026, 12, 30)),
        ("dia 5", date(2027, 1, 5)),
        ("28/12", date(2026, 12, 28)),
        ("5/1", date(2027, 1, 5)),
        ("05/01/27", date(2027, 1, 5)),
        # Não dá para ter certeza.
        ("quarta", None),
        ("sexta que vem", None),
        ("seg de manhã", date(2026, 12, 28)),
        ("na quarta da semana que vem", date(2026, 12, 30)),
        ("semana que vem", None),
        ("quinta ou sexta", None),
        ("de manhã", None),
        ("o quanto antes", None),
        ("31/02", None),
        ("20/12/2026", None),
        ("dia 45", None),
    ],
)
def test_prazo_vira_data_so_com_certeza(texto: str, data: date | None) -> None:
    # Recebida em uma quarta-feira.
    assert data_pedida(texto, date(2026, 12, 23)) == data
