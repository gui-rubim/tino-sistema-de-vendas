import { expect, test } from '@playwright/test'
import { abrirPeloMenu, entrar, montarPedido, verComo } from './visitante'

test('vendedor aprova, estoque entrega e financeiro recebe o mesmo pedido', async ({ page }) => {
  await entrar(page, 'vendedor')
  await montarPedido(page)
  await page.getByRole('button', { name: 'Aprovar' }).click()
  await expect(page.getByText('Quem separa é o estoque ou o gerente.')).toBeVisible()

  // Trocar de perfil não sai da tela, e o estoque não vê preço.
  await verComo(page, 'Estoque')
  await page.getByRole('button', { name: 'Marcar como separado' }).click()
  await page.getByRole('button', { name: 'Marcar como entregue' }).click()
  await expect(page.getByText('Entregue', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('R$')).toHaveCount(0)
  await page.goto('/clientes')
  await expect(page.getByText('Seu perfil não pode ver isto.')).toBeVisible()

  await verComo(page, 'Financeiro')
  await abrirPeloMenu(page, 'Contas a receber')
  await page.getByLabel('Buscar por cliente').fill('monte sereno')
  await page.getByRole('button', { name: 'Buscar' }).click()
  await page.getByLabel('Situação').selectOption('A vencer')
  const contas = page.getByRole('row').filter({ hasText: 'A vencer' })
  await expect(contas.first()).toBeVisible()
  const antes = await contas.count()
  page.on('dialog', (janela) => void janela.accept())
  await contas.last().getByRole('button', { name: /Marcar como paga/ }).click()
  await expect(contas).toHaveCount(antes - 1)
})

test('desconto alto espera o gerente, e cancelar devolve a reserva', async ({ page }) => {
  await entrar(page, 'vendedor')
  await montarPedido(page, { desconto: '20' })
  await page.getByRole('button', { name: 'Aprovar' }).click()
  await expect(page.getByText('Este pedido tem mais de 10% de desconto.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Liberar' })).toHaveCount(0)

  await verComo(page, 'Gerente')
  await page.getByRole('button', { name: 'Liberar' }).click()
  await expect(page.getByText('O estoque está reservado para este pedido.')).toBeVisible()
  page.on('dialog', (janela) => void janela.accept())
  await page.getByRole('button', { name: 'Cancelar pedido' }).click()
  await expect(page.getByText('Cancelado', { exact: true }).first()).toBeVisible()

  // O histórico do pedido é só dele.
  const historico = page.getByRole('listitem').filter({ hasText: /pedido \d+/ })
  await expect(historico.filter({ hasText: 'cancelou o pedido' })).toBeVisible()
  await expect(page.getByText('criou a empresa')).toHaveCount(0)
})

test('editar o rascunho troca os itens e o total', async ({ page }) => {
  await entrar(page, 'vendedor')
  await montarPedido(page)
  await page.getByRole('link', { name: 'Editar' }).click()
  await page.getByLabel('Quantidade de Lápis preto HB').fill('10')
  await page.getByLabel('Data de entrega').fill('2030-05-20')
  await page.getByRole('button', { name: 'Salvar rascunho' }).click()

  await expect(page.getByRole('cell', { name: '10 unidades' })).toBeVisible()
  await expect(page.getByText('20/05/2030')).toBeVisible()
})

test('gerente cadastra, muda preço, ajusta o estoque e vê tudo no histórico', async ({ page }) => {
  await entrar(page, 'gerente')
  await abrirPeloMenu(page, 'Produtos')
  await page.getByRole('link', { name: 'Novo produto' }).click()
  await page.getByLabel('Código', { exact: true }).fill('TES-01')
  await page.getByLabel('Nome', { exact: true }).fill('Tesoura escolar')
  await page.getByLabel('Unidades por embalagem').fill('12')
  await page.getByLabel('Preço por unidade').fill('7.5')
  await page.getByLabel('Custo por unidade').fill('4')
  await page.getByLabel('Estoque inicial').fill('24')
  await page.getByRole('button', { name: 'Salvar', exact: true }).click()
  await expect(page.getByText('24 unidades (2 caixas)')).toBeVisible()

  await page.getByLabel('Quantidade').fill('1')
  await page.getByLabel('Medida').selectOption('embalagem')
  await page.getByLabel('Motivo').fill('Caixa molhada')
  await page.getByRole('button', { name: 'Ajustar' }).click()
  await expect(page.getByText('12 unidades (1 caixa)')).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Ajuste Caixa molhada' })).toBeVisible()

  await abrirPeloMenu(page, 'Clientes')
  await page.getByRole('link', { name: 'Novo cliente' }).click()
  await page.getByLabel('Nome', { exact: true }).fill('Bazar do Teste')
  await page.getByLabel('Limite de crédito').fill('500')
  await page.getByRole('button', { name: 'Salvar', exact: true }).click()
  await page.getByLabel('Buscar produto').fill('TES-01')
  await page.getByRole('button', { name: 'Buscar' }).click()
  await page.getByRole('button', { name: 'Mudar o preço de Tesoura escolar' }).click()
  await page.getByLabel('Preço deste cliente').fill('6.99')
  await page.getByRole('button', { name: 'Salvar', exact: true }).click()
  await expect(page.getByRole('cell', { name: 'R$ 6,99 Preço próprio' })).toBeVisible()

  await page.getByRole('button', { name: 'Editar cadastro' }).click()
  await page.getByLabel('Prazo para pagar, em dias').fill('15')
  await page.getByRole('button', { name: 'Salvar', exact: true }).click()
  await expect(page.getByText('15 dias')).toBeVisible()

  await abrirPeloMenu(page, 'Histórico')
  await expect(page.getByText('prazo em dias: 0 → 15')).toBeVisible()
  await expect(page.getByText('motivo: Caixa molhada')).toBeVisible()
})

test('recomeçar troca a cópia, e sair fecha a sessão', async ({ page }) => {
  await entrar(page, 'gerente')
  await page.goto('/clientes/novo')
  await page.getByLabel('Nome', { exact: true }).fill('Só na cópia velha')
  await page.getByRole('button', { name: 'Salvar', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Só na cópia velha' })).toBeVisible()

  page.on('dialog', (janela) => void janela.accept())
  await page.getByRole('button', { name: 'Recomeçar' }).click()
  await expect(page.getByRole('heading', { name: /Painel de/ })).toBeVisible()
  await page.goto('/clientes?busca=copia+velha')
  await expect(page.getByText('Nada encontrado.')).toBeVisible()

  await page.getByRole('button', { name: 'Sair' }).click()
  await expect(page.getByRole('button', { name: 'Entrar como gerente' })).toBeVisible()
  await expect(page.getByText(/Entre para abrir aquela tela/)).toHaveCount(0)
  await page.goto('/painel')
  await expect(page.getByText(/Entre para abrir aquela tela/)).toBeVisible()
})
