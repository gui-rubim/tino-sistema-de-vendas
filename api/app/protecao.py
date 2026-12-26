from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers


def _veio_de_outro_site(cabecalhos: Headers, site: str | None) -> bool:
    """O navegador preenche estes cabeçalhos, e a página que faz o pedido não consegue mudar."""
    if relacao := cabecalhos.get("sec-fetch-site"):
        return relacao not in ("same-origin", "none")
    # Navegador antigo. Sem nenhum dos dois, não é navegador e não há cookie de ninguém para usar.
    if origem := cabecalhos.get("origin"):
        # Não usa X-Forwarded-Host: cada intermediário no caminho pode trocar o valor.
        return origem != site and urlsplit(origem).netloc != cabecalhos.get("host")
    return False


async def proteger(request: Request, seguir: Callable[[Request], Awaitable[Response]]) -> Response:
    site = request.app.state.endereco_do_site
    if request.method not in ("GET", "HEAD") and _veio_de_outro_site(request.headers, site):
        return JSONResponse({"detail": "Pedido recusado: veio de outro site."}, status_code=403)
    resposta = await seguir(request)
    # As respostas são de quem está logado: ninguém no caminho pode guardar uma cópia.
    resposta.headers["Cache-Control"] = "no-store"
    return resposta
