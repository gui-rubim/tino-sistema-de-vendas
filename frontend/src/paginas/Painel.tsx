import { useEu } from '../api/acesso'
import { usePainel } from '../api/painel'
import { CartaoDeNumero } from '../componentes/CartaoDeNumero'
import { Consulta } from '../componentes/Consulta'
import { Titulo } from '../componentes/Titulo'
import { dinheiro, inteiro } from '../formatos'
import { STATUS_DO_PEDIDO } from '../nomes'
import type { StatusDoPedido } from '../api/pedidos'

const contagem = (quantos: number, um: string, varios: string) => `${inteiro(quantos)} ${quantos === 1 ? um : varios}`

/** Os números do dia. A API só manda as partes que o perfil pode ver. */
export function Painel() {
  const eu = useEu().data
  const painel = usePainel()
  return (
    <>
      <Titulo aba="Painel">{eu ? `Painel de ${eu.nome}` : 'Painel'}</Titulo>
      <Consulta consulta={painel}>
        {({ pedidos, faltando, vendas, contas }) => (
          <>
            <h2>Pedidos em andamento</h2>
            <ul className="cartoes">
              {Object.entries(pedidos).map(([status, quantos]) => (
                <CartaoDeNumero
                  key={status}
                  nome={STATUS_DO_PEDIDO[status as StatusDoPedido]}
                  valor={inteiro(quantos)}
                  para={`/pedidos?status=${status}`}
                />
              ))}
            </ul>
            {faltando !== null && (
              <>
                <h2>Estoque</h2>
                <ul className="cartoes">
                  <CartaoDeNumero
                    nome="Para repor"
                    valor={inteiro(faltando)}
                    detalhe="abaixo do estoque de segurança"
                    para="/produtos?faltando=sim"
                  />
                </ul>
              </>
            )}
            {vendas && (
              <>
                <h2>Vendas</h2>
                <ul className="cartoes">
                  <CartaoDeNumero
                    nome="Hoje"
                    valor={dinheiro(vendas.hoje.valor)}
                    detalhe={contagem(vendas.hoje.quantidade, 'pedido', 'pedidos')}
                  />
                  <CartaoDeNumero
                    nome="Este mês"
                    valor={dinheiro(vendas.mes.valor)}
                    detalhe={contagem(vendas.mes.quantidade, 'pedido', 'pedidos')}
                  />
                </ul>
              </>
            )}
            {contas && (
              <>
                <h2>Contas a receber</h2>
                <ul className="cartoes">
                  <CartaoDeNumero
                    nome="Vencidas"
                    valor={dinheiro(contas.vencidas.valor)}
                    detalhe={contagem(contas.vencidas.quantidade, 'conta', 'contas')}
                    para="/contas?situacao=vencida"
                  />
                  <CartaoDeNumero
                    nome="A vencer"
                    valor={dinheiro(contas.a_vencer.valor)}
                    detalhe={contagem(contas.a_vencer.quantidade, 'conta', 'contas')}
                    para="/contas?situacao=a_vencer"
                  />
                </ul>
              </>
            )}
          </>
        )}
      </Consulta>
    </>
  )
}
