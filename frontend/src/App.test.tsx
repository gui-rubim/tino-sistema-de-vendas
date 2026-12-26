import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { App } from './App'

function abrir(endereco = '/') {
  const consultas = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={consultas}>
      <MemoryRouter initialEntries={[endereco]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const noAr = () => Response.json({ banco: 'ok', hora_do_banco: '2026-01-10T12:00:00Z' })
const semBanco = () => Response.json({ banco: 'fora', hora_do_banco: null }, { status: 503 })

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('mostra que a API e o banco estão no ar', async () => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(noAr())))
  abrir()

  expect(screen.getByRole('status').textContent).toContain('Consultando')
  expect(await screen.findByText(/API e banco no ar/)).toBeTruthy()
})

test('avisa quando o banco cai e deixa tentar de novo', async () => {
  const pedido = vi.fn(() => Promise.resolve(semBanco()))
  vi.stubGlobal('fetch', pedido)
  abrir()

  await screen.findByRole('alert')
  pedido.mockImplementation(() => Promise.resolve(noAr()))
  fireEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }))

  expect(await screen.findByText(/API e banco no ar/)).toBeTruthy()
})

test('mostra o aviso quando a API está inacessível', async () => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('sem rede'))))
  abrir()

  expect(await screen.findByRole('alert')).toBeTruthy()
  expect(screen.getByRole('heading', { level: 1 })).toBeTruthy()
})

test('endereço desconhecido mostra o caminho de volta', () => {
  abrir('/nao-existe')

  expect(screen.getByRole('heading', { name: 'Página não encontrada' })).toBeTruthy()
})
