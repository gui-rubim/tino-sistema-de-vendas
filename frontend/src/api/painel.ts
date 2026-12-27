import { useQuery } from '@tanstack/react-query'
import { api, pedir } from './cliente'

export function usePainel() {
  return useQuery({ queryKey: ['painel'], queryFn: () => pedir(api.GET('/api/painel')) })
}
