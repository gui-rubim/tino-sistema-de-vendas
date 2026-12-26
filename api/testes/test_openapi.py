from app.exportar_openapi import ARQUIVO, gerar


def test_contrato_gravado_esta_em_dia_com_a_api() -> None:
    assert ARQUIVO.read_text(encoding="utf-8") == gerar(), (
        "Rode `uv run python -m app.exportar_openapi` e depois `npm run tipos` no frontend."
    )
