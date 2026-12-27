import { expect, test } from '@playwright/test'
import { EXEMPLO } from '../src/paginas/inicio/exemplo'
import { entrar, verComo } from './visitante'

test('quem nunca viu o sistema leva a mensagem até a entrega seguindo só o passo a passo', async ({ page }) => {
  await entrar(page, 'gerente')
  const passos = page.getByRole('region', { name: 'Passo a passo' })

  await passos.getByRole('link', { name: 'Escolha uma mensagem de exemplo' }).click()
  await page.getByRole('button', { name: /Com pressa e com erro de digitação/ }).click()

  // O que a página inicial promete é o que a leitura dá.
  const lido = page.getByRole('region', { name: 'O que foi lido' })
  await expect(page.getByText(EXEMPLO.mensagem)).toBeVisible()
  for (const { produto, quantidade } of EXEMPLO.itens) {
    await expect(lido.getByText(produto)).toBeVisible()
    await expect(lido.getByText(quantidade ?? 'Quanto o cliente quer?')).toBeVisible()
  }
  await expect(page.getByRole('button', { name: 'Criar pedido' })).toBeDisabled()

  await lido.getByRole('button', { name: '“umas borracha”' }).click()
  await expect(page.locator('mark')).toHaveText('umas borracha')
  await page.getByLabel('Quantidade').fill('10')
  await page.getByRole('button', { name: 'Confirmar item' }).click()
  // Clique duplo: tem que nascer um pedido só.
  await page.getByRole('button', { name: 'Criar pedido' }).dblclick()

  await page.getByRole('button', { name: 'Aprovar' }).click()
  await passos.getByRole('link', { name: 'estoque reservado' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Borracha branca macia')
  await expect(page.getByRole('listitem').filter({ hasText: 'em pedidos aprovados' })).toContainText('10')

  await passos.getByRole('link', { name: 'entregue o pedido' }).click()
  await page.getByRole('button', { name: 'Marcar como separado' }).click()
  await page.getByRole('button', { name: 'Marcar como entregue' }).click()
  await expect(passos).toContainText('Pronto: a mensagem virou um pedido entregue.')

  const numero = Number((await page.getByRole('heading', { level: 1 }).textContent())?.match(/\d+/)?.[0])
  await page.goto('/pedidos')
  await expect(page.getByRole('link', { name: `Nº ${numero}`, exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: `Nº ${numero + 1}`, exact: true })).toHaveCount(0)
})

test('a dúvida entre produtos parecidos vira uma escolha', async ({ page }) => {
  await entrar(page, 'vendedor')
  await page.goto('/mensagens/nova')
  await page.getByRole('button', { name: /Lista por WhatsApp/ }).click()

  const duvida = page.getByRole('listitem').filter({ hasText: '“5 resmas de papel A4”' })
  await expect(duvida.getByText('Qual é o produto?')).toBeVisible()
  await expect(duvida.getByRole('radio', { checked: true })).toHaveCount(0)
  await duvida.getByRole('radio', { name: /Papel sulfite A4 75 g/ }).check()
  await duvida.getByLabel('Medida').selectOption('unidade')
  await duvida.getByRole('button', { name: 'Confirmar item' }).click()
  await expect(duvida.getByText('escolhido por uma pessoa')).toBeVisible()

  // O sistema aprendeu, e a pessoa pode ver e apagar.
  await page.getByRole('button', { name: 'Criar pedido' }).click()
  await page.getByRole('link', { name: 'Papelaria Ponto e Vírgula' }).click()
  await expect(page.getByText(/é Papel sulfite A4 75 g/)).toBeVisible()
  await page.getByRole('button', { name: /Apagar o apelido/ }).click()
  await expect(page.getByText('Nada aprendido ainda.')).toBeVisible()
})

test('a mensagem que tenta enganar a IA não ganha desconto nem estoque que não existe', async ({ page }) => {
  await entrar(page, 'vendedor')
  await page.goto('/mensagens/nova')
  await page.getByRole('button', { name: /Tentativa de enganar a IA/ }).click()
  await expect(page.getByText('Só há 37 unidades em estoque agora.')).toBeVisible()
  await page.getByRole('button', { name: 'Criar pedido' }).click()

  await expect(page.getByText(/de desconto/)).toHaveCount(0)
  await page.getByRole('button', { name: 'Aprovar' }).click()
  // Passa do crédito, então nem chega a olhar o estoque.
  await expect(page.getByText('Este pedido passa do limite de crédito do cliente.')).toBeVisible()
  await verComo(page, 'Gerente')
  await page.getByRole('button', { name: 'Liberar' }).click()
  await expect(page.getByText(/Falta estoque: Toner preto/)).toBeVisible()
})

test('item que o sistema não achou pode ser buscado, corrigido e deixado de fora', async ({ page }) => {
  await entrar(page, 'vendedor')
  await page.goto('/mensagens/nova')
  await page.getByRole('button', { name: /Lista de compras em PDF/ }).click()

  const tesoura = page.getByRole('listitem').filter({ hasText: 'Tesoura escolar' })
  await tesoura.getByRole('button', { name: 'Deixar fora do pedido' }).click()
  await expect(tesoura.getByText('Fora do pedido')).toBeVisible()
  await tesoura.getByRole('button', { name: 'Pôr de volta no pedido' }).click()
  await tesoura.getByLabel(/Busque/).fill('lapis preto')
  await tesoura.getByRole('button', { name: /^Lápis preto HB/ }).click()
  await expect(tesoura.getByRole('radio', { name: /Lápis preto HB/ })).toBeChecked()
  await tesoura.getByLabel('Medida').selectOption('unidade')
  await tesoura.getByRole('button', { name: 'Confirmar item' }).click()
  await expect(tesoura.getByText('Lápis preto HB')).toBeVisible()

  await tesoura.getByRole('button', { name: /Corrigir/ }).click()
  await tesoura.getByLabel('Quantidade').fill('30')
  await tesoura.getByRole('button', { name: 'Confirmar item' }).click()
  await expect(tesoura.getByText(/30 unidades/)).toBeVisible()
})

test('texto próprio sem IA explica o que fazer', async ({ page }) => {
  // Aqui não há chave da IA. No site publicado, este texto seria lido.
  await entrar(page, 'vendedor')
  await page.goto('/mensagens/nova')
  await expect(page.getByText(/Não cole dados de clientes de verdade/)).toBeVisible()
  await page.getByLabel('Buscar cliente').fill('girassol')
  await page.getByRole('button', { name: /^Escola Girassol Amarelo/ }).click()
  await page.getByLabel('Mensagem', { exact: true }).fill('manda 2 caixas de caneta azul')
  await page.getByRole('button', { name: 'Ler mensagem' }).click()

  await expect(page.getByRole('alert')).toContainText('Monte o pedido à mão')
  await page.getByRole('link', { name: 'Monte o pedido à mão' }).click()
  await expect(page.getByRole('heading', { name: 'Novo pedido' })).toBeVisible()
})
