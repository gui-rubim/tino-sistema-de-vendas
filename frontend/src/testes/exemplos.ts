/** Respostas da API para os testes, com o formato conferido pelo TypeScript. */
import type { ItemDaMensagem, Mensagem, ProdutoDaVenda } from '../api/mensagens'
import type { Pedido } from '../api/pedidos'

export const caneta: ProdutoDaVenda = {
  id: 'p-azul',
  codigo: 'CAN-AZ',
  nome: 'Caneta azul',
  unidade: 'unidade',
  embalagem: 'caixa',
  unidades_por_embalagem: 50,
  preco: '1.60',
  disponivel: 500,
}

export const item: ItemDaMensagem = {
  id: 'i-1',
  trecho: '2 cx de caneta azul',
  produto: caneta,
  achado_por: 'nome',
  quantidade: 2,
  medida: 'embalagem',
  unidades: 100,
  preco_citado: null,
  preco_diferente: false,
  duvidas: [],
  opcoes: [],
  ignorado: false,
  respondido: false,
}

export const mensagem: Mensagem = {
  id: 'm-1',
  cliente_id: 'c-1',
  cliente: 'Escola Girassol',
  origem: 'texto',
  exemplo: null,
  texto: 'manda 2 cx de caneta azul',
  recebida_em: '2026-01-10T12:00:00Z',
  repetida_de: null,
  leitura: {
    status: 'pronta',
    erro: null,
    gravada: false,
    modelo: 'modelo',
    entrega_pedida: null,
    entrega: null,
    observacao: null,
    descartados: [],
  },
  itens: [item],
  pedido_id: null,
}

export const pedido: Pedido = {
  id: 'pe-1',
  numero: 7,
  cliente_id: 'c-1',
  cliente: 'Escola Girassol',
  status: 'rascunho',
  total: '160.00',
  entrega: null,
  criado_em: '2026-01-10T12:00:00Z',
  itens: [
    {
      produto_id: 'p-azul',
      codigo: 'CAN-AZ',
      nome: 'Caneta azul',
      unidade: 'unidade',
      embalagem: 'caixa',
      quantidade: 100,
      em_embalagens: { embalagens: 2, soltas: 0 },
      preco: '1.60',
      total: '160.00',
    },
  ],
  desconto: '0.00',
  subtotal: '160.00',
  motivos_da_liberacao: [],
  versao: 3,
  quem_criou: 'Ana Prado',
  mensagem_id: null,
  aprovado_em: null,
  entregue_em: null,
}
