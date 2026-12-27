import { useNavigate } from 'react-router'
import { useCriarCliente } from '../api/clientes'
import { Titulo } from '../componentes/Titulo'
import { FormularioDoCliente } from './cliente/FormularioDoCliente'

export function NovoCliente() {
  const ir = useNavigate()
  const criar = useCriarCliente((cliente) => ir(`/clientes/${cliente.id}`))
  return (
    <>
      <Titulo aba="Novo cliente">Novo cliente</Titulo>
      <FormularioDoCliente
        acao={criar}
        aoEnviar={(dados) => {
          criar.mutate(dados)
        }}
      />
    </>
  )
}
