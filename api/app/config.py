from pydantic_settings import BaseSettings


class Config(BaseSettings):
    """Lida das variáveis de ambiente."""

    database_url: str
    # Onde o site abre, quando não é no mesmo endereço em que a API recebe os pedidos.
    endereco_do_site: str | None = None
    # A Vercel manda este valor em cada pedido, e só ela o conhece (ver app/protecao.py).
    segredo_do_site: str | None = None
    # Uma rede sozinha abre até 240 cópias por dia e não enche a demonstração. Cheia, com 300
    # cópias valendo e outras 300 esperando a limpeza, ela ocupa uns 150 MB do 1 GB do banco.
    copias_por_hora: int = 10
    copias_ao_mesmo_tempo: int = 300
    # O commit que está no ar.
    versao: str = "local"


class ConfigDoDono(Config):
    """Só para preparar o banco. A API nunca recebe o endereço do dono das tabelas."""

    database_url_dono: str
