"""Do texto do cliente ao rascunho: receber, ver o que foi lido, responder as dúvidas e criar."""

import hashlib
from datetime import date, datetime
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query, Request
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
)
from sqlalchemy import func, select

from app import cota, respostas
from app import exemplo_dados as dados
from app.acesso import Acesso, exigir
from app.campos import Erro, Nome, com_linhas
from app.conferencia import Duvida
from app.config import Config
from app.embalagem import Medida, em_unidades
from app.fila import Trabalhador
from app.leituras import hash_do_texto, leitura_atual, pedir_leitura
from app.listas import Filtro, Pagina, contem, paginar
from app.modelos import (
    AchadoPor,
    Cliente,
    Estoque,
    ItemDaMensagem,
    Leitura,
    Mensagem,
    OrigemDaMensagem,
    Pedido,
    PrecoDoCliente,
    Produto,
    StatusDaLeitura,
    StatusDoPedido,
)
from app.pdf import MAIOR_ARQUIVO, PdfRecusado, VagaParaPdf, tirar_texto
from app.pedidos import PedidoVisto, ver_pedido
from app.permissoes import Permissao
from app.protecao import rede_de_quem_pede
from app.repeticao import Chave, uma_vez

# A mensagem e a resposta precisam caber nos 8 mil tokens por minuto da IA.
MAIOR_TEXTO = 4_000

rotas = APIRouter(
    prefix="/mensagens",
    tags=["mensagens"],
    responses={401: {"model": Erro}, 403: {"model": Erro}},
)
Edicao = Annotated[Acesso, exigir(Permissao.EDITAR_PEDIDO)]
PODE_FALHAR: dict[int | str, dict[str, Any]] = {404: {"model": Erro}, 409: {"model": Erro}}
PODE_RECUSAR = PODE_FALHAR | {429: {"model": Erro}, 503: {"model": Erro}}

ERROS = {
    "cota": "A cota de leituras com IA acabou por hoje.",
    "demorou": "A IA demorou demais para responder.",
    "fora_do_ar": "A IA está fora do ar.",
    "ilegivel": "A IA não conseguiu ler a mensagem inteira. Divida em partes menores.",
    "recusada": "A IA recusou a leitura.",
}


class MensagemNova(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cliente_id: UUID
    texto: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAIOR_TEXTO),
        AfterValidator(com_linhas),
    ]


class ExemploEscolhido(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exemplo: Nome


class Exemplo(BaseModel):
    exemplo: str
    titulo: str
    cliente_id: UUID
    cliente: str
    origem: OrigemDaMensagem
    texto: str


class ProdutoDaVenda(BaseModel):
    id: UUID
    codigo: str
    nome: str
    unidade: str
    embalagem: str
    unidades_por_embalagem: int
    preco: Decimal = Field(description="O que vale para este cliente, por unidade.")
    disponivel: int = Field(description="Em unidades.")


class ItemDaMensagemVisto(BaseModel):
    id: UUID
    trecho: str
    produto: ProdutoDaVenda | None
    achado_por: AchadoPor | None
    quantidade: int | None
    medida: Medida | None
    unidades: int | None = Field(description="A quantidade em unidades, quando já dá para saber.")
    preco_citado: Decimal | None
    preco_diferente: bool = Field(description="O cliente citou um preço que não é o do sistema.")
    duvidas: list[Duvida]
    opcoes: list[ProdutoDaVenda]
    ignorado: bool
    respondido: bool


class LeituraVista(BaseModel):
    status: StatusDaLeitura
    erro: str | None
    gravada: bool = Field(description="Usou a resposta salva do exemplo, e não uma de agora.")
    modelo: str | None
    entrega_pedida: str | None = Field(description="Como o cliente escreveu.")
    entrega: date | None
    observacao: str | None
    descartados: list[str] = Field(description="O que a IA devolveu e não está na mensagem.")


class MensagemVista(BaseModel):
    id: UUID
    cliente_id: UUID
    cliente: str
    origem: OrigemDaMensagem
    exemplo: str | None
    texto: str
    recebida_em: datetime
    repetida_de: UUID | None = Field(description="A mesma mensagem, deste cliente, já hoje.")
    leitura: LeituraVista
    itens: list[ItemDaMensagemVisto]
    pedido_id: UUID | None


class MensagemNaLista(BaseModel):
    id: UUID
    cliente_id: UUID
    cliente: str
    comeco: str
    recebida_em: datetime
    status: StatusDaLeitura
    duvidas: int = Field(description="Quantos itens esperam resposta.")
    pedido_id: UUID | None


class DadosDoRascunho(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entrega: date | None = Field(None, description="Sem ela, vale a que foi lida na mensagem.")


# Ver


def _produtos(acesso: Acesso, cliente_id: UUID, ids: set[UUID]) -> dict[UUID, ProdutoDaVenda]:
    linhas = acesso.db.execute(
        select(Produto, Estoque, PrecoDoCliente.preco)
        .join(
            Estoque, (Estoque.empresa_id == Produto.empresa_id) & (Estoque.produto_id == Produto.id)
        )
        .outerjoin(
            PrecoDoCliente,
            (PrecoDoCliente.empresa_id == Produto.empresa_id)
            & (PrecoDoCliente.produto_id == Produto.id)
            & (PrecoDoCliente.cliente_id == cliente_id),
        )
        .where(Produto.id.in_(ids))
    )
    return {
        produto.id: ProdutoDaVenda(
            id=produto.id,
            codigo=produto.codigo,
            nome=produto.nome,
            unidade=produto.unidade,
            embalagem=produto.embalagem,
            unidades_por_embalagem=produto.unidades_por_embalagem,
            preco=proprio or produto.preco,
            disponivel=estoque.fisico - estoque.reservado,
        )
        for produto, estoque, proprio in linhas
    }


def _ver_item(item: ItemDaMensagem, produtos: dict[UUID, ProdutoDaVenda]) -> ItemDaMensagemVisto:
    produto = produtos[item.produto_id] if item.produto_id else None
    unidades = None
    if produto and item.quantidade and item.medida:
        unidades = em_unidades(item.quantidade, item.medida, produto.unidades_por_embalagem)
    return ItemDaMensagemVisto(
        id=item.id,
        trecho=item.trecho,
        produto=produto,
        achado_por=item.achado_por,
        quantidade=item.quantidade,
        medida=item.medida,
        unidades=unidades,
        preco_citado=item.preco_citado,
        preco_diferente=bool(
            produto
            and item.preco_citado
            and item.preco_citado
            not in (produto.preco, produto.preco * produto.unidades_por_embalagem)
        ),
        duvidas=[Duvida(duvida) for duvida in item.duvidas],
        opcoes=[produtos[id_] for id_ in item.opcoes if id_ in produtos],
        ignorado=item.ignorado,
        respondido=item.respondido_por is not None,
    )


def _ver(acesso: Acesso, mensagem: Mensagem) -> MensagemVista:
    leitura = leitura_atual(acesso.db, acesso.empresa.id, mensagem.id)
    itens = respostas.itens_de(acesso, mensagem)
    ids = {id_ for item in itens for id_ in (item.produto_id, *item.opcoes) if id_}
    produtos = _produtos(acesso, mensagem.cliente_id, ids)
    dia = func.date(func.timezone("America/Sao_Paulo", Mensagem.recebida_em))
    repetida_de = acesso.db.scalar(
        select(Mensagem.id)
        .where(
            Mensagem.texto_hash == mensagem.texto_hash,
            Mensagem.cliente_id == mensagem.cliente_id,
            Mensagem.id < mensagem.id,
            dia == select(dia).where(Mensagem.id == mensagem.id).scalar_subquery(),
        )
        .order_by(Mensagem.id)
        .limit(1)
    )
    return MensagemVista(
        id=mensagem.id,
        cliente_id=mensagem.cliente_id,
        cliente=acesso.achar(Cliente, mensagem.cliente_id, "Cliente").nome,
        origem=mensagem.origem,
        exemplo=mensagem.exemplo,
        texto=mensagem.texto,
        recebida_em=mensagem.recebida_em,
        repetida_de=repetida_de,
        leitura=LeituraVista(
            status=leitura.status,
            erro=ERROS[leitura.erro] if leitura.erro else None,
            gravada=leitura.gravada,
            modelo=leitura.modelo,
            entrega_pedida=leitura.entrega_pedida,
            entrega=leitura.entrega,
            observacao=leitura.observacao,
            descartados=leitura.descartados,
        ),
        itens=[_ver_item(item, produtos) for item in itens],
        pedido_id=respostas.pedido_de(acesso, mensagem),
    )


# Receber


class ParaLer:
    """O que as rotas de receber precisam além do acesso: a cota de quem pede e a fila."""

    def __init__(self, request: Request, depois: BackgroundTasks) -> None:
        self.config: Config = request.app.state.config
        self.trabalhador: Trabalhador | None = request.app.state.trabalhador
        rede = f"leitura\n{self.config.segredo_do_site}\n{rede_de_quem_pede(request)}"
        self.rede = hashlib.sha256(rede.encode()).digest()
        if self.trabalhador:
            # Depois da resposta, porque só então a leitura já está gravada na fila.
            depois.add_task(self.trabalhador.acordar)


Leitor = Annotated[ParaLer, Depends()]


def _pedir(acesso: Acesso, leitor: ParaLer, mensagem: Mensagem) -> None:
    ligada = leitor.trabalhador is not None
    try:
        pedir_leitura(
            acesso.db,
            leitor.config,
            mensagem,
            # Só o visitante da demonstração tem limite próprio.
            leitor.rede if acesso.empresa.demonstracao else None,
            ligada=ligada,
        )
    except cota.SemCota as erro:
        if not ligada:
            raise HTTPException(
                503, "A leitura com IA está desligada. Monte o pedido à mão."
            ) from erro
        quem = "Você já usou suas leituras com IA de hoje." if erro.do_visitante else ERROS["cota"]
        raise HTTPException(429, f"{quem} Use um exemplo ou monte o pedido à mão.") from erro


def _receber(
    acesso: Acesso,
    leitor: ParaLer,
    cliente_id: UUID,
    texto: str,
    origem: OrigemDaMensagem = OrigemDaMensagem.TEXTO,
    exemplo: str | None = None,
) -> MensagemVista:
    cliente = acesso.achar(Cliente, cliente_id, "Cliente")
    if not cliente.ativo:
        raise HTTPException(409, f"{cliente.nome} está desativado.")
    mensagem = Mensagem(
        empresa_id=acesso.empresa.id,
        cliente_id=cliente.id,
        recebida_por=acesso.usuario.id,
        origem=origem,
        exemplo=exemplo,
        texto=texto,
        texto_hash=hash_do_texto(texto),
    )
    acesso.db.add(mensagem)
    acesso.db.flush()
    _pedir(acesso, leitor, mensagem)
    # O texto fica só na mensagem, e não no histórico.
    acesso.registrar(
        "recebeu", "mensagem", mensagem.id, depois={"cliente": cliente.nome, "origem": origem}
    )
    return _ver(acesso, mensagem)


@rotas.post("", status_code=201, responses=PODE_RECUSAR)
def receber(nova: MensagemNova, acesso: Edicao, leitor: Leitor, chave: Chave) -> MensagemVista:
    """Guarda a mensagem e põe na fila da IA. A leitura aparece depois, na mesma mensagem."""
    return uma_vez(
        acesso,
        chave,
        "receber mensagem",
        nova,
        MensagemVista,
        lambda: _receber(acesso, leitor, nova.cliente_id, nova.texto),
    )


@rotas.post("/pdf", status_code=201, responses=PODE_RECUSAR, max_body_size=MAIOR_ARQUIVO)
def receber_pdf(
    cliente_id: Annotated[UUID, Query()],
    arquivo: Annotated[bytes, Body(media_type="application/pdf")],
    acesso: Edicao,
    leitor: Leitor,
    chave: Chave,
    _: VagaParaPdf,
) -> MensagemVista:
    """O texto é tirado sem IA e segue o mesmo caminho. O arquivo não é guardado."""
    if acesso.empresa.demonstracao:
        raise HTTPException(403, "A demonstração não recebe arquivos. Use o PDF de exemplo.")
    nova = MensagemNova(cliente_id=cliente_id, texto=_texto_do_pdf(arquivo))
    return uma_vez(
        acesso,
        chave,
        "receber PDF",
        nova,
        MensagemVista,
        lambda: _receber(acesso, leitor, nova.cliente_id, nova.texto, OrigemDaMensagem.PDF),
    )


def _texto_do_pdf(arquivo: bytes) -> str:
    try:
        texto = tirar_texto(arquivo)
    except PdfRecusado as erro:
        raise HTTPException(422, str(erro)) from erro
    if len(texto) > MAIOR_TEXTO:
        raise HTTPException(422, f"Este PDF passa de {MAIOR_TEXTO} letras. Divida o pedido.")
    return texto


@cache
def texto_do_exemplo(nome: str) -> str:
    """O do PDF sai do arquivo de verdade, uma vez só."""
    exemplo = dados.MENSAGENS[nome]
    if not exemplo.arquivo:
        return exemplo.texto
    return _texto_do_pdf((Path(__file__).parent / "exemplos" / exemplo.arquivo).read_bytes())


@rotas.get("/exemplos")
def listar_exemplos(acesso: Edicao) -> list[Exemplo]:
    """Mensagens prontas para testar. Só aparecem para quem tem os clientes de exemplo."""
    clientes = {
        nome: id_
        for nome, id_ in acesso.db.execute(
            select(Cliente.nome, Cliente.id).where(
                Cliente.nome.in_([exemplo.cliente for exemplo in dados.MENSAGENS.values()]),
                Cliente.ativo,
            )
        )
    }
    return [
        Exemplo(
            exemplo=nome,
            titulo=exemplo.titulo,
            cliente_id=clientes[exemplo.cliente],
            cliente=exemplo.cliente,
            origem=OrigemDaMensagem.PDF if exemplo.arquivo else OrigemDaMensagem.TEXTO,
            texto=texto_do_exemplo(nome),
        )
        for nome, exemplo in dados.MENSAGENS.items()
        if exemplo.cliente in clientes
    ]


@rotas.post("/exemplos", status_code=201, responses=PODE_FALHAR)
def receber_exemplo(
    escolhido: ExemploEscolhido, acesso: Edicao, leitor: Leitor, chave: Chave
) -> MensagemVista:
    """Tenta a IA de verdade. Sem cota, usa a leitura gravada e avisa em `gravada`."""
    exemplo = next(
        (cada for cada in listar_exemplos(acesso) if cada.exemplo == escolhido.exemplo), None
    )
    if exemplo is None:
        raise HTTPException(404, "Exemplo não encontrado.")
    return uma_vez(
        acesso,
        chave,
        "receber exemplo",
        escolhido,
        MensagemVista,
        lambda: _receber(
            acesso, leitor, exemplo.cliente_id, exemplo.texto, exemplo.origem, exemplo.exemplo
        ),
    )


@rotas.get("")
def listar(filtro: Annotated[Filtro, Query()], acesso: Edicao) -> Pagina[MensagemNaLista]:
    """A caixa de entrada, da mais nova para a mais antiga. A busca é por cliente."""
    ultima = (
        select(Leitura.status)
        .where(Leitura.empresa_id == Mensagem.empresa_id, Leitura.mensagem_id == Mensagem.id)
        .order_by(Leitura.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    duvidas = (
        select(func.count())
        .where(
            ItemDaMensagem.empresa_id == Mensagem.empresa_id,
            ItemDaMensagem.mensagem_id == Mensagem.id,
            func.cardinality(ItemDaMensagem.duvidas) > 0,
        )
        .scalar_subquery()
    )
    pedido = (
        select(Pedido.id)
        .where(
            Pedido.empresa_id == Mensagem.empresa_id,
            Pedido.mensagem_id == Mensagem.id,
            Pedido.status != StatusDoPedido.CANCELADO,
        )
        .scalar_subquery()
    )
    consulta = (
        select(Mensagem, Cliente.nome, ultima, duvidas, pedido)
        .join(
            Cliente,
            (Cliente.empresa_id == Mensagem.empresa_id) & (Cliente.id == Mensagem.cliente_id),
        )
        .order_by(Mensagem.id.desc())
    )
    if filtro.busca:
        consulta = consulta.where(contem(filtro.busca, Cliente.nome))
    linhas, total = paginar(acesso.db, consulta, filtro)
    return Pagina(
        itens=[
            MensagemNaLista(
                id=mensagem.id,
                cliente_id=mensagem.cliente_id,
                cliente=cliente,
                comeco=mensagem.texto[:100],
                recebida_em=mensagem.recebida_em,
                status=status,
                duvidas=quantas,
                pedido_id=pedido_id,
            )
            for mensagem, cliente, status, quantas, pedido_id in linhas
        ],
        total=total,
    )


@rotas.get("/{mensagem_id}", responses={404: {"model": Erro}})
def ver(mensagem_id: UUID, acesso: Edicao) -> MensagemVista:
    return _ver(acesso, acesso.achar(Mensagem, mensagem_id, "Mensagem"))


# Responder e criar o pedido


@rotas.post("/{mensagem_id}/ler", responses=PODE_RECUSAR)
def ler_de_novo(mensagem_id: UUID, acesso: Edicao, leitor: Leitor) -> MensagemVista:
    """Pede outra leitura. O que já foi respondido por uma pessoa fica como está."""
    mensagem, _ = respostas.abrir(acesso, mensagem_id)
    _pedir(acesso, leitor, mensagem)
    acesso.registrar("releu", "mensagem", mensagem.id)
    return _ver(acesso, mensagem)


@rotas.post("/{mensagem_id}/respostas", responses=PODE_FALHAR)
def responder(mensagem_id: UUID, dadas: respostas.Respostas, acesso: Edicao) -> MensagemVista:
    """Resolve uma ou mais dúvidas de uma vez. Serve também para corrigir o que veio errado."""
    return _ver(acesso, respostas.responder(acesso, mensagem_id, dadas))


@rotas.post("/{mensagem_id}/pedido", status_code=201, responses=PODE_FALHAR)
def criar_pedido(
    mensagem_id: UUID, rascunho: DadosDoRascunho, acesso: Edicao, chave: Chave
) -> PedidoVisto:
    """Cria o rascunho quando não há mais dúvida. Daqui em diante é um pedido como os outros."""
    return uma_vez(
        acesso,
        chave,
        f"criar pedido da mensagem {mensagem_id}",
        rascunho,
        PedidoVisto,
        lambda: ver_pedido(respostas.criar_pedido(acesso, mensagem_id, rascunho.entrega), acesso),
    )
