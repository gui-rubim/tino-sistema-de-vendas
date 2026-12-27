/** Toda tela de dentro tem carregando, erro, vazio e "sem permissão". Tela nova entra nesta lista. */
import { fireEvent, screen } from '@testing-library/react'
import { describe, expect, test } from 'vitest'
import { abrir, erro, fingirApi, json, nuncaResponde, pessoa, quebrou } from './ferramentas'

const nada = { itens: [], total: 0 }
const doCliente = {
  id: 'c-1', nome: 'Escola Girassol', contato: '', limite_de_credito: '0.00', prazo_em_dias: 0, observacao: '', ativo: true,
}
const doProduto = {
  id: 'p-1', codigo: 'X', nome: 'Caneta azul', unidade: 'unidade', embalagem: 'caixa', unidades_por_embalagem: 1,
  preco: '1.00', custo: '0.50', estoque_de_seguranca: 0, ativo: true,
  estoque: { fisico: 0, reservado: 0, disponivel: 0, disponivel_em_embalagens: { embalagens: 0, soltas: 0 } },
}

interface Tela {
  endereco: string
  /** O que a tela diz quando não há nada. */
  vazio: string | RegExp
  respostas: Record<string, unknown>
  /** Todo mundo que entrou pode abrir. */
  livre?: boolean
}

const TELAS: Tela[] = [
  { endereco: '/painel', livre: true, vazio: 'Pedidos em andamento', respostas: { '/api/painel': { pedidos: { rascunho: 0 }, faltando: 0, vendas: null, contas: null } } },
  { endereco: '/mensagens', vazio: /Nenhuma mensagem ainda/, respostas: { '/api/mensagens': nada } },
  { endereco: '/mensagens/nova', vazio: 'Ou cole uma mensagem', respostas: { '/api/mensagens/exemplos': [] } },
  { endereco: '/pedidos', livre: true, vazio: 'Nenhum pedido ainda.', respostas: { '/api/pedidos': nada } },
  { endereco: '/clientes', vazio: 'Nenhum cliente cadastrado.', respostas: { '/api/clientes': nada } },
  {
    endereco: '/clientes/c-1',
    vazio: 'Este cliente ainda não fez pedidos.',
    respostas: {
      '/api/clientes/c-1': doCliente,
      '/api/clientes/c-1/credito': { limite: '0.00', usado: '0.00', disponivel: '0.00' },
      '/api/clientes/c-1/apelidos': [],
      '/api/clientes/c-1/precos': nada,
      '/api/pedidos': nada,
    },
  },
  { endereco: '/produtos', livre: true, vazio: 'Nenhum produto cadastrado.', respostas: { '/api/produtos': nada } },
  { endereco: '/produtos/p-1', livre: true, vazio: 'Nenhuma movimentação ainda.', respostas: { '/api/produtos/p-1': doProduto, '/api/produtos/p-1/movimentacoes': [] } },
  { endereco: '/contas', vazio: /Nenhuma conta ainda/, respostas: { '/api/contas': nada } },
  { endereco: '/historico', vazio: 'Nada aconteceu ainda.', respostas: { '/api/historico': [] } },
]

describe.each(TELAS)('$endereco', ({ endereco, vazio, respostas, livre }) => {
  const eu = { 'GET /api/eu': () => json(pessoa()) }
  const cheia = Object.fromEntries(Object.entries(respostas).map(([rota, corpo]) => [`GET ${rota}`, () => json(corpo)]))

  test('avisa que está carregando', async () => {
    fingirApi(eu, nuncaResponde)
    abrir(endereco)
    expect((await screen.findAllByText('Carregando…')).length).toBeGreaterThan(0)
  })

  test('mostra o erro e deixa tentar de novo', async () => {
    fingirApi(eu, quebrou)
    abrir(endereco)
    const [tentar] = await screen.findAllByRole('button', { name: 'Tentar de novo' })
    expect(screen.getAllByText(/O servidor não respondeu/).length).toBeGreaterThan(0)

    fingirApi({ ...eu, ...cheia })
    if (tentar) fireEvent.click(tentar)
    expect(await screen.findByText(vazio)).toBeTruthy()
  })

  test('diz quando não há nada', async () => {
    fingirApi({ ...eu, ...cheia })
    abrir(endereco)
    expect(await screen.findByText(vazio)).toBeTruthy()
  })

  test('explica quando o perfil não pode ver', async () => {
    const pedidos = fingirApi({ 'GET /api/eu': () => json(pessoa([])) }, () => erro(403))
    abrir(endereco)
    expect(await screen.findByText('Seu perfil não pode ver isto.')).toBeTruthy()
    // A tela fechada nem pergunta à API.
    if (!livre) expect(pedidos.map(({ url }) => new URL(url).pathname)).toEqual(['/api/eu'])
  })
})

test('o que é de outra empresa ou não existe mostra o motivo', async () => {
  const pedidos = fingirApi({ 'GET /api/eu': () => json(pessoa()) }, () => erro(404, 'Pedido não encontrado.'))
  abrir('/pedidos/outro')
  expect(await screen.findByText('Pedido não encontrado.')).toBeTruthy()
  // Perguntar de novo daria a mesma resposta.
  expect(pedidos.filter(({ url }) => url.endsWith('/api/pedidos/outro'))).toHaveLength(1)
})
