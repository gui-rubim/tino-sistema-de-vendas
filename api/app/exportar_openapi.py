"""Grava o contrato da API em openapi.json, de onde saem os tipos do site.

Uso: uv run python -m app.exportar_openapi
"""

import json
from pathlib import Path

from app.config import Config
from app.main import criar_app

ARQUIVO = Path(__file__).parent.parent / "openapi.json"


def gerar() -> str:
    # O endereço não é usado: gerar o contrato não abre conexão com o banco.
    app = criar_app(Config(database_url="postgresql://localhost/tino"))
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    ARQUIVO.write_text(gerar(), encoding="utf-8")
