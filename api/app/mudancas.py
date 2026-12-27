"""Acha o que o cliente pediu e depois, na mesma mensagem, tirou, trocou ou corrigiu.

A IA lê "1 caixa de pasta" no começo e nem sempre liga ao "pode tirar" do fim. O código também não
decide: marca o item, e a pessoa responde olhando a mensagem. Sem banco e sem IA.

São três pistas, e todas só olham para o que foi pedido antes:
- o cliente volta a falar de um produto que já pediu, com qualquer verbo;
- ele usa uma palavra de mudança sem dizer o produto: "pode tirar", "cancela tudo", "aliás, 5";
- ele dá outra quantidade sem dizer de quê: "opa, 10 resmas, caixa não".
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.conferencia import (
    OUTRO_ASSUNTO,
    nao_lidas,
    palavras,
    para_comparar,
    quantidades,
    serve_de_apelido,
    singular,
)

# Quantas palavras olhar de cada lado de "em vez de" e "pode tirar".
PERTO = 8

_TIRAR = re.compile(
    r"\b(?:(?:tira|tirar|tire|tirem|remove|remover|remova)"
    r"(?! (?:(?:uma|umas|a|as) )?(?:duvida|foto))"
    r"|cancel\w+|(?<!nao )(?:esquece|esquecer|esqueca)|desconsider\w+|desist\w+"
    r"|nao (?:quero|precisa|preciso|vou querer|vou precisar|vamos querer|vamos precisar)"
    r" (?:mais|(?:de )?nada)"
    r"|deixa (?:pra la|sem))\b"
)
_TROCAR = re.compile(
    r"\b(?:em vez d\w+|ao inves d\w+|no lugar d\w+(?! sempre| costume)"
    r"|na verdade|corrig\w+|correcao|errei|quis dizer|minto)\b"
)
# Sozinhas, são conversa: "aliás, quando chega o papel?". Com um número, não: "aliás, 5 caixas".
_TALVEZ_TROCAR = re.compile(
    r"\b(?:troca|trocar|troque|muda|mudar|mude|alias|pera|perai|espera|aumenta\w*|diminui\w*"
    r"|reduz\w*)\b"
)
_TUDO = {"tudo", "nada", "todos", "todas", "pedido"}
# Estão no nome do "mouse sem fio", mas "sem pressa" não fala dele.
_LIGACAO = {"com", "sem"}


@dataclass
class Mudanca:
    # Se há um número por perto, que pode ser a quantidade nova.
    quantidade: bool = False
    # O que o cliente disse ao trocar e que não é do item: "azul", em "em vez da preta manda azul".
    novas: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Item:
    comeco: int
    fim: int
    palavras: frozenset[str]


def mudancas(texto: str, itens: Sequence[tuple[str, str]]) -> dict[int, Mudanca]:
    """Em quais itens o cliente mexeu depois de pedir. Cada item é o trecho e o que se procurou."""
    # O que a IA pulou já vira pergunta. Se a mudança fala dele, não é de nenhum dos outros.
    pulados = [
        (parte, " ".join(para_comparar(sobrou.split())))
        for parte, sobrou in nao_lidas(texto, [trecho for trecho, _ in itens])
    ]
    todas = palavras(texto)
    pedidos: dict[int, _Item] = {}
    cobertas: set[int] = set()
    for i, (trecho, procurado) in enumerate([*itens, *pulados]):
        if lugar := _onde(trecho, todas, cobertas):
            pedidos[i] = _Item(*lugar, frozenset(procurado.split()))
            if i < len(itens):
                cobertas.update(range(*lugar))
    achadas = _so_quantidade(itens, pedidos)
    for inicio, escritas in _frases(texto):
        # Um pulado desta mesma frase é a própria mudança: "tira 2 caixas de lápis".
        antes = {i: p for i, p in pedidos.items() if i < len(itens) or p.fim <= inicio}
        for i in _de_novo(inicio, escritas, antes, cobertas):
            sobrou = [p for n, p in enumerate(escritas, inicio) if n not in cobertas]
            achadas.setdefault(i, Mudanca()).quantidade |= _tem_numero(sobrou)
        _por_sinal(inicio, escritas, antes, achadas)
    return {i: mudanca for i, mudanca in achadas.items() if i < len(itens)}


def _tem_numero(escritas: list[str]) -> bool:
    """ "Um rapaz" e "uma semana" não são quantidade."""
    return bool(quantidades(" ".join(p for p in escritas if p not in ("um", "uma"))))


def _so_quantidade(
    itens: Sequence[tuple[str, str]], pedidos: dict[int, _Item]
) -> dict[int, Mudanca]:
    """Item sem produto nenhum: corrige o de mesma quantidade ou, se não houver, o de antes."""
    achadas = {}
    for i, (trecho, procurado) in enumerate(itens):
        if i not in pedidos or para_comparar(procurado.split()):
            continue
        # "Mais 20 da mesma" soma. Não corrige o que veio antes.
        if not serve_de_apelido(map(singular, palavras(trecho))):
            continue
        antes = [j for j, p in pedidos.items() if j < len(itens) and p.fim <= pedidos[i].comeco]
        iguais = [j for j in antes if quantidades(itens[j][0]) & quantidades(trecho)]
        for j in iguais or antes[-1:]:
            achadas[j] = Mudanca(quantidade=True)
    return achadas


def _frases(texto: str) -> Iterator[tuple[int, list[str]]]:
    """Cada frase, com o lugar da primeira palavra dela na mensagem."""
    inicio = 0
    for frase in re.split(r"[\n;!?]|\.(?=\s|$)", texto):
        escritas = palavras(frase)
        yield inicio, escritas
        inicio += len(escritas)


def _de_novo(
    inicio: int, escritas: list[str], pedidos: dict[int, _Item], cobertas: set[int]
) -> set[int]:
    """Os itens que o cliente citou de novo, fora do trecho de qualquer pedido."""
    citados: set[int] = set()
    parte: list[str] = []
    for n, palavra in enumerate([*escritas, ""], inicio):
        if palavra and n not in cobertas:
            # Número sozinho não cita nada: "Rua das Flores, 40" não é a cola de 40 g.
            parte.append("" if palavra.isdigit() else palavra)
            continue
        if parte:
            citados |= _citados(
                parte, {i: p for i, p in pedidos.items() if p.fim <= n - len(parte)}
            )
        parte = []
    return citados


def _por_sinal(
    inicio: int, escritas: list[str], pedidos: dict[int, _Item], achadas: dict[int, Mudanca]
) -> None:
    junta = " ".join(escritas)
    for sinal in (_TIRAR, _TROCAR, _TALVEZ_TROCAR):
        for achado in sinal.finditer(junta):
            comeco = junta[: achado.start()].count(" ")
            fim = comeco + achado[0].count(" ") + 1
            depois, antes = escritas[fim : fim + PERTO], escritas[max(0, comeco - PERTO) : comeco]
            anteriores = {
                i: item
                for i, item in pedidos.items()
                if item.comeco < inicio + comeco
                # "10 pacotes, aliás, 6" lido junto: a quantidade já é conferida.
                and (sinal is _TIRAR or item.fim <= inicio + comeco)
            }
            tem_numero = _tem_numero(depois)
            mexidos = _citados(depois, anteriores) or _citados(antes, anteriores)
            if not mexidos and anteriores:
                de_outra_coisa = bool(OUTRO_ASSUNTO.search(junta))
                if sinal is _TIRAR and (
                    not de_outra_coisa or _TUDO & {*achado[0].split(), *depois}
                ):
                    # "Pode tirar" sem dizer o quê: na dúvida, pergunta de todos.
                    mexidos = set(anteriores)
                elif tem_numero or (sinal is _TROCAR and not de_outra_coisa):
                    mexidos = {max(anteriores, key=lambda i: anteriores[i].comeco)}
            for i in mexidos:
                mudanca = achadas.setdefault(i, Mudanca())
                mudanca.quantidade |= tem_numero
                if sinal is not _TIRAR:
                    ditas = [p for p in para_comparar(depois) if not p.isdigit()]
                    mudanca.novas += tuple(p for p in ditas if p not in anteriores[i].palavras)


def _onde(trecho: str, todas: list[str], cobertas: set[int]) -> tuple[int, int] | None:
    """Em que palavras da mensagem o trecho começa e termina.

    "2 borrachas, 2 borrachas" são dois pedidos: o segundo fica com o lugar que sobrou.
    """
    procuradas = palavras(trecho)
    lugares = [
        (i, i + len(procuradas))
        for i in range(len(todas) - len(procuradas) + 1)
        if procuradas and todas[i : i + len(procuradas)] == procuradas
    ]
    livres = [lugar for lugar in lugares if cobertas.isdisjoint(range(*lugar))]
    return next(iter(livres or lugares), None)


def _citados(perto: list[str], itens: dict[int, _Item]) -> set[int]:
    """Os itens com alguma palavra em comum.

    "Tira a caneta preta" fala da preta: a azul só tem "caneta" em comum, e a preta tem as duas.
    """
    escritas = para_comparar(perto)
    comuns = {
        i: {p for p in item.palavras - _LIGACAO if any(_mesma(p, escrita) for escrita in escritas)}
        for i, item in itens.items()
    }
    return {
        i
        for i, comum in comuns.items()
        if comum and not any(comum < outra for outra in comuns.values())
    }


def _mesma(palavra: str, escrita: str) -> bool:
    """Mais exigente que a busca de produto: "escola" não é "cola", e "precisa" não é "preta"."""
    if palavra == escrita:
        return True
    curta, longa = sorted((palavra, escrita), key=len)
    if len(curta) < 4 or curta[0] != longa[0] or not (palavra + escrita).isalpha():
        return False
    return longa.startswith(curta) or SequenceMatcher(None, palavra, escrita).ratio() >= 0.8
