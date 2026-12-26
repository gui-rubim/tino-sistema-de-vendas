import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.acesso import COOKIE, EMPRESA_VALE, Logado, hash_do_token, transacoes
from app.banco import informar_empresa
from app.campos import Apelido, Email, Erro
from app.modelos import ChaveUsada, Empresa, Papel, Sessao, TentativaDeEntrada, Usuario
from app.permissoes import PERMISSOES, Permissao
from app.senhas import VagaParaSenha, senha_confere

SESSAO_DURA = timedelta(hours=12)
TENTATIVAS = 10
JANELA = timedelta(minutes=15)
MAIOR_JANELA = timedelta(hours=1)
# Ninguém tenta de novo o mesmo clique uma semana depois.
CHAVE_DURA = timedelta(days=7)

rotas = APIRouter(tags=["acesso"])


class Entrada(BaseModel):
    empresa: Apelido
    email: Email
    senha: Annotated[str, StringConstraints(max_length=128)]


class EmpresaAtual(BaseModel):
    nome: str
    apelido: str
    demonstracao: bool
    # Quando a cópia da demonstração some. Vazio em empresa de verdade.
    vence_em: datetime | None


class Eu(BaseModel):
    nome: str
    email: str
    papel: Papel
    permissoes: list[Permissao]
    empresa: EmpresaAtual


def descrever(usuario: Usuario, empresa: Empresa) -> Eu:
    return Eu(
        nome=usuario.nome,
        email=usuario.email,
        papel=usuario.papel,
        permissoes=sorted(PERMISSOES[usuario.papel]),
        empresa=EmpresaAtual.model_validate(empresa, from_attributes=True),
    )


def contar_tentativa(db: Session, conta: bytes, janela: timedelta) -> int:
    """Soma em um comando só, para tentativas ao mesmo tempo não passarem do limite."""
    recomecar = TentativaDeEntrada.desde < func.now() - janela
    return db.execute(
        insert(TentativaDeEntrada)
        .values(conta_hash=conta, quantidade=1, desde=func.now())
        .on_conflict_do_update(
            index_elements=[TentativaDeEntrada.conta_hash],
            set_={
                "quantidade": case((recomecar, 1), else_=TentativaDeEntrada.quantidade + 1),
                "desde": case((recomecar, func.now()), else_=TentativaDeEntrada.desde),
            },
        )
        .returning(TentativaDeEntrada.quantidade)
    ).scalar_one()


def abrir_sessao(db: Session, response: Response, usuario: Usuario, ate: datetime) -> None:
    token = secrets.token_urlsafe(32)
    db.add(
        Sessao(
            token_hash=hash_do_token(token),
            empresa_id=usuario.empresa_id,
            usuario_id=usuario.id,
            vence_em=ate,
        )
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=int((ate - datetime.now(UTC)).total_seconds()),
        path="/api",
        secure=True,
        httponly=True,
        samesite="strict",
    )


@rotas.post("/entrar", responses={401: {"model": Erro}, 429: {"model": Erro}})
def entrar(dados: Entrada, request: Request, response: Response, _: VagaParaSenha) -> Eu:
    transacao = transacoes(request)
    conta = hashlib.sha256(f"{dados.empresa}\n{dados.email}".encode()).digest()

    # Gravada antes de conferir a senha: se fosse na mesma transação, o erro desfaria a conta.
    with transacao.begin() as db:
        if contar_tentativa(db, conta, JANELA) > TENTATIVAS:
            raise HTTPException(429, "Muitas tentativas. Espere 15 minutos e tente de novo.")

    usuario = None
    with transacao.begin() as db:
        empresa = db.scalar(select(Empresa).where(Empresa.apelido == dados.empresa, EMPRESA_VALE))
        if empresa:
            informar_empresa(db, empresa.id)
            usuario = db.scalar(select(Usuario).where(Usuario.email == dados.email, Usuario.ativo))

    # Fora da transação, porque demora de propósito e seguraria uma conexão com o banco.
    confere = senha_confere(dados.senha, usuario.senha_hash if usuario else None)
    if not (confere and usuario and empresa):
        raise HTTPException(401, "Empresa, e-mail ou senha incorretos.")

    with transacao.begin() as db:
        db.execute(delete(Sessao).where(Sessao.vence_em < func.now()))
        db.execute(
            delete(TentativaDeEntrada).where(
                (TentativaDeEntrada.conta_hash == conta)
                | (TentativaDeEntrada.desde < func.now() - MAIOR_JANELA)
            )
        )
        # Só alcança as chaves da própria empresa, como toda busca (ver migracoes/rls.py).
        informar_empresa(db, empresa.id)
        db.execute(delete(ChaveUsada).where(ChaveUsada.criada_em < func.now() - CHAVE_DURA))
        abrir_sessao(db, response, usuario, datetime.now(UTC) + SESSAO_DURA)
    return descrever(usuario, empresa)


@rotas.post("/sair", status_code=204)
def sair(request: Request, response: Response) -> None:
    if token := request.cookies.get(COOKIE):
        with transacoes(request).begin() as db:
            db.execute(delete(Sessao).where(Sessao.token_hash == hash_do_token(token)))
    response.delete_cookie(COOKIE, path="/api", secure=True, httponly=True, samesite="strict")


@rotas.get("/eu", responses={401: {"model": Erro}})
def ver_eu(acesso: Logado) -> Eu:
    """Quem está logado e o que pode fazer. O site usa para esconder o que não é permitido."""
    return descrever(acesso.usuario, acesso.empresa)
