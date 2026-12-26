"""Uma distribuidora de papelaria e informática inventada, para testar e demonstrar.

Nada aqui é de verdade: o DDD 00 não existe, e ".example" nunca vira endereço na internet.
"""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.estoque import abrir_estoque
from app.modelos import Cliente, PrecoDoCliente, Produto

# código, nome, unidade, embalagem, por embalagem, preço, custo, estoque de segurança, estoque
PRODUTOS = [
    ("PAP-A4-75", "Papel sulfite A4 75 g", "resma", "caixa", 10, "28.90", "21.40", 100, 640),
    ("PAP-A4-90", "Papel sulfite A4 90 g", "resma", "caixa", 5, "37.50", "28.10", 30, 85),
    ("PAP-A3-75", "Papel sulfite A3 75 g", "resma", "caixa", 5, "61.90", "46.80", 15, 40),
    ("PAP-FOT-A4", "Papel fotográfico A4 brilhante", "pacote", "caixa", 20, "24.90", "15.70", 20, 12),
    ("CAD-UNI-10", "Caderno universitário 10 matérias", "unidade", "pacote", 5, "22.90", "14.60", 60, 310),
    ("CAD-UNI-1", "Caderno universitário 1 matéria", "unidade", "pacote", 10, "11.50", "6.90", 80, 420),
    ("CAD-BRO-96", "Caderno brochura 96 folhas", "unidade", "pacote", 10, "8.20", "4.75", 80, 65),
    ("AGE-DIA", "Agenda diária capa dura", "unidade", "caixa", 12, "34.90", "21.00", 12, 48),
    ("CAN-AZ-07", "Caneta esferográfica azul 0,7 mm", "unidade", "caixa", 50, "1.60", "0.82", 500, 3150),
    ("CAN-PT-07", "Caneta esferográfica preta 0,7 mm", "unidade", "caixa", 50, "1.60", "0.82", 500, 2480),
    ("CAN-VM-07", "Caneta esferográfica vermelha 0,7 mm", "unidade", "caixa", 50, "1.60", "0.82", 200, 130),
    ("CAN-GEL-PT", "Caneta gel preta 0,5 mm", "unidade", "caixa", 12, "5.40", "2.95", 60, 264),
    ("LAP-HB", "Lápis preto HB", "unidade", "caixa", 144, "0.95", "0.41", 432, 2016),
    ("LAP-COR-24", "Lápis de cor 24 cores", "estojo", "caixa", 12, "26.80", "17.30", 24, 96),
    ("BOR-BR", "Borracha branca macia", "unidade", "caixa", 40, "1.30", "0.55", 120, 560),
    ("MAR-TX-AM", "Marca-texto amarelo", "unidade", "caixa", 12, "3.90", "1.98", 96, 372),
    ("MAR-QB-PT", "Marcador de quadro branco preto", "unidade", "caixa", 12, "6.70", "3.60", 48, 30),
    ("COL-BAS-40", "Cola em bastão 40 g", "unidade", "caixa", 12, "9.80", "5.45", 36, 144),
    ("FIT-TR-45", "Fita adesiva transparente 45 mm", "rolo", "pacote", 6, "5.90", "3.10", 60, 252),
    ("GRA-26-6", "Grampo 26/6 com 5.000", "caixinha", "caixa", 20, "7.40", "3.85", 40, 180),
    ("PAS-ELA-OF", "Pasta com elástico ofício", "unidade", "pacote", 10, "4.60", "2.30", 100, 390),
    ("PAS-SUS", "Pasta suspensa marrom", "unidade", "caixa", 50, "3.80", "1.95", 100, 450),
    ("TON-PT-15", "Toner preto compatível, modelo 15", "unidade", "caixa", 10, "79.90", "48.00", 15, 37),
    ("TIN-PT-70", "Tinta preta para tanque 70 ml", "frasco", "caixa", 12, "39.90", "23.50", 24, 18),
    ("MOU-USB", "Mouse óptico com fio USB", "unidade", "caixa", 20, "29.90", "16.40", 20, 74),
    ("MOU-SF", "Mouse sem fio 2,4 GHz", "unidade", "caixa", 20, "54.90", "32.00", 20, 53),
    ("TEC-USB", "Teclado com fio USB ABNT2", "unidade", "caixa", 10, "49.90", "29.80", 15, 41),
    ("PEN-32", "Pen drive 32 GB", "unidade", "caixa", 25, "32.90", "19.20", 40, 112),
    ("CAB-HDMI-2", "Cabo HDMI 2 m", "unidade", "pacote", 10, "24.50", "11.90", 20, 68),
    ("CAL-MESA", "Calculadora de mesa 12 dígitos", "unidade", "caixa", 10, "44.90", "26.70", 8, 22),
]  # fmt: skip

# nome, contato, limite de crédito, prazo em dias, observação
CLIENTES = [
    ("Papelaria Ponto e Vírgula", "(00) 90000-0001", "8000", 28, "Pede toda segunda. Prefere entrega de manhã."),
    ("Papelaria Folha Nova", "(00) 90000-0002", "5000", 21, ""),
    ("Livraria Página Marcada", "compras@paginamarcada.example", "6500", 28, "Nota sempre com o número do pedido deles."),
    ("Escola Girassol Amarelo", "secretaria@girassolamarelo.example", "12000", 30, "Compra grande em janeiro e julho."),
    ("Colégio Monte Sereno", "almoxarifado@montesereno.example", "15000", 30, ""),
    ("Creche Pé de Moleque", "(00) 90000-0006", "1500", 14, "Só lápis e borracha sem cheiro."),
    ("Contabilidade Três Colunas", "financeiro@trescolunas.example", "3000", 21, "Papel A4 todo mês."),
    ("Advocacia Vírgula & Ponto", "(00) 90000-0008", "2500", 21, ""),
    ("Clínica Bem-te-vi", "recepcao@clinicabemtevi.example", "4000", 28, ""),
    ("Gráfica Tinta Fresca", "(00) 90000-0010", "10000", 14, "Avisar quando o papel fotográfico chegar."),
    ("Copiadora Sai na Hora", "(00) 90000-0011", "3500", 7, "Costuma pedir de última hora."),
    ("Mercadinho da Ladeira", "(00) 90000-0012", "1200", 7, ""),
    ("Informática Tecla Certa", "vendas@teclacerta.example", "9000", 28, "Compra mouse e teclado em caixa fechada."),
    ("Imobiliária Chave na Porta", "(00) 90000-0014", "2000", 21, ""),
    ("Ateliê Lápis Torto", "ola@lapistorto.example", "800", 0, "Paga na entrega."),
]  # fmt: skip

# Quem compra muito tem preço próprio: cliente, produto, preço.
PRECOS = [
    ("Papelaria Ponto e Vírgula", "CAN-AZ-07", "1.42"),
    ("Papelaria Ponto e Vírgula", "CAD-UNI-10", "20.90"),
    ("Escola Girassol Amarelo", "PAP-A4-75", "26.50"),
    ("Escola Girassol Amarelo", "LAP-HB", "0.82"),
    ("Colégio Monte Sereno", "PAP-A4-75", "26.20"),
    ("Contabilidade Três Colunas", "PAP-A4-75", "27.90"),
    ("Gráfica Tinta Fresca", "PAP-A3-75", "56.90"),
    ("Informática Tecla Certa", "MOU-USB", "26.40"),
    ("Informática Tecla Certa", "TEC-USB", "44.90"),
]


def encher(db: Session, empresa_id: UUID) -> None:
    """Põe os dados em uma empresa vazia. A transação já precisa ter informado a empresa."""
    produtos = {
        codigo: Produto(
            empresa_id=empresa_id,
            codigo=codigo,
            nome=nome,
            unidade=unidade,
            embalagem=embalagem,
            unidades_por_embalagem=por_embalagem,
            preco=Decimal(preco),
            custo=Decimal(custo),
            estoque_de_seguranca=seguranca,
        )
        for codigo, nome, unidade, embalagem, por_embalagem, preco, custo, seguranca, _ in PRODUTOS
    }
    clientes = {
        nome: Cliente(
            empresa_id=empresa_id,
            nome=nome,
            contato=contato,
            limite_de_credito=Decimal(limite),
            prazo_em_dias=prazo,
            observacao=observacao,
        )
        for nome, contato, limite, prazo, observacao in CLIENTES
    }
    db.add_all([*produtos.values(), *clientes.values()])
    db.flush()

    for codigo, *_, quantidade in PRODUTOS:
        abrir_estoque(db, produtos[str(codigo)], int(quantidade))
    db.add_all(
        PrecoDoCliente(
            empresa_id=empresa_id,
            cliente_id=clientes[cliente].id,
            produto_id=produtos[produto].id,
            preco=Decimal(preco),
        )
        for cliente, produto, preco in PRECOS
    )
    db.flush()
