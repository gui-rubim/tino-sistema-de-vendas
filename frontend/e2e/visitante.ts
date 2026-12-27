import { expect, type Page } from '@playwright/test'

type Perfil = 'gerente' | 'vendedor' | 'estoque' | 'financeiro'

/** Entra pela página inicial, como alguém que nunca viu o sistema. */
export async function entrar(page: Page, perfil: Perfil) {
  await page.goto('/')
  await page.getByRole('button', { name: `Entrar como ${perfil}` }).click()
  await expect(page.getByRole('heading', { name: /Painel de/ })).toBeVisible()
}

export async function verComo(page: Page, perfil: 'Gerente' | 'Vendedor' | 'Estoque' | 'Financeiro') {
  const botao = page.getByRole('group', { name: 'Ver como' }).getByRole('button', { name: perfil })
  await botao.click()
  await expect(botao).toHaveAttribute('aria-pressed', 'true')
}

export async function abrirPeloMenu(page: Page, nome: string) {
  await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name: nome }).click()
}

/** Busca no campo e clica no resultado. */
export async function escolher(page: Page, campo: string, busca: string, nome: string) {
  await page.getByLabel(campo).fill(busca)
  await page.getByRole('button', { name: new RegExp(`^${nome}`) }).click()
}

/** Monta um pedido à mão e para no rascunho. */
export async function montarPedido(page: Page, { quantidade = '1', desconto = '0' } = {}) {
  await abrirPeloMenu(page, 'Pedidos')
  await page.getByRole('link', { name: 'Novo pedido' }).click()
  await escolher(page, 'Buscar cliente', 'monte sereno', 'Colégio Monte Sereno')
  await escolher(page, 'Buscar produto para incluir', 'lapis preto', 'Lápis preto HB')
  await page.getByLabel('Quantidade de Lápis preto HB').fill(quantidade)
  await page.getByLabel('Medida de Lápis preto HB').selectOption('caixa')
  await page.getByLabel('Desconto em %').fill(desconto)
  await page.getByRole('button', { name: 'Salvar rascunho' }).click()
  await expect(page.getByRole('heading', { name: /Pedido nº/ })).toBeVisible()
}
