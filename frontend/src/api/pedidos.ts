import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, pedir, type Esquema } from './cliente'
import { useAcao } from './consultas'

export type Pedido = Esquema<'PedidoVisto'>
export type PedidoNaLista = Esquema<'PedidoNaLista'>
export type StatusDoPedido = Esquema<'StatusDoPedido'>
export type AcaoDoPedido = 'aprovar' | 'liberar' | 'separar' | 'entregar' | 'cancelar'

export interface FiltrosDePedidos {
  busca?: string
  status?: StatusDoPedido
  cliente_id?: string
  pagina?: number
  por_pagina?: number
}

export function usePedidos(filtros: FiltrosDePedidos) {
  return useQuery({
    queryKey: ['pedidos', filtros],
    queryFn: () => pedir(api.GET('/api/pedidos', { params: { query: filtros } })),
  })
}

export function usePedido(id: string | null) {
  return useQuery({
    queryKey: ['pedido', id],
    queryFn: () => pedir(api.GET('/api/pedidos/{pedido_id}', { params: { path: { pedido_id: id ?? '' } } })),
    enabled: id !== null,
  })
}

/** Cria um pedido ou troca o rascunho inteiro. A versão é a que a pessoa estava vendo. */
export function useSalvarPedido(depois: (pedido: Pedido) => unknown) {
  return useAcao(
    ({ id, versao, ...dados }: Esquema<'DadosDoPedido'> & { id?: string; versao: number }, chave) =>
      id
        ? pedir(
            api.PUT('/api/pedidos/{pedido_id}', {
              params: { path: { pedido_id: id } },
              body: { ...dados, versao },
            }),
          )
        : pedir(api.POST('/api/pedidos', { params: { header: { 'Idempotency-Key': chave } }, body: dados })),
    depois,
  )
}

/** Passa o pedido para a próxima etapa, ou cancela. */
export function useMudarEtapa() {
  const consultas = useQueryClient()
  return useAcao(
    ({ id, acao, versao }: { id: string; acao: AcaoDoPedido; versao: number }, chave) =>
      pedir(
        api.POST(`/api/pedidos/{pedido_id}/${acao}`, {
          params: { path: { pedido_id: id }, header: { 'Idempotency-Key': chave } },
          body: { versao },
        }),
      ),
    (pedido) => consultas.setQueryData(['pedido', pedido.id], pedido),
  )
}
