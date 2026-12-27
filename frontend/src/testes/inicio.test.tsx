import { fireEvent, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { abrir, erro, fingirApi, json, pessoa, semRede } from './ferramentas'

const painel = { pedidos: { rascunho: 2 }, faltando: null, vendas: null, contas: null }
const deslogado = { 'GET /api/eu': () => erro(401, 'Entre para continuar.') }

test('entra sem cadastro no perfil escolhido e vai para o painel', async () => {
  const pedidos = fingirApi({
    ...deslogado,
    'POST /api/demonstracao': () => json(pessoa()),
    'GET /api/painel': () => json(painel),
  })
  abrir('/')
  fireEvent.click(await screen.findByRole('button', { name: 'Entrar como estoque' }))

  expect(await screen.findByRole('heading', { name: 'Painel de Ana Prado' })).toBeTruthy()
  const entrada = pedidos.find(({ method }) => method === 'POST')
  expect(await entrada?.json()).toEqual({ papel: 'estoque' })
})

test('com a API fora do ar, o site abre, explica e mostra as imagens', async () => {
  fingirApi({}, semRede)
  abrir('/')

  expect((await screen.findByRole('alert')).textContent).toContain('O servidor não respondeu')
  expect(screen.getByRole('heading', { level: 1 })).toBeTruthy()
  expect(screen.getAllByRole('img')).toHaveLength(4)

  fingirApi(deslogado)
  fireEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }))
  expect(await screen.findByRole('button', { name: 'Entrar como gerente' })).toBeTruthy()
})

test('com a demonstração cheia, mostra o aviso da API e as imagens', async () => {
  fingirApi({ ...deslogado, 'POST /api/demonstracao': () => erro(503, 'A demonstração está cheia agora.') })
  abrir('/')
  fireEvent.click(await screen.findByRole('button', { name: 'Entrar como gerente' }))

  expect(await screen.findByText('A demonstração está cheia agora.')).toBeTruthy()
  expect(screen.getAllByRole('img')).toHaveLength(4)
})

test('quem abre uma tela de dentro sem entrar volta para o início com o motivo', async () => {
  fingirApi(deslogado)
  abrir('/pedidos')

  expect(await screen.findByText(/Entre para abrir aquela tela/)).toBeTruthy()

  // Depois de entrar, voltar ao início não repete o aviso.
  fingirApi({ 'GET /api/eu': () => json(pessoa()), 'POST /api/demonstracao': () => json(pessoa()), 'GET /api/painel': () => json(painel) })
  fireEvent.click(screen.getByRole('button', { name: 'Entrar como gerente' }))
  await screen.findByRole('heading', { name: 'Painel de Ana Prado' })
  fireEvent.click(screen.getByRole('link', { name: 'Tino' }))
  expect(await screen.findByText(/Sua demonstração continua aberta/)).toBeTruthy()
  expect(screen.queryByText(/Entre para abrir aquela tela/)).toBeNull()
})

test('quem é de uma empresa de verdade não vê a troca de perfil nem abre demonstração sem querer', async () => {
  fingirApi({ 'GET /api/eu': () => json(pessoa([], false)) })
  abrir('/')

  expect(await screen.findByRole('link', { name: 'Abrir o painel' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Entrar como/ })).toBeNull()
  expect(screen.queryByRole('group', { name: 'Ver como' })).toBeNull()
})

test('a senha errada mostra o que a API disse', async () => {
  fingirApi({ ...deslogado, 'POST /api/entrar': () => erro(401, 'Empresa, e-mail ou senha incorretos.') })
  abrir('/entrar')
  for (const [campo, valor] of [['Empresa', 'papelaria'], ['E-mail', 'ana@exemplo.example'], ['Senha', ' errada ']] as const) {
    fireEvent.change(await screen.findByLabelText(new RegExp(`^${campo}`)), { target: { value: valor } })
  }
  fireEvent.click(screen.getByRole('button', { name: 'Entrar' }))

  expect(await screen.findByText('Empresa, e-mail ou senha incorretos.')).toBeTruthy()
})

test('endereço desconhecido mostra o caminho de volta', async () => {
  fingirApi(deslogado)
  abrir('/nao-existe')
  expect(await screen.findByRole('heading', { name: 'Página não encontrada' })).toBeTruthy()
})
