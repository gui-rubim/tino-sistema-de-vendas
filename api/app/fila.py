"""A fila das leituras, no próprio PostgreSQL.

Cada leitura passa por três passos, em transações separadas: pegar, chamar a IA e gravar. Nenhuma
transação fica aberta enquanto a IA responde. Se o processo cair no meio, a leitura fica livre de
novo depois de `RESERVA` e outro continua.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app import cota
from app.banco import informar_empresa
from app.config import Config
from app.ia import FalhaDaIA, Leitor, Resposta
from app.leituras import concluir, falhar
from app.modelos import ChamadaDaIA, Leitura, Mensagem, NaFila, UsoDaIA

registro = logging.getLogger(__name__)

# Por quanto tempo quem pegou é o dono. Bem mais que o tempo máximo da IA.
RESERVA = timedelta(seconds=90)
TENTATIVAS = 3
# Quem espera mais que isto recebe a resposta de que não deu.
DESISTE = timedelta(minutes=10)
MAIOR_ESPERA = 120


@dataclass(frozen=True)
class Trabalho:
    empresa_id: UUID
    leitura_id: UUID
    uso_id: UUID
    dono: UUID
    tentativas: int
    texto: str


class Trabalhador:
    """Lê as mensagens da fila, uma por vez: a cota por minuto não deixaria ir mais rápido."""

    def __init__(self, transacoes: sessionmaker[Session], config: Config, leitor: Leitor) -> None:
        self._transacoes = transacoes
        self._config = config
        self._leitor = leitor
        self._tem_coisa = threading.Event()
        self._parar = threading.Event()
        # Daemon: se a IA demorar, não segura o desligamento. A leitura volta para a fila sozinha.
        self._linha = threading.Thread(target=self._rodar, name="fila-ia", daemon=True)

    def comecar(self) -> None:
        self._linha.start()

    def acordar(self) -> None:
        self._tem_coisa.set()

    def parar(self) -> None:
        self._parar.set()
        self.acordar()
        self._linha.join(timeout=5)

    def _rodar(self) -> None:
        while not self._parar.is_set():
            # Antes de olhar a fila: se chegar algo durante, ela é olhada de novo.
            self._tem_coisa.clear()
            try:
                espera = self.trabalhar()
            except Exception as erro:
                # Sem o texto do erro, que pode ter dados do cliente.
                registro.error("A fila da IA parou por 30 segundos: %s", type(erro).__name__)
                espera = 30
            # Fila vazia espera sem prazo e sem consultar o banco, que assim pode pausar.
            self._tem_coisa.wait(espera)

    def trabalhar(self) -> float | None:
        """Lê tudo o que der agora. Devolve em quantos segundos olhar de novo, ou nada."""
        while not self._parar.is_set() and self._proxima():
            pass
        with self._transacoes.begin() as db:
            falta = db.scalar(
                select(func.extract("epoch", func.min(NaFila.livre_em) - func.clock_timestamp()))
            )
        return None if falta is None else max(float(falta), 0.1)

    def _proxima(self) -> bool:
        """Cuida da mais antiga que estiver livre. Falso quando não há nenhuma."""
        with self._transacoes.begin() as db:
            vez = db.scalar(
                select(NaFila)
                .where(NaFila.livre_em <= func.now())
                .order_by(NaFila.criada_em)
                .limit(1)
                # Pula a que outra cópia da API está pegando agora, em vez de esperar por ela.
                .with_for_update(skip_locked=True)
            )
            if vez is None:
                return False
            trabalho = self._pegar(db, vez)
        # Aqui a transação já fechou. A IA pode demorar sem segurar o banco.
        if trabalho:
            self._fazer(trabalho)
        return True

    def _pegar(self, db: Session, vez: NaFila) -> Trabalho | None:
        """Marca como dono e gasta uma chamada da cota. Nada, se ainda não for a hora."""
        agora = db.execute(select(func.now())).scalar_one()
        informar_empresa(db, vez.empresa_id)
        leitura = db.get_one(Leitura, (vez.empresa_id, vez.leitura_id))
        texto = db.get_one(Mensagem, (vez.empresa_id, leitura.mensagem_id)).texto
        if vez.tentativas >= TENTATIVAS or agora - vez.criada_em > DESISTE:
            self._desistir(db, vez, leitura, "demorou")
            return None
        try:
            if db.get_one(ChamadaDaIA, vez.uso_id).chamado_em:
                # A vaga dela já foi gasta. A nova tentativa sai da folga.
                tokens = cota.estimar_tokens(texto)
                vez.uso_id = cota.reservar(db, self._config, UsoDaIA.FOLGA, tokens)
        except cota.SemCota:
            self._desistir(db, vez, leitura, "cota")
            return None

        if espera := cota.liberar(db, self._config, vez.uso_id):
            vez.livre_em = agora + timedelta(seconds=espera)
            return None
        dono = vez.dono = uuid4()
        vez.tentativas += 1
        vez.livre_em = agora + RESERVA
        return Trabalho(vez.empresa_id, vez.leitura_id, vez.uso_id, dono, vez.tentativas, texto)

    def _fazer(self, trabalho: Trabalho) -> None:
        try:
            resposta = self._leitor.ler(trabalho.texto)
        except FalhaDaIA as falha:
            self._tratar(trabalho, falha)
            return
        self._gravar(trabalho, lambda db, leitura: concluir(db, leitura, resposta), resposta)

    def _tratar(self, trabalho: Trabalho, falha: FalhaDaIA) -> None:
        espera = falha.esperar
        if espera and espera <= MAIOR_ESPERA and trabalho.tentativas < TENTATIVAS:
            volta = func.now() + timedelta(seconds=espera)
            with self._transacoes.begin() as db:
                db.execute(
                    update(NaFila).where(NaFila.dono == trabalho.dono).values(livre_em=volta)
                )
                if falha.motivo == "cota":
                    # O limite é da conta: as outras também precisam esperar.
                    db.execute(update(NaFila).where(NaFila.livre_em < volta).values(livre_em=volta))
            return

        def gravar(db: Session, leitura: Leitura) -> None:
            falhar(db, leitura, falha.motivo)
            # Mensagem que a IA não consegue ler gasta a vez. Senão, daria para tentar sem fim.
            if falha.motivo != "ilegivel":
                cota.devolver(db, trabalho.uso_id)

        self._gravar(trabalho, gravar)

    def _gravar(
        self,
        trabalho: Trabalho,
        gravar: Callable[[Session, Leitura], None],
        resposta: Resposta | None = None,
    ) -> None:
        """Só quem ainda é dono grava. Um resultado atrasado não passa por cima do novo."""
        with self._transacoes.begin() as db:
            if resposta:
                cota.acertar(db, trabalho.uso_id, resposta.tokens)
            minha = db.scalar(
                delete(NaFila).where(NaFila.dono == trabalho.dono).returning(NaFila.leitura_id)
            )
            if minha is None:
                return
            informar_empresa(db, trabalho.empresa_id)
            gravar(db, db.get_one(Leitura, (trabalho.empresa_id, trabalho.leitura_id)))

    def _desistir(self, db: Session, vez: NaFila, leitura: Leitura, motivo: str) -> None:
        cota.devolver(db, vez.uso_id)
        falhar(db, leitura, motivo)
        db.delete(vez)
