import { Link, useParams } from 'react-router'
import { usePode } from '../api/acesso'
import { usePedido, type Pedido as UmPedido } from '../api/pedidos'
import { Consulta } from '../componentes/Consulta'
import { Tabela } from '../componentes/Lista'
import { ListaDeEventos } from '../componentes/ListaDeEventos'
import { EtapaDoPedido } from '../componentes/TabelaDePedidos'
import { Titulo } from '../componentes/Titulo'
import { data, dataEHora, dinheiro, nasDuasMedidas, porcentagem } from '../formatos'
import { AcoesDoPedido } from './pedido/AcoesDoPedido'
import { SituacaoDoCredito } from './cliente/SituacaoDoCredito'

export function Pedido() {
  const { id = '' } = useParams()
  const pode = usePode()
  const pedido = usePedido(id)
  return (
    <Consulta consulta={pedido}>
      {(pedido) => (
        <>
          <Titulo aba={`Pedido ${pedido.numero}`}>Pedido nº {pedido.numero}</Titulo>
          <p className="linha">
            <EtapaDoPedido status={pedido.status} />
            {pode('ver_clientes_e_precos') ? (
              <Link to={`/clientes/${pedido.cliente_id}`}>{pedido.cliente}</Link>
            ) : (
              <span>{pedido.cliente}</span>
            )}
          </p>
          <AcoesDoPedido key={pedido.id} pedido={pedido} />
          <Itens pedido={pedido} />
          <Etapas pedido={pedido} />
          {pode('ver_clientes_e_precos') && (
            <section>
              <h2>Crédito do cliente</h2>
              <SituacaoDoCredito clienteId={pedido.cliente_id} />
            </section>
          )}
          {pode('historico_e_usuarios') && (
            <section>
              <h2>Histórico</h2>
              <ListaDeEventos alvo={pedido.id} />
            </section>
          )}
        </>
      )}
    </Consulta>
  )
}

function Itens({ pedido: { itens, subtotal, desconto, total } }: { pedido: UmPedido }) {
  const comPreco = total !== null
  return (
    <section>
      <h2>Itens</h2>
      <Tabela titulo="Itens" colunas={['Produto', 'Quantidade', ...(comPreco ? ['Preço', 'Total'] : [])]}>
        {itens.map((item) => (
          <tr key={item.produto_id}>
            <td>
              <Link to={`/produtos/${item.produto_id}`}>{item.nome}</Link>
              <small>{item.codigo}</small>
            </td>
            <td>{nasDuasMedidas(item.quantidade, item.em_embalagens, item)}</td>
            {comPreco && <td className="numero">{item.preco && dinheiro(item.preco)}</td>}
            {comPreco && <td className="numero">{item.total && dinheiro(item.total)}</td>}
          </tr>
        ))}
      </Tabela>
      {comPreco && (
        <p className="total">
          {subtotal && desconto && Number(desconto) > 0 && (
            <>
              Subtotal {dinheiro(subtotal)}, com {porcentagem(desconto)} de desconto.{' '}
            </>
          )}
          Total: <strong>{dinheiro(total)}</strong>
        </p>
      )}
    </section>
  )
}

function Etapas({ pedido }: { pedido: UmPedido }) {
  return (
    <section>
      <h2>Datas</h2>
      <dl>
        <dt>Criado</dt>
        <dd>
          {dataEHora(pedido.criado_em)}
          {pedido.quem_criou && `, por ${pedido.quem_criou}`}
          <Origem mensagemId={pedido.mensagem_id} />
        </dd>
        <dt>Entrega combinada</dt>
        <dd>{pedido.entrega ? data(pedido.entrega) : 'Sem data'}</dd>
        <dt>Aprovado</dt>
        <dd>{pedido.aprovado_em ? dataEHora(pedido.aprovado_em) : 'Ainda não'}</dd>
        <dt>Entregue</dt>
        <dd>{pedido.entregue_em ? dataEHora(pedido.entregue_em) : 'Ainda não'}</dd>
      </dl>
    </section>
  )
}

function Origem({ mensagemId }: { mensagemId: string | null }) {
  const pode = usePode()
  if (!mensagemId) return null
  if (!pode('editar_pedido')) return ', a partir de uma mensagem'
  return (
    <>
      , a partir de <Link to={`/mensagens/${mensagemId}`}>uma mensagem</Link>
    </>
  )
}
