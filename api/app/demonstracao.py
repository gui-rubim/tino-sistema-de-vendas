"""A demonstração aberta: cada visitante mexe em uma cópia só dele, que some depois de um dia."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app import exemplo_dados as dados
from app.acesso import COOKIE, EMPRESA_VALE, Logado, hash_do_token, ler_sessao, transacoes
from app.banco import gravar_em_lote
from app.campos import Erro
from app.config import Config
from app.empresas import criar_empresa
from app.entrada import MAIOR_JANELA, Eu, abrir_sessao, contar_tentativa, descrever
from app.exemplo import encher
from app.modelos import Empresa, Papel, Sessao, TentativaDeEntrada, Usuario
from app.protecao import rede_de_quem_pede

COPIA_DURA = timedelta(hours=24)
# Espera um pouco para apagar, porque alguém pode estar no meio de um pedido quando a cópia vence.
FOLGA = timedelta(minutes=10)
LOTE = 5
SO_UMA_LIMPEZA = 7301  # Um número qualquer, que só a limpeza usa.

rotas = APIRouter(prefix="/demonstracao", tags=["demonstração"], responses={429: {"model": Erro}})


class Visita(BaseModel):
    model_config = ConfigDict(extra="forbid")

    papel: Papel


def limpar(transacao: sessionmaker[Session]) -> None:
    """Apaga algumas cópias vencidas. O banco só deixa a API apagar essas, mesmo se o filtro errar.

    Cada visita apaga até cinco, então elas não se acumulam. Roda antes de criar a nova e em
    transação separada: se o banco encher, é a limpeza que abre espaço para voltar a funcionar.
    """
    with transacao.begin() as db:
        # Duas limpezas juntas disputariam as mesmas linhas.
        if not db.scalar(select(func.pg_try_advisory_xact_lock(SO_UMA_LIMPEZA))):
            return
        vencidas = db.scalars(
            select(Empresa.id)
            .where(Empresa.demonstracao, Empresa.vence_em < func.now() - FOLGA)
            .order_by(Empresa.vence_em)
            .limit(LOTE)
        ).all()
        db.execute(delete(Empresa).where(Empresa.id.in_(vencidas)))
        db.execute(
            delete(TentativaDeEntrada).where(TentativaDeEntrada.desde < func.now() - MAIOR_JANELA)
        )


def _quem_tem(db: Session, papel: Papel) -> Usuario:
    usuario = db.scalar(
        select(Usuario).where(Usuario.papel == papel, Usuario.ativo).order_by(Usuario.id).limit(1)
    )
    if usuario is None:
        raise HTTPException(409, "Ninguém ativo tem este perfil. Recomece a demonstração.")
    return usuario


def _criar_copia(db: Session, request: Request, response: Response, papel: Papel) -> Eu:
    config: Config = request.app.state.config
    # Guarda só o hash, com o segredo junto: pela tabela não dá para descobrir o endereço.
    rede = f"demonstracao\n{config.segredo_do_site}\n{rede_de_quem_pede(request)}"
    conta = hashlib.sha256(rede.encode()).digest()
    if contar_tentativa(db, conta, timedelta(hours=1)) > config.copias_por_hora:
        raise HTTPException(429, "Muitas demonstrações abertas desta rede. Tente em uma hora.")

    # Visitas no mesmo instante podem passar um pouco do máximo, que já tem folga para isso.
    abertas = db.scalar(
        select(func.count()).select_from(Empresa).where(Empresa.demonstracao, EMPRESA_VALE)
    )
    if (abertas or 0) >= config.copias_ao_mesmo_tempo:
        raise HTTPException(503, "A demonstração está cheia agora. Tente mais tarde.")

    (gerente, email, _), *outras = dados.PESSOAS
    vence_em = datetime.now(UTC) + COPIA_DURA
    empresa, _ = criar_empresa(
        db,
        nome=dados.EMPRESA,
        apelido=f"demonstracao-{secrets.token_hex(6)}",
        gerente=gerente,
        email=email,
        senha_hash=None,
        vence_em=vence_em,
    )
    gravar_em_lote(
        db,
        [
            Usuario(empresa_id=empresa.id, nome=nome, email=email, papel=Papel(papel_dela))
            for nome, email, papel_dela in outras
        ],
    )
    encher(db, empresa.id)
    usuario = _quem_tem(db, papel)
    abrir_sessao(db, response, usuario, vence_em)
    return descrever(usuario, empresa)


@rotas.post("", responses={409: {"model": Erro}, 503: {"model": Erro}})
def entrar(visita: Visita, request: Request, response: Response) -> Eu:
    """Entra sem cadastro no perfil escolhido. Quem já tem uma cópia só troca de perfil nela."""
    token = request.cookies.get(COOKIE)
    with transacoes(request).begin() as db:
        acesso = ler_sessao(db, token)
        if token and acesso and acesso.empresa.demonstracao:
            usuario = _quem_tem(db, visita.papel)
            db.execute(
                update(Sessao)
                .where(Sessao.token_hash == hash_do_token(token))
                .values(usuario_id=usuario.id)
            )
            return descrever(usuario, acesso.empresa)

    limpar(transacoes(request))
    with transacoes(request).begin() as db:
        return _criar_copia(db, request, response, visita.papel)


@rotas.post(
    "/recomecar",
    responses={401: {"model": Erro}, 403: {"model": Erro}, 503: {"model": Erro}},
)
def recomecar(acesso: Logado, request: Request, response: Response) -> Eu:
    """Troca a cópia por uma nova, no mesmo perfil. A antiga deixa de valer na hora."""
    if not acesso.empresa.demonstracao:
        raise HTTPException(403, "Só dá para recomeçar na demonstração.")
    papel = acesso.usuario.papel
    acesso.db.execute(
        update(Empresa).where(Empresa.id == acesso.empresa.id).values(vence_em=func.now())
    )
    return _criar_copia(acesso.db, request, response, papel)
