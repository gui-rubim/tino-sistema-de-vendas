"""Lê os exemplos com a IA de verdade e salva as respostas em app/exemplos/leituras.json.

Uso: GROQ_API_KEY=... python -m app.gravar_leituras

Rode de novo quando o prompt, o modelo ou um exemplo mudar. Gasta uma chamada por exemplo.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from app.config import Config
from app.exemplo_dados import MENSAGENS
from app.ia import VERSAO_DO_PROMPT, criar_leitor
from app.mensagens import texto_do_exemplo

ARQUIVO = Path(__file__).parent / "exemplos" / "leituras.json"


def main() -> None:
    leitor = criar_leitor(Config())
    if leitor is None:
        raise SystemExit("Falta a GROQ_API_KEY.")
    gravadas = {}
    for nome in MENSAGENS:
        resposta = leitor.ler(texto_do_exemplo(nome))
        gravadas[nome] = {
            "modelo": resposta.modelo,
            "versao_do_prompt": VERSAO_DO_PROMPT,
            "gravada_em": datetime.now(UTC).date().isoformat(),
            "lida": resposta.lida.model_dump(mode="json"),
        }
        print(f"{nome}: {resposta.tokens} tokens em {resposta.duracao_ms} ms")
    ARQUIVO.write_text(json.dumps(gravadas, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
