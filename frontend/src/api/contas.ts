import { useQuery } from '@tanstack/react-query'
import { api, pedir, type Esquema } from './cliente'
import { useAcao } from './consultas'

export type Conta = Esquema<'ContaVista'>
export type Situacao = Esquema<'Situacao'>

export interface FiltrosDeContas {
  busca?: string
  situacao?: Situacao
  cliente_id?: string
  pagina?: number
  por_pagina?: number
}

export function useContas(filtros: FiltrosDeContas) {
  return useQuery({
    queryKey: ['contas', filtros],
    queryFn: () => pedir(api.GET('/api/contas', { params: { query: filtros } })),
  })
}

export function usePagarConta() {
  return useAcao((id: string, chave) =>
    pedir(
      api.POST('/api/contas/{conta_id}/pagar', {
        params: { path: { conta_id: id }, header: { 'Idempotency-Key': chave } },
      }),
    ),
  )
}
