import type { ReactNode } from 'react'
import { useEu } from '../api/acesso'
import { ErroDaApi } from '../api/cliente'

interface UmaConsulta<Dados> {
  data: Dados | undefined
  error: Error | null
  isFetching: boolean
  refetch: () => unknown
}

interface Props<Dados> {
  consulta: UmaConsulta<Dados>
  /** O que mostrar quando os dados chegam. */
  children: (dados: Dados) => ReactNode
}

/** Carregando, erro e "sem permissão" de toda busca na API. O vazio é com cada tela. */
export function Consulta<Dados>({ consulta, children }: Props<Dados>) {
  const { data, error, isFetching, refetch } = consulta
  const status = error instanceof ErroDaApi ? error.status : null

  if (status === 403) return <SemPermissao />
  if (status === 404) return <p role="alert">{error?.message}</p>
  if (data === undefined && !error) return <p role="status">Carregando…</p>
  return (
    <>
      {error && (
        <div role="alert" className="aviso erro">
          <p>{data === undefined ? error.message : `${error.message} O que está na tela pode estar velho.`}</p>
          <button type="button" onClick={() => void refetch()} disabled={isFetching}>
            Tentar de novo
          </button>
        </div>
      )}
      {data !== undefined && children(data)}
    </>
  )
}

export function SemPermissao() {
  const demonstracao = useEu().data?.empresa.demonstracao
  return (
    <div role="alert" className="aviso">
      <p>Seu perfil não pode ver isto.</p>
      <p>{demonstracao ? 'Troque de perfil no topo da página para ver.' : 'Peça a quem é gerente na sua empresa.'}</p>
    </div>
  )
}
