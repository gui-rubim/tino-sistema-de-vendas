import { useQuery } from '@tanstack/react-query'
import { api, pedir, type Esquema } from './cliente'
import { useAcao } from './consultas'

export type Cliente = Esquema<'ClienteVisto'>
export type DadosDoCliente = Required<Esquema<'ClienteNovo'>>

export interface FiltrosDeCadastro {
  busca?: string
  ativo?: boolean
  pagina?: number
  por_pagina?: number
}

const doCliente = (id: string) => ({ path: { cliente_id: id } })

export function useClientes(filtros: FiltrosDeCadastro, buscar = true) {
  return useQuery({
    queryKey: ['clientes', filtros],
    queryFn: () => pedir(api.GET('/api/clientes', { params: { query: filtros } })),
    enabled: buscar,
  })
}

export function useCliente(id: string | null) {
  return useQuery({
    queryKey: ['cliente', id],
    queryFn: () => pedir(api.GET('/api/clientes/{cliente_id}', { params: doCliente(id ?? '') })),
    enabled: id !== null,
  })
}

export function useCredito(id: string) {
  return useQuery({
    queryKey: ['cliente', id, 'credito'],
    queryFn: () => pedir(api.GET('/api/clientes/{cliente_id}/credito', { params: doCliente(id) })),
  })
}

export function useCriarCliente(depois: (cliente: Cliente) => unknown) {
  return useAcao((dados: DadosDoCliente) => pedir(api.POST('/api/clientes', { body: dados })), depois)
}

export function useMudarCliente(id: string) {
  return useAcao((dados: Esquema<'ClienteMudado'>) =>
    pedir(api.PATCH('/api/clientes/{cliente_id}', { params: doCliente(id), body: dados })),
  )
}

export function usePrecos(id: string, filtros: FiltrosDeCadastro) {
  return useQuery({
    queryKey: ['cliente', id, 'precos', filtros],
    queryFn: () =>
      pedir(api.GET('/api/clientes/{cliente_id}/precos', { params: { ...doCliente(id), query: filtros } })),
  })
}

/** Sem preço, o cliente volta a pagar o preço padrão. */
export function useMudarPreco(id: string, depois?: () => unknown) {
  return useAcao(({ produto_id, preco }: { produto_id: string; preco: string | null }) => {
    const params = { path: { cliente_id: id, produto_id } }
    return preco === null
      ? pedir(api.DELETE('/api/clientes/{cliente_id}/precos/{produto_id}', { params }))
      : pedir(api.PUT('/api/clientes/{cliente_id}/precos/{produto_id}', { params, body: { preco } }))
  }, depois)
}

export function useApelidos(id: string) {
  return useQuery({
    queryKey: ['cliente', id, 'apelidos'],
    queryFn: () => pedir(api.GET('/api/clientes/{cliente_id}/apelidos', { params: doCliente(id) })),
  })
}

export function useApagarApelido(id: string) {
  return useAcao((apelido_id: string) =>
    pedir(
      api.DELETE('/api/clientes/{cliente_id}/apelidos/{apelido_id}', {
        params: { path: { cliente_id: id, apelido_id } },
      }),
    ),
  )
}
