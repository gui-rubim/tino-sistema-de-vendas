import secrets
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session
from starlette.requests import Request

from app import acesso
from app.acesso import COOKIE
from app.banco import informar_empresa
from app.config import Config
from app.demonstracao import FOLGA, LOTE, limpar
from app.main import MAIOR_CORPO, criar_app
from app.modelos import ChaveUsada, Cliente, Empresa, Papel, Sessao, Usuario
from app.permissoes import PERMISSOES
from app.protecao import rede_de_quem_pede
from testes.conftest import SENHA, CriarEmpresa, EmpresaDeTeste, navegador, nova_chave

SEGREDO = "segredo de teste"


def _visitar(
    cliente: TestClient, papel: Papel = Papel.GERENTE, cabecalhos: dict[str, str] | None = None
) -> Response:
    resposta: Response = cliente.post(
        "/api/demonstracao", json={"papel": papel}, headers=cabecalhos
    )
    return resposta


def _visitante(app: FastAPI, papel: Papel = Papel.GERENTE) -> TestClient:
    cliente = navegador(app)
    resposta = _visitar(cliente, papel)
    assert resposta.status_code == 200, resposta.text
    return cliente


def _apelido(cliente: TestClient) -> str:
    return str(cliente.get("/api/eu").json()["empresa"]["apelido"])


def _empresa(db: Session, apelido: str) -> Empresa | None:
    return db.scalar(select(Empresa).where(Empresa.apelido == apelido))


def _abertas(dono: Engine) -> int:
    with Session(dono) as db:
        return (
            db.scalar(
                select(func.count())
                .select_from(Empresa)
                .where(Empresa.demonstracao, Empresa.vence_em > func.now())
            )
            or 0
        )


@pytest.fixture
def app_com(app: FastAPI) -> Callable[..., FastAPI]:
    """A API com os limites que o teste quiser. O segredo novo começa a contagem do zero."""

    def criar(**mudanca: Any) -> FastAPI:
        limites: dict[str, Any] = {
            "segredo_do_site": secrets.token_hex(),
            "copias_por_hora": 1_000_000,
            "copias_ao_mesmo_tempo": 1_000_000,
        }
        return criar_app(Config(**limites | mudanca))

    return criar


# Entrar e trocar de perfil


@pytest.mark.parametrize("papel", Papel)
def test_entra_sem_cadastro_no_perfil_escolhido(app: FastAPI, papel: Papel) -> None:
    cliente = navegador(app)
    resposta = _visitar(cliente, papel)

    eu = resposta.json()
    assert eu == cliente.get("/api/eu").json()
    assert eu["papel"] == papel
    assert eu["permissoes"] == sorted(PERMISSOES[papel])
    assert eu["empresa"]["demonstracao"]
    falta = datetime.fromisoformat(eu["empresa"]["vence_em"]) - datetime.now(UTC)
    assert timedelta(hours=23, minutes=59) < falta <= timedelta(hours=24)

    cookie = resposta.headers["set-cookie"]
    for protecao in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api"):
        assert protecao in cookie
    # A sessão dura o mesmo que a cópia: o visitante não tem senha para entrar de novo.
    assert int(cookie.split("Max-Age=")[1].split(";")[0]) > 86_300


def test_a_copia_ja_vem_com_historia(app: FastAPI) -> None:
    cliente = _visitante(app)

    painel = cliente.get("/api/painel").json()
    assert painel["vendas"]["mes"]["quantidade"] or painel["pedidos"]
    assert cliente.get("/api/produtos").json()["total"] == 30
    assert cliente.get("/api/pedidos").json()["total"] > 60
    assert {usuario["papel"] for usuario in cliente.get("/api/usuarios").json()} == set(Papel)


def test_trocar_de_perfil_fica_na_mesma_copia_e_muda_o_que_pode_na_hora(
    app: FastAPI, dono: Engine
) -> None:
    cliente = _visitante(app, Papel.GERENTE)
    apelido, token = _apelido(cliente), cliente.cookies[COOKIE]
    novo = cliente.post("/api/clientes", json={"nome": "Feito pelo gerente"}).json()
    antes = _abertas(dono)

    assert _visitar(cliente, Papel.VENDEDOR).json()["papel"] == "vendedor"

    assert _apelido(cliente) == apelido
    assert cliente.cookies[COOKIE] == token
    assert _abertas(dono) == antes, "Trocar de perfil não pode criar outra cópia."
    assert cliente.get(f"/api/clientes/{novo['id']}").status_code == 200
    assert cliente.get("/api/historico").status_code == 403
    assert _visitar(cliente, Papel.ESTOQUE).json()["papel"] == "estoque"
    assert cliente.get("/api/clientes").status_code == 403


def test_perfil_sem_ninguem_ativo_avisa(app: FastAPI) -> None:
    cliente = _visitante(app)
    (vendedor,) = [u for u in cliente.get("/api/usuarios").json() if u["papel"] == "vendedor"]
    assert cliente.patch(f"/api/usuarios/{vendedor['id']}", json={"ativo": False}).is_success

    assert _visitar(cliente, Papel.VENDEDOR).status_code == 409
    assert cliente.get("/api/eu").json()["papel"] == "gerente"
    assert cliente.post("/api/demonstracao/recomecar").is_success
    assert _visitar(cliente, Papel.VENDEDOR).is_success


def test_dois_visitantes_nao_se_enxergam(app: FastAPI) -> None:
    um, outro = _visitante(app), _visitante(app)
    assert _apelido(um) != _apelido(outro)

    novo = um.post("/api/clientes", json={"nome": "Só do primeiro"}).json()

    assert um.get("/api/clientes").json()["total"] == 16
    assert outro.get("/api/clientes").json()["total"] == 15
    assert outro.get(f"/api/clientes/{novo['id']}").status_code == 404


def test_quem_e_de_empresa_de_verdade_nao_troca_de_perfil(
    app: FastAPI, empresa: EmpresaDeTeste
) -> None:
    vendedor = empresa.cliente(Papel.VENDEDOR)
    token = vendedor.cookies[COOKIE]

    eu = _visitar(vendedor, Papel.GERENTE).json()

    assert eu["empresa"]["apelido"] != empresa.empresa.apelido, "Ganha uma cópia, como todo mundo."
    de_antes = navegador(app)
    de_antes.cookies.set(COOKIE, token)
    assert de_antes.get("/api/eu").json()["papel"] == "vendedor"
    assert _apelido(de_antes) == empresa.empresa.apelido


def test_ninguem_entra_na_copia_com_senha(app: FastAPI) -> None:
    apelido = _apelido(_visitante(app))
    for senha in ("", "senha de ninguém", SENHA):
        dados = {"empresa": apelido, "email": "ana@exemplo.example", "senha": senha}
        assert navegador(app).post("/api/entrar", json=dados).status_code == 401


# Recomeçar


def test_recomecar_da_uma_copia_nova_no_mesmo_perfil(app: FastAPI) -> None:
    cliente = _visitante(app)
    cliente.post("/api/clientes", json={"nome": "Vai sumir"})
    _visitar(cliente, Papel.VENDEDOR)
    antiga, token = _apelido(cliente), cliente.cookies[COOKIE]

    eu = cliente.post("/api/demonstracao/recomecar").json()

    assert eu["papel"] == "vendedor"
    assert eu["empresa"]["apelido"] == _apelido(cliente) != antiga
    assert cliente.get("/api/clientes").json()["total"] == 15
    velho = navegador(app)
    velho.cookies.set(COOKIE, token)
    assert velho.get("/api/eu").status_code == 401, "A cópia antiga deixa de valer na hora."


def test_empresa_de_verdade_nao_recomeca(dono: Engine, empresa: EmpresaDeTeste) -> None:
    cliente = empresa.cliente()
    assert cliente.post("/api/demonstracao/recomecar").status_code == 403
    assert _apelido(cliente) == empresa.empresa.apelido
    with Session(dono) as db:
        assert db.get_one(Empresa, empresa.empresa.id).vence_em is None


def test_se_nao_der_para_criar_a_nova_a_antiga_continua(app_com: Callable[..., FastAPI]) -> None:
    cliente = _visitante(app_com(copias_por_hora=1))
    apelido = _apelido(cliente)

    assert cliente.post("/api/demonstracao/recomecar").status_code == 429
    assert _apelido(cliente) == apelido


# Limites


@pytest.mark.parametrize(
    ("cabecalhos", "rede"),
    [
        ({"X-Tino-Segredo": SEGREDO, "X-Vercel-Forwarded-For": "203.0.113.7"}, "203.0.113.7/32"),
        (
            {"X-Tino-Segredo": SEGREDO, "X-Vercel-Forwarded-For": "2001:db8:1:2:aaaa::1"},
            "2001:db8:1:2::/64",
        ),
        ({"X-Tino-Segredo": SEGREDO, "X-Vercel-Forwarded-For": "qualquer coisa"}, "direto"),
        ({"X-Tino-Segredo": SEGREDO}, "direto"),
        ({"X-Tino-Segredo": "chute", "X-Vercel-Forwarded-For": "203.0.113.7"}, "direto"),
        ({"X-Tino-Segredo": "é", "X-Vercel-Forwarded-For": "203.0.113.7"}, "direto"),
        ({"X-Vercel-Forwarded-For": "203.0.113.7"}, "direto"),
        ({"X-Forwarded-For": "203.0.113.7", "X-Real-Ip": "203.0.113.7"}, "direto"),
    ],
    ids=str,
)
def test_so_acredita_no_endereco_se_veio_pela_vercel(
    app_com: Callable[..., FastAPI], cabecalhos: dict[str, str], rede: str
) -> None:
    pares = [(nome.lower().encode(), valor.encode()) for nome, valor in cabecalhos.items()]
    app = app_com(segredo_do_site=SEGREDO)
    assert rede_de_quem_pede(Request({"type": "http", "app": app, "headers": pares})) == rede


def test_sem_segredo_configurado_nenhum_endereco_vale(app_com: Callable[..., FastAPI]) -> None:
    for segredo in (None, ""):
        app = app_com(segredo_do_site=segredo)
        pares = [(b"x-tino-segredo", b""), (b"x-vercel-forwarded-for", b"203.0.113.7")]
        pedido = Request({"type": "http", "app": app, "headers": pares})
        assert rede_de_quem_pede(pedido) == "direto"


def test_limite_por_rede_vale_mesmo_com_varias_visitas_juntas(
    app_com: Callable[..., FastAPI],
) -> None:
    segredo = secrets.token_hex()
    app = app_com(segredo_do_site=segredo, copias_por_hora=3)

    def da(endereco: str) -> int:
        cabecalhos = {"X-Tino-Segredo": segredo, "X-Vercel-Forwarded-For": endereco}
        return _visitar(navegador(app), cabecalhos=cabecalhos).status_code

    with ThreadPoolExecutor(8) as varios:
        codigos = Counter(varios.map(lambda _: da("203.0.113.7"), range(8)))
    assert codigos == {200: 3, 429: 5}
    assert da("203.0.113.8") == 200, "Outra rede não paga por esta."


def test_trocar_de_perfil_nao_gasta_o_limite(app_com: Callable[..., FastAPI]) -> None:
    cliente = _visitante(app_com(copias_por_hora=1))
    for papel in Papel:
        assert _visitar(cliente, papel).status_code == 200


def test_maximo_de_copias_ao_mesmo_tempo(app_com: Callable[..., FastAPI], dono: Engine) -> None:
    app = app_com(copias_ao_mesmo_tempo=_abertas(dono) + 1)

    cliente = _visitante(app)
    assert _visitar(navegador(app)).status_code == 503
    assert cliente.post("/api/demonstracao/recomecar").is_success, "Trocar a sua não aumenta nada."


def test_a_copia_para_de_crescer(
    app: FastAPI, empresa: EmpresaDeTeste, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(acesso, "MUDANCAS_NA_DEMONSTRACAO", 3)
    cliente = _visitante(app)
    codigos = [
        cliente.post("/api/clientes", json={"nome": f"Cliente {n}"}).status_code for n in range(4)
    ]
    # A criação da empresa é a primeira linha do histórico.
    assert codigos == [201, 201, 429, 429]
    assert cliente.get("/api/clientes").json()["total"] == 17

    produto = cliente.get("/api/produtos").json()["itens"][0]
    ajuste = {"quantidade": 1, "medida": "unidade", "motivo": "x"}
    resposta = cliente.post(
        f"/api/produtos/{produto['id']}/ajustes", json=ajuste, headers=nova_chave()
    )
    assert resposta.status_code == 429
    assert cliente.get(f"/api/produtos/{produto['id']}").json()["estoque"] == produto["estoque"]

    assert cliente.post("/api/demonstracao/recomecar").is_success
    assert cliente.post("/api/clientes", json={"nome": "Cabe"}).status_code == 201
    for n in range(5):
        resposta = empresa.cliente().post("/api/clientes", json={"nome": f"Cliente {n}"})
        assert resposta.status_code == 201, "Empresa de verdade não tem esse limite."


def test_corpo_grande_demais_nem_e_lido(app: FastAPI) -> None:
    grande = b" " * (MAIOR_CORPO + 1)
    json = {"Content-Type": "application/json"}

    def em_pedacos() -> Any:
        yield from (grande[:1000] for _ in range(70))

    assert navegador(app).post("/api/entrar", content=grande, headers=json).status_code == 413
    # Sem dizer o tamanho antes.
    resposta = navegador(app).post("/api/entrar", content=em_pedacos(), headers=json)
    assert resposta.status_code == 413


# Limpeza


def _vencer(dono: Engine, apelido: str, ha: timedelta) -> UUID:
    with Session(dono) as db, db.begin():
        empresa = _empresa(db, apelido)
        assert empresa
        empresa.vence_em = datetime.now(UTC) - ha
        return empresa.id


def _linhas(dono: Engine, empresa_id: UUID) -> dict[str, int]:
    """Quantas linhas a empresa tem em cada tabela, com a lista lida do banco."""
    with dono.connect() as conexao:
        tabelas = conexao.exec_driver_sql(
            "select table_name from information_schema.columns where column_name = 'empresa_id'"
        ).scalars()
        linhas = {
            tabela: conexao.exec_driver_sql(
                f"select count(*) from {tabela} where empresa_id = %s",  # noqa: S608
                (empresa_id,),
            ).scalar_one()
            for tabela in tabelas.all()
        }
    return linhas


def test_limpeza_apaga_a_vencida_inteira_e_nao_encosta_nas_outras(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    vencida, recente, ativa = _visitante(app), _visitante(app), _visitante(app)
    venceu = _vencer(dono, _apelido(vencida), FOLGA + timedelta(minutes=1))
    por_pouco = _vencer(dono, _apelido(recente), FOLGA - timedelta(minutes=1))
    with Session(dono) as db:
        da_ativa = _empresa(db, _apelido(ativa))
    assert da_ativa
    ficam = [por_pouco, da_ativa.id, empresa.empresa.id]
    antes = [_linhas(dono, id_) for id_ in ficam]
    assert min(_linhas(dono, venceu)[t] for t in ("pedidos", "movimentacoes", "sessoes")) > 0

    limpar(app.state.transacoes)

    assert set(_linhas(dono, venceu).values()) == {0}
    assert [_linhas(dono, id_) for id_ in ficam] == antes
    with Session(dono) as db:
        assert db.get(Empresa, venceu) is None
        assert all(db.get(Empresa, id_) for id_ in ficam)


def test_cada_visita_apaga_um_lote_das_vencidas(
    app: FastAPI, app_com: Callable[..., FastAPI], dono: Engine, nova_empresa: CriarEmpresa
) -> None:
    limpar(app.state.transacoes)
    ontem = datetime.now(UTC) - timedelta(days=1)
    velhas = [nova_empresa(vence_em=ontem).empresa.id for _ in range(LOTE + 2)]

    def restam() -> int:
        with Session(dono) as db:
            return len(db.scalars(select(Empresa.id).where(Empresa.id.in_(velhas))).all())

    cheia = app_com(copias_ao_mesmo_tempo=0)
    assert _visitar(navegador(cheia)).status_code == 503
    assert restam() == 2, "Limpa mesmo quando não consegue criar."
    with ThreadPoolExecutor(4) as varios:
        list(varios.map(lambda _: limpar(app.state.transacoes), range(4)))
    assert restam() == 0


def test_o_banco_so_deixa_a_api_apagar_demonstracao_vencida(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    ativa = _apelido(_visitante(app))
    vencida = _vencer(dono, _apelido(_visitante(app)), timedelta(seconds=1))

    with Session(app.state.engine) as db, db.begin():
        db.execute(delete(Empresa))  # Sem filtro nenhum, de propósito.

    with Session(dono) as db:
        assert db.get(Empresa, vencida) is None
        assert _empresa(db, ativa)
        assert db.get(Empresa, empresa.empresa.id)


def test_o_banco_so_deixa_vencer_a_propria_copia_e_nunca_prorrogar(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste
) -> None:
    propria, alheia = _apelido(_visitante(app)), _apelido(_visitante(app))
    with Session(dono) as db:
        minha = _empresa(db, propria)
    assert minha

    with Session(app.state.engine) as db, db.begin():
        informar_empresa(db, minha.id)
        db.execute(update(Empresa).values(vence_em=func.now()))
    with Session(dono) as db:
        restou = _empresa(db, alheia)
        assert restou and restou.vence_em and restou.vence_em > datetime.now(UTC)
        assert db.get_one(Empresa, empresa.empresa.id).vence_em is None

    with Session(app.state.engine) as db:
        informar_empresa(db, minha.id)
        with pytest.raises(ProgrammingError, match="row-level security"):
            db.execute(update(Empresa).values(vence_em=func.now() + timedelta(days=1)))
    for proibido in ({"nome": "x"}, {"demonstracao": True}):
        with Session(app.state.engine) as db:
            informar_empresa(db, empresa.empresa.id)
            with pytest.raises(ProgrammingError, match="permission denied"):
                db.execute(update(Empresa).values(**proibido))


def test_entrar_apaga_as_chaves_antigas_so_da_propria_empresa(
    app: FastAPI, dono: Engine, empresa: EmpresaDeTeste, outra: EmpresaDeTeste
) -> None:
    for alvo in (empresa, outra):
        alvo.rascunho()
        alvo.rascunho()
    with Session(dono) as db, db.begin():
        for alvo in (empresa, outra):
            velha = db.scalars(
                select(ChaveUsada).where(ChaveUsada.empresa_id == alvo.empresa.id).limit(1)
            ).one()
            velha.criada_em = datetime.now(UTC) - timedelta(days=8)

    dados = {
        "empresa": empresa.empresa.apelido,
        "email": empresa.usuarios[Papel.GERENTE].email,
        "senha": SENHA,
    }
    assert navegador(app).post("/api/entrar", json=dados).status_code == 200

    assert _linhas(dono, empresa.empresa.id)["chaves_repeticao"] == 1
    assert _linhas(dono, outra.empresa.id)["chaves_repeticao"] == 2


def test_sessao_e_usuario_da_copia_ficam_na_mesma_empresa(app: FastAPI, dono: Engine) -> None:
    """O banco recusa trocar a sessão para alguém de outra empresa, mesmo se o código errar."""
    cliente = _visitante(app)
    with Session(dono) as db:
        minha = _empresa(db, _apelido(cliente))
        assert minha
        sessoes = db.scalars(select(Sessao).where(Sessao.empresa_id == minha.id)).all()
        assert len(sessoes) == 1
        usuario = db.get(Usuario, (minha.id, sessoes[0].usuario_id))
        assert usuario and usuario.papel == Papel.GERENTE
        assert (
            db.scalar(
                select(func.count()).select_from(Cliente).where(Cliente.empresa_id == minha.id)
            )
            == 15
        )
