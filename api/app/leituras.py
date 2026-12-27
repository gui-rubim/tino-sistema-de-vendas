"""Da mensagem à lista de itens: pede a leitura e transforma a resposta em itens conferidos."""

import hashlib
import json
import re
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import cota
from app.acesso import TRAVA
from app.busca import MAIS_OPCOES, Achado, parecidos, procurar
from app.conferencia import (
    Duvida,
    conferir_medida,
    conferir_quantidade,
    e_o_mesmo,
    em_inteiros,
    emendar,
    fala_de_antes,
    nao_lidas,
    palavras,
    para_procurar,
    preco,
    quantas_vezes,
    quantidades,
    serve_de_apelido,
    so_o_jeito,
    tirar_medida,
)
from app.config import Config
from app.embalagem import Medida
from app.ia import VERSAO_DO_PROMPT, ItemLido, MensagemLida, Resposta
from app.modelos import (
    AchadoPor,
    ItemDaMensagem,
    ItemDoPedido,
    Leitura,
    Mensagem,
    NaFila,
    Pedido,
    Produto,
    StatusDaLeitura,
    StatusDoPedido,
    UsoDaIA,
)
from app.mudancas import mudancas
from app.prazos import data_pedida

BRASILIA = ZoneInfo("America/Sao_Paulo")
# As respostas da IA para os exemplos, salvas por app/gravar_leituras.py. Só a leitura é gravada:
# produto, preço e estoque são conferidos na hora, como em qualquer mensagem.
GRAVADAS: dict[str, dict[str, Any]] = json.loads(
    (Path(__file__).parent / "exemplos" / "leituras.json").read_text()
)


def hash_do_texto(texto: str) -> bytes:
    """Igual para a mesma mensagem com outra pontuação, maiúscula ou espaço."""
    return hashlib.sha256(" ".join(palavras(texto)).encode()).digest()


def pedir_leitura(
    db: Session, config: Config, mensagem: Mensagem, visitante: bytes | None, *, ligada: bool
) -> Leitura:
    """Põe na fila. Sem IA ou sem cota, o exemplo usa a leitura gravada e o resto dá `SemCota`."""
    leitura = Leitura(
        empresa_id=mensagem.empresa_id, mensagem_id=mensagem.id, status=StatusDaLeitura.NA_FILA
    )
    try:
        if not ligada:
            raise cota.SemCota
        tokens = cota.estimar_tokens(mensagem.texto)
        uso_id = cota.reservar(db, config, UsoDaIA.LEITOR, tokens, visitante)
    except cota.SemCota:
        if mensagem.exemplo not in GRAVADAS:
            raise
        db.add(leitura)
        db.flush()
        usar_gravada(db, mensagem, leitura)
        return leitura
    db.add(leitura)
    db.flush()
    db.add(NaFila(empresa_id=leitura.empresa_id, leitura_id=leitura.id, uso_id=uso_id))
    return leitura


def usar_gravada(db: Session, mensagem: Mensagem, leitura: Leitura) -> None:
    gravada = GRAVADAS[mensagem.exemplo or ""]
    leitura.gravada = True
    leitura.modelo = gravada["modelo"]
    leitura.versao_do_prompt = gravada["versao_do_prompt"]
    _aplicar(db, mensagem, leitura, MensagemLida.model_validate(gravada["lida"]))


def concluir(db: Session, leitura: Leitura, resposta: Resposta) -> None:
    leitura.modelo = resposta.modelo
    leitura.versao_do_prompt = VERSAO_DO_PROMPT
    leitura.tokens = resposta.tokens
    leitura.duracao_ms = resposta.duracao_ms
    _aplicar(db, travar_mensagem(db, leitura), leitura, resposta.lida)


def falhar(db: Session, leitura: Leitura, motivo: str) -> None:
    mensagem = travar_mensagem(db, leitura)
    if mensagem.exemplo in GRAVADAS:
        usar_gravada(db, mensagem, leitura)
        return
    leitura.status = StatusDaLeitura.FALHOU
    leitura.erro = motivo
    leitura.terminada_em = db.execute(select(func.now())).scalar_one()


def travar_mensagem(db: Session, leitura: Leitura) -> Mensagem:
    """Enquanto os itens são trocados, ninguém responde dúvida nem cria o pedido."""
    return db.get_one(Mensagem, (leitura.empresa_id, leitura.mensagem_id), with_for_update=TRAVA)


def _aplicar(db: Session, mensagem: Mensagem, leitura: Leitura, lida: MensagemLida) -> None:
    """Confere tudo contra a mensagem e grava os itens."""
    texto = mensagem.texto
    descartados: list[str] = []

    def copiado(trecho: str | None) -> str | None:
        """A IA só pode devolver o que está escrito. O que não está é descartado e anotado."""
        if not trecho or not trecho.strip():
            return None
        if quantas_vezes(trecho, texto):
            return trecho.strip()
        descartados.append(trecho)
        return None

    lidos_pela_ia, repetir = _separar_repeticao(lida, texto)
    itens: list[ItemDaMensagem] = []
    vistos: Counter[tuple[str, ...]] = Counter()
    # O item logo antes, para "mais 20 da mesma". Vazio se a IA inventou o anterior.
    anterior: ItemDaMensagem | None = None
    for item in lidos_pela_ia:
        trecho = copiado(item.trecho)
        if trecho is None:
            anterior = None
            continue
        # O mesmo trecho e o mesmo produto de novo: a IA repetiu, e o cliente não pediu dobrado.
        igual = (*palavras(trecho), "|", *palavras(item.descricao))
        vistos[igual] += 1
        if vistos[igual] > quantas_vezes(trecho, texto):
            descartados.append(trecho)
        else:
            anterior = _conferir(db, mensagem, item, trecho, anterior)
            itens.append(anterior)
    _marcar_mudancas(db, mensagem, itens)
    repetir, entrega, observacao = map(copiado, (repetir, lida.entrega, lida.observacao))
    if repetir:
        itens += _do_pedido_anterior(db, mensagem, repetir)
    if lida.itens or repetir:
        lidos = [item.trecho for item in itens]
        lidos += [trecho for trecho in (repetir, entrega, observacao) if trecho]
        itens += _o_que_a_ia_pulou(db, mensagem, lidos)

    for novo in _trocar_itens(db, mensagem, itens):
        db.add(novo)
        # Um por vez, para os ids seguirem a ordem da mensagem.
        db.flush()

    leitura.resultado = lida.model_dump(mode="json")
    leitura.entrega_pedida = entrega
    leitura.entrega = data_pedida(entrega, _dia(mensagem)) if entrega else None
    leitura.observacao = observacao
    leitura.descartados = descartados
    leitura.status = StatusDaLeitura.PRONTA
    leitura.terminada_em = db.execute(select(func.now())).scalar_one()


def _separar_repeticao(lida: MensagemLida, texto: str) -> tuple[list[ItemLido], str | None]:
    """A IA às vezes chama de "o de sempre" o que só descreve o item ou o jeito de pagar."""
    parte = lida.repetir
    if not parte or not lida.itens:
        return lida.itens, parte
    if so_o_jeito(parte, texto):
        return lida.itens, None
    if not fala_de_antes(parte):
        for i, item in enumerate(lida.itens):
            # "Dez resmas do A4 comum, o de setenta e cinco": é o mesmo item.
            if trecho := emendar(item.trecho, parte, texto):
                descricao = f"{item.descricao} {parte}"
                inteiro = item.model_copy(update={"trecho": trecho, "descricao": descricao})
                return [*lida.itens[:i], inteiro, *lida.itens[i + 1 :]], None
    return lida.itens, parte


def _marcar_mudancas(db: Session, mensagem: Mensagem, itens: list[ItemDaMensagem]) -> None:
    """O que o cliente pediu e depois tirou ou trocou fica no lugar, mas vira pergunta."""
    lidos = [(item.trecho, item.procurado) for item in itens]
    for i, mudanca in mudancas(mensagem.texto, lidos).items():
        item = itens[i]
        duvidas = {*item.duvidas, Duvida.MUDOU}
        if mudanca.quantidade:
            duvidas.add(Duvida.QUANTIDADE)
        # "Em vez da preta manda azul": o produto certo pode ser outro, então ninguém escolhe.
        novas = list(mudanca.novas)
        if item.produto_id and novas and parecidos(db, mensagem.empresa_id, novas):
            outros = parecidos(db, mensagem.empresa_id, [*item.procurado.split(), *novas])
            opcoes = [item.produto_id, *(produto.id for produto in outros)]
            item.opcoes = list(dict.fromkeys(opcoes))[:MAIS_OPCOES]
            item.produto_id = item.achado_por = None
            duvidas.add(Duvida.PRODUTO)
        item.duvidas = sorted(duvidas)


def _trocar_itens(
    db: Session, mensagem: Mensagem, novos: list[ItemDaMensagem]
) -> list[ItemDaMensagem]:
    """Apaga a leitura anterior, menos o que uma pessoa respondeu, e diz o que falta gravar.

    A IA pode cortar o trecho ou descrever o produto de outro jeito na segunda vez. Cada item
    respondido tira só um dos novos: o mais parecido entre os que falam do mesmo lugar.
    """
    db.execute(
        delete(ItemDaMensagem).where(
            ItemDaMensagem.empresa_id == mensagem.empresa_id,
            ItemDaMensagem.mensagem_id == mensagem.id,
            ItemDaMensagem.respondido_por.is_(None),
        )
    )
    respondidos = db.scalars(
        select(ItemDaMensagem).where(
            ItemDaMensagem.empresa_id == mensagem.empresa_id,
            ItemDaMensagem.mensagem_id == mensagem.id,
        )
    ).all()

    def mesmo_lugar(um: str, outro: str) -> bool:
        return bool(quantas_vezes(um, outro) or quantas_vezes(outro, um))

    faltam = list(novos)
    for feito in respondidos:
        ditas = set(feito.procurado.split())
        # "O de sempre" traz vários itens do mesmo lugar, e cada um é de um produto.
        candidatos = [
            novo
            for novo in faltam
            if mesmo_lugar(novo.trecho, feito.trecho)
            and (novo.procurado or novo.produto_id == feito.produto_id)
        ]
        if candidatos:
            faltam.remove(max(candidatos, key=lambda novo: len(ditas & {*novo.procurado.split()})))
    return faltam


def _dia(mensagem: Mensagem) -> date:
    return mensagem.recebida_em.astimezone(BRASILIA).date()


def _o_que_a_ia_pulou(db: Session, mensagem: Mensagem, lidos: list[str]) -> list[ItemDaMensagem]:
    """Item que some é o pior erro, porque ninguém fica sabendo.

    Uma parte com quantidade e com nome de produto, que nenhum trecho cobre, vira pergunta.
    """
    itens = []
    for parte, sobrou in nao_lidas(mensagem.texto, lidos):
        procuradas = para_procurar(sobrou, sobrou)
        opcoes = parecidos(db, mensagem.empresa_id, procuradas) if procuradas else []
        if opcoes:
            itens.append(
                ItemDaMensagem(
                    empresa_id=mensagem.empresa_id,
                    mensagem_id=mensagem.id,
                    trecho=parte,
                    # Vazio: a frase inteira não serve de apelido.
                    procurado="",
                    opcoes=[produto.id for produto in opcoes],
                    duvidas=[Duvida.PRODUTO, Duvida.QUANTIDADE],
                )
            )
    return itens


def _do_anterior(
    db: Session, mensagem: Mensagem, trecho: str, anterior: ItemDaMensagem | None
) -> Achado:
    """ "1 caixa de caneta azul e mais 20 da mesma": o produto, ou a dúvida, do item anterior."""
    if anterior is None:
        return Achado()
    # Se há outra quantidade no meio, "a mesma" pode ser de um item que a IA pulou.
    juntos = re.search(
        rf"{re.escape(anterior.trecho)}(.*?){re.escape(trecho)}", mensagem.texto, re.DOTALL
    )
    if not juntos or quantidades(juntos[1]):
        return Achado()
    if anterior.produto_id:
        produto = db.get_one(Produto, (mensagem.empresa_id, anterior.produto_id))
        return Achado(produto, anterior.achado_por)
    return Achado(
        opcoes=[db.get_one(Produto, (mensagem.empresa_id, id_)) for id_ in anterior.opcoes]
    )


def _conferir(
    db: Session,
    mensagem: Mensagem,
    item: ItemLido,
    trecho: str,
    anterior: ItemDaMensagem | None,
) -> ItemDaMensagem:
    descricao, unidade = tirar_medida(item.descricao, item.unidade)
    procuradas = para_procurar(descricao, trecho)
    if e_o_mesmo(procuradas):
        achado = _do_anterior(db, mensagem, trecho, anterior)
    else:
        achado = procurar(db, mensagem.empresa_id, mensagem.cliente_id, trecho, procuradas)
    sem_codigo = trecho
    if achado.produto and achado.por == AchadoPor.CODIGO:
        # "2 12AB": o 12 é do código, e não outra quantidade.
        sem_codigo = re.sub(re.escape(achado.produto.codigo), " ", trecho, flags=re.IGNORECASE)
    lida = conferir_quantidade(
        sem_codigo,
        descricao,
        None if item.quantidade is None else Decimal(str(item.quantidade)),
        unidade,
        item.preco_citado,
    )
    duvidas = [] if achado.produto else [Duvida.PRODUTO]

    # Sem produto certo, a medida só é preenchida se for a mesma em todas as opções.
    possiveis = [achado.produto] if achado.produto else achado.opcoes
    medidas = {medida_do_produto(trecho, descricao, lida.unidade, produto) for produto in possiveis}
    medida = medidas.pop() if len(medidas) == 1 else None
    quantidade = None
    if lida.valor is not None:
        por_embalagem = {produto.unidades_por_embalagem for produto in possiveis}
        inteiros = em_inteiros(
            lida.valor,
            medida or Medida.UNIDADE,
            por_embalagem.pop() if len(por_embalagem) == 1 else 1,
        )
        if inteiros:
            quantidade = inteiros[0]
            medida = medida and inteiros[1]
    if not lida.certa or quantidade is None:
        duvidas.append(Duvida.QUANTIDADE)
    if medida is None and achado.produto:
        duvidas.append(Duvida.MEDIDA)
    return ItemDaMensagem(
        empresa_id=mensagem.empresa_id,
        mensagem_id=mensagem.id,
        trecho=trecho,
        procurado=" ".join(procuradas) if serve_de_apelido(procuradas) else "",
        unidade=lida.unidade,
        preco_citado=preco(item.preco_citado) if _citou(item.preco_citado, trecho) else None,
        produto_id=achado.produto.id if achado.produto else None,
        achado_por=achado.por,
        quantidade=quantidade,
        medida=medida,
        opcoes=[produto.id for produto in achado.opcoes],
        duvidas=duvidas,
    )


def _citou(preco_citado: str | None, trecho: str) -> bool:
    return bool(preco_citado and quantas_vezes(preco_citado, trecho))


def medida_do_produto(
    trecho: str, descricao: str, unidade: str | None, produto: Produto
) -> Medida | None:
    return conferir_medida(
        trecho, descricao, unidade, produto.unidade, produto.embalagem, produto.nome
    )


def _do_pedido_anterior(db: Session, mensagem: Mensagem, trecho: str) -> list[ItemDaMensagem]:
    """ "O de sempre" sugere o último pedido do cliente. Cada item espera alguém confirmar."""

    def item(**mais: Any) -> ItemDaMensagem:
        return ItemDaMensagem(
            empresa_id=mensagem.empresa_id,
            mensagem_id=mensagem.id,
            trecho=trecho,
            procurado="",
            **mais,
        )

    ultimo = (
        select(Pedido.id)
        .where(
            Pedido.empresa_id == mensagem.empresa_id,
            Pedido.cliente_id == mensagem.cliente_id,
            Pedido.status.not_in((StatusDoPedido.CANCELADO, StatusDoPedido.RASCUNHO)),
        )
        .order_by(Pedido.numero.desc())
        .limit(1)
        .scalar_subquery()
    )
    linhas = db.execute(
        select(ItemDoPedido.produto_id, ItemDoPedido.quantidade)
        .join(
            Produto,
            (Produto.empresa_id == ItemDoPedido.empresa_id)
            & (Produto.id == ItemDoPedido.produto_id),
        )
        .where(
            ItemDoPedido.empresa_id == mensagem.empresa_id,
            ItemDoPedido.pedido_id == ultimo,
            Produto.ativo,
        )
        .order_by(Produto.nome)
    ).all()
    if not linhas:
        return [item(duvidas=[Duvida.PRODUTO, Duvida.QUANTIDADE])]
    return [
        item(
            produto_id=produto_id,
            achado_por=AchadoPor.PEDIDO_ANTERIOR,
            quantidade=quantidade,
            medida=Medida.UNIDADE,
            duvidas=[Duvida.CONFIRMAR],
        )
        for produto_id, quantidade in linhas
    ]


def leitura_atual(db: Session, empresa_id: UUID, mensagem_id: UUID) -> Leitura:
    return db.scalars(
        select(Leitura)
        .where(Leitura.empresa_id == empresa_id, Leitura.mensagem_id == mensagem_id)
        .order_by(Leitura.id.desc())
        .limit(1)
    ).one()
