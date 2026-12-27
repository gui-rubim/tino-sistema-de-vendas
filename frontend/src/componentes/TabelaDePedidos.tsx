import { Link } from 'react-router'
import type { PedidoNaLista, StatusDoPedido } from '../api/pedidos'
import { data, dataEHora, dinheiro } from '../formatos'
import { STATUS_DO_PEDIDO } from '../nomes'
import { Etiqueta, type Tom } from './Etiqueta'
import { Tabela } from './Lista'

const TONS: Record<StatusDoPedido, Tom> = {
  rascunho: 'neutro',
  aguardando_liberacao: 'atencao',
  aprovado: 'bom',
  separado: 'bom',
  entregue: 'bom',
  cancelado: 'ruim',
}

export function EtapaDoPedido({ status }: { status: StatusDoPedido }) {
  return <Etiqueta tom={TONS[status]}>{STATUS_DO_PEDIDO[status]}</Etiqueta>
}

export function TabelaDePedidos({ pedidos, comCliente = true }: { pedidos: PedidoNaLista[]; comCliente?: boolean }) {
  // Quem não pode ver preços recebe o total vazio.
  const comTotal = pedidos.some((pedido) => pedido.total !== null)
  const colunas = ['Pedido', comCliente && 'Cliente', 'Etapa', 'Criado', 'Entrega', comTotal && 'Total']
  return (
    <Tabela titulo="Pedidos" colunas={colunas.filter((coluna) => coluna !== false)}>
      {pedidos.map((pedido) => (
        <tr key={pedido.id}>
          <td>
            <Link to={`/pedidos/${pedido.id}`}>Nº {pedido.numero}</Link>
          </td>
          {comCliente && <td>{pedido.cliente}</td>}
          <td>
            <EtapaDoPedido status={pedido.status} />
          </td>
          <td>{dataEHora(pedido.criado_em)}</td>
          <td>{pedido.entrega ? data(pedido.entrega) : 'Sem data'}</td>
          {comTotal && <td className="numero">{pedido.total && dinheiro(pedido.total)}</td>}
        </tr>
      ))}
    </Tabela>
  )
}
