import { Link } from 'react-router'

interface Props {
  nome: string
  valor: string
  detalhe?: string
  para?: string
}

/** Um número do painel. Com `para`, leva à lista de onde ele saiu. */
export function CartaoDeNumero({ nome, valor, detalhe, para }: Props) {
  return (
    <li className="cartao">
      {para ? <Link to={para}>{nome}</Link> : <span>{nome}</span>}
      <strong>{valor}</strong>
      {detalhe && <small>{detalhe}</small>}
    </li>
  )
}
