from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.banco import informar_empresa
from app.modelos import Empresa, Evento, Papel, Usuario


def criar_empresa(
    db: Session,
    *,
    nome: str,
    apelido: str,
    gerente: str,
    email: str,
    senha_hash: str | None,
    vence_em: datetime | None = None,
) -> tuple[Empresa, Usuario]:
    """Cria a empresa e o primeiro gerente. Com data para vencer, é uma demonstração."""
    empresa = Empresa(
        nome=nome, apelido=apelido, demonstracao=vence_em is not None, vence_em=vence_em
    )
    db.add(empresa)
    db.flush()
    informar_empresa(db, empresa.id)

    usuario = Usuario(
        empresa_id=empresa.id, nome=gerente, email=email, senha_hash=senha_hash, papel=Papel.GERENTE
    )
    db.add(usuario)
    db.flush()

    depois: dict[str, Any] = {"nome": nome, "apelido": apelido, "gerente": email}
    db.add(
        Evento(
            empresa_id=empresa.id,
            acao="criou",
            alvo="empresa",
            alvo_id=empresa.id,
            depois=depois,
        )
    )
    return empresa, usuario
