import { useNavigate, useParams, useSearchParams } from 'react-router'
import { usePedido, type Pedido } from '../api/pedidos'
import { Consulta } from '../componentes/Consulta'
import { Titulo } from '../componentes/Titulo'
import { FormularioDoPedido } from './pedido/FormularioDoPedido'

export function NovoPedido() {
  const [parametros] = useSearchParams()
  const ir = useNavigate()
  return (
    <>
      <Titulo aba="Novo pedido">Novo pedido</Titulo>
      <FormularioDoPedido clienteId={parametros.get('cliente')} aoSalvar={(pedido) => ir(`/pedidos/${pedido.id}`)} />
    </>
  )
}

export function EditarPedido() {
  const { id = '' } = useParams()
  const ir = useNavigate()
  const pedido = usePedido(id)
  const abrir = (pedido: Pedido) => ir(`/pedidos/${pedido.id}`)
  return (
    <Consulta consulta={pedido}>
      {(pedido) => (
        <>
          <Titulo aba={`Editar pedido ${pedido.numero}`}>Editar pedido nº {pedido.numero}</Titulo>
          <FormularioDoPedido key={pedido.id} pedido={pedido} clienteId={pedido.cliente_id} aoSalvar={abrir} />
        </>
      )}
    </Consulta>
  )
}
