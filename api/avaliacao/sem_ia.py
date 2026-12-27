"""O mesmo trabalho da IA feito com expressões regulares, para saber se a IA vale a pena.

Devolve o mesmo formato, e daí em diante o caminho é igual: conferência, busca e dúvidas.
"""

import re

from app.ia import ItemLido, MensagemLida, Resposta

# "0,7 mm", "75 g" e "10 matérias" são do produto, e não a quantidade.
_NUMERO = (
    r"(?:(?<![\d,.])(?:\d{1,3}(?:\.\d{3})+|\d+)(?!\d|,\d|\.\d"
    r"|\s*(?:mm|cm|m|g|kg|ml|gb|ghz|mat|mat[eé]rias?|folhas|f|fls|cores|d[ií]gitos"
    r"|giga|gramas|dias|reais)\b|/\d)"
    r"|(?:meia|meio|uma?|dois|duas|tr[eê]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|quinze"
    r"|vinte|trinta|quarenta|cinquenta|cem|cento|duzent[oa]s|trezent[oa]s|quinhent[oa]s"
    r"|uns|umas|alguns|algumas)\b)"
)
_UNIDADE = (
    r"(?:cxs?|caixas?|(?:cai|c)xinhas?|pcte?s?|pacotes?|unds?|unid|unidades?|un|resmas?|rolos?|frascos?"
    r"|estojos?|d[uú]zias?|dzs?|centos?|kits?|fardos?|pe[cç]as?)"
)
_PRECO = r"(?:(?:a|por|de)\s+)?(?:R\$\s*)?\d+,\d{2}(?:\s*(?:reais|cada|a \w+))?"

_NA_FRENTE = re.compile(
    rf"\b(?P<quantidade>{_NUMERO})\s*x?\s*(?:(?P<unidade>{_UNIDADE})\b\.?)?\s*(?:d[eoa]s?\s+)?"
    rf"(?!{_UNIDADE}\b)(?P<produto>[^\W\d_].*)",
    re.IGNORECASE,
)
# "Lápis x 12", "caneta: 3 cx", "pasta - 30 unidades".
_LISTA = re.compile(
    rf"(?P<produto>[^\W\d_].*?)\s*(?:\sx\s|:|=|\s[\-\u2013]\s)\s*(?P<quantidade>{_NUMERO})\s*"
    rf"(?P<unidade>{_UNIDADE})?\s*$",
    re.IGNORECASE,
)
_NO_FIM = re.compile(
    rf"(?P<produto>[^\W\d_].*?)\s*[:=\-\u2013(]*\s*\b(?P<quantidade>{_NUMERO})\s*x?\s*"
    rf"(?P<unidade>{_UNIDADE})?\s*\)?\s*$",
    re.IGNORECASE,
)
# Vírgula entre números é decimal, e ponto seguido de minúscula é abreviação: "pasta susp. marrom".
_SEPARA = re.compile(
    rf"\n|;|,(?!\d)|\.(?=\s+(?-i:[A-ZÀ-Ú])|\s*$)|[!?]|\s\+\s|\s(?:e|mais)\s(?=(?:mais\s)?{_NUMERO})",
    re.IGNORECASE,
)
_ENTREGA = re.compile(
    r"\b(?:(?:at[eé]|pr[ao]|para|entrega[r]?|na|no)\s+(?:o\s+|a\s+)?)*"
    r"(?:(?:depois de\s+)?amanh[aã]|hoje|seg|segunda|ter[cç]a|quarta|quinta|sexta|s[aá]bado"
    r"|dia\s+\d{1,2}(?:/\d{1,2})?|(?<=at[eé] )\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b"
    r"(?:-feira)?(?:,?\s+dia\s+\d{1,2})?(?:\s+que vem|\s+da semana que vem)?",
    re.IGNORECASE,
)
_REPETIR = re.compile(
    r"\b(?:o\s+(?:mesmo\s+)?de\s+sempre|o?\s*mesmo\s+pedido|igual\s+(?:ao?|o)\s+(?:[uú]ltim[oa]|outr[oa])"
    r"|repet\w+\s+o\s+(?:[uú]ltimo\s+)?pedido)",
    re.IGNORECASE,
)


# Números que não são de produto.
_OUTRO_ASSUNTO = re.compile(r"\b(?:ped(?:ido)?\.?|boleto|nota|nf)\s+\w*\s*\d", re.IGNORECASE)


class LeitorSemIA:
    def ler(self, texto: str) -> Resposta:
        entrega = _ENTREGA.search(texto)
        repetir = _REPETIR.search(texto)
        resto = texto
        for achado in (entrega, repetir):
            if achado:
                resto = resto.replace(achado[0], "\n")
        itens = [item for parte in _SEPARA.split(resto) if (item := _item(parte.strip(" -•*\t")))]
        return Resposta(
            lida=MensagemLida(
                itens=itens,
                entrega=entrega[0].strip() if entrega else None,
                observacao=None,
                repetir=repetir[0].strip() if repetir else None,
            ),
            modelo="sem-ia",
            tokens=0,
            duracao_ms=0,
        )


def _item(parte: str) -> ItemLido | None:
    if _OUTRO_ASSUNTO.search(parte):
        return None
    preco = re.search(_PRECO, parte, re.IGNORECASE)
    sem_preco = parte.replace(preco[0], " ").strip() if preco else parte
    achado = _LISTA.search(sem_preco) or _NA_FRENTE.search(sem_preco) or _NO_FIM.search(sem_preco)
    if not achado:
        return None
    escrita = achado["quantidade"].lower()
    return ItemLido(
        trecho=parte,
        descricao=achado["produto"].strip(" .:-"),
        quantidade=_valor(escrita),
        unidade=achado["unidade"],
        preco_citado=preco[0] if preco else None,
    )


_POR_EXTENSO = {
    "meia": 0.5, "meio": 0.5, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "três": 3,
    "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11,
    "doze": 12, "quinze": 15, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50,
    "cem": 100, "cento": 100, "duzentos": 200, "duzentas": 200, "trezentos": 300,
    "trezentas": 300, "quinhentos": 500, "quinhentas": 500,
}  # fmt: skip


def _valor(escrita: str) -> float | None:
    if escrita[0].isdigit():
        return float(escrita.replace(".", ""))
    # "Uns" e "algumas" não dizem quantos.
    return _POR_EXTENSO.get(escrita)
