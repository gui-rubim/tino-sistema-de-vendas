/**
 * Tira de novo as imagens do passeio, que aparecem quando a API está fora do ar.
 * Uso, com tudo no ar: npm run passeio
 */
import { chromium } from '@playwright/test'

const SITE = process.env.ENDERECO ?? 'http://127.0.0.1:8090'

const navegador = await chromium.launch()
const pagina = await navegador.newPage({ viewport: { width: 1200, height: 800 }, locale: 'pt-BR', colorScheme: 'light' })
const botao = (name: string | RegExp) => pagina.getByRole('button', { name })
const foto = (nome: string) => pagina.screenshot({ path: `public/imagens/${nome}.png` })

await pagina.goto(SITE)
await botao('Entrar como gerente').click()
await botao('Fechar').click()
await pagina.getByText('Para repor').waitFor()
await foto('painel')

await pagina.goto(`${SITE}/mensagens/nova`)
await botao(/Lista por WhatsApp/).click()
await botao('“5 resmas de papel A4”').click()
await pagina.getByRole('heading', { name: 'O que foi lido' }).scrollIntoViewIfNeeded()
await pagina.evaluate(() => {
  window.scrollTo(0, document.body.scrollHeight)
})
await foto('conferencia')

await pagina.getByRole('radio', { name: /Papel sulfite A4 75 g/ }).check()
await pagina.getByLabel('Medida').selectOption('unidade')
await botao('Confirmar item').click()
await botao('Criar pedido').click()
await botao('Aprovar').click()
await botao('Marcar como separado').waitFor()
await foto('pedido')

await pagina.getByRole('link', { name: /Caneta esferográfica azul/ }).click()
await pagina.getByRole('cell', { name: /Reserva/ }).first().waitFor()
// Mais alta, para caber das quantidades até as movimentações. Mudou aqui, mude em Passeio.tsx.
await pagina.setViewportSize({ width: 1200, height: 1250 })
await foto('estoque')
await navegador.close()
