"""Cria uma empresa e o primeiro gerente. A senha é pedida na hora e não aparece na tela.

Uso: python -m app.criar_empresa --nome "Papelaria Exemplo" --apelido exemplo \\
        --gerente "Ana" --email ana@exemplo.com [--com-exemplos]
"""

import argparse
from getpass import getpass

from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.banco import criar_engine
from app.campos import Apelido, Email, Nome, SenhaNova
from app.config import Config
from app.empresas import criar_empresa
from app.exemplo import encher
from app.senhas import gerar_hash


class EmpresaNova(BaseModel):
    nome: Nome
    apelido: Apelido
    gerente: Nome
    email: Email
    senha: SenhaNova


def main() -> None:
    leitor = argparse.ArgumentParser(description="Cria uma empresa e o primeiro gerente.")
    for campo in ("nome", "apelido", "gerente", "email"):
        leitor.add_argument(f"--{campo}", required=True)
    leitor.add_argument(
        "--com-exemplos", action="store_true", help="já vem com produtos e clientes inventados"
    )
    dados = vars(leitor.parse_args())
    com_exemplos = dados.pop("com_exemplos")
    try:
        nova = EmpresaNova(**dados, senha=getpass("Senha do gerente (10 letras ou mais): "))
    except ValidationError as erro:
        # Sem o texto do Pydantic, que repetiria a senha digitada.
        campos = ", ".join(str(item["loc"][0]) for item in erro.errors())
        raise SystemExit(f"Confira: {campos}.") from None

    try:
        with Session(criar_engine(Config().database_url)) as db, db.begin():
            empresa, _ = criar_empresa(
                db,
                nome=nova.nome,
                apelido=nova.apelido,
                gerente=nova.gerente,
                email=nova.email,
                senha_hash=gerar_hash(nova.senha),
            )
            if com_exemplos:
                encher(db, empresa.id)
    except IntegrityError:
        raise SystemExit(f"Já existe uma empresa com o apelido {nova.apelido}.") from None
    print(f"Empresa {nova.apelido} criada. Entre com {nova.email}.")


if __name__ == "__main__":
    main()
