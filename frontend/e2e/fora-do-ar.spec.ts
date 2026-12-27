import { expect, test } from '@playwright/test'
import { entrar } from './visitante'

test('com a API fora do ar, o site abre, explica e mostra as imagens', async ({ page }) => {
  await page.route('**/api/**', (rota) => rota.abort())
  await page.goto('/')

  await expect(page.getByText(/O servidor não respondeu/)).toBeVisible()
  const imagens = page.getByRole('img')
  await expect(imagens).toHaveCount(4)
  for (const imagem of await imagens.all()) {
    await imagem.scrollIntoViewIfNeeded()
    await expect.poll(() => imagem.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0)
  }

  await page.unroute('**/api/**')
  await page.getByRole('button', { name: 'Tentar de novo' }).click()
  await expect(page.getByRole('button', { name: 'Entrar como gerente' })).toBeVisible()
})

test('se a API cai no meio do uso, a tela avisa e volta sozinha com um clique', async ({ page }) => {
  await entrar(page, 'gerente')
  await page.route('**/api/**', (rota) => rota.fulfill({ status: 502, body: 'Bad Gateway' }))
  await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name: 'Pedidos' }).click()
  await expect(page.getByText('O servidor não respondeu. Tente de novo em instantes.')).toBeVisible()

  await page.unroute('**/api/**')
  await page.getByRole('button', { name: 'Tentar de novo' }).click()
  await expect(page.getByRole('table')).toBeVisible()
})

test('abrir um endereço interno direto não dá erro do servidor', async ({ page }) => {
  await page.goto('/nao-existe')
  await expect(page.getByRole('heading', { name: 'Página não encontrada' })).toBeVisible()
})

test('nenhuma tela passa da largura do celular nem quebra', async ({ page }) => {
  const quebras: string[] = []
  page.on('pageerror', (erro) => quebras.push(erro.message))
  await entrar(page, 'gerente')
  const enderecos = ['/', '/painel', '/mensagens', '/mensagens/nova', '/pedidos', '/pedidos/novo', '/clientes', '/clientes/novo']
  for (const endereco of [...enderecos, '/produtos', '/produtos/novo', '/contas', '/historico', '/como-funciona', '/passeio', '/entrar']) {
    await page.goto(endereco)
    await expect(page.getByText('Carregando…')).toHaveCount(0)
    const sobra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    expect(sobra, endereco).toBeLessThanOrEqual(0)
  }
  expect(quebras).toEqual([])
})
