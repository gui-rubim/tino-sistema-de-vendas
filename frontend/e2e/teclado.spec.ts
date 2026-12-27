import { expect, test, type Page } from '@playwright/test'

test.skip(({ isMobile }) => isMobile, 'Celular não tem Tab.')

/** Aperta Tab até chegar, como quem não usa o mouse. */
async function tabAte(page: Page, nome: RegExp) {
  for (let vezes = 0; vezes < 80; vezes++) {
    await page.keyboard.press('Tab')
    const atual = await page.evaluate(() => {
      const foco = document.activeElement
      const rotulo = foco instanceof HTMLInputElement ? foco.labels?.[0]?.textContent : null
      return foco?.getAttribute('aria-label') ?? rotulo ?? foco?.textContent ?? ''
    })
    if (nome.test(atual)) return
  }
  throw new Error(`O Tab não chegou em ${nome.source}.`)
}

test('dá para ir da página inicial ao pedido aprovado sem o mouse', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('button', { name: 'Entrar como gerente' })).toBeVisible()
  await tabAte(page, /^Entrar como gerente/)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('link', { name: 'Escolha uma mensagem de exemplo' })).toBeVisible()
  await tabAte(page, /^Escolha uma mensagem/)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: /Com pressa/ })).toBeVisible()
  await tabAte(page, /Com pressa/)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Confirmar item' })).toBeVisible()
  await tabAte(page, /^Quantidade/)
  await page.keyboard.type('10')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Criar pedido' })).toBeEnabled()
  await tabAte(page, /^Criar pedido/)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Aprovar' })).toBeVisible()
  await tabAte(page, /^Aprovar/)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Marcar como separado' })).toBeVisible()
})

test('buscar numa lista não tira o foco do campo, e voltar desfaz a busca', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Entrar como gerente' }).click()
  await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name: 'Produtos' }).click()
  const campo = page.getByLabel('Buscar por nome ou código')
  await campo.fill('toner')
  await campo.press('Enter')
  await expect(page.getByRole('row')).toHaveCount(2)
  await expect(campo).toBeFocused()

  await page.goBack()
  await expect(campo).toHaveValue('')
  await expect(page.getByText('Página 1 de 2, 30 no total')).toBeVisible()
})
