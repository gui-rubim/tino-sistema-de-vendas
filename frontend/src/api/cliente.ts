import createClient from 'openapi-fetch'
import type { components, paths } from './tipos'

/** Um formato da API pelo nome que ele tem lá, como `Esquema<'PedidoVisto'>`. */
export type Esquema<Nome extends keyof components['schemas']> = components['schemas'][Nome]

const ESPERA_NO_MAXIMO = 30_000
const SEM_RESPOSTA = 'O servidor não respondeu. Tente de novo em instantes.'

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (pedido) => fetch(pedido, { signal: AbortSignal.timeout(ESPERA_NO_MAXIMO) }),
})

/** O que deu errado, em uma frase que já dá para mostrar. O status é 0 quando nem veio resposta. */
export class ErroDaApi extends Error {
  readonly status: number

  constructor(status: number, frase: string) {
    super(frase)
    this.status = status
  }
}

/** Devolve só os dados. Qualquer erro vira um `ErroDaApi`. */
export async function pedir<Dados>(
  pedido: Promise<{ data?: Dados; error?: unknown; response: Response }>,
): Promise<NonNullable<Dados>> {
  const { data, error, response } = await pedido.catch(() => {
    throw new ErroDaApi(0, SEM_RESPOSTA)
  })
  if (!response.ok) throw new ErroDaApi(response.status, explicar(error, response.status))
  return data as NonNullable<Dados>
}

function explicar(erro: unknown, status: number): string {
  const detalhe = typeof erro === 'object' && erro !== null && 'detail' in erro ? erro.detail : null
  if (typeof detalhe === 'string') return detalhe
  if (Array.isArray(detalhe)) return explicarCampos(detalhe as Esquema<'ValidationError'>[])
  return status >= 500 ? SEM_RESPOSTA : 'Não deu certo. Tente de novo.'
}

/** As telas já conferem os campos antes de enviar, então isto quase nunca aparece. */
function explicarCampos(campos: Esquema<'ValidationError'>[]): string {
  // As regras escritas no Tino já vêm em português. As da biblioteca vêm em inglês.
  const nossa = campos.find((campo) => campo.msg.startsWith('Value error, '))
  if (nossa) return nossa.msg.replace('Value error, ', '')
  const nomes = campos.map((campo) => String(campo.loc.at(-1)).replaceAll('_', ' '))
  return `Confira o que foi preenchido: ${[...new Set(nomes)].join(', ')}.`
}
