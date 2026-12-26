from collections.abc import Awaitable, Callable
from ipaddress import ip_address, ip_network
from secrets import compare_digest
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

from app.config import Config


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
    config: Config = request.app.state.config
    if request.method not in ("GET", "HEAD") and _veio_de_outro_site(
        request.headers, config.endereco_do_site
    ):
        return JSONResponse({"detail": "Pedido recusado: veio de outro site."}, status_code=403)
    resposta = await seguir(request)
    # As respostas são de quem está logado: ninguém no caminho pode guardar uma cópia.
    resposta.headers["Cache-Control"] = "no-store"
    return resposta


def rede_de_quem_pede(request: Request) -> str:
    """De onde a pessoa está acessando, para limitar o uso por lugar.

    Só vale quando o pedido prova que passou pela Vercel, que confere o endereço. A API também
    pode ser chamada sem passar por ela, e aí o cabeçalho diria qualquer coisa: esses pedidos
    dividem um limite só.
    """
    config: Config = request.app.state.config
    recebido = request.headers.get("x-tino-segredo", "")
    if config.segredo_do_site and compare_digest(
        recebido.encode(), config.segredo_do_site.encode()
    ):
        try:
            endereco = ip_address(request.headers.get("x-vercel-forwarded-for", ""))
        except ValueError:
            return "direto"
        # Em IPv6, uma casa recebe um bloco inteiro e pode trocar de endereço à vontade.
        return str(ip_network((endereco, 64 if endereco.version == 6 else 32), strict=False))
    return "direto"
