import { expect, test } from '@playwright/test'

test('o site lê do banco passando pela API', async ({ page }) => {
  await page.goto('/')

  await expect(page.getByText(/API e banco no ar\. Hora do banco/)).toBeVisible()
})

test('o site abre mesmo com a API fora do ar', async ({ page }) => {
  await page.route('**/api/**', (rota) => rota.abort())
  await page.goto('/')

  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByRole('alert')).toBeVisible()
})

test('abrir um endereço interno direto não dá erro do servidor', async ({ page }) => {
  await page.goto('/nao-existe')

  await expect(page.getByRole('heading', { name: 'Página não encontrada' })).toBeVisible()
})
