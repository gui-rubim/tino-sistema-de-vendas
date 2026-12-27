import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { api, pedir, type Esquema } from './cliente'
import type { FiltrosDeCadastro } from './clientes'
import { useAcao } from './consultas'

export type Produto = Esquema<'ProdutoVisto'>
export type DadosDoProduto = Required<Omit<Esquema<'ProdutoNovo'>, 'estoque_inicial'>>

const POR_VEZ = 20
const doProduto = (id: string) => ({ path: { produto_id: id } })

export function useProdutos(filtros: FiltrosDeCadastro & { faltando?: boolean }, buscar = true) {
  return useQuery({
    queryKey: ['produtos', filtros],
    queryFn: () => pedir(api.GET('/api/produtos', { params: { query: filtros } })),
    enabled: buscar,
  })
}

export function useProduto(id: string) {
  return useQuery({
    queryKey: ['produto', id],
    queryFn: () => pedir(api.GET('/api/produtos/{produto_id}', { params: doProduto(id) })),
  })
}

export function useMovimentacoes(id: string) {
  return useInfiniteQuery({
    queryKey: ['produto', id, 'movimentacoes'],
    queryFn: ({ pageParam }) =>
      pedir(
        api.GET('/api/produtos/{produto_id}/movimentacoes', {
          params: { ...doProduto(id), query: { limite: POR_VEZ, antes_de: pageParam } },
        }),
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (ultima) => (ultima.length < POR_VEZ ? undefined : ultima.at(-1)?.id),
  })
}

export function useCriarProduto(depois: (produto: Produto) => unknown) {
  return useAcao((dados: Esquema<'ProdutoNovo'>) => pedir(api.POST('/api/produtos', { body: dados })), depois)
}

export function useMudarProduto(id: string) {
  return useAcao((dados: Esquema<'ProdutoMudado'>) =>
    pedir(api.PATCH('/api/produtos/{produto_id}', { params: doProduto(id), body: dados })),
  )
}

export function useAjustarEstoque(id: string, depois?: () => unknown) {
  return useAcao(
    (dados: Esquema<'Ajuste'>, chave) =>
      pedir(
        api.POST('/api/produtos/{produto_id}/ajustes', {
          params: { ...doProduto(id), header: { 'Idempotency-Key': chave } },
          body: dados,
        }),
      ),
    depois,
  )
}
