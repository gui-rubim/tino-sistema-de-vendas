"""Mede quanto o leitor de pedidos acerta e escreve a tabela em Markdown.

Uso, dentro de api/ e com um PostgreSQL (o endereço em DATABASE_URL):

    python -m avaliacao.medir                    mede com as leituras gravadas
    python -m avaliacao.medir --detalhes         mostra também cada item que não saiu certo
    python -m avaliacao.medir --gravar           antes, pede à IA as leituras que faltam
    python -m avaliacao.medir --gravar --prova   inclui a prova guardada. Só uma vez, no fim

A tabela publicada é a saída deste comando em RESULTADO.md, e um teste confere se está em dia.

As leituras da IA ficam gravadas em respostas/. Medir de novo não gasta cota, e corrigir o pedido
certo de uma mensagem não pede outra leitura. Cada mensagem passa pelo mesmo caminho de uma de
verdade, com os dados de exemplo, em uma transação desfeita no fim.
"""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.banco import criar_engine
from app.conferencia import Duvida
from app.config import Config
from app.empresas import criar_empresa
from app.exemplo import encher
from app.ia import PROMPT, VERSAO_DO_PROMPT, FalhaDaIA, MensagemLida, Resposta, criar_leitor
from app.leituras import concluir, hash_do_texto
from app.modelos import (
    Cliente,
    ItemDaMensagem,
    Leitura,
    Mensagem,
    OrigemDaMensagem,
    Produto,
    StatusDaLeitura,
)
from avaliacao.gabarito import CONJUNTOS, PASTA, PROVAS, RECEBIDAS_EM, Caso, ler_casos
from avaliacao.notas import Lido, Nota, Resultado, comparar
from avaliacao.sem_ia import LeitorSemIA

RESPOSTAS = Path(__file__).parent / "respostas"
SEM_IA = "sem IA"
# A conta grátis aceita 8 mil tokens por minuto, e a mais longa usa uns 3 mil.
ENTRE_CHAMADAS = 12


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()[:12]


# As leituras gravadas


@dataclass(frozen=True)
class Gravacao:
    """As leituras de um modelo com uma versão do prompt, por mensagem."""

    modelo: str
    versao: str

    @property
    def arquivo(self) -> Path:
        return RESPOSTAS / f"{self.modelo.split('/')[-1]}-{self.versao}.json"

    @property
    def nome(self) -> str:
        nome = f"{self.modelo.split('/')[-1]}, prompt {self.versao}"
        return f"{nome} (no ar)" if self.no_ar else nome

    @property
    def no_ar(self) -> bool:
        usado: str = Config.model_fields["modelo_da_ia"].default
        return (self.modelo, self.versao) == (usado, VERSAO_DO_PROMPT)

    def abrir(self) -> dict[str, Any]:
        if not self.arquivo.exists():
            return {
                "modelo": self.modelo,
                "versao_do_prompt": self.versao,
                "prompt": PROMPT,
                "leituras": {},
            }
        gravado: dict[str, Any] = json.loads(self.arquivo.read_text())
        return gravado

    def ler(self, casos: Sequence[Caso]) -> dict[str, Resposta | None] | None:
        """Nada, se faltar alguma. Uma mensagem com o texto mudado também conta como falta."""
        leituras = self.abrir()["leituras"]
        lidas: dict[str, Resposta | None] = {}
        for caso in casos:
            gravada = leituras.get(caso.id)
            if not gravada or gravada["texto"] != _hash(caso.texto):
                return None
            lidas[caso.id] = (
                Resposta(
                    MensagemLida.model_validate(gravada["lida"]),
                    self.modelo,
                    gravada["tokens"],
                    gravada["duracao_ms"],
                )
                if gravada["lida"]
                else None
            )
        return lidas


def todas_as_gravacoes() -> list[Gravacao]:
    abertas = [json.loads(arquivo.read_text()) for arquivo in sorted(RESPOSTAS.glob("*.json"))]
    gravacoes = [Gravacao(gravado["modelo"], gravado["versao_do_prompt"]) for gravado in abertas]
    return sorted(gravacoes, key=lambda gravacao: not gravacao.no_ar)


def gravar(casos: Sequence[Caso], config: Config) -> None:
    leitor = criar_leitor(config)
    if leitor is None:
        raise SystemExit("Falta a GROQ_API_KEY.")
    gravacao = Gravacao(config.modelo_da_ia, VERSAO_DO_PROMPT)
    gravado = gravacao.abrir()
    faltam = [caso for caso in casos if gravacao.ler([caso]) is None]
    for i, caso in enumerate(faltam):
        resposta = None
        for tentativa in range(3):
            if i or tentativa:
                time.sleep(ENTRE_CHAMADAS)
            try:
                resposta = leitor.ler(caso.texto)
                break
            except FalhaDaIA as falha:
                if falha.motivo == "ilegivel":
                    break
                if tentativa == 2 or not falha.esperar or falha.esperar > 120:
                    raise SystemExit(
                        f"A IA parou em {caso.id}: {falha.motivo}. O que já foi lido está salvo."
                    ) from None
                time.sleep(falha.esperar)
        gravado["leituras"][caso.id] = {
            "texto": _hash(caso.texto),
            "tokens": resposta.tokens if resposta else 0,
            "duracao_ms": resposta.duracao_ms if resposta else 0,
            "lida": resposta.lida.model_dump(mode="json") if resposta else None,
        }
        # A cada uma, para não perder nem repetir chamada se parar no meio.
        gravacao.arquivo.write_text(json.dumps(gravado, ensure_ascii=False, indent=1) + "\n")
        print(f"{i + 1} de {len(faltam)}: {caso.id}", file=sys.stderr)


# O caminho de verdade


@dataclass(frozen=True)
class Medido:
    caso: Caso
    notas: list[Nota]
    entrega: str | None
    resposta: Resposta | None


class Distribuidora:
    """Uma empresa com os dados de exemplo, que só existe durante a medição."""

    def __init__(self, db: Session) -> None:
        self._db = db
        empresa, pessoa = criar_empresa(
            db,
            nome="Avaliação",
            apelido=f"avaliacao-{uuid4().hex[:12]}",
            gerente="Avaliação",
            email="avaliacao@exemplo.example",
            senha_hash=None,
        )
        self._empresa_id, self._pessoa_id = empresa.id, pessoa.id
        encher(db, empresa.id, RECEBIDAS_EM)
        self._clientes = {
            cliente.nome: cliente.id
            for cliente in db.scalars(select(Cliente).where(Cliente.empresa_id == empresa.id))
        }
        self._produtos: dict[UUID, Produto] = {
            produto.id: produto
            for produto in db.scalars(select(Produto).where(Produto.empresa_id == empresa.id))
        }

    def medir(self, caso: Caso, resposta: Resposta | None) -> Medido:
        if resposta is None:
            # A IA não conseguiu ler, e a pessoa é avisada: tudo é montado à mão.
            motivo = "a IA não leu a mensagem"
            notas = [Nota(Resultado.A_TOA, certo, None, motivo) for certo in caso.certos]
            return Medido(caso, notas, None, None)
        mensagem = Mensagem(
            empresa_id=self._empresa_id,
            cliente_id=self._clientes[caso.cliente],
            recebida_por=self._pessoa_id,
            origem=OrigemDaMensagem.TEXTO,
            texto=caso.texto,
            texto_hash=hash_do_texto(caso.texto),
            recebida_em=RECEBIDAS_EM,
        )
        self._db.add(mensagem)
        self._db.flush()
        leitura = Leitura(
            empresa_id=self._empresa_id, mensagem_id=mensagem.id, status=StatusDaLeitura.NA_FILA
        )
        self._db.add(leitura)
        self._db.flush()
        concluir(self._db, leitura, resposta)
        itens = self._db.scalars(
            select(ItemDaMensagem)
            .where(
                ItemDaMensagem.empresa_id == self._empresa_id,
                ItemDaMensagem.mensagem_id == mensagem.id,
            )
            .order_by(ItemDaMensagem.id)
        )
        entrega = leitura.entrega.isoformat() if leitura.entrega else None
        if leitura.entrega_pedida and not entrega:
            entrega = "?"
        notas = comparar(caso.certos, [self._ver(item) for item in itens])
        return Medido(caso, notas, entrega, resposta)

    def _ver(self, item: ItemDaMensagem) -> Lido:
        produto = self._produtos[item.produto_id] if item.produto_id else None
        return Lido(
            trecho=item.trecho,
            produto=produto.codigo if produto else None,
            quantidade=item.quantidade,
            medida=item.medida,
            duvidas=frozenset(Duvida(duvida) for duvida in item.duvidas),
            opcoes=frozenset(self._produtos[id_].codigo for id_ in item.opcoes),
        )


@contextmanager
def distribuidora(config: Config) -> Iterator[Distribuidora]:
    engine = criar_engine(config.database_url)
    try:
        with Session(engine) as db:
            yield Distribuidora(db)
            db.rollback()
    finally:
        engine.dispose()


def medir_tudo(casos: Sequence[Caso], config: Config) -> dict[str, list[Medido]]:
    """Cada modelo com as leituras completas e o leitor sem IA."""
    leitores = {
        gravacao.nome: lidas
        for gravacao in todas_as_gravacoes()
        if (lidas := gravacao.ler(casos)) is not None
    }
    if not leitores:
        return {}
    sem_ia = LeitorSemIA()
    leitores[SEM_IA] = {caso.id: sem_ia.ler(caso.texto) for caso in casos}
    with distribuidora(config) as lugar:
        return {
            nome: [lugar.medir(caso, lidas[caso.id]) for caso in casos]
            for nome, lidas in leitores.items()
        }


# A tabela


def _parte(quantos: int, total: int) -> str:
    return f"{quantos} de {total} ({100 * quantos / total:.0f}%)" if total else "-"


def _coluna(medidos: Sequence[Medido]) -> dict[str, str]:
    notas = [nota for medido in medidos for nota in medido.notas]
    contas = Counter(nota.resultado for nota in notas)
    certos = [certo for medido in medidos for certo in medido.caso.certos]
    claros = sum(1 for certo in certos if not certo.perguntas)
    com_pedido_claro = [
        medido
        for medido in medidos
        if medido.caso.certos and not any(certo.perguntas for certo in medido.caso.certos)
    ]
    prontos = sum(
        all(nota.resultado == Resultado.CERTO for nota in medido.notas)
        for medido in com_pedido_claro
    )
    sem_pedido = [medido for medido in medidos if not medido.caso.certos]
    com_prazo = [medido for medido in medidos if medido.caso.entrega or medido.entrega]
    respostas = [medido.resposta for medido in medidos if medido.resposta]
    tokens = sum(resposta.tokens for resposta in respostas) / max(len(respostas), 1)
    segundos = sum(resposta.duracao_ms for resposta in respostas) / max(len(respostas), 1) / 1000
    return {
        "**Erro silencioso**": f"**{_parte(contas[Resultado.SILENCIOSO], len(certos))}**",
        "Itens certos": _parte(contas[Resultado.CERTO], claros),
        "Perguntou quando devia": _parte(contas[Resultado.PERGUNTOU], len(certos) - claros),
        "Perguntou à toa": _parte(contas[Resultado.A_TOA], claros),
        "Pedidos prontos, sem correção": _parte(prontos, len(com_pedido_claro)),
        "Viu que não era pedido": _parte(
            sum(not medido.notas for medido in sem_pedido), len(sem_pedido)
        ),
        "Data de entrega certa": _parte(
            sum(medido.entrega == medido.caso.entrega for medido in com_prazo), len(com_prazo)
        ),
        "Tokens por mensagem": f"{tokens:.0f}",
        "Tempo por mensagem": f"{segundos:.1f} s",
    }


def tabela(resultado: dict[str, list[Medido]]) -> str:
    colunas = {nome: _coluna(medidos) for nome, medidos in resultado.items()}
    linhas = [f"| | {' | '.join(colunas)} |", "|---" * (len(colunas) + 1) + "|"]
    for medida in next(iter(colunas.values())):
        linhas.append(f"| {medida} | {' | '.join(c[medida] for c in colunas.values())} |")
    return "\n".join(linhas)


def detalhes(resultado: dict[str, list[Medido]]) -> str:
    linhas = []
    for nome, medidos in resultado.items():
        linhas.append(f"\n### {nome}\n")
        for medido in medidos:
            errados = [
                nota
                for nota in medido.notas
                if nota.resultado in (Resultado.SILENCIOSO, Resultado.A_TOA)
            ]
            for nota in errados:
                certo = nota.certo.escrito if nota.certo else "-"
                lido = f'"{nota.lido.trecho}" virou {_resumo(nota.lido)}' if nota.lido else "-"
                linhas.append(
                    f"- {medido.caso.id}: **{nota.resultado}**, {nota.motivo}."
                    f" Certo: {certo}. Lido: {lido}"
                )
            if medido.entrega != medido.caso.entrega:
                linhas.append(
                    f"- {medido.caso.id}: entrega {medido.entrega}, certo {medido.caso.entrega}"
                )
    return "\n".join(linhas)


def _resumo(lido: Lido) -> str:
    return f"{lido.quantidade or '?'} {lido.medida or '?'} de {lido.produto or '?'}"


TITULOS = {
    "ajuste": "As 28 mensagens de ajuste",
    "prova-1": "A primeira prova: 12 mensagens",
    "prova-2": "A segunda prova: 12 mensagens novas",
}
OTIMISTA = "O leitor foi melhorado olhando para elas, então o resultado aqui é otimista."
DEPOIS = (
    "As mesmas mensagens com o leitor de hoje. Ele foi corrigido com o que esta prova mostrou, "
    "então este resultado também é otimista."
)


def _guardada(prova: str) -> Path:
    """A tabela da prova como saiu na primeira vez. Não muda quando o leitor melhora."""
    return PASTA / "provas" / f"{prova}.md"


def guardar_provas(config: Config) -> None:
    for prova in PROVAS:
        if not _guardada(prova).exists():
            resultado = medir_tudo(ler_casos([prova]), config)
            _guardada(prova).write_text(
                f"Medida uma vez, em {date.today().isoformat()}, antes de qualquer ajuste olhando "
                f"para ela. É a medida honesta.\n\n{tabela(resultado)}\n"
            )


def relatorio(config: Config, *, com_detalhes: bool = False) -> str:
    """Só entra o conjunto que já foi lido pela IA."""
    partes = ["# Quanto o leitor de pedidos acerta"]
    for conjunto in CONJUNTOS:
        resultado = medir_tudo(ler_casos([conjunto]), config)
        if not resultado:
            continue
        partes.append(f"## {TITULOS[conjunto]}")
        if conjunto in PROVAS:
            guardada = _guardada(conjunto).read_text().strip()
            partes.append(guardada)
            if tabela(resultado) not in guardada:
                partes += ["### Depois das correções", DEPOIS, tabela(resultado)]
        else:
            partes += [OTIMISTA, tabela(resultado)]
        if com_detalhes:
            partes.append(detalhes(resultado))
    return "\n\n".join(partes) + "\n"


def main() -> None:
    leitor = argparse.ArgumentParser(description="Mede quanto o leitor de pedidos acerta.")
    leitor.add_argument("--gravar", action="store_true", help="pede à IA o que falta")
    leitor.add_argument("--prova", action="store_true", help="com --gravar, lê a prova guardada")
    leitor.add_argument("--detalhes", action="store_true", help="mostra o que não saiu certo")
    pedido = leitor.parse_args()
    config = Config()
    if pedido.gravar:
        gravar(ler_casos(CONJUNTOS if pedido.prova else CONJUNTOS[:1]), config)
        if pedido.prova:
            guardar_provas(config)
    print(relatorio(config, com_detalhes=pedido.detalhes), end="")


if __name__ == "__main__":
    main()
