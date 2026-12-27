import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ErroDaApi, pedir, type Esquema } from './cliente'

export type Eu = Esquema<'Eu'>
export type Papel = Esquema<'Papel'>
export type Permissao = Esquema<'Permissao'>

/** Quem está logado. Vazio quando ninguém entrou. */
export function useEu() {
  return useQuery({
    queryKey: ['eu'],
    // Quase toda parte da tela pergunta isto. Sem o prazo, cada uma faria a própria busca.
    staleTime: 60_000,
    queryFn: async (): Promise<Eu | null> => {
      try {
        return await pedir(api.GET('/api/eu'))
      } catch (erro) {
        if (erro instanceof ErroDaApi && erro.status === 401) return null
        throw erro
      }
    },
  })
}

/** Só para esconder o que não vai funcionar. Quem decide é a API. */
export function usePode(): (permissao: Permissao) => boolean {
  const permissoes = useEu().data?.permissoes ?? []
  return (permissao) => permissoes.includes(permissao)
}

/** Troca a pessoa logada e joga fora o que a anterior tinha buscado. */
function useTrocarDePessoa() {
  const consultas = useQueryClient()
  return (eu: Eu) => {
    consultas.setQueryData(['eu'], eu)
    void consultas.resetQueries({ predicate: (consulta) => consulta.queryKey[0] !== 'eu' })
  }
}

/** Abre a demonstração no perfil escolhido. Com ela já aberta, só troca de perfil. */
export function useEntrarNaDemonstracao(depois?: () => unknown) {
  const trocar = useTrocarDePessoa()
  return useMutation({
    mutationFn: (papel: Papel) => pedir(api.POST('/api/demonstracao', { body: { papel } })),
    onSuccess: async (eu) => {
      trocar(eu)
      await depois?.()
    },
  })
}

export function useEntrar(depois: () => unknown) {
  const trocar = useTrocarDePessoa()
  return useMutation({
    mutationFn: (dados: Esquema<'Entrada'>) => pedir(api.POST('/api/entrar', { body: dados })),
    onSuccess: async (eu) => {
      trocar(eu)
      await depois()
    },
  })
}

/** Vai para o painel antes de trocar: o que a tela de agora mostra deixa de existir. */
export function useRecomecar(antes: () => unknown) {
  const trocar = useTrocarDePessoa()
  return useMutation({
    mutationFn: () => pedir(api.POST('/api/demonstracao/recomecar')),
    onSuccess: async (eu) => {
      await antes()
      trocar(eu)
    },
  })
}

/** Recarrega o site do começo, para nada de quem saiu continuar na memória. */
export function useSair() {
  return useMutation({
    mutationFn: () => pedir(api.POST('/api/sair')),
    onSuccess: () => {
      window.location.assign('/')
    },
  })
}
