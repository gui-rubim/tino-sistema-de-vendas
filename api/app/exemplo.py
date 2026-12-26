"""Enche uma empresa com a distribuidora inventada: cadastros e 90 dias de vendas.

Grava tudo de uma vez, porque passar pedido por pedido levaria tempo demais no banco publicado.
As contas são as mesmas das vendas de verdade (app/vendas.py), e os testes conferem o resultado.
"""

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from random import Random
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import exemplo_dados as dados
from app.banco import gravar_em_lote
from app.modelos import (
    Cliente,
    Conta,
    Contador,
    Estoque,
    ItemDoPedido,
    Movimentacao,
    Pedido,
    PrecoDoCliente,
    Produto,
    StatusDoPedido,
    TipoDeMovimentacao,
)
from app.vendas import COM_RESERVA, motivos_para_liberar, somar, vencimento

DIAS = 90
BRASILIA = timezone(timedelta(hours=-3))


@dataclass
class _Venda:
    pedido: Pedido
    cliente: Cliente
    itens: dict[str, int]
    paga_em: datetime | None = None


@dataclass
class _Historia:
    """O que já foi vendido, na ordem em que aconteceu."""

    empresa_id: UUID
    produtos: dict[str, Produto]
    clientes: dict[str, Cliente]
    precos: dict[tuple[str, str], Decimal]
    vendas: list[_Venda] = field(default_factory=list)

    def preco(self, cliente: str, codigo: str) -> Decimal:
        return self.precos.get((cliente, codigo), self.produtos[codigo].preco)

    def usado(self, cliente: Cliente, quando: datetime) -> Decimal:
        return sum(
            (
                venda.pedido.total
                for venda in self.vendas
                if venda.cliente is cliente
                and venda.pedido.aprovado_em
                and (venda.paga_em is None or venda.paga_em > quando)
            ),
            Decimal(0),
        )

    def montar(
        self, nome: str, quando: datetime, itens: dict[str, int], desconto: Decimal
    ) -> _Venda:
        _, total = somar(
            ((quantos, self.preco(nome, codigo)) for codigo, quantos in itens.items()), desconto
        )
        pedido = Pedido(
            empresa_id=self.empresa_id,
            numero=len(self.vendas) + 1,
            cliente_id=self.clientes[nome].id,
            status=StatusDoPedido.RASCUNHO,
            desconto=desconto,
            total=total,
            motivos_da_liberacao=[],
            versao=1,
            criado_em=quando - timedelta(minutes=20),
            aprovado_em=None,
            entregue_em=None,
        )
        return _Venda(pedido, self.clientes[nome], itens)


def _dia_util(dia: date) -> date:
    while dia.weekday() >= 5:
        dia += timedelta(days=1)
    return dia


def _as(dia: date, hora: int, minuto: int = 0) -> datetime:
    return datetime.combine(dia, time(hora, minuto), BRASILIA)


def _quantidade(valor: float, preco: Decimal, por_embalagem: int) -> int:
    """Quem compra muito leva caixa fechada; quem compra pouco leva solto."""
    unidades = max(1, round(valor / float(preco)))
    return unidades - unidades % por_embalagem if unidades >= por_embalagem else unidades


def _vendas_entregues(historia: _Historia, hoje: date, agora: datetime, sorte: Random) -> None:
    compras = []
    for nome, intervalo, gasto, atraso, parou_ha, leva in dados.HABITOS:
        dias_atras = DIAS - sorte.randrange(intervalo)
        # As últimas já aparecem em aberto, então aqui param antes.
        while dias_atras > max(parou_ha, 5):
            dia = _dia_util(hoje - timedelta(days=dias_atras))
            quando = _as(dia, sorte.randint(9, 16), sorte.randrange(60))
            compras.append((quando, nome, gasto, atraso, leva.split()))
            dias_atras -= max(3, intervalo + sorte.randint(-2, 2))

    for quando, nome, gasto, atraso, codigos in sorted(compras):
        escolhidos = sorte.sample(codigos, k=sorte.randint(2, min(4, len(codigos))))
        itens = {
            codigo: _quantidade(
                gasto * sorte.uniform(0.6, 1.4),
                historia.preco(nome, codigo),
                historia.produtos[codigo].unidades_por_embalagem,
            )
            for codigo in escolhidos
        }
        venda = historia.montar(nome, quando, itens, Decimal(sorte.choice([0, 0, 0, 0, 5])))
        cliente, pedido = venda.cliente, venda.pedido
        if motivos_para_liberar(
            historia.usado(cliente, quando),
            cliente.limite_de_credito,
            pedido.total,
            pedido.desconto,
        ):
            continue  # Sem crédito, a compra não aconteceu.

        entregue = _dia_util(quando.date() + timedelta(days=1))
        pedido.status = StatusDoPedido.ENTREGUE
        pedido.versao = 4
        pedido.aprovado_em = quando
        pedido.entregue_em = _as(entregue, sorte.randint(8, 17), sorte.randrange(60))
        paga_em = _dia_util(
            vencimento(entregue, cliente.prazo_em_dias)
            + timedelta(days=sorte.randint(atraso // 2, atraso * 2))
        )
        # Paga no fim do dia, sempre depois da entrega.
        if _as(paga_em, 18) <= agora:
            venda.paga_em = _as(paga_em, 18)
        historia.vendas.append(venda)


def _em_aberto(historia: _Historia, agora: datetime) -> None:
    for nome, horas, etapa, desconto, itens in dados.EM_ABERTO:
        quando = agora - timedelta(hours=horas)
        venda = historia.montar(nome, quando, itens, Decimal(desconto))
        pedido = venda.pedido
        pedido.status = StatusDoPedido(etapa)
        if pedido.status == StatusDoPedido.AGUARDANDO_LIBERACAO:
            pedido.motivos_da_liberacao = motivos_para_liberar(
                historia.usado(venda.cliente, quando),
                venda.cliente.limite_de_credito,
                pedido.total,
                pedido.desconto,
            )
            pedido.versao = 2
        elif pedido.status in COM_RESERVA:
            pedido.versao = 3 if pedido.status == StatusDoPedido.SEPARADO else 2
            pedido.aprovado_em = quando
        historia.vendas.append(venda)


def _ids(db: Session, quantos: int) -> Iterator[UUID]:
    """Os ids que as outras linhas vão citar, pedidos de uma vez."""
    return iter(db.scalars(select(func.uuidv7()).select_from(func.generate_series(1, quantos))))


def _gravar(db: Session, historia: _Historia, inicio: datetime) -> None:
    empresa_id, produtos = historia.empresa_id, historia.produtos
    for venda, id_ in zip(historia.vendas, _ids(db, len(historia.vendas)), strict=True):
        venda.pedido.id = id_
    gravar_em_lote(db, [venda.pedido for venda in historia.vendas])
    db.add(Contador(empresa_id=empresa_id, pedidos=len(historia.vendas)))

    saiu: Counter[str] = Counter()
    reservado: Counter[str] = Counter()
    movimentacoes: list[Movimentacao] = []
    itens: list[ItemDoPedido] = []
    contas: list[Conta] = []
    saldos: list[Estoque] = []

    def anotar(
        tipo: TipoDeMovimentacao,
        codigo: str,
        quando: datetime,
        pedido_id: UUID | None,
        **mudou: int,
    ) -> None:
        movimentacoes.append(
            Movimentacao(
                empresa_id=empresa_id,
                produto_id=produtos[codigo].id,
                tipo=tipo,
                pedido_id=pedido_id,
                criada_em=quando,
                **mudou,
            )
        )

    for venda in historia.vendas:
        pedido = venda.pedido
        for codigo, quantos in venda.itens.items():
            itens.append(
                ItemDoPedido(
                    empresa_id=empresa_id,
                    pedido_id=pedido.id,
                    produto_id=produtos[codigo].id,
                    quantidade=quantos,
                    preco=historia.preco(venda.cliente.nome, codigo),
                )
            )
            if pedido.aprovado_em:
                anotar(
                    TipoDeMovimentacao.RESERVA,
                    codigo,
                    pedido.aprovado_em,
                    pedido.id,
                    fisico=0,
                    reservado=quantos,
                )
                reservado[codigo] += quantos
            if pedido.entregue_em:
                anotar(
                    TipoDeMovimentacao.ENTREGA,
                    codigo,
                    pedido.entregue_em,
                    pedido.id,
                    fisico=-quantos,
                    reservado=-quantos,
                )
                reservado[codigo] -= quantos
                saiu[codigo] += quantos
        if pedido.entregue_em:
            entregue = pedido.entregue_em.astimezone(BRASILIA).date()
            contas.append(
                Conta(
                    empresa_id=empresa_id,
                    pedido_id=pedido.id,
                    cliente_id=venda.cliente.id,
                    valor=pedido.total,
                    vencimento=vencimento(entregue, venda.cliente.prazo_em_dias),
                    paga_em=venda.paga_em,
                    criada_em=pedido.entregue_em,
                )
            )

    # O estoque começou com o que saiu mais o que sobrou.
    for codigo, *_, sobrou in dados.PRODUTOS:
        codigo, sobrou = str(codigo), int(sobrou)
        entrou = saiu[codigo] + sobrou
        anotar(TipoDeMovimentacao.ENTRADA_INICIAL, codigo, inicio, None, fisico=entrou, reservado=0)
        saldos.append(
            Estoque(
                empresa_id=empresa_id,
                produto_id=produtos[codigo].id,
                fisico=sobrou,
                reservado=reservado[codigo],
            )
        )
    # Os ids seguem a ordem de gravação, e as listas usam os ids.
    movimentacoes.sort(key=lambda movimentacao: movimentacao.criada_em)
    for linhas in (itens, contas, saldos, movimentacoes):
        gravar_em_lote(db, linhas)


def encher(db: Session, empresa_id: UUID, agora: datetime | None = None) -> None:
    """Põe os dados em uma empresa vazia. A transação já precisa ter informado a empresa."""
    agora = (agora or db.execute(select(func.now())).scalar_one()).astimezone(BRASILIA)
    hoje = agora.date()
    inicio = _as(hoje - timedelta(days=DIAS + 5), 8)

    produtos = {
        codigo: Produto(
            empresa_id=empresa_id,
            codigo=codigo,
            nome=nome,
            unidade=unidade,
            embalagem=embalagem,
            unidades_por_embalagem=por_embalagem,
            preco=Decimal(preco),
            custo=Decimal(custo),
            estoque_de_seguranca=seguranca,
            criado_em=inicio,
        )
        for codigo, nome, unidade, embalagem, por_embalagem, preco, custo, seguranca, _ in (
            dados.PRODUTOS
        )
    }
    clientes = {
        nome: Cliente(
            empresa_id=empresa_id,
            nome=nome,
            contato=contato,
            limite_de_credito=Decimal(limite),
            prazo_em_dias=prazo,
            observacao=observacao,
            criado_em=inicio,
        )
        for nome, contato, limite, prazo, observacao in dados.CLIENTES
    }
    ids = _ids(db, len(produtos) + len(clientes))
    for produto in produtos.values():
        produto.id = next(ids)
    for cliente in clientes.values():
        cliente.id = next(ids)
    gravar_em_lote(db, list(produtos.values()))
    gravar_em_lote(db, list(clientes.values()))
    precos = {(cliente, codigo): Decimal(preco) for cliente, codigo, preco in dados.PRECOS}
    gravar_em_lote(
        db,
        [
            PrecoDoCliente(
                empresa_id=empresa_id,
                cliente_id=clientes[cliente].id,
                produto_id=produtos[codigo].id,
                preco=preco,
            )
            for (cliente, codigo), preco in precos.items()
        ],
    )

    historia = _Historia(empresa_id, produtos, clientes, precos)
    # Sempre a mesma semente: toda cópia conta a mesma história, só muda o dia de hoje.
    _vendas_entregues(historia, hoje, agora, Random(2026))  # noqa: S311 (não é segredo)
    _em_aberto(historia, agora)
    _gravar(db, historia, inicio)
