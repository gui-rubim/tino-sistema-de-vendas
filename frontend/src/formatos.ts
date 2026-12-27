/** Dinheiro, datas e quantidades do jeito que a pessoa lê. */

// O mesmo fuso das regras da API, para "hoje" ser o mesmo dia nos dois lados.
const FUSO = 'America/Sao_Paulo'

const reais = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })
const numero = new Intl.NumberFormat('pt-BR')
const dia = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'UTC' })
const diaDaSemana = new Intl.DateTimeFormat('pt-BR', { weekday: 'long', timeZone: 'UTC' })
const diaEHora = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: FUSO })

/** A API manda dinheiro como texto, "1234.50", para não perder centavos no caminho. */
export const dinheiro = (valor: string) => reais.format(Number(valor))

/** Em centavos inteiros, porque 0.1 + 0.2 não dá 0.3 em número de ponto flutuante. */
export const emCentavos = (valor: string) => Math.round(Number(valor) * 100)
export const deCentavos = (centavos: number) => reais.format(centavos / 100)

export const inteiro = (valor: number) => numero.format(valor)
export const porcentagem = (valor: string) => `${numero.format(Number(valor))}%`

/** Uma data sem hora, como "2026-12-30". Não passa pelo fuso, senão viraria o dia anterior. */
export const data = (valor: string) => dia.format(new Date(valor))
export const dataComDia = (valor: string) => `${diaDaSemana.format(new Date(valor))}, ${data(valor)}`

export const dataEHora = (valor: string) => diaEHora.format(new Date(valor))

/** "1 caixa", "2 caixas". O nome da embalagem é livre, então cobre só o plural mais comum. */
export function contar(quantos: number, nome: string): string {
  if (Math.abs(quantos) === 1) return `${inteiro(quantos)} ${nome}`
  if (/[aeiou]$/i.test(nome)) return `${inteiro(quantos)} ${nome}s`
  if (/[rz]$/i.test(nome)) return `${inteiro(quantos)} ${nome}es`
  return `${inteiro(quantos)} ${nome}`
}

interface Embalado {
  unidade: string
  embalagem: string
}

/** As duas medidas: "120 unidades (2 caixas e mais 20)". */
export function nasDuasMedidas(
  unidades: number,
  { embalagens, soltas }: { embalagens: number; soltas: number },
  { unidade, embalagem }: Embalado,
): string {
  const total = contar(unidades, unidade)
  if (embalagens === 0) return total
  const partes = [contar(embalagens, embalagem), soltas !== 0 && `mais ${inteiro(soltas)}`]
  return `${total} (${partes.filter(Boolean).join(' e ')})`
}
