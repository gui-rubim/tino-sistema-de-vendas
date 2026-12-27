import type { SyntheticEvent } from 'react'

/** Lê os campos de um formulário pelo nome. Só texto: arquivo é lido na própria tela. */
export function lerCampos(evento: SyntheticEvent<HTMLFormElement>): (nome: string) => string {
  evento.preventDefault()
  const campos = new FormData(evento.currentTarget)
  return (nome) => {
    const valor = campos.get(nome)
    return typeof valor === 'string' ? valor.trim() : ''
  }
}
