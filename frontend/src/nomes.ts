/** Como cada valor da API aparece na tela. */

import type { Papel } from './api/acesso'
import type { Situacao } from './api/contas'
import type { ItemDaMensagem } from './api/mensagens'
import type { StatusDoPedido } from './api/pedidos'
import type { Esquema } from './api/cliente'

export const PAPEIS: Record<Papel, string> = {
  gerente: 'Gerente',
  vendedor: 'Vendedor',
  estoque: 'Estoque',
  financeiro: 'Financeiro',
}

export const STATUS_DO_PEDIDO: Record<StatusDoPedido, string> = {
  rascunho: 'Rascunho',
  aguardando_liberacao: 'Aguardando liberação',
  aprovado: 'Aprovado',
  separado: 'Separado',
  entregue: 'Entregue',
  cancelado: 'Cancelado',
}

export const STATUS_DA_LEITURA: Record<Esquema<'StatusDaLeitura'>, string> = {
  na_fila: 'Lendo',
  pronta: 'Lida',
  falhou: 'Não foi lida',
}

export const SITUACOES: Record<Situacao, string> = {
  a_vencer: 'A vencer',
  vencida: 'Vencida',
  paga: 'Paga',
}

export const MOVIMENTACOES: Record<Esquema<'TipoDeMovimentacao'>, string> = {
  entrada_inicial: 'Entrada inicial',
  ajuste: 'Ajuste',
  reserva: 'Reserva',
  devolucao: 'Devolução da reserva',
  entrega: 'Entrega',
}

export const MOTIVOS_DA_LIBERACAO: Record<string, string> = {
  credito: 'passa do limite de crédito do cliente',
  desconto: 'tem mais de 10% de desconto',
}

export const DUVIDAS: Record<ItemDaMensagem['duvidas'][number], string> = {
  produto: 'Qual é o produto?',
  quantidade: 'Quanto o cliente quer?',
  medida: 'É por unidade ou por embalagem?',
  confirmar: 'É isso mesmo?',
  mudou: 'O cliente voltou a falar deste item. Ainda vale?',
}

export const ACHADO_POR: Record<NonNullable<ItemDaMensagem['achado_por']>, string> = {
  codigo: 'achado pelo código',
  apelido: 'este cliente já chamou assim',
  nome: 'achado pelo nome',
  pedido_anterior: 'veio do último pedido',
  pessoa: 'escolhido por uma pessoa',
}

/** O valor do endereço, se for um dos que existem. Endereço digitado errado não vira erro. */
export function seExistir<Valor extends string>(nomes: Record<Valor, string>, valor: string | null): Valor | undefined {
  return valor !== null && Object.hasOwn(nomes, valor) ? (valor as Valor) : undefined
}

// O histórico guarda textos livres, então tudo aqui pode faltar: a tela mostra o original.

export const ACOES: Partial<Record<string, string>> = {
  ajustou: 'ajustou',
  apagou: 'apagou',
  aprendeu: 'ensinou',
  aprovou: 'aprovou',
  cancelou: 'cancelou',
  criou: 'criou',
  entregou: 'entregou',
  liberou: 'liberou',
  mudou: 'mudou',
  pediu_liberacao: 'pediu ao gerente para liberar',
  recebeu: 'recebeu',
  releu: 'pediu outra leitura de',
  respondeu: 'respondeu às dúvidas de',
  separou: 'separou',
}

export const ALVOS: Partial<Record<string, { nome: string; endereco?: (id: string) => string }>> = {
  apelido: { nome: 'um apelido de produto' },
  cliente: { nome: 'um cliente', endereco: (id) => `/clientes/${id}` },
  conta: { nome: 'uma conta' },
  empresa: { nome: 'a empresa' },
  estoque: { nome: 'um estoque', endereco: (id) => `/produtos/${id}` },
  mensagem: { nome: 'uma mensagem', endereco: (id) => `/mensagens/${id}` },
  pedido: { nome: 'o pedido', endereco: (id) => `/pedidos/${id}` },
  preco_do_cliente: { nome: 'o preço de um cliente', endereco: (id) => `/clientes/${id}` },
  produto: { nome: 'um produto', endereco: (id) => `/produtos/${id}` },
  usuario: { nome: 'um usuário' },
}

export const CAMPOS: Partial<Record<string, string>> = {
  codigo: 'código',
  estoque_de_seguranca: 'estoque de segurança',
  fisico: 'no estoque',
  itens: 'respostas',
  limite_de_credito: 'limite de crédito',
  observacao: 'observação',
  papel: 'perfil',
  prazo_em_dias: 'prazo em dias',
  preco: 'preço',
  status: 'etapa',
  unidades_por_embalagem: 'unidades por embalagem',
}
