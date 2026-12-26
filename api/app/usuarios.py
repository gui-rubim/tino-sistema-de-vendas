from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.acesso import Acesso, exigir
from app.campos import Email, Erro, Nome, SenhaNova
from app.modelos import Papel, Sessao, Usuario
from app.permissoes import Permissao
from app.senhas import VagaParaSenha, gerar_hash

rotas = APIRouter(
    prefix="/usuarios",
    tags=["usuarios"],
    responses={401: {"model": Erro}, 403: {"model": Erro}},
)
Gerente = Annotated[Acesso, exigir(Permissao.HISTORICO_E_USUARIOS)]


class UsuarioVisto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    nome: str
    email: str
    papel: Papel
    ativo: bool
    criado_em: datetime


class UsuarioNovo(BaseModel):
    nome: Nome
    email: Email
    papel: Papel
    senha: SenhaNova


class UsuarioMudado(BaseModel):
    """Só muda o que for enviado."""

    model_config = ConfigDict(extra="forbid")

    nome: Nome | None = None
    papel: Papel | None = None
    ativo: bool | None = None


@rotas.get("")
def listar(acesso: Gerente) -> list[UsuarioVisto]:
    # Sem filtro de empresa de propósito: quem separa é o banco (ver migracoes/rls.py).
    usuarios = acesso.db.scalars(select(Usuario).order_by(Usuario.nome, Usuario.id))
    return [UsuarioVisto.model_validate(usuario) for usuario in usuarios]


@rotas.post("", status_code=201, responses={409: {"model": Erro}})
def criar(dados: UsuarioNovo, acesso: Gerente, _: VagaParaSenha) -> UsuarioVisto:
    usuario = Usuario(
        empresa_id=acesso.empresa.id,
        nome=dados.nome,
        email=dados.email,
        papel=dados.papel,
        senha_hash=gerar_hash(dados.senha),
    )
    acesso.db.add(usuario)
    try:
        acesso.db.flush()
    except IntegrityError as erro:
        raise HTTPException(409, "Já existe um usuário com este e-mail.") from erro
    acesso.registrar(
        "criou",
        "usuario",
        usuario.id,
        depois={"nome": usuario.nome, "email": usuario.email, "papel": usuario.papel},
    )
    return UsuarioVisto.model_validate(usuario)


def _travar_gerentes(db: Session) -> set[UUID]:
    """Segura os gerentes ativos até o fim da transação, sempre na mesma ordem.

    Sem isso, dois gerentes tirando um ao outro ao mesmo tempo deixariam a empresa sem nenhum.
    """
    return set(
        db.scalars(
            select(Usuario.id)
            .where(Usuario.papel == Papel.GERENTE, Usuario.ativo)
            .order_by(Usuario.id)
            .with_for_update()
        )
    )


@rotas.patch("/{usuario_id}", responses={404: {"model": Erro}, 409: {"model": Erro}})
def mudar(usuario_id: UUID, dados: UsuarioMudado, acesso: Gerente) -> UsuarioVisto:
    db = acesso.db
    gerentes = _travar_gerentes(db)
    usuario = db.get(
        Usuario, (acesso.empresa.id, usuario_id), with_for_update=True, populate_existing=True
    )
    if usuario is None:
        raise HTTPException(404, "Usuário não encontrado.")

    depois = {
        campo: valor
        for campo, valor in dados.model_dump(exclude_none=True).items()
        if valor != getattr(usuario, campo)
    }
    if not depois:
        return UsuarioVisto.model_validate(usuario)

    antes = {campo: getattr(usuario, campo) for campo in depois}
    for campo, valor in depois.items():
        setattr(usuario, campo, valor)
    continua_gerente = usuario.ativo and usuario.papel == Papel.GERENTE
    if gerentes == {usuario.id} and not continua_gerente:
        raise HTTPException(409, "A empresa precisa de pelo menos um gerente ativo.")

    if not usuario.ativo:
        db.execute(
            delete(Sessao).where(
                Sessao.empresa_id == acesso.empresa.id, Sessao.usuario_id == usuario.id
            )
        )
    acesso.registrar("mudou", "usuario", usuario.id, antes=antes, depois=depois)
    return UsuarioVisto.model_validate(usuario)
