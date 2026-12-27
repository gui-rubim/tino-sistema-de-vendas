/** O que não pode dar errado quando a pessoa clica: repetir, perder ou apagar o trabalho dos outros. */
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'
import { pedido } from './exemplos'
import { abrir, erro, fingirApi, json, pessoa, semRede } from './ferramentas'

const eu = { 'GET /api/eu': () => json(pessoa()) }
const verPedido = { ...eu, 'GET /api/pedidos/pe-1': () => json(pedido) }
const aprovado = { ...pedido, status: 'aprovado' as const, versao: 4, aprovado_em: '2026-01-10T13:00:00Z' }
const chaves = (pedidos: Request[]) =>
  pedidos.filter(({ method }) => method === 'POST').map(({ headers }) => headers.get('Idempotency-Key'))

test('tentar de novo depois de a internet cair manda a mesma chave', async () => {
  const antes = fingirApi({ ...verPedido, 'POST /api/pedidos/pe-1/aprovar': semRede })
  abrir('/pedidos/pe-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Aprovar' }))
  await screen.findByText(/O servidor não respondeu/)

  const depois = fingirApi({
    ...eu,
    'GET /api/pedidos/pe-1': () => json(aprovado),
    'POST /api/pedidos/pe-1/aprovar': () => json(aprovado),
  })
  fireEvent.click(screen.getByRole('button', { name: 'Aprovar' }))
  await screen.findByRole('button', { name: 'Marcar como separado' })

  expect(chaves(antes)[0]).toMatch(/^[A-Za-z0-9_-]{8,100}$/)
  expect(chaves(depois)).toEqual(chaves(antes))
})

test('cada ação nova tem a sua chave e manda a versão que estava na tela', async () => {
  let atual: unknown = pedido
  const pedidos = fingirApi({
    ...eu,
    'GET /api/pedidos/pe-1': () => json(atual),
    'POST /api/pedidos/pe-1/aprovar': () => json((atual = aprovado)),
    'POST /api/pedidos/pe-1/separar': () => json((atual = { ...aprovado, status: 'separado', versao: 5 })),
  })
  abrir('/pedidos/pe-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Aprovar' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Marcar como separado' }))
  await screen.findByRole('button', { name: 'Marcar como entregue' })

  const [primeira, segunda] = chaves(pedidos)
  expect(primeira).not.toBe(segunda)
  const corpos = await Promise.all(pedidos.filter(({ method }) => method === 'POST').map((p) => p.json()))
  expect(corpos).toEqual([{ versao: 3 }, { versao: 4 }])
})

test('se outra pessoa mudou antes, avisa e mostra como ficou', async () => {
  let atual: unknown = pedido
  fingirApi({
    ...eu,
    'GET /api/pedidos/pe-1': () => json(atual),
    'POST /api/pedidos/pe-1/aprovar': () => {
      atual = { ...pedido, status: 'cancelado', versao: 4 }
      return erro(409, 'Este pedido mudou enquanto você olhava. Abra de novo.')
    },
  })
  abrir('/pedidos/pe-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Aprovar' }))

  expect(await screen.findByText('Cancelado')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Aprovar' })).toBeNull()
  expect(screen.getByText(/Este pedido mudou enquanto você olhava/)).toBeTruthy()
})

test('editar manda a versão de quando a tela abriu, mesmo que o pedido mude no meio', async () => {
  let atual = pedido
  const pedidos = fingirApi({
    ...eu,
    'GET /api/clientes/c-1': () => json({ id: 'c-1', nome: 'Escola Girassol' }),
    'GET /api/pedidos/pe-1': () => json(atual),
    'PUT /api/pedidos/pe-1': () => erro(409, 'Este pedido mudou enquanto você olhava. Abra de novo.'),
  })
  abrir('/pedidos/pe-1/editar')
  const quantidade = await screen.findByLabelText('Quantidade de Caneta azul')
  fireEvent.change(quantidade, { target: { value: '5' } })

  // Voltar para a aba busca tudo de novo, e o pedido já é outro.
  atual = { ...pedido, versao: 9 }
  const antes = pedidos.length
  window.dispatchEvent(new Event('visibilitychange'))
  await waitFor(() => {
    expect(pedidos.length).toBeGreaterThan(antes)
  })
  fireEvent.click(screen.getByRole('button', { name: 'Salvar rascunho' }))

  await screen.findByText(/Este pedido mudou enquanto você olhava/)
  const enviado = pedidos.find(({ method }) => method === 'PUT')
  expect(await enviado?.json()).toEqual({
    versao: 3,
    cliente_id: 'c-1',
    desconto: '0.00',
    entrega: null,
    itens: [{ produto_id: 'p-azul', quantidade: 5, medida: 'unidade' }],
  })
})

test('se a sessão acaba no meio, volta para o início', async () => {
  fingirApi({ ...verPedido, 'POST /api/pedidos/pe-1/aprovar': () => erro(401, 'Entre para continuar.') })
  abrir('/pedidos/pe-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Aprovar' }))

  expect(await screen.findByText(/a demonstração ou a sessão venceu/)).toBeTruthy()
})

test('trocar de perfil joga fora o que o anterior tinha buscado', async () => {
  let papel = 'gerente'
  fingirApi({
    'GET /api/eu': () => json(pessoa()),
    'GET /api/pedidos/pe-1': () => json(papel === 'gerente' ? pedido : { ...pedido, total: null, desconto: null, subtotal: null, itens: [] }),
    'POST /api/demonstracao': () => {
      papel = 'estoque'
      return json({ ...pessoa(['mover_estoque']), nome: 'Elisa Nunes', papel })
    },
  })
  abrir('/pedidos/pe-1')
  await screen.findAllByText(/160,00/)
  fireEvent.click(screen.getByRole('button', { name: 'Estoque' }))

  await screen.findByText('Elisa Nunes, estoque')
  await waitFor(() => {
    expect(screen.queryByText(/160,00/)).toBeNull()
  })
  expect(screen.queryByRole('link', { name: 'Clientes' })).toBeNull()
  expect(await screen.findByText('Quem aprova é o vendedor ou o gerente.')).toBeTruthy()
})

test('desistir na confirmação não cancela o pedido', async () => {
  const pedidos = fingirApi(verPedido)
  window.confirm = () => false
  abrir('/pedidos/pe-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Cancelar pedido' }))

  expect(pedidos.some(({ method }) => method === 'POST')).toBe(false)
})

test('depois da ação, o resto da tela também é buscado de novo', async () => {
  const pedidos = fingirApi({
    ...verPedido,
    'GET /api/historico': () => json([]),
    'POST /api/pedidos/pe-1/aprovar': () => json(aprovado),
  })
  const buscas = () => pedidos.filter(({ url }) => new URL(url).pathname === '/api/historico').length
  abrir('/pedidos/pe-1')
  fireEvent.click(await screen.findByRole('button', { name: 'Aprovar' }))

  await waitFor(() => {
    expect(buscas()).toBe(2)
  })
})

test('quem não pode fazer a próxima etapa vê de quem ela é, sem o botão', async () => {
  fingirApi({ ...verPedido, 'GET /api/eu': () => json(pessoa(['mover_estoque'])) })
  abrir('/pedidos/pe-1')

  expect(await screen.findByText('Quem aprova é o vendedor ou o gerente.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Aprovar' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Cancelar pedido' })).toBeNull()
})
