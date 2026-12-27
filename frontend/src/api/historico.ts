import { useInfiniteQuery } from '@tanstack/react-query'
import { api, pedir, type Esquema } from './cliente'

export type Evento = Esquema<'EventoVisto'>

const POR_VEZ = 30

/** Do mais novo para o mais antigo. Com um alvo, só o que aconteceu com ele. */
export function useHistorico(alvo_id?: string) {
  return useInfiniteQuery({
    queryKey: ['historico', alvo_id ?? null],
    queryFn: ({ pageParam }) =>
      pedir(api.GET('/api/historico', { params: { query: { limite: POR_VEZ, antes_de: pageParam, alvo_id } } })),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (ultima) => (ultima.length < POR_VEZ ? undefined : ultima.at(-1)?.id),
  })
}
