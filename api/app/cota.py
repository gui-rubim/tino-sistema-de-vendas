"""A cota da IA, que é da conta inteira e não de cada visitante.

Tem duas etapas. Quando a mensagem chega, reserva um lugar no dia: quem fica de fora sabe na hora.
Quando a vez dela chega na fila, confere o último minuto e libera a chamada.
"""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.orm import Session

from app.config import Config
from app.modelos import ChamadaDaIA, UsoDaIA

UM_POR_VEZ = 7302  # Um número qualquer, que só a cota usa.
DIA = timedelta(days=1)
MINUTO = timedelta(minutes=1)


class SemCota(Exception):
    def __init__(self, do_visitante: bool = False) -> None:
        super().__init__()
        self.do_visitante = do_visitante


def estimar_tokens(texto: str) -> int:
    """Um pouco acima do medido: 1.240 tokens para 170 letras e 3.540 para 40 itens."""
    return min(900 + 3 * len(texto), 6_500)


def _somar(db: Session, *filtros: ColumnElement[bool]) -> tuple[int, int]:
    pedidos, tokens = db.execute(
        select(func.count(), func.coalesce(func.sum(ChamadaDaIA.tokens), 0)).where(*filtros)
    ).one()
    return pedidos, tokens


def _travar(db: Session) -> None:
    # Sem isto, duas mensagens juntas veriam a mesma vaga.
    db.execute(select(func.pg_advisory_xact_lock(UM_POR_VEZ)))


def reservar(
    db: Session, config: Config, uso: UsoDaIA, tokens: int, visitante: bytes | None = None
) -> UUID:
    """Conta as últimas 24 horas, porque a cota da Groq volta aos poucos e não à meia-noite."""
    _travar(db)
    db.execute(delete(ChamadaDaIA).where(ChamadaDaIA.reservado_em < func.now() - DIA))
    if visitante:
        dele, _ = _somar(db, ChamadaDaIA.visitante == visitante)
        if dele >= config.leituras_por_visitante:
            raise SemCota(do_visitante=True)
    limite = config.leituras_por_dia if uso == UsoDaIA.LEITOR else config.novas_tentativas_por_dia
    usados, _ = _somar(db, ChamadaDaIA.uso == uso)
    _, do_dia = _somar(db)
    if usados >= limite or do_dia + tokens > config.tokens_por_dia:
        raise SemCota
    chamada = ChamadaDaIA(uso=uso, tokens=tokens, visitante=visitante)
    db.add(chamada)
    db.flush()
    return chamada.id


def liberar(db: Session, config: Config, uso_id: UUID) -> float:
    """Marca a chamada como feita e devolve 0, ou diz quantos segundos esperar."""
    _travar(db)
    recente = ChamadaDaIA.chamado_em > func.now() - MINUTO
    chamada = db.get_one(ChamadaDaIA, uso_id)
    pedidos, tokens = _somar(db, recente)
    # Sozinha no minuto, passa mesmo que a estimativa seja maior que o limite.
    muitos_tokens = pedidos > 0 and tokens + chamada.tokens > config.tokens_por_minuto
    if pedidos >= config.chamadas_por_minuto or muitos_tokens:
        falta = select(
            func.extract("epoch", func.min(ChamadaDaIA.chamado_em) + MINUTO - func.now())
        ).where(recente)
        return max(float(db.execute(falta).scalar_one()), 1)
    chamada.chamado_em = db.execute(select(func.now())).scalar_one()
    return 0


def acertar(db: Session, uso_id: UUID, tokens: int) -> None:
    """Troca a estimativa pelo que foi gasto."""
    db.execute(update(ChamadaDaIA).where(ChamadaDaIA.id == uso_id).values(tokens=tokens))


def devolver(db: Session, uso_id: UUID) -> None:
    """A falha não foi do visitante, então ele não perde a vez. A chamada, se houve, conta."""
    db.execute(
        delete(ChamadaDaIA).where(ChamadaDaIA.id == uso_id, ChamadaDaIA.chamado_em.is_(None))
    )
    db.execute(update(ChamadaDaIA).where(ChamadaDaIA.id == uso_id).values(visitante=None))
