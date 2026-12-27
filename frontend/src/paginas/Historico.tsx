import { ListaDeEventos } from '../componentes/ListaDeEventos'
import { Titulo } from '../componentes/Titulo'

export function Historico() {
  return (
    <>
      <Titulo aba="Histórico">Histórico</Titulo>
      <p>Tudo o que mudou, quem mudou e quando. Ninguém consegue editar nem apagar.</p>
      <ListaDeEventos />
    </>
  )
}
