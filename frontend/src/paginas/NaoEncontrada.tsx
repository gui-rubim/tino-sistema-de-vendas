import { Link } from 'react-router'
import { Titulo } from '../componentes/Titulo'

export function NaoEncontrada() {
  return (
    <>
      <Titulo aba="Página não encontrada">Página não encontrada</Titulo>
      <p>
        <Link to="/">Voltar para o início</Link>
      </p>
    </>
  )
}
