"""PDF que vem de fora: escaneado, com senha, quebrado, comprido ou feito para travar."""

import zlib
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from app import pdf
from app.pdf import MAIOR_ARQUIVO, MAIS_PAGINAS, PdfRecusado, tirar_texto
from testes.conftest import EmpresaDeTeste, nova_chave

EXEMPLO = (Path(pdf.__file__).parent / "exemplos" / "lista-de-compras.pdf").read_bytes()


def _gravar(escritor: PdfWriter) -> bytes:
    saida = BytesIO()
    escritor.write(saida)
    return saida.getvalue()


def _em_branco(paginas: int) -> bytes:
    escritor = PdfWriter()
    for _ in range(paginas):
        escritor.add_blank_page(595, 842)
    return _gravar(escritor)


def _com_senha() -> bytes:
    escritor = PdfWriter(clone_from=PdfReader(BytesIO(EXEMPLO)))
    escritor.encrypt("segredo", algorithm="RC4-128")
    return _gravar(escritor)


def _bomba() -> bytes:
    """Menos de 1 MB que vira 900 MB ao abrir."""
    escritor = PdfWriter()
    pagina = escritor.add_blank_page(595, 842)
    conteudo = DecodedStreamObject()
    conteudo.set_data(b"MARCA")
    pagina[NameObject("/Contents")] = escritor._add_object(conteudo)
    cheio = zlib.compress(b" " * 900_000_000, 9)
    cru = _gravar(escritor)
    return cru.replace(b"/Length 5", b"/Filter /FlateDecode /Length %d" % len(cheio)).replace(
        b"MARCA", cheio
    )


def test_texto_do_pdf_sai_inteiro() -> None:
    linhas = tirar_texto(EXEMPLO).splitlines()
    assert linhas[0] == "Colégio Monte Sereno"
    assert "4 caixas PAP-A4-75 Papel sulfite A4 75 g" in linhas
    assert linhas[-1] == "Entregar na portaria dos fundos."


@pytest.mark.parametrize(
    ("arquivo", "motivo"),
    [
        (b"", "não é um PDF"),
        (b"<html>oi</html>", "não é um PDF"),
        (b"%PDF-1.7\nlixo", "não é um PDF"),
        (EXEMPLO[: len(EXEMPLO) // 3], "não é um PDF"),
        (_com_senha(), "tem senha"),
        (_em_branco(1), "só tem imagem"),
        (_em_branco(MAIS_PAGINAS + 1), "mais de 10 páginas"),
    ],
    ids=["vazio", "html", "lixo", "cortado", "com senha", "escaneado", "comprido"],
)
def test_pdf_recusado_diz_por_que(arquivo: bytes, motivo: str) -> None:
    with pytest.raises(PdfRecusado, match=motivo):
        tirar_texto(arquivo)


def test_pdf_que_enche_a_memoria_so_derruba_o_processo_dele() -> None:
    bomba = _bomba()
    assert len(bomba) < MAIOR_ARQUIVO
    with pytest.raises(PdfRecusado):
        tirar_texto(bomba)


def test_pdf_que_demora_e_interrompido(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf, "SEGUNDOS", 0.001)
    with pytest.raises(PdfRecusado, match="demorou demais"):
        tirar_texto(EXEMPLO)


@pytest.mark.parametrize(
    ("arquivo", "status"),
    [(_em_branco(1), 422), (b"%PDF-" + b"x" * MAIOR_ARQUIVO, 413)],
    ids=["escaneado", "grande"],
)
def test_rota_do_pdf_recusa(empresa: EmpresaDeTeste, arquivo: bytes, status: int) -> None:
    resposta = empresa.cliente().post(
        "/api/mensagens/pdf",
        params={"cliente_id": str(empresa.comprador.id)},
        content=arquivo,
        headers={"Content-Type": "application/pdf"} | nova_chave(),
    )
    assert resposta.status_code == status, resposta.text
