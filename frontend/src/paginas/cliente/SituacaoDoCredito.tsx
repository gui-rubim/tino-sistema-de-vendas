import { useCredito } from '../../api/clientes'
import { CartaoDeNumero } from '../../componentes/CartaoDeNumero'
import { Consulta } from '../../componentes/Consulta'
import { dinheiro } from '../../formatos'

export function SituacaoDoCredito({ clienteId }: { clienteId: string }) {
  const credito = useCredito(clienteId)
  return (
    <Consulta consulta={credito}>
      {({ limite, usado, disponivel }) => (
        <ul className="cartoes">
          <CartaoDeNumero nome="Limite" valor={dinheiro(limite)} />
          <CartaoDeNumero nome="Usado" valor={dinheiro(usado)} detalhe="contas abertas e pedidos aprovados" />
          <CartaoDeNumero nome="Disponível" valor={dinheiro(disponivel)} />
        </ul>
      )}
    </Consulta>
  )
}
