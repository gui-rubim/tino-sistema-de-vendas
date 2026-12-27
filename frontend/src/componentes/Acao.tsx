import type { ReactNode } from 'react'

interface Props {
  acao: { isPending: boolean; error: Error | null }
  children: ReactNode
  aoClicar?: () => void
  principal?: boolean
  desligado?: boolean
}

/** Um botão que chama a API. Sem `aoClicar`, ele envia o formulário em que está. */
export function BotaoDeAcao({ acao, children, aoClicar, principal, desligado = false }: Props) {
  return (
    <button
      type={aoClicar ? 'button' : 'submit'}
      className={principal ? 'principal' : undefined}
      onClick={aoClicar}
      disabled={desligado || acao.isPending}
    >
      {acao.isPending ? 'Aguarde…' : children}
    </button>
  )
}

/** O que a API respondeu quando a ação não deu certo. */
export function ErroDaAcao({ acao }: Pick<Props, 'acao'>) {
  if (!acao.error) return null
  return (
    <p role="alert" className="aviso erro">
      {acao.error.message}
    </p>
  )
}
