import { expect, test } from 'vitest'
import { ErroDaApi, pedir } from '../api/cliente'
import { contar, data, dataComDia, dataEHora, deCentavos, dinheiro, emCentavos, nasDuasMedidas } from '../formatos'
import { seExistir, STATUS_DO_PEDIDO } from '../nomes'

const semEspacoEspecial = (texto: string) => texto.replaceAll('\u00a0', ' ')

test('dinheiro não perde centavos', () => {
  expect(semEspacoEspecial(dinheiro('1234.50'))).toBe('R$ 1.234,50')
  // Em ponto flutuante, 1.15 * 100 dá 114.99999999999999.
  expect(emCentavos('1.15')).toBe(115)
  expect(semEspacoEspecial(deCentavos(emCentavos('0.10') * 3))).toBe('R$ 0,30')
})

test('uma data sem hora continua no mesmo dia', () => {
  expect(data('2026-12-30')).toBe('30/12/2026')
  expect(dataComDia('2026-12-30')).toBe('quarta-feira, 30/12/2026')
})

test('a hora aparece no fuso da distribuidora', () => {
  expect(dataEHora('2026-12-28T01:30:00Z')).toContain('27/12/2026')
})

test('quantidade nas duas medidas, com o plural certo', () => {
  const rolo = { unidade: 'rolo', embalagem: 'pacote' }
  expect(nasDuasMedidas(12, { embalagens: 2, soltas: 0 }, rolo)).toBe('12 rolos (2 pacotes)')
  expect(nasDuasMedidas(8, { embalagens: 1, soltas: 2 }, rolo)).toBe('8 rolos (1 pacote e mais 2)')
  expect(nasDuasMedidas(1, { embalagens: 0, soltas: 1 }, rolo)).toBe('1 rolo')
  expect([contar(0, 'dia'), contar(1, 'dia'), contar(2, 'par')]).toEqual(['0 dias', '1 dia', '2 pares'])
})

test('filtro inventado no endereço é ignorado', () => {
  expect(seExistir(STATUS_DO_PEDIDO, 'aprovado')).toBe('aprovado')
  expect(seExistir(STATUS_DO_PEDIDO, 'toString')).toBeUndefined()
  expect(seExistir(STATUS_DO_PEDIDO, null)).toBeUndefined()
})

test.each([
  ['uma frase da API', 409, { detail: 'Falta estoque.' }, 'Falta estoque.'],
  ['campo recusado', 422, { detail: [{ loc: ['body', 'limite_de_credito'], msg: 'Input should be…', type: 'x' }] }, 'Confira o que foi preenchido: limite de credito.'],
  ['regra nossa', 422, { detail: [{ loc: ['body'], msg: 'Value error, O mesmo produto aparece duas vezes.', type: 'x' }] }, 'O mesmo produto aparece duas vezes.'],
  ['página de erro do caminho', 502, '<html>', 'O servidor não respondeu. Tente de novo em instantes.'],
])('explica o erro: %s', async (_, status, error, frase) => {
  const falha = await pedir(Promise.resolve({ error, response: new Response(null, { status }) })).catch((erro: unknown) => erro)
  expect(falha).toBeInstanceOf(ErroDaApi)
  expect(falha).toMatchObject({ status, message: frase })
})
