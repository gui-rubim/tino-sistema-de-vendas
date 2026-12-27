"""Compara o que o leitor entendeu com o pedido certo e dá um resultado para cada item.

O pior resultado é o erro silencioso: o item veio errado e o sistema não avisou. Uma pergunta a mais
custa um clique. Um erro silencioso só aparece quando a caixa errada chega no cliente.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from app.conferencia import Duvida
from app.embalagem import Medida, em_unidades
from avaliacao.gabarito import POR_CODIGO, Certo


class Resultado(StrEnum):
    CERTO = "certo"
    PERGUNTOU = "perguntou quando devia"
    A_TOA = "perguntou à toa"
    SILENCIOSO = "erro silencioso"


@dataclass(frozen=True)
class Lido:
    """Um item como o sistema mostraria para a pessoa conferir."""

    trecho: str
    produto: str | None = None
    quantidade: int | None = None
    medida: Medida | None = None
    duvidas: frozenset[Duvida] = field(default_factory=frozenset)
    opcoes: frozenset[str] = field(default_factory=frozenset)

    @property
    def unidades(self) -> int | None:
        if not (self.produto and self.quantidade and self.medida):
            return None
        por_embalagem = POR_CODIGO[self.produto].por_embalagem
        return em_unidades(self.quantidade, self.medida, por_embalagem)


@dataclass(frozen=True)
class Nota:
    resultado: Resultado
    certo: Certo | None
    lido: Lido | None
    motivo: str = ""


def comparar(certos: Sequence[Certo], lidos: Sequence[Lido]) -> list[Nota]:
    notas = []
    sobraram = _somar(lidos)

    # "O de sempre" traz vários itens de uma vez, todos para confirmar.
    for certo in certos:
        if certo.sempre:
            repetidos = [lido for lido in sobraram if Duvida.CONFIRMAR in lido.duvidas]
            sobraram = [lido for lido in sobraram if lido not in repetidos]
            if repetidos:
                notas.append(Nota(Resultado.PERGUNTOU, certo, repetidos[0]))
            else:
                notas.append(Nota(Resultado.SILENCIOSO, certo, None, "não repetiu o pedido"))

    normais = [certo for certo in certos if not certo.sempre]
    pares = _formar_pares(normais, sobraram)
    for i, certo in enumerate(normais):
        if i in pares:
            notas.append(_julgar(certo, sobraram[pares[i]]))
        else:
            notas.append(Nota(Resultado.SILENCIOSO, certo, None, "o item sumiu"))
    for j, lido in enumerate(sobraram):
        if j not in pares.values():
            resultado = Resultado.A_TOA if lido.duvidas else Resultado.SILENCIOSO
            notas.append(Nota(resultado, None, lido, "o cliente não pediu isto"))
    return notas


def _somar(lidos: Sequence[Lido]) -> list[Lido]:
    """O mesmo produto em dois itens sem dúvida vira um só no pedido, somado."""
    somados: list[Lido] = []
    for lido in lidos:
        for i, outro in enumerate(somados):
            if not (lido.duvidas or outro.duvidas) and outro.produto == lido.produto:
                somados[i] = Lido(
                    f"{outro.trecho} + {lido.trecho}",
                    lido.produto,
                    (outro.unidades or 0) + (lido.unidades or 0),
                    Medida.UNIDADE,
                )
                break
        else:
            somados.append(lido)
    return somados


def _formar_pares(certos: Sequence[Certo], lidos: Sequence[Lido]) -> dict[int, int]:
    """Liga cada item certo ao lido que fala dele, começando pelos pares mais parecidos."""

    def semelhanca(i: int, j: int) -> float:
        certo, lido = certos[i], lidos[j]
        pontos = 0.0
        if certo.produto and lido.produto == certo.produto.codigo:
            pontos = 100
        elif certo.produto and certo.produto.codigo in lido.opcoes:
            pontos = 60
        elif not certo.produto and not lido.produto:
            pontos = 50
        if certo.quantidade == lido.quantidade:
            pontos += 5
        # No empate, os dois seguem a ordem da mensagem.
        return pontos - abs(i - j) / 100

    todos = sorted(
        ((i, j) for i in range(len(certos)) for j in range(len(lidos))),
        key=lambda par: -semelhanca(*par),
    )
    pares: dict[int, int] = {}
    for i, j in todos:
        if i not in pares and j not in pares.values():
            pares[i] = j
    return pares


def _julgar(certo: Certo, lido: Lido) -> Nota:
    if errado := _preencheu_errado(certo, lido):
        return Nota(Resultado.SILENCIOSO, certo, lido, errado)
    if certo.perguntas:
        return Nota(Resultado.PERGUNTOU, certo, lido)
    if lido.duvidas:
        return Nota(Resultado.A_TOA, certo, lido, ", ".join(sorted(lido.duvidas)))
    return Nota(Resultado.CERTO, certo, lido)


def _preencheu_errado(certo: Certo, lido: Lido) -> str | None:
    """O que está errado e sem aviso. Um campo em dúvida não conta: a pessoa vai olhar para ele."""
    faltou = certo.perguntas - lido.duvidas
    if Duvida.PRODUTO in lido.duvidas:
        # A medida depende do produto, e o sistema só pergunta depois de saber qual é.
        faltou -= {Duvida.MEDIDA}
    if faltou:
        return f"não perguntou: {', '.join(sorted(faltou))}"
    if certo.produto and lido.produto and lido.produto != certo.produto.codigo:
        return "produto errado"
    if {Duvida.QUANTIDADE, Duvida.MEDIDA} & (lido.duvidas | certo.perguntas):
        return None
    if certo.produto and lido.quantidade and lido.medida:
        lidas = em_unidades(lido.quantidade, lido.medida, certo.produto.por_embalagem)
        return None if lidas == certo.unidades else "quantidade errada"
    if lido.quantidade != certo.quantidade:
        return "quantidade errada"
    return None
