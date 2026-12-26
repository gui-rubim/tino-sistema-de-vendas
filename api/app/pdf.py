"""Tira o texto de um PDF, sem IA.

O arquivo vem de fora e pode ter sido feito para travar o leitor. Por isso ele é lido em outro
processo, com tempo e memória limitados: se algo der errado, só ele morre.
"""

import resource
import subprocess
import sys
from collections.abc import Iterator
from io import BytesIO
from typing import Annotated

from fastapi import Depends

MAIOR_ARQUIVO = 1024 * 1024
MAIS_PAGINAS = 10
SEGUNDOS = 10
# Um PDF comum usa uns 70 MB. Dois no limite ainda cabem nos 512 MB do contêiner, com a API.
MEMORIA = 160 * 1024 * 1024

# O processo filho avisa o motivo pelo código de saída.
_MOTIVOS = {
    10: "Este arquivo não é um PDF ou está quebrado.",
    11: "Este PDF tem senha. Tire a senha ou cole o texto.",
    12: f"Este PDF tem mais de {MAIS_PAGINAS} páginas.",
    13: "Este PDF só tem imagem, sem texto para copiar. Digite o pedido.",
}


class PdfRecusado(Exception):
    pass


def tirar_texto(arquivo: bytes) -> str:
    if not arquivo.startswith(b"%PDF-"):
        raise PdfRecusado(_MOTIVOS[10])
    try:
        filho = subprocess.run(
            [sys.executable, "-m", "app.pdf"],
            input=arquivo,
            capture_output=True,
            timeout=SEGUNDOS,
        )
    except subprocess.TimeoutExpired as erro:
        raise PdfRecusado("Este PDF demorou demais para abrir. Cole o texto.") from erro
    if filho.returncode:
        raise PdfRecusado(_MOTIVOS.get(filho.returncode, _MOTIVOS[10]))
    return filho.stdout.decode()


def _vaga() -> Iterator[None]:
    yield


# Cada leitura abre um processo. Muitas juntas derrubariam a API.
VagaParaPdf = Annotated[None, Depends(_vaga, scope="function", max_concurrency=2)]


def _ler(arquivo: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        pdf = PdfReader(BytesIO(arquivo))
        if pdf.is_encrypted:
            sys.exit(11)
        if len(pdf.pages) > MAIS_PAGINAS:
            sys.exit(12)
        texto = "\n".join(pagina.extract_text() for pagina in pdf.pages)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        sys.exit(10)
    # O banco não aceita o caractere nulo, e os outros de controle não servem para nada.
    limpo = "".join(letra for letra in texto if letra >= " " or letra == "\n")
    linhas = [" ".join(linha.split()) for linha in limpo.splitlines()]
    texto = "\n".join(linha for linha in linhas if linha)
    if not any(letra.isalpha() for letra in texto):
        sys.exit(13)
    return texto


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (MEMORIA, MEMORIA))
    resource.setrlimit(resource.RLIMIT_CPU, (SEGUNDOS, SEGUNDOS))
    sys.stdout.buffer.write(_ler(sys.stdin.buffer.read()).encode())
