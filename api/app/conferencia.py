"""Confere o que a IA leu contra o que o cliente escreveu.

Nada aqui usa IA nem banco. A regra é uma só: na dúvida, pergunta. Preencher errado sem avisar é
o pior erro possível, porque ninguém percebe.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from enum import StrEnum

from app.embalagem import MAIOR_QUANTIDADE, Medida


class Duvida(StrEnum):
    PRODUTO = "produto"
    QUANTIDADE = "quantidade"
    MEDIDA = "medida"
    # Veio do pedido anterior, porque o cliente pediu "o de sempre".
    CONFIRMAR = "confirmar"


def _sem_acento(texto: str) -> str:
    separado = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(letra for letra in separado if not unicodedata.combining(letra))


# Medidas que fazem parte do nome do produto: "75 g", "0,7 mm", "10 matérias".
_DO_PRODUTO = (
    r"(?:kg|g|gr|gramas?|mg|mm|cm|m|mt|metros?|ml|l|litros?|gb|tb|mb|ghz|hz|w|v|pol|polegadas?"
    r"|mat|materias?|folhas?|fls?|cores|cor|digitos?)\b"
)


def palavras(texto: str) -> list[str]:
    """Minúsculas, sem acento e sem pontuação. "1cx papel A4 75g" vira 1, cx, papel, a4, 75, g."""
    separado = re.sub(rf"(\d)({_DO_PRODUTO}|[a-z]{{2}})", r"\1 \2", _sem_acento(texto))
    return re.findall(r"[a-z0-9]+", separado)


def quantas_vezes(trecho: str, texto: str) -> int:
    """Quantas vezes o trecho aparece no texto, em palavras inteiras.

    Não liga para maiúscula, acento e pontuação: a IA às vezes arruma isso ao copiar.
    """

    def separar(escrito: str) -> str:
        return "".join(f" {palavra} " for palavra in palavras(escrito))

    procurado = separar(trecho)
    return separar(texto).count(procurado) if procurado else 0


# Quantidade

_NUMEROS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6,
    "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13,
    "catorze": 14, "quatorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18,
    "dezenove": 19, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60,
    "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100, "cento": 100, "duzentos": 200,
    "duzentas": 200, "trezentos": 300, "trezentas": 300, "quatrocentos": 400,
    "quatrocentas": 400, "quinhentos": 500, "quinhentas": 500,
}  # fmt: skip
_GRUPOS = {"duzia": 12, "duzias": 12, "dz": 12, "dzs": 12, "cento": 100, "centos": 100}
_MEIO = Decimal("0.5")


def _pedacos(trecho: str) -> list[str]:
    """As palavras e os números que podem ser quantidade, na ordem."""
    texto = re.sub(r"r\$\s*[\d.,]+|\b\d+(?:,\d+)?\s*(?:reais|%)", " ", _sem_acento(trecho))
    # "Modelo 15", "26/6", "10x15", "A4" e "0,7" identificam o produto.
    texto = re.sub(r"\b(?:modelo|mod|ref|cod|codigo|numero|n[o.]?)\s*\d+\b", " ", texto)
    texto = re.sub(r"\d+\s*/\s*\d+|\d+\s*x\s*\d+|\b[a-z]+\d+\w*", " ", texto)
    texto = re.sub(r"(?<!\d)(\d{1,3})((?:\.\d{3})+)(?!\d|,\d)", _juntar_milhar, texto)
    texto = re.sub(rf"\d+[.,]\d+(?:\s*{_DO_PRODUTO})?|\d+\s*{_DO_PRODUTO}", " ", texto)
    # "85A" e "4K" também são do produto. "3x" não: é quantidade.
    texto = re.sub(r"\b\d+[a-wyz]\b", " ", texto)
    return re.findall(r"\d+|[a-z]+", texto)


def _juntar_milhar(achado: re.Match[str]) -> str:
    return achado[0].replace(".", "")


def quantidades(trecho: str) -> set[Decimal]:
    """Todos os números do trecho que podem ser a quantidade. Dúzia e cento já multiplicados."""
    pedacos = _pedacos(trecho)
    achadas: set[Decimal] = set()
    so_artigo: set[Decimal] = set()
    i = 0
    while i < len(pedacos):
        inicio, valor = i, None
        if pedacos[i].isdigit():
            valor, i = Decimal(pedacos[i]), i + 1
        elif pedacos[i] in ("meia", "meio"):
            valor, i = _MEIO, i + 1
        elif pedacos[i] in _NUMEROS:
            valor, i = Decimal(_NUMEROS[pedacos[i]]), i + 1
            # "Cento e vinte e cinco": cada parte é menor que a anterior.
            ultimo = valor
            while (
                i + 1 < len(pedacos)
                and pedacos[i] == "e"
                and 0 < _NUMEROS.get(pedacos[i + 1], 0) < min(int(ultimo), 100)
                and ultimo >= 20
            ):
                ultimo = Decimal(_NUMEROS[pedacos[i + 1]])
                valor, i = valor + ultimo, i + 2
        elif pedacos[i] in _GRUPOS:
            valor = Decimal(1)
        if valor is None:
            i += 1
            continue
        multiplicou = i < len(pedacos) and pedacos[i] in _GRUPOS
        if multiplicou:
            grupo = _GRUPOS[pedacos[i]]
            i += 1
            if pedacos[i : i + 2] in (["e", "meia"], ["e", "meio"]):
                valor, i = valor + _MEIO, i + 2
            valor *= grupo
        # "Uma" pode ser só artigo: em "2 caixas de uma caneta boa", a quantidade é 2.
        artigo = pedacos[inicio] in ("um", "uma") and i == inicio + 1
        (so_artigo if artigo else achadas).add(valor)
    return achadas or so_artigo


def _numero(texto: str) -> Decimal | None:
    try:
        return Decimal(texto)
    except InvalidOperation:
        return None


@dataclass(frozen=True)
class Quantidade:
    # Pode ser quebrada: "meia caixa" é 0,5.
    valor: Decimal | None
    # Como o cliente contou, já sem dúzia e cento. Vazio se ele não disse.
    unidade: str | None
    certa: bool


def conferir_quantidade(
    trecho: str,
    descricao: str,
    valor: Decimal | None,
    unidade: str | None,
    preco_citado: str | None = None,
) -> Quantidade:
    """Só é certa quando o número da IA é o único do trecho que pode ser quantidade."""
    da_unidade = palavras(unidade or "")
    grupo = next((_GRUPOS[palavra] for palavra in da_unidade if palavra in _GRUPOS), None)
    if grupo:
        if valor is None or "meia" in da_unidade:
            valor = _MEIO if "meia" in da_unidade else Decimal(1)
        valor, unidade = valor * grupo, None
    elif unidade and not quantas_vezes(unidade, trecho):
        unidade = None

    sem_preco = trecho.replace(preco_citado, " ") if preco_citado else trecho
    possiveis = quantidades(sem_preco)
    # "2 toner 15": o 15 já está na descrição, então é do produto.
    do_produto = {numero for palavra in palavras(descricao) if (numero := _numero(palavra))}
    possiveis = (possiveis - do_produto) or possiveis
    cabe = valor is not None and 0 < valor <= MAIOR_QUANTIDADE
    return Quantidade(valor if cabe else None, unidade, cabe and possiveis == {valor})


# Unidade ou embalagem

_ABREVIACOES = {
    "cx": "caixa", "cxs": "caixa", "caixas": "caixa", "pct": "pacote", "pcts": "pacote",
    "pcte": "pacote", "pctes": "pacote", "pacotes": "pacote", "un": "unidade", "und": "unidade",
    "unid": "unidade", "uni": "unidade", "unidades": "unidade", "uns": "unidade",
    "pecas": "unidade", "peca": "unidade", "rl": "rolo", "rls": "rolo", "fr": "frasco",
    "frs": "frasco", "fardos": "fardo", "kits": "kit", "cxinha": "caixinha", "cxinhas": "caixinha",
}  # fmt: skip
_EMBALAGENS = {"caixa", "pacote", "fardo", "kit"}


def _por_extenso(palavra: str) -> str:
    return _ABREVIACOES.get(palavra, singular(palavra))


def conferir_medida(
    trecho: str, descricao: str, unidade: str | None, do_produto: str, embalagem: str, nome: str
) -> Medida | None:
    """Se o cliente contou em unidades ou em embalagens deste produto. Vazio é dúvida."""
    if unidade is None:
        # Escreveu "caixa" e a IA não disse que era a unidade: 2 caixas não podem virar 2 canetas.
        escritas = {_por_extenso(palavra) for palavra in palavras(trecho)}
        do_nome = {_por_extenso(palavra) for palavra in palavras(descricao)}
        return None if (escritas - do_nome) & _EMBALAGENS else Medida.UNIDADE
    contou = {_por_extenso(palavra) for palavra in palavras(unidade)}
    menor = {_por_extenso(palavra) for palavra in palavras(do_produto)}
    maior = {_por_extenso(palavra) for palavra in palavras(embalagem)}
    if contou & maior:
        return None if contou & menor else Medida.EMBALAGEM
    # "10 canetas": contou pelo nome do próprio produto.
    do_nome = {_por_extenso(palavra) for palavra in palavras(nome)}
    if contou & (menor | {"unidade"} | (do_nome - _EMBALAGENS)):
        return Medida.UNIDADE
    return None


def em_inteiros(valor: Decimal, medida: Medida, por_embalagem: int) -> tuple[int, Medida] | None:
    """Meia caixa com 12 são 6 unidades. Vazio quando não dá um número inteiro."""
    if valor == valor.to_integral_value():
        return int(valor), medida
    unidades = valor * por_embalagem
    if medida == Medida.EMBALAGEM and unidades == unidades.to_integral_value():
        return int(unidades), Medida.UNIDADE
    return None


# Palavras para procurar o produto

_SEM_VALOR = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "da", "do", "das", "dos", "e", "em",
    "no", "na", "para", "pra", "por", "mais", "aquele", "aquela", "aqueles", "aquelas", "daquele",
    "daquela", "daqueles", "daquelas", "esse", "essa", "desse", "dessa", "este", "esta", "tipo",
    "me", "manda", "mande", "quero", "ve", "favor",
}  # fmt: skip


def singular(palavra: str) -> str:
    for fim, troca in (("oes", "ao"), ("ais", "al"), ("eis", "el"), ("uis", "ul"), ("ns", "m")):
        if len(palavra) > len(fim) + 1 and palavra.endswith(fim):
            return palavra.removesuffix(fim) + troca
    # "Lápis" já é singular.
    if len(palavra) > 3 and palavra.endswith("s") and not palavra.endswith(("is", "ss", "us")):
        return palavra[:-1]
    return palavra


def _apoiada(palavra: str, escritas: Iterable[str]) -> bool:
    """Se a palavra da IA pode ter saído do que o cliente escreveu: igual, abreviada ou errada."""

    def dentro(curta: str, longa: str) -> bool:
        letras = iter(longa)
        return curta[0] == longa[0] and all(letra in letras for letra in curta)

    return any(
        palavra == escrita
        or (
            not (palavra + escrita).isdigit()
            and (
                (len(escrita) >= 2 and dentro(escrita, palavra))
                or SequenceMatcher(None, palavra, escrita).ratio() >= 0.65
            )
        )
        for escrita in escritas
    )


def para_procurar(descricao: str, trecho: str) -> list[str]:
    """As palavras da descrição que têm apoio no trecho.

    A IA pode escrever "caneta preta" quando o cliente só disse "caneta". A palavra sem apoio sai,
    e a busca acha várias canetas em vez de uma só.
    """
    escritas = palavras(trecho)
    uteis = [
        singular(palavra)
        for palavra in palavras(descricao)
        if palavra not in _SEM_VALOR
        and (len(palavra) > 1 or palavra.isdigit())
        and _apoiada(palavra, escritas)
    ]
    return list(dict.fromkeys(uteis))


def preco(texto: str | None) -> Decimal | None:
    """ "R$ 1.234,50" vira 1234.50. Vazio se não for um preço só."""
    achados = re.findall(r"\d[\d.,]*", texto or "")
    if len(achados) != 1:
        return None
    numero = achados[0].rstrip(".,")
    if "," in numero:
        numero = numero.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", numero):
        numero = numero.replace(".", "")
    valor = _numero(numero)
    return valor.quantize(Decimal("0.01")) if valor and 0 < valor < 10**9 else None
