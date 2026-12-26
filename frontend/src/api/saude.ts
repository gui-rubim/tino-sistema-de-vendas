import { useQuery } from '@tanstack/react-query'
import { api } from './cliente'

export function useSaude() {
  return useQuery({
    queryKey: ['saude'],
    queryFn: async () => {
      const { data } = await api.GET('/api/saude')
      if (!data) throw new Error('A API ou o banco não respondeu.')
      return data
    },
  })
}
