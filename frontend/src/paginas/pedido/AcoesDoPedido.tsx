import { Link } from 'react-router'
import { usePode, type Permissao } from '../../api/acesso'
import { useMudarEtapa, type AcaoDoPedido, type Pedido, type StatusDoPedido } from '../../api/pedidos'
import { BotaoDeAcao, ErroDaAcao } from '../../componentes/Acao'
import { MOTIVOS_DA_LIBERACAO } from '../../nomes'

interface Proxima {
  acao: AcaoDoPedido
  botao: string
  permissao: Permissao
  explica: string
  /** Para quem está vendo e não pode fazer. */
  quem: string
}

/** O próximo passo de cada etapa. A API confere tudo de novo. */
const PROXIMA: Partial<Record<StatusDoPedido, Proxima>> = {
  rascunho: {
    acao: 'aprovar',
    botao: 'Aprovar',
    permissao: 'aprovar_pedido',
    explica: 'Aprovar confere o crédito e o desconto e reserva o estoque.',
    quem: 'Quem aprova é o vendedor ou o gerente.',
  },
  aguardando_liberacao: {
    acao: 'liberar',
    botao: 'Liberar',
    permissao: 'liberar_pedido',
    explica: 'Liberar aceita passar do limite e reserva o estoque.',
    quem: 'Quem libera é o gerente.',
  },
  aprovado: {
    acao: 'separar',
    botao: 'Marcar como separado',
    permissao: 'mover_estoque',
    explica: 'O estoque está reservado para este pedido.',
    quem: 'Quem separa é o estoque ou o gerente.',
  },
  separado: {
    acao: 'entregar',
    botao: 'Marcar como entregue',
    permissao: 'mover_estoque',
    explica: 'Entregar baixa o estoque e cria a conta a receber.',
    quem: 'Quem entrega é o estoque ou o gerente.',
  },
}

export function AcoesDoPedido({ pedido }: { pedido: Pedido }) {
  const pode = usePode()
  const mudar = useMudarEtapa()
  const proxima = PROXIMA[pedido.status]
  const agir = (acao: AcaoDoPedido) => () => {
    mudar.mutate({ id: pedido.id, acao, versao: pedido.versao })
  }

  if (!proxima) {
    return (
      <>
        {/* O pedido pode ter acabado de mudar por outra pessoa, e o motivo da recusa está aqui. */}
        <ErroDaAcao acao={mudar} />
        {pedido.status === 'entregue' && pode('contas_e_cobranca') && (
          <p>
            O estoque baixou e a conta a receber foi criada.{' '}
            <Link to={`/contas?cliente=${pedido.cliente_id}`}>Ver as contas deste cliente</Link>
          </p>
        )}
      </>
    )
  }
  return (
    <div className="aviso">
      {pedido.status === 'aguardando_liberacao' && (
        <p>
          Este pedido {pedido.motivos_da_liberacao.map((motivo) => MOTIVOS_DA_LIBERACAO[motivo] ?? motivo).join(' e ')}.
        </p>
      )}
      <p>{pode(proxima.permissao) ? proxima.explica : proxima.quem}</p>
      <ErroDaAcao acao={mudar} />
      <div className="linha">
        {pode(proxima.permissao) && (
          <BotaoDeAcao acao={mudar} principal aoClicar={agir(proxima.acao)}>
            {proxima.botao}
          </BotaoDeAcao>
        )}
        {pedido.status === 'rascunho' && pode('editar_pedido') && (
          <Link to={`/pedidos/${pedido.id}/editar`} className="botao">
            Editar
          </Link>
        )}
        {pode('editar_pedido') && (
          <BotaoDeAcao
            acao={mudar}
            aoClicar={() => {
              if (window.confirm(`Cancelar o pedido nº ${pedido.numero}? Não dá para desfazer.`)) agir('cancelar')()
            }}
          >
            Cancelar pedido
          </BotaoDeAcao>
        )}
      </div>
    </div>
  )
}
