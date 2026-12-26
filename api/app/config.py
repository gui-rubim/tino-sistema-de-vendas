from pydantic_settings import BaseSettings


class Config(BaseSettings):
    """Lida das variáveis de ambiente."""

    database_url: str
