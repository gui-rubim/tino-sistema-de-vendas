from pydantic_settings import BaseSettings


class Config(BaseSettings):
    """Lida das variáveis de ambiente."""

    database_url: str
    # Onde o site abre, quando não é no mesmo endereço em que a API recebe os pedidos.
    endereco_do_site: str | None = None


class ConfigDoDono(Config):
    """Só para preparar o banco. A API nunca recebe o endereço do dono das tabelas."""

    database_url_dono: str
