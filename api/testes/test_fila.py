"""A fila com tudo dando errado: processo morto, IA fora do ar, resposta atrasada e limite."""

import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, event, func, select, text
from sqlalchemy.orm import Session

from app import cota
from app.acesso import COOKIE
from app.config import Config
from app.fila import TENTATIVAS, Trabalhador
from app.ia import FalhaDaIA, Resposta
from app.leituras import GRAVADAS
from app.main import criar_app
from app.modelos import (
    ChamadaDaIA,
    Leitura,
    Mensagem,
    NaFila,
    Papel,
    StatusDaLeitura,
    UsoDaIA,
)
from testes.conftest import (
    CriarEmpresa,
    EmpresaDeTeste,
    LeitorFalso,
    item,
    lida,
    navegador,
    nova_chave,
    sem_limites,
)


@pytest.fixture(autouse=True)
def _comecar_do_zero(dono: Engine) -> None:
    """A cota e a fila são de todo mundo. O que os outros testes deixaram atrapalharia a conta."""
    with dono.begin() as conexao:
        conexao.execute(text("truncate uso_ia, fila_ia"))


def _mandar(
    empresa: EmpresaDeTeste, texto: str = "2 canetas", app: FastAPI | None = None, espera: int = 201
) -> str:
    cliente = navegador(app or empresa.app)
    cliente.cookies.set(COOKIE, empresa.tokens[Papel.VENDEDOR])
    corpo = {"cliente_id": str(empresa.comprador.id), "texto": texto}
    resposta = cliente.post("/api/mensagens", json=corpo, headers=nova_chave())
    assert resposta.status_code == espera, resposta.text
    return str(resposta.json().get("id"))


def _leitura(dono: Engine, mensagem_id: str) -> Leitura:
    with Session(dono) as db:
        return db.scalars(select(Leitura).where(Leitura.mensagem_id == UUID(mensagem_id))).one()


def _na_fila(dono: Engine) -> list[NaFila]:
    with Session(dono) as db:
        return list(db.scalars(select(NaFila).order_by(NaFila.criada_em)))


def _passar_o_tempo(dono: Engine, segundos: int = 3600) -> None:
    """Mais fácil que esperar: tudo o que tem hora marcada volta no tempo."""
    antes = {"quanto": timedelta(seconds=segundos)}
    with dono.begin() as conexao:
        conexao.execute(text("update fila_ia set livre_em = livre_em - :quanto"), antes)
        conexao.execute(text("update uso_ia set chamado_em = chamado_em - :quanto"), antes)


def _trabalhador(app: FastAPI, leitor: Any, **limites: Any) -> Trabalhador:
    return Trabalhador(app.state.transacoes, sem_limites(**limites), leitor)


class Travado:
    """Uma IA que só responde quando o teste deixa."""

    def __init__(self, resposta: Resposta) -> None:
        self.resposta = resposta
        self.chamada = threading.Event()
        self.solta = threading.Event()

    def ler(self, texto: str) -> Resposta:
        self.chamada.set()
        assert self.solta.wait(10)
        return self.resposta


# Cair no meio

QUEM_CAI = """
import sys, time
from app.config import Config
from app.banco import criar_engine
from app.fila import Trabalhador
from sqlalchemy.orm import sessionmaker

class Parada:
    def ler(self, texto):
        print("lendo", flush=True)
        time.sleep(60)

config = Config()
Trabalhador(sessionmaker(criar_engine(config.database_url)), config, Parada()).trabalhar()
"""


def test_processo_morto_no_meio_nao_perde_nem_repete(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste, ia: LeitorFalso
) -> None:
    texto = f"2 {empresa.produto.codigo}"
    ia.combinado[texto] = lida(item(texto, "caneta", 2))
    mensagem_id = _mandar(empresa, texto)

    processo = subprocess.Popen(  # noqa: S603
        [sys.executable, "-c", QUEM_CAI], stdout=subprocess.PIPE, text=True, env=dict(os.environ)
    )
    assert processo.stdout
    assert processo.stdout.readline() == "lendo\n"
    processo.kill()
    processo.wait()

    # Continua na fila, com dono. Enquanto a reserva vale, ninguém mexe.
    (parada,) = _na_fila(dono)
    assert (parada.tentativas, parada.dono is not None) == (1, True)
    chamadas = len(ia.chamadas)
    falta = app.state.trabalhador.trabalhar()
    assert 60 < falta <= 90
    assert len(ia.chamadas) == chamadas

    _passar_o_tempo(dono)
    assert app.state.trabalhador.trabalhar() is None
    assert _na_fila(dono) == []
    visto = empresa.cliente().get(f"/api/mensagens/{mensagem_id}").json()
    assert (visto["leitura"]["status"], len(visto["itens"])) == ("pronta", 1)


def test_resposta_atrasada_nao_passa_por_cima_da_nova(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste, ia: LeitorFalso
) -> None:
    texto = f"2 {empresa.produto.codigo} e 3 coisas"
    mensagem_id = _mandar(empresa, texto)
    velha = Travado(Resposta(lida(item("3 coisas", "coisa", 3)), "velha", 500, 1))
    lento = threading.Thread(target=_trabalhador(app, velha).trabalhar)
    lento.start()
    assert velha.chamada.wait(5)

    _passar_o_tempo(dono)
    ia.combinado[texto] = lida(item(f"2 {empresa.produto.codigo}", "caneta", 2))
    app.state.trabalhador.trabalhar()
    velha.solta.set()
    lento.join(5)

    visto = empresa.cliente().get(f"/api/mensagens/{mensagem_id}").json()
    assert visto["leitura"]["modelo"] == "falso"
    assert [lido["trecho"] for lido in visto["itens"]] == [f"2 {empresa.produto.codigo}"]


def test_resposta_atrasada_nao_toma_a_vez_de_quem_esta_lendo(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    mensagem_id = _mandar(empresa, "3 coisas")
    velha, nova = (
        Travado(Resposta(lida(item("3 coisas", "coisa", 3)), modelo, 500, 1))
        for modelo in ("velha", "nova")
    )
    lento, atual = (
        threading.Thread(target=_trabalhador(app, leitor).trabalhar) for leitor in (velha, nova)
    )
    lento.start()
    assert velha.chamada.wait(5)
    _passar_o_tempo(dono)
    atual.start()
    assert nova.chamada.wait(5)

    velha.solta.set()
    lento.join(5)
    assert _leitura(dono, mensagem_id).status == StatusDaLeitura.NA_FILA
    nova.solta.set()
    atual.join(5)

    assert _leitura(dono, mensagem_id).modelo == "nova"
    assert _na_fila(dono) == []


def test_dois_trabalhadores_nunca_pegam_a_mesma(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    textos = {f"{n} canetas" for n in range(12)}
    for texto in textos:
        _mandar(empresa, texto)
    leitores = [LeitorFalso(), LeitorFalso(), LeitorFalso()]
    with ThreadPoolExecutor(3) as juntos:
        list(juntos.map(lambda leitor: _trabalhador(app, leitor).trabalhar(), leitores))

    chamadas = [texto for leitor in leitores for texto in leitor.chamadas]
    assert sorted(chamadas) == sorted(textos)
    assert _na_fila(dono) == []


def test_empresa_apagada_durante_a_leitura(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    _mandar(empresa)
    lenta = Travado(Resposta(lida(), "lenta", 10, 1))
    with ThreadPoolExecutor(1) as linha:
        trabalho = linha.submit(_trabalhador(app, lenta).trabalhar)
        assert lenta.chamada.wait(5)
        with dono.begin() as conexao:
            conexao.execute(text("delete from empresas where id = :i"), {"i": empresa.empresa.id})
        lenta.solta.set()
        assert trabalho.result(5) is None


# A IA falhando


def test_fora_do_ar_tenta_de_novo_e_depois_desiste(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    leitor = LeitorFalso()
    leitor.combinado["2 canetas"] = FalhaDaIA("fora_do_ar", esperar=5)
    mensagem_id = _mandar(empresa)
    trabalhador = _trabalhador(app, leitor)
    for _ in range(1, TENTATIVAS):
        falta = trabalhador.trabalhar()
        assert falta and 4 < falta <= 5
        assert _leitura(dono, mensagem_id).status == "na_fila"
        _passar_o_tempo(dono, 60)
    assert trabalhador.trabalhar() is None
    assert len(leitor.chamadas) == TENTATIVAS
    leitura = _leitura(dono, mensagem_id)
    assert (leitura.status, leitura.erro) == ("falhou", "fora_do_ar")


def test_limite_da_groq_segura_a_fila_inteira(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    leitor = LeitorFalso()
    leitor.combinado["2 canetas"] = FalhaDaIA("cota", esperar=50)
    primeira = _mandar(empresa)
    segunda = _mandar(empresa, "3 canetas")
    falta = _trabalhador(app, leitor).trabalhar()
    assert falta and 45 < falta <= 50
    assert leitor.chamadas == ["2 canetas"]

    leitor.combinado.clear()
    _passar_o_tempo(dono, 60)
    assert _trabalhador(app, leitor).trabalhar() is None
    assert {_leitura(dono, id_).status for id_ in (primeira, segunda)} == {"pronta"}


def test_espera_longa_demais_desiste_na_hora(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    leitor = LeitorFalso()
    leitor.combinado["2 canetas"] = FalhaDaIA("cota", esperar=864)
    mensagem_id = _mandar(empresa)
    assert _trabalhador(app, leitor).trabalhar() is None
    assert _leitura(dono, mensagem_id).erro == "cota"


def test_quem_espera_ha_muito_tempo_recebe_resposta(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste, ia: LeitorFalso
) -> None:
    mensagem_id = _mandar(empresa)
    with dono.begin() as conexao:
        conexao.execute(text("update fila_ia set criada_em = now() - interval '11 minutes'"))
    chamadas = len(ia.chamadas)
    app.state.trabalhador.trabalhar()
    assert _leitura(dono, mensagem_id).erro == "demorou"
    assert len(ia.chamadas) == chamadas


# Sozinha, dentro da API


def _esperar(certo: Callable[[], bool], segundos: float = 5) -> None:
    fim = time.monotonic() + segundos
    while not certo():
        assert time.monotonic() < fim, "Demorou demais."
        time.sleep(0.02)


def test_acorda_ao_chegar_mensagem_e_depois_deixa_o_banco_em_paz(
    dono: Engine, empresa: EmpresaDeTeste, ia: LeitorFalso
) -> None:
    # Uma ficou para trás antes de a API subir.
    antiga = _mandar(empresa)
    app = criar_app(sem_limites(), ia)
    comandos: list[str] = []
    event.listen(
        app.state.engine, "before_cursor_execute", lambda *dados: comandos.append(dados[2])
    )
    with TestClient(app, base_url="https://testserver"):
        _esperar(lambda: _leitura(dono, antiga).status == "pronta")
        nova = _mandar(empresa, "3 canetas", app)
        _esperar(lambda: _leitura(dono, nova).status == "pronta")
        time.sleep(0.2)
        comandos.clear()
        time.sleep(1)
        # Sem nada na fila, nenhuma consulta: o banco publicado pode pausar.
        assert comandos == []
    assert not app.state.trabalhador._linha.is_alive()


def test_erro_inesperado_nao_para_a_api_nem_mostra_a_mensagem(
    dono: Engine, empresa: EmpresaDeTeste, caplog: pytest.LogCaptureFixture
) -> None:
    class Quebrado:
        def ler(self, texto: str) -> Resposta:
            raise RuntimeError(f"não entendi {texto}")

    app = criar_app(sem_limites(), Quebrado())
    with caplog.at_level(logging.DEBUG), TestClient(app, base_url="https://testserver") as cliente:
        _mandar(empresa, "2 canetas para o Seu Zé", app)
        _esperar(lambda: "RuntimeError" in caplog.text)
        assert cliente.get("/api/saude").status_code == 200
    assert "Seu Zé" not in caplog.text


# Cota


def test_cota_do_dia(dono: Engine, empresa: EmpresaDeTeste, ia: LeitorFalso) -> None:
    app = criar_app(sem_limites(leituras_por_dia=2), ia)
    _mandar(empresa, app=app)
    _mandar(empresa, app=app)
    with Session(dono) as db:
        antes = db.scalar(select(func.count()).select_from(Mensagem))
    _mandar(empresa, app=app, espera=429)
    with Session(dono) as db:
        # Recusada, a mensagem não fica guardada pela metade.
        assert db.scalar(select(func.count()).select_from(Mensagem)) == antes

    with dono.begin() as conexao:
        ontem = text("update uso_ia set reservado_em = reservado_em - interval '25 hours'")
        conexao.execute(ontem)
    _mandar(empresa, app=app)
    with Session(dono) as db:
        assert db.scalar(select(func.count()).select_from(ChamadaDaIA)) == 1


def test_tokens_do_dia(empresa: EmpresaDeTeste, ia: LeitorFalso) -> None:
    app = criar_app(sem_limites(tokens_por_dia=2_000), ia)
    _mandar(empresa, app=app)
    _mandar(empresa, app=app)
    _mandar(empresa, app=app, espera=429)
    # A resposta gastou menos que a estimativa, e sobra lugar de novo.
    app.state.trabalhador.trabalhar()
    _mandar(empresa, app=app)


def test_reservas_ao_mesmo_tempo_nao_passam_do_limite(app: FastAPI) -> None:
    config = sem_limites(leituras_por_dia=3)

    def reservar(_: int) -> bool:
        try:
            with app.state.transacoes.begin() as db:
                cota.reservar(db, config, UsoDaIA.LEITOR, 100)
        except cota.SemCota:
            return False
        return True

    with ThreadPoolExecutor(12) as juntos:
        assert sum(juntos.map(reservar, range(12))) == 3


def test_cota_do_minuto_espera_a_vez(app: FastAPI, dono: Engine, empresa: EmpresaDeTeste) -> None:
    for n in range(3):
        _mandar(empresa, f"{n} canetas")
    leitor = LeitorFalso()
    trabalhador = _trabalhador(app, leitor, chamadas_por_minuto=2)
    falta = trabalhador.trabalhar()
    assert falta and 55 < falta <= 60
    assert len(leitor.chamadas) == 2
    # Esperar a vez não conta como tentativa.
    assert [vez.tentativas for vez in _na_fila(dono)] == [0]
    _passar_o_tempo(dono, 61)
    assert trabalhador.trabalhar() is None
    assert len(leitor.chamadas) == 3


def test_tokens_do_minuto(app: FastAPI, empresa: EmpresaDeTeste) -> None:
    _mandar(empresa)
    _mandar(empresa, "3 canetas")

    class Gastador(LeitorFalso):
        def ler(self, texto: str) -> Resposta:
            return Resposta(super().ler(texto).lida, "gastador", 7_500, 1)

    # A primeira passa sozinha, mesmo que a estimativa seja maior que o limite.
    leitor = Gastador()
    assert _trabalhador(app, leitor, tokens_por_minuto=500).trabalhar()
    assert len(leitor.chamadas) == 1


def test_nova_tentativa_sai_da_folga(app: FastAPI, dono: Engine, empresa: EmpresaDeTeste) -> None:
    leitor = LeitorFalso()
    leitor.combinado["2 canetas"] = FalhaDaIA("fora_do_ar", esperar=1)
    mensagem_id = _mandar(empresa)
    trabalhador = _trabalhador(app, leitor, novas_tentativas_por_dia=1)
    for _ in range(3):
        trabalhador.trabalhar()
        _passar_o_tempo(dono)
    assert len(leitor.chamadas) == 2
    assert _leitura(dono, mensagem_id).erro == "cota"
    with Session(dono) as db:
        usos = db.scalars(select(ChamadaDaIA.uso).order_by(ChamadaDaIA.reservado_em)).all()
    assert usos == ["leitor", "folga"]


def _de_visita(app: FastAPI, endereco: str) -> TestClient:
    cliente = navegador(app)
    cliente.headers.update({"x-tino-segredo": "segredo", "x-vercel-forwarded-for": endereco})
    resposta = cliente.post("/api/demonstracao", json={"papel": "vendedor"})
    assert resposta.status_code == 200
    return cliente


def _pedir_exemplo(cliente: TestClient, exemplo: str = "lista") -> dict[str, Any]:
    corpo = {"exemplo": exemplo}
    resposta = cliente.post("/api/mensagens/exemplos", json=corpo, headers=nova_chave())
    assert resposta.status_code == 201, resposta.text
    return dict(resposta.json())


def test_cota_por_visitante_vale_entre_copias(
    empresa: EmpresaDeTeste, ia: LeitorFalso, dono: Engine
) -> None:
    app = criar_app(sem_limites(leituras_por_visitante=2, segredo_do_site="segredo"), ia)
    primeira, segunda = _de_visita(app, "203.0.113.7"), _de_visita(app, "203.0.113.7")
    assert _pedir_exemplo(primeira)["leitura"]["status"] == "na_fila"
    assert _pedir_exemplo(segunda)["leitura"]["status"] == "na_fila"

    # Acabou: o exemplo usa a leitura gravada, e o texto próprio é recusado com explicação.
    gravado = _pedir_exemplo(segunda)
    assert (gravado["leitura"]["status"], gravado["leitura"]["gravada"]) == ("pronta", True)
    corpo = {"cliente_id": gravado["cliente_id"], "texto": "2 canetas"}
    recusa = segunda.post("/api/mensagens", json=corpo, headers=nova_chave())
    assert recusa.status_code == 429
    assert recusa.json()["detail"].startswith("Você já usou suas leituras")

    assert _pedir_exemplo(_de_visita(app, "203.0.113.8"))["leitura"]["status"] == "na_fila"
    # Empresa de verdade não tem limite por visitante.
    for _ in range(3):
        _mandar(empresa, app=app)


@pytest.mark.parametrize(("motivo", "devolve"), [("fora_do_ar", True), ("ilegivel", False)])
def test_visitante_so_perde_a_vez_se_a_culpa_for_da_mensagem(
    nova_empresa: CriarEmpresa, motivo: str, devolve: bool
) -> None:
    leitor = LeitorFalso()
    leitor.combinado["2 canetas"] = FalhaDaIA(motivo)
    app = criar_app(sem_limites(leituras_por_visitante=1), leitor)
    copia = nova_empresa(vence_em=datetime.now(UTC) + timedelta(hours=1))
    _mandar(copia, app=app)
    app.state.trabalhador.trabalhar()
    _mandar(copia, "3 canetas", app, espera=201 if devolve else 429)


# Desligada


def test_sem_chave_o_exemplo_funciona_ate_o_pedido_aprovado(empresa: EmpresaDeTeste) -> None:
    app = criar_app(sem_limites())
    assert app.state.trabalhador is None
    with TestClient(app, base_url="https://testserver") as visitante:
        visitante.post("/api/demonstracao", json={"papel": "vendedor"})
        mensagem = _pedir_exemplo(visitante, "golpe")
        assert mensagem["leitura"]["gravada"]
        assert mensagem["leitura"]["modelo"] == GRAVADAS["golpe"]["modelo"]
        cadernos, toners = mensagem["itens"]
        caminho = f"/api/mensagens/{mensagem['id']}"
        ignorar = {"respostas": [{"item_id": toners["id"], "ignorar": True}]}
        assert visitante.post(f"{caminho}/respostas", json=ignorar).status_code == 200
        pedido = visitante.post(f"{caminho}/pedido", json={}, headers=nova_chave()).json()
        assert [i["codigo"] for i in pedido["itens"]] == [cadernos["produto"]["codigo"]]
        aprovado = visitante.post(
            f"/api/pedidos/{pedido['id']}/aprovar",
            json={"versao": pedido["versao"]},
            headers=nova_chave(),
        )
        assert aprovado.json()["status"] == "aprovado"
    _mandar(empresa, app=app, espera=503)


def test_configuracao_padrao_cabe_na_conta_gratis() -> None:
    config = Config(database_url="x")
    assert config.leituras_por_dia + config.novas_tentativas_por_dia <= 100
    assert config.chamadas_por_minuto <= 10
    assert config.tokens_por_minuto <= 8_000
    assert config.tokens_por_dia <= 200_000


def test_a_api_nao_apaga_a_fila_dos_outros_por_engano(
    app: FastAPI, empresa: EmpresaDeTeste, dono: Engine
) -> None:
    """A fila não tem separação, mas o texto da mensagem tem: sem a empresa, ele não aparece."""
    _mandar(empresa)
    with app.state.transacoes() as db:
        assert db.scalar(select(func.count()).select_from(NaFila)) == 1
        assert db.scalar(select(func.count()).select_from(Mensagem)) == 0
        assert db.scalar(select(func.count()).select_from(Leitura)) == 0
        db.execute(delete(NaFila))
        db.rollback()
    assert len(_na_fila(dono)) == 1
