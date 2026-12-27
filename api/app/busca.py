"""Acha o produto pelo que o cliente escreveu: código, apelido e, por último, nome parecido."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import ARRAY, ColumnElement, Text, and_, case, cast, func, select, true
from sqlalchemy.orm import Session

from app.conferencia import palavras
from app.modelos import (
    AchadoPor,
    ApelidoDoProduto,
    ItemDoPedido,
    Pedido,
    Produto,
    StatusDoPedido,
)

# Quanto duas palavras se parecem, de 0 a 1. "Caneta" e "canetas" dão 0,67; "azul" e "azu", 0,5.
PALAVRA_PARECIDA = 0.45
# "Univ" é o começo de "universitário", mas as duas só têm 0,27 de parecidas.
MENOR_ABREVIACAO = 3
# Na média das palavras. Mais longe que isto do primeiro, não aparece nem como opção.
AINDA_PERTO = 0.25
MAIS_OPCOES = 5
# Um código curto como "A4" se confunde com o tamanho do papel.
MENOR_CODIGO = 4


@dataclass(frozen=True)
class Achado:
    produto: Produto | None = None
    por: AchadoPor | None = None
    opcoes: Sequence[Produto] = field(default_factory=list)


def procurar(
    db: Session, empresa_id: UUID, cliente_id: UUID, trecho: str, procuradas: list[str]
) -> Achado:
    """`procuradas` são as palavras do produto, já limpas (ver app/conferencia.py)."""
    codigos = {parte.strip(".,;:()\"'").upper() for parte in trecho.split()}
    por_codigo = db.scalars(
        select(Produto).where(
            Produto.empresa_id == empresa_id,
            Produto.codigo.in_([codigo for codigo in codigos if len(codigo) >= MENOR_CODIGO]),
            Produto.ativo,
        )
    ).all()
    if len(por_codigo) == 1:
        return Achado(por_codigo[0], AchadoPor.CODIGO)
    if not procuradas:
        return Achado()

    por_apelido = db.scalar(
        select(Produto)
        .join(
            ApelidoDoProduto,
            (ApelidoDoProduto.empresa_id == Produto.empresa_id)
            & (ApelidoDoProduto.produto_id == Produto.id),
        )
        .where(
            Produto.empresa_id == empresa_id,
            ApelidoDoProduto.cliente_id == cliente_id,
            ApelidoDoProduto.texto == " ".join(procuradas),
            Produto.ativo,
        )
    )
    if por_apelido:
        return Achado(por_apelido, AchadoPor.APELIDO)
    return _por_nome(db, empresa_id, cliente_id, procuradas)


def _semelhanca(palavra: ColumnElement[str]) -> ColumnElement[float]:
    """De 0 a 1, entre uma palavra do cliente e a mais próxima no nome do produto."""
    nome = func.unaccent(Produto.nome)
    # Só letras: "10" não é abreviação de "1000". A palavra já vem só com letras e números.
    comeco = and_(
        func.length(palavra) >= MENOR_ABREVIACAO,
        palavra.op("~")("^[a-z]+$"),
        nome.op("~*")(func.concat("\\m", palavra)),
    )
    # "Pta" e "txt" pulam as vogais. Com duas vogais já é uma palavra, e não uma abreviação.
    sem_vogais = and_(
        palavra.op("~")("^[a-z]{2,}$"),
        palavra.op("!~")("[aeiou].*[aeiou]"),
        nome.op("~*")(func.concat("\\m", func.regexp_replace(palavra, "(.)", "\\1\\w*", "g"))),
    )
    return func.greatest(
        func.strict_word_similarity(palavra, nome),
        case((comeco, 0.9), (sem_vogais, 0.6), else_=0.0),
    )


def parecidos(db: Session, empresa_id: UUID, procuradas: list[str]) -> Sequence[Produto]:
    """Para um texto que ninguém separou: os produtos com mais palavras em comum.

    Exige uma palavra comprida quase igual, porque aqui "dia" e "com" não querem dizer nada.
    """
    tabela = func.unnest(cast(procuradas, ARRAY(Text))).table_valued("palavra").render_derived()
    parecida = _semelhanca(tabela.c.palavra)
    comprida = func.max(case((func.length(tabela.c.palavra) >= 4, parecida), else_=0.0))
    return db.scalars(
        select(Produto)
        .join(tabela, true())
        .where(Produto.empresa_id == empresa_id, Produto.ativo)
        .group_by(Produto.empresa_id, Produto.id)
        .having(comprida >= 0.75)
        .order_by(
            func.sum(case((parecida >= PALAVRA_PARECIDA, parecida), else_=0.0)).desc(),
            Produto.nome,
        )
        .limit(MAIS_OPCOES)
    ).all()


def _por_nome(db: Session, empresa_id: UUID, cliente_id: UUID, procuradas: list[str]) -> Achado:
    """Compara palavra por palavra. O nome inteiro não serve: "caneta azul" ficaria igualmente
    longe da azul e da preta, porque o resto do nome é o mesmo."""
    tabela = func.unnest(cast(procuradas, ARRAY(Text))).table_valued("palavra").render_derived()
    parecida = _semelhanca(tabela.c.palavra)
    media, pior = func.avg(parecida), func.min(parecida)
    comprado = (
        select(func.count())
        .select_from(ItemDoPedido)
        .join(
            Pedido,
            (Pedido.empresa_id == ItemDoPedido.empresa_id) & (Pedido.id == ItemDoPedido.pedido_id),
        )
        .where(
            ItemDoPedido.empresa_id == empresa_id,
            ItemDoPedido.produto_id == Produto.id,
            Pedido.cliente_id == cliente_id,
            Pedido.status != StatusDoPedido.CANCELADO,
        )
        .correlate(Produto)
        .scalar_subquery()
    )
    linhas = db.execute(
        select(Produto, media, pior, comprado)
        .select_from(Produto)
        .join(tabela, true())
        .where(Produto.empresa_id == empresa_id, Produto.ativo)
        .group_by(Produto.empresa_id, Produto.id)
        .having(media >= PALAVRA_PARECIDA)
        .order_by(media.desc(), Produto.nome)
        .limit(20)
    ).all()
    if not linhas:
        return Achado()

    # Só serve quem tem todas as palavras e os mesmos números: "papel 90 g" não é o de 75, e
    # "caneta verde" não é a azul, mesmo que o resto seja igual.
    numeros = {parte for parte in procuradas if any(letra.isdigit() for letra in parte)}
    servem = [
        produto
        for produto, _, pior_palavra, _ in linhas
        if pior_palavra >= PALAVRA_PARECIDA and numeros <= set(palavras(produto.nome))
    ]
    if len(servem) == 1:
        return Achado(servem[0], AchadoPor.NOME)
    perto = [linha for linha in linhas if linhas[0][1] - linha[1] <= AINDA_PERTO]
    # Os que o cliente mais compra vêm primeiro, mas nenhum é escolhido por isso.
    perto.sort(key=lambda linha: (-linha[3], -linha[1]))
    return Achado(opcoes=[linha[0] for linha in perto[:MAIS_OPCOES]])
