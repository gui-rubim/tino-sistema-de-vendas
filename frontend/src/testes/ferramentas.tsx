import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import type { Eu, Permissao } from '../api/acesso'
import { criarConsultas } from '../api/consultas'
import { App } from '../App'

const TODAS: Permissao[] = [
  'ver_clientes_e_precos',
  'editar_pedido',
  'aprovar_pedido',
  'liberar_pedido',
  'mover_estoque',
  'comprar',
  'contas_e_cobranca',
  'historico_e_usuarios',
  'editar_cadastros',
]

export function pessoa(permissoes: Permissao[] = TODAS, demonstracao = true): Eu {
  return {
    nome: 'Ana Prado',
    email: 'ana@exemplo.example',
    papel: 'gerente',
    permissoes,
    empresa: {
      nome: 'Distribuidora de Exemplo',
      apelido: 'demonstracao-1',
      demonstracao,
      vence_em: demonstracao ? '2026-01-11T12:00:00Z' : null,
    },
  }
}

type Resposta = Response | Promise<Response>
/** "GET /api/pedidos" ou só "GET /api/pedidos/*". O que não está aqui responde com `resto`. */
type Rotas = Record<string, (pedido: Request) => Resposta>

export const json = (corpo: unknown, status = 200) => Response.json(corpo, { status })
export const erro = (status: number, detail: unknown = 'Recusado pela API.') => json({ detail }, status)
/** Quando a API quebra, vem um texto solto, e não o formato dela. */
export const quebrou = () => new Response('Internal Server Error', { status: 500 })
export const semRede = () => Promise.reject(new TypeError('sem rede'))
export const nuncaResponde = () => new Promise<Response>(() => undefined)

/** Uma API de mentira. Devolve os pedidos que chegaram, para o teste conferir. */
export function fingirApi(rotas: Rotas, resto: Rotas[string] = () => erro(404)) {
  const pedidos: Request[] = []
  vi.stubGlobal('fetch', (pedido: Request) => {
    pedidos.push(pedido.clone())
    const caminho = `${pedido.method} ${new URL(pedido.url).pathname}`
    const certa = Object.keys(rotas).find((rota) =>
      rota.endsWith('*') ? caminho.startsWith(rota.slice(0, -1)) : caminho === rota,
    )
    return Promise.resolve((certa ? rotas[certa] : resto)?.(pedido))
  })
  return pedidos
}

/** Abre o site em um endereço, com a mesma configuração de verdade, só sem esperar entre tentativas. */
export function abrir(endereco: string) {
  const consultas = criarConsultas()
  const { queries } = consultas.getDefaultOptions()
  consultas.setDefaultOptions({ ...consultas.getDefaultOptions(), queries: { ...queries, retryDelay: 0 } })
  return render(
    <QueryClientProvider client={consultas}>
      <MemoryRouter initialEntries={[endereco]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
