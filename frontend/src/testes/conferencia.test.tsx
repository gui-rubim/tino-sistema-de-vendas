import { fireEvent, screen, within } from '@testing-library/react'
import { expect, test } from 'vitest'
import type { Mensagem } from '../api/mensagens'
import { acharTrecho } from '../paginas/conferencia/MensagemOriginal'
import { caneta, item, mensagem, pedido } from './exemplos'
import { abrir, erro, fingirApi, json, pessoa } from './ferramentas'

const preta = { ...caneta, id: 'p-preta', nome: 'Caneta preta' }
const emDuvida = { ...item, produto: null, achado_por: null, unidades: null, duvidas: ['produto' as const], opcoes: [caneta, preta] }

function abrirMensagem(atual: Mensagem, outras: Parameters<typeof fingirApi>[0] = {}) {
  const pedidos = fingirApi({
    'GET /api/eu': () => json(pessoa()),
    'GET /api/mensagens/m-1': () => json(atual),
    ...outras,
  })
  abrir('/mensagens/m-1')
  return pedidos
}

test('com dúvida, não dá para criar o pedido, e nenhuma opção vem escolhida', async () => {
  abrirMensagem({ ...mensagem, itens: [emDuvida] })

  expect(await screen.findByText('Falta responder 1 item para criar o pedido.')).toBeTruthy()
  expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Criar pedido' }).disabled).toBe(true)
  expect(screen.getAllByRole<HTMLInputElement>('radio').map((opcao) => opcao.checked)).toEqual([false, false])
})

test('responder manda a escolha e libera o pedido', async () => {
  let atual: Mensagem = { ...mensagem, itens: [emDuvida] }
  const pedidos = abrirMensagem(atual, {
    'GET /api/mensagens/m-1': () => json(atual),
    'POST /api/mensagens/m-1/respostas': () => {
      atual = { ...mensagem, itens: [{ ...item, produto: preta, respondido: true }] }
      return json(atual)
    },
    'POST /api/mensagens/m-1/pedido': () => json(pedido, 201),
    'GET /api/pedidos/pe-1': () => json(pedido),
  })
  fireEvent.click(await screen.findByRole('radio', { name: /Caneta preta/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar item' }))

  const criar = await screen.findByRole<HTMLButtonElement>('button', { name: 'Criar pedido' })
  await screen.findByText('Caneta preta')
  expect(await pedidos.find(({ method }) => method === 'POST')?.json()).toEqual({
    respostas: [{ item_id: 'i-1', ignorar: false, produto_id: 'p-preta', quantidade: 2, medida: 'embalagem' }],
  })
  expect(criar.disabled).toBe(false)
  fireEvent.click(criar)
  expect(await screen.findByRole('heading', { name: 'Pedido nº 7' })).toBeTruthy()
})

test('escolher um item marca o trecho dele na mensagem', async () => {
  abrirMensagem(mensagem)
  expect(document.querySelector('mark')).toBeNull()
  fireEvent.click(await screen.findByRole('button', { name: '“2 cx de caneta azul”' }))

  expect(document.querySelector('mark')?.textContent).toBe('2 cx de caneta azul')
})

test('o mesmo trecho duas vezes marca o lugar de cada um', () => {
  const texto = '1 caneta e 1 caneta'
  expect([0, 1, 2].map((vez) => acharTrecho(texto, '1 caneta', vez))).toEqual([0, 11, 11])
  expect(acharTrecho(texto, 'lápis', 0)).toBe(-1)
})

test('o texto do cliente aparece como texto, e nunca como código da página', async () => {
  const texto = '<img src=x onerror="alert(1)"> 2 cx de caneta azul'
  abrirMensagem({ ...mensagem, texto })

  expect(await screen.findByText(texto)).toBeTruthy()
  expect(document.querySelector('main img')).toBeNull()
})

test('avisa preço diferente, falta de estoque, leitura gravada e o que foi descartado', async () => {
  abrirMensagem({
    ...mensagem,
    leitura: { ...mensagem.leitura, gravada: true, descartados: ['1 trator'] },
    itens: [{ ...item, preco_citado: '1.00', preco_diferente: true, produto: { ...caneta, disponivel: 20 } }],
  })

  expect(await screen.findByText(/O cliente falou em R\$\s1,00/)).toBeTruthy()
  expect(screen.getByText('Só há 20 unidades em estoque agora.')).toBeTruthy()
  expect(screen.getByText(/Resposta gravada/)).toBeTruthy()
  expect(screen.getByText(/foi descartado: 1 trator/)).toBeTruthy()
})

test('leitura que falhou diz o motivo e deixa ler de novo ou montar à mão', async () => {
  abrirMensagem({ ...mensagem, itens: [], leitura: { ...mensagem.leitura, status: 'falhou', erro: 'A IA está fora do ar.' } })

  const aviso = await screen.findByRole('alert')
  expect(aviso.textContent).toContain('A IA está fora do ar.')
  expect(within(aviso).getByRole('button', { name: 'Ler de novo' })).toBeTruthy()
  expect(within(aviso).getByRole('link', { name: 'Montar o pedido à mão' }).getAttribute('href')).toBe('/pedidos/novo?cliente=c-1')
})

test('enquanto a IA lê, a tela pergunta de novo sozinha até ficar pronta', async () => {
  let vezes = 0
  fingirApi({
    'GET /api/eu': () => json(pessoa()),
    'GET /api/mensagens/m-1': () => {
      vezes += 1
      return json(vezes === 1 ? { ...mensagem, itens: [], leitura: { ...mensagem.leitura, status: 'na_fila' } } : mensagem)
    },
  })
  abrir('/mensagens/m-1')

  expect(await screen.findByText(/A IA está lendo/)).toBeTruthy()
  expect(await screen.findByText('Caneta azul', {}, { timeout: 4000 })).toBeTruthy()
})

test('a recusa da API aparece perto do botão', async () => {
  abrirMensagem(mensagem, { 'POST /api/mensagens/m-1/pedido': () => erro(409, 'Caneta azul está desativado.') })
  fireEvent.click(await screen.findByRole('button', { name: 'Criar pedido' }))

  expect(await screen.findByText('Caneta azul está desativado.')).toBeTruthy()
})
