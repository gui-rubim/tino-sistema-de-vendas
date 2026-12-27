import { expect, test } from '@playwright/test'
import { entrar } from './visitante'

test('a IA está desligada, para os testes não gastarem a cota do dia', async ({ page }) => {
  await entrar(page, 'vendedor')
  await page.goto('/mensagens/nova')
  await page.getByRole('button', { name: /O de sempre/ }).click()
  await expect(
    page.getByText(/^Resposta gravada/),
    'A IA está ligada. Suba com ela desligada: GROQ_API_KEY= docker compose up -d --wait',
  ).toBeVisible({ timeout: 15_000 })
})
