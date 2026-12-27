import { useSearchParams } from 'react-router'

const MAIOR_PAGINA = 10_000

/** Os filtros da lista moram no endereço: dá para voltar, atualizar e mandar o link. */
export function useFiltros() {
  const [parametros, setParametros] = useSearchParams()
  const pagina = Math.trunc(Number(parametros.get('pagina')))

  /** Muda os filtros que vieram. Texto vazio tira o filtro. Outro filtro volta para a página 1. */
  function mudar(novos: Record<string, string>) {
    setParametros((atuais) => {
      const proximos = new URLSearchParams(atuais)
      proximos.delete('pagina')
      for (const [nome, valor] of Object.entries(novos)) {
        if (valor) proximos.set(nome, valor)
        else proximos.delete(nome)
      }
      return proximos
    })
  }

  return {
    ler: (nome: string) => parametros.get(nome),
    busca: (parametros.get('busca') ?? '').slice(0, 120),
    pagina: pagina >= 1 ? Math.min(pagina, MAIOR_PAGINA) : 1,
    mudar,
  }
}

export type Filtros = ReturnType<typeof useFiltros>
