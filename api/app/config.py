from pydantic import SecretStr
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
    # Sem a chave, a leitura com IA fica desligada e os exemplos usam a resposta gravada.
    groq_api_key: SecretStr | None = None
    modelo_da_ia: str = "openai/gpt-oss-120b"
    # A conta grátis dá 100 chamadas e 200 mil tokens por dia, 10 chamadas e 8 mil tokens por
    # minuto. O leitor fica com menos da metade do dia, para sobrar para o que ainda vem.
    leituras_por_dia: int = 45
    leituras_por_visitante: int = 3
    novas_tentativas_por_dia: int = 5
    tokens_por_dia: int = 200_000
    chamadas_por_minuto: int = 10
    tokens_por_minuto: int = 8_000
    # O commit que está no ar.
    versao: str = "local"


class ConfigDoDono(Config):
    """Só para preparar o banco. A API nunca recebe o endereço do dono das tabelas."""

    database_url_dono: str
