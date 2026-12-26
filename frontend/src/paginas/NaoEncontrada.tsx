import { Link } from 'react-router'

export function NaoEncontrada() {
  return (
    <>
      <h1>Página não encontrada</h1>
      <p>
        <Link to="/">Voltar para o início</Link>
      </p>
    </>
  )
}
