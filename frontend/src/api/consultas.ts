import { MutationCache, QueryCache, QueryClient, useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ErroDaApi } from './cliente'

/** Tentar de novo só ajuda quando o servidor não respondeu. "Não encontrado" vai repetir igual. */
const vaiRepetirIgual = (erro: Error) => erro instanceof ErroDaApi && erro.status >= 400 && erro.status < 500

export function criarConsultas(): QueryClient {
  // A sessão acabou no meio do uso: a estrutura das telas percebe e volta para o início.
  const aoFalhar = (erro: Error) => {
    if (erro instanceof ErroDaApi && erro.status === 401) consultas.setQueryData(['eu'], null)
  }
  const consultas = new QueryClient({
    queryCache: new QueryCache({ onError: aoFalhar }),
    mutationCache: new MutationCache({ onError: aoFalhar }),
    defaultOptions: {
      // "always": sem internet, mostra o erro em vez de ficar carregando para sempre.
      queries: { networkMode: 'always', retry: (vezes, erro) => vezes < 1 && !vaiRepetirIgual(erro) },
      mutations: { networkMode: 'always' },
    },
  })
  return consultas
}

/**
 * Uma chave por clique. Se a internet cair no meio, tentar de novo com os mesmos dados manda a
 * mesma chave, e a API devolve a primeira resposta em vez de repetir a ação.
 */
function criarChaveiro() {
  let atual: { conteudo: string; chave: string } | null = null
  return {
    pegar(dados: unknown): string {
      const conteudo = JSON.stringify(dados)
      if (atual?.conteudo !== conteudo) atual = { conteudo, chave: crypto.randomUUID() }
      return atual.chave
    },
    soltar() {
      atual = null
    },
  }
}

/** Uma ação que muda algo na API. Depois dela, tudo o que está na tela é buscado de novo. */
export function useAcao<Dados, Resposta>(
  fazer: (dados: Dados, chave: string) => Promise<Resposta>,
  depois?: (resposta: Resposta) => unknown,
) {
  const consultas = useQueryClient()
  const [chaveiro] = useState(criarChaveiro)
  return useMutation({
    mutationFn: (dados: Dados) => fazer(dados, chaveiro.pegar(dados)),
    onSuccess: async (resposta) => {
      chaveiro.soltar()
      await depois?.(resposta)
      void consultas.invalidateQueries()
    },
    onError: (erro) => {
      // Outra pessoa mudou antes: mostra como está agora, junto com o aviso.
      if (erro instanceof ErroDaApi && erro.status === 409) void consultas.invalidateQueries()
    },
  })
}
