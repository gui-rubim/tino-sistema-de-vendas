from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.banco import Base
from app.embalagem import Medida


class Papel(StrEnum):
    VENDEDOR = "vendedor"
    ESTOQUE = "estoque"
    FINANCEIRO = "financeiro"
    GERENTE = "gerente"


class TipoDeMovimentacao(StrEnum):
    ENTRADA_INICIAL = "entrada_inicial"
    AJUSTE = "ajuste"
    RESERVA = "reserva"
    DEVOLUCAO = "devolucao"
    ENTREGA = "entrega"


class OrigemDaMensagem(StrEnum):
    TEXTO = "texto"
    PDF = "pdf"


class StatusDaLeitura(StrEnum):
    NA_FILA = "na_fila"
    PRONTA = "pronta"
    FALHOU = "falhou"


class AchadoPor(StrEnum):
    """Como o sistema chegou no produto. A tela mostra, para a pessoa saber no que confiar."""

    CODIGO = "codigo"
    APELIDO = "apelido"
    NOME = "nome"
    PEDIDO_ANTERIOR = "pedido_anterior"
    PESSOA = "pessoa"


class UsoDaIA(StrEnum):
    LEITOR = "leitor"
    # Novas tentativas, quando a primeira chamada não deu certo.
    FOLGA = "folga"


class StatusDoPedido(StrEnum):
    RASCUNHO = "rascunho"
    AGUARDANDO_LIBERACAO = "aguardando_liberacao"
    APROVADO = "aprovado"
    SEPARADO = "separado"
    ENTREGUE = "entregue"
    CANCELADO = "cancelado"


NOVO_ID = text("uuidv7()")


def _um_de(opcoes: type[StrEnum], nome: str) -> Enum:
    return Enum(
        opcoes,
        name=nome,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda valores: [valor.value for valor in valores],
    )


class Empresa(Base):
    __tablename__ = "empresas"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    nome: Mapped[str]
    apelido: Mapped[str] = mapped_column(unique=True)
    demonstracao: Mapped[bool] = mapped_column(server_default=text("false"))
    vence_em: Mapped[datetime | None]
    criada_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        UniqueConstraint("empresa_id", "email"),
        CheckConstraint("email = lower(email)", name="email_minusculo"),
    )

    # A empresa faz parte da chave: quem aponta para um usuário precisa ser da mesma empresa.
    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    nome: Mapped[str]
    email: Mapped[str]
    senha_hash: Mapped[str | None]
    papel: Mapped[Papel] = mapped_column(_um_de(Papel, "papel"))
    ativo: Mapped[bool] = mapped_column(server_default=text("true"))
    criado_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Sessao(Base):
    """Fica fora da separação por empresa, porque é daqui que se descobre a empresa."""

    __tablename__ = "sessoes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["empresa_id", "usuario_id"], ["usuarios.empresa_id", "usuarios.id"], ondelete="CASCADE"
        ),
        Index(None, "empresa_id", "usuario_id"),
    )

    token_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    empresa_id: Mapped[UUID]
    usuario_id: Mapped[UUID]
    vence_em: Mapped[datetime]


class TentativaDeEntrada(Base):
    __tablename__ = "tentativas_entrada"

    conta_hash: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    quantidade: Mapped[int]
    desde: Mapped[datetime]


class Evento(Base):
    """Histórico. A API só inclui e lê: o banco recusa mudar ou apagar."""

    __tablename__ = "eventos"
    __table_args__ = (
        ForeignKeyConstraint(["empresa_id", "usuario_id"], ["usuarios.empresa_id", "usuarios.id"]),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    # Vazio quando não foi uma pessoa logada, como na criação da empresa.
    usuario_id: Mapped[UUID | None]
    acao: Mapped[str]
    alvo: Mapped[str]
    alvo_id: Mapped[UUID]
    antes: Mapped[dict[str, Any] | None]
    depois: Mapped[dict[str, Any] | None]
    criado_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Produto(Base):
    __tablename__ = "produtos"
    __table_args__ = (
        UniqueConstraint("empresa_id", "codigo"),
        CheckConstraint("codigo = upper(codigo)", name="codigo_maiusculo"),
        CheckConstraint("unidades_por_embalagem >= 1", name="unidades_por_embalagem"),
        CheckConstraint("preco > 0", name="preco"),
        CheckConstraint("custo >= 0", name="custo"),
        CheckConstraint("estoque_de_seguranca >= 0", name="estoque_de_seguranca"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    codigo: Mapped[str]
    nome: Mapped[str]
    # A menor medida vendida. Preço, custo e estoque são sempre nela.
    unidade: Mapped[str]
    embalagem: Mapped[str]
    unidades_por_embalagem: Mapped[int]
    preco: Mapped[Decimal]
    custo: Mapped[Decimal]
    estoque_de_seguranca: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    ativo: Mapped[bool] = mapped_column(server_default=text("true"))
    criado_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Estoque(Base):
    """O saldo de cada produto. Só muda junto com uma movimentação (ver app/estoque.py)."""

    __tablename__ = "estoque"
    __table_args__ = (
        ForeignKeyConstraint(["empresa_id", "produto_id"], ["produtos.empresa_id", "produtos.id"]),
        CheckConstraint("fisico >= 0", name="fisico"),
        CheckConstraint("reservado between 0 and fisico", name="reservado"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    produto_id: Mapped[UUID] = mapped_column(primary_key=True)
    fisico: Mapped[int] = mapped_column(BigInteger)
    reservado: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))


class Movimentacao(Base):
    """Cada mudança no saldo. A API só inclui e lê, e a soma de cada coluna tem que dar o saldo."""

    __tablename__ = "movimentacoes"
    __table_args__ = (
        ForeignKeyConstraint(["empresa_id", "produto_id"], ["produtos.empresa_id", "produtos.id"]),
        ForeignKeyConstraint(["empresa_id", "usuario_id"], ["usuarios.empresa_id", "usuarios.id"]),
        ForeignKeyConstraint(["empresa_id", "pedido_id"], ["pedidos.empresa_id", "pedidos.id"]),
        CheckConstraint("fisico <> 0 or reservado <> 0", name="muda_algo"),
        CheckConstraint("tipo <> 'ajuste' or motivo <> ''", name="ajuste_tem_motivo"),
        Index(None, "empresa_id", "produto_id", "id"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    produto_id: Mapped[UUID]
    # Vazio quando não foi uma pessoa logada, como nos dados de exemplo.
    usuario_id: Mapped[UUID | None]
    tipo: Mapped[TipoDeMovimentacao] = mapped_column(_um_de(TipoDeMovimentacao, "tipo"))
    # Quanto mudou em cada saldo, em unidades. Negativo quando sai.
    fisico: Mapped[int] = mapped_column(BigInteger)
    reservado: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    pedido_id: Mapped[UUID | None]
    motivo: Mapped[str] = mapped_column(server_default=text("''"))
    criada_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Cliente(Base):
    __tablename__ = "clientes"
    __table_args__ = (
        CheckConstraint("limite_de_credito >= 0", name="limite_de_credito"),
        CheckConstraint("prazo_em_dias between 0 and 365", name="prazo_em_dias"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    nome: Mapped[str]
    contato: Mapped[str] = mapped_column(server_default=text("''"))
    limite_de_credito: Mapped[Decimal] = mapped_column(server_default=text("0"))
    prazo_em_dias: Mapped[int] = mapped_column(server_default=text("0"))
    observacao: Mapped[str] = mapped_column(server_default=text("''"))
    ativo: Mapped[bool] = mapped_column(server_default=text("true"))
    criado_em: Mapped[datetime] = mapped_column(server_default=func.now())


class PrecoDoCliente(Base):
    """Só existe quando o cliente tem preço próprio. Sem linha aqui, vale o preço padrão."""

    __tablename__ = "precos_cliente"
    __table_args__ = (
        ForeignKeyConstraint(["empresa_id", "cliente_id"], ["clientes.empresa_id", "clientes.id"]),
        ForeignKeyConstraint(["empresa_id", "produto_id"], ["produtos.empresa_id", "produtos.id"]),
        CheckConstraint("preco > 0", name="preco"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    cliente_id: Mapped[UUID] = mapped_column(primary_key=True)
    produto_id: Mapped[UUID] = mapped_column(primary_key=True)
    preco: Mapped[Decimal]


class Contador(Base):
    """O número do último pedido de cada empresa."""

    __tablename__ = "contadores"

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    pedidos: Mapped[int]


class Pedido(Base):
    __tablename__ = "pedidos"
    __table_args__ = (
        UniqueConstraint("empresa_id", "numero"),
        ForeignKeyConstraint(["empresa_id", "cliente_id"], ["clientes.empresa_id", "clientes.id"]),
        ForeignKeyConstraint(["empresa_id", "criado_por"], ["usuarios.empresa_id", "usuarios.id"]),
        CheckConstraint("desconto between 0 and 100", name="desconto"),
        ForeignKeyConstraint(
            ["empresa_id", "mensagem_id"], ["mensagens.empresa_id", "mensagens.id"]
        ),
        CheckConstraint("total >= 0", name="total"),
        Index(None, "empresa_id", "cliente_id", "status"),
        # A mesma mensagem não vira dois pedidos. Se o primeiro for cancelado, pode virar outro.
        Index(
            "uq_pedidos_mensagem",
            "empresa_id",
            "mensagem_id",
            unique=True,
            postgresql_where=text("status <> 'cancelado'"),
        ),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    numero: Mapped[int]
    cliente_id: Mapped[UUID]
    # Vazio quando não foi uma pessoa logada, como nos dados de exemplo.
    criado_por: Mapped[UUID | None]
    # Vazio quando foi montado à mão.
    mensagem_id: Mapped[UUID | None]
    status: Mapped[StatusDoPedido] = mapped_column(_um_de(StatusDoPedido, "status"))
    entrega: Mapped[date | None]
    # Em porcentagem.
    desconto: Mapped[Decimal] = mapped_column(Numeric(5, 2), server_default=text("0"))
    total: Mapped[Decimal]
    # Por que parou esperando o gerente: "credito", "desconto" ou os dois.
    motivos_da_liberacao: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'")
    )
    # Sobe a cada mudança. Quem mandar um número antigo estava olhando uma tela velha.
    versao: Mapped[int] = mapped_column(server_default=text("1"))
    criado_em: Mapped[datetime] = mapped_column(server_default=func.now())
    aprovado_em: Mapped[datetime | None]
    entregue_em: Mapped[datetime | None]


class ItemDoPedido(Base):
    __tablename__ = "itens_pedido"
    __table_args__ = (
        UniqueConstraint("empresa_id", "pedido_id", "produto_id"),
        ForeignKeyConstraint(["empresa_id", "pedido_id"], ["pedidos.empresa_id", "pedidos.id"]),
        ForeignKeyConstraint(["empresa_id", "produto_id"], ["produtos.empresa_id", "produtos.id"]),
        CheckConstraint("quantidade > 0", name="quantidade"),
        CheckConstraint("preco > 0", name="preco"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    pedido_id: Mapped[UUID]
    produto_id: Mapped[UUID]
    quantidade: Mapped[int] = mapped_column(BigInteger)
    # O preço do momento em que o rascunho foi salvo. Mudar o cadastro depois não mexe aqui.
    preco: Mapped[Decimal]


class Conta(Base):
    """A receber. Nasce na entrega. "Vencida" não é gravada: sai da data."""

    __tablename__ = "contas_receber"
    __table_args__ = (
        UniqueConstraint("empresa_id", "pedido_id"),
        ForeignKeyConstraint(["empresa_id", "pedido_id"], ["pedidos.empresa_id", "pedidos.id"]),
        ForeignKeyConstraint(["empresa_id", "cliente_id"], ["clientes.empresa_id", "clientes.id"]),
        CheckConstraint("valor > 0", name="valor"),
        Index(None, "empresa_id", "cliente_id"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    pedido_id: Mapped[UUID]
    cliente_id: Mapped[UUID]
    valor: Mapped[Decimal]
    vencimento: Mapped[date]
    # Vazio enquanto está aberta.
    paga_em: Mapped[datetime | None]
    criada_em: Mapped[datetime] = mapped_column(server_default=func.now())


class ChaveUsada(Base):
    """O que já foi feito com cada chave, para repetir a resposta sem repetir a ação."""

    __tablename__ = "chaves_repeticao"
    __table_args__ = (
        ForeignKeyConstraint(["empresa_id", "usuario_id"], ["usuarios.empresa_id", "usuarios.id"]),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    usuario_id: Mapped[UUID] = mapped_column(primary_key=True)
    chave: Mapped[str] = mapped_column(primary_key=True)
    acao_hash: Mapped[bytes] = mapped_column(LargeBinary)
    resultado: Mapped[dict[str, Any] | None]
    criada_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Mensagem(Base):
    """O que o cliente mandou. O texto não muda depois de recebido."""

    __tablename__ = "mensagens"
    __table_args__ = (
        ForeignKeyConstraint(["empresa_id", "cliente_id"], ["clientes.empresa_id", "clientes.id"]),
        ForeignKeyConstraint(
            ["empresa_id", "recebida_por"], ["usuarios.empresa_id", "usuarios.id"]
        ),
        Index(None, "empresa_id", "texto_hash"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    cliente_id: Mapped[UUID]
    recebida_por: Mapped[UUID]
    origem: Mapped[OrigemDaMensagem] = mapped_column(_um_de(OrigemDaMensagem, "origem"))
    # O nome do exemplo pronto, que tem uma leitura gravada para quando a IA não responde.
    exemplo: Mapped[str | None]
    texto: Mapped[str]
    texto_hash: Mapped[bytes] = mapped_column(LargeBinary)
    recebida_em: Mapped[datetime] = mapped_column(server_default=func.now())


class Leitura(Base):
    """Uma ida à IA. A mensagem pode ter várias, e vale a última."""

    __tablename__ = "leituras"
    __table_args__ = (
        ForeignKeyConstraint(
            ["empresa_id", "mensagem_id"], ["mensagens.empresa_id", "mensagens.id"]
        ),
        Index(None, "empresa_id", "mensagem_id", "id"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    mensagem_id: Mapped[UUID]
    status: Mapped[StatusDaLeitura] = mapped_column(_um_de(StatusDaLeitura, "status"))
    # Usou a resposta salva do exemplo, e não uma chamada de agora.
    gravada: Mapped[bool] = mapped_column(server_default=text("false"))
    modelo: Mapped[str | None]
    versao_do_prompt: Mapped[str | None]
    # A resposta da IA como veio, antes de qualquer conferência.
    resultado: Mapped[dict[str, Any] | None]
    # Trechos que a IA devolveu e que não estão na mensagem.
    descartados: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    entrega_pedida: Mapped[str | None]
    entrega: Mapped[date | None]
    observacao: Mapped[str | None]
    erro: Mapped[str | None]
    tokens: Mapped[int | None]
    duracao_ms: Mapped[int | None]
    criada_em: Mapped[datetime] = mapped_column(server_default=func.now())
    terminada_em: Mapped[datetime | None]


class ItemDaMensagem(Base):
    """Um item lido, já conferido pelo código. Só vira item de pedido quando não tem dúvida."""

    __tablename__ = "itens_mensagem"
    __table_args__ = (
        ForeignKeyConstraint(
            ["empresa_id", "mensagem_id"], ["mensagens.empresa_id", "mensagens.id"]
        ),
        ForeignKeyConstraint(["empresa_id", "produto_id"], ["produtos.empresa_id", "produtos.id"]),
        ForeignKeyConstraint(
            ["empresa_id", "respondido_por"], ["usuarios.empresa_id", "usuarios.id"]
        ),
        CheckConstraint("quantidade > 0", name="quantidade"),
        CheckConstraint(
            "ignorado or cardinality(duvidas) > 0"
            " or (produto_id is not null and quantidade is not null and medida is not null)",
            name="sem_duvida_esta_completo",
        ),
        Index(None, "empresa_id", "mensagem_id"),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    # Os ids seguem a ordem da mensagem.
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    mensagem_id: Mapped[UUID]
    trecho: Mapped[str]
    # As palavras usadas na busca. São elas que viram apelido se a pessoa escolher o produto.
    procurado: Mapped[str]
    # Como o cliente escreveu: "cx", "pacotes". Vazio se ele não disse.
    unidade: Mapped[str | None]
    preco_citado: Mapped[Decimal | None]
    produto_id: Mapped[UUID | None]
    achado_por: Mapped[AchadoPor | None] = mapped_column(_um_de(AchadoPor, "achado_por"))
    quantidade: Mapped[int | None] = mapped_column(BigInteger)
    medida: Mapped[Medida | None] = mapped_column(_um_de(Medida, "medida"))
    opcoes: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid), server_default=text("'{}'"))
    duvidas: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    ignorado: Mapped[bool] = mapped_column(server_default=text("false"))
    # Depois de respondido por uma pessoa, uma nova leitura não mexe mais nele.
    respondido_por: Mapped[UUID | None]


class ApelidoDoProduto(Base):
    """O jeito de cada cliente chamar um produto, aprendido quando alguém responde uma dúvida."""

    __tablename__ = "apelidos_produto"
    __table_args__ = (
        UniqueConstraint("empresa_id", "cliente_id", "texto"),
        ForeignKeyConstraint(["empresa_id", "cliente_id"], ["clientes.empresa_id", "clientes.id"]),
        ForeignKeyConstraint(["empresa_id", "produto_id"], ["produtos.empresa_id", "produtos.id"]),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    cliente_id: Mapped[UUID]
    texto: Mapped[str]
    produto_id: Mapped[UUID]
    criado_em: Mapped[datetime] = mapped_column(server_default=func.now())


class ChamadaDaIA(Base):
    """A cota. A conta na Groq é uma só, então esta tabela não é separada por empresa."""

    __tablename__ = "uso_ia"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=NOVO_ID)
    uso: Mapped[UsoDaIA] = mapped_column(_um_de(UsoDaIA, "uso"))
    visitante: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Uma estimativa na reserva e o gasto de verdade depois da resposta.
    tokens: Mapped[int]
    reservado_em: Mapped[datetime] = mapped_column(server_default=func.now())
    chamado_em: Mapped[datetime | None]


class NaFila(Base):
    """Leituras esperando a IA. Fica fora da separação, porque a fila atende todas as empresas.

    Só tem identificadores: o texto da mensagem é lido depois de informar a empresa ao banco.
    """

    __tablename__ = "fila_ia"
    __table_args__ = (
        ForeignKeyConstraint(["empresa_id", "leitura_id"], ["leituras.empresa_id", "leituras.id"]),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        ForeignKey("empresas.id", ondelete="CASCADE"), primary_key=True
    )
    leitura_id: Mapped[UUID] = mapped_column(primary_key=True)
    uso_id: Mapped[UUID]
    # Quantas vezes a IA já foi chamada para esta leitura.
    tentativas: Mapped[int] = mapped_column(server_default=text("0"))
    # Quem pegou por último. Só ele pode gravar o resultado.
    dono: Mapped[UUID | None]
    # Antes desta hora ninguém pega: ou alguém está lendo, ou é preciso esperar a cota.
    livre_em: Mapped[datetime] = mapped_column(server_default=func.now())
    criada_em: Mapped[datetime] = mapped_column(server_default=func.now())
