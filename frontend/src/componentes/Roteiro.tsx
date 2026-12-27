import { useState } from 'react'
import { Link } from 'react-router'
import { usePode } from '../api/acesso'
import { useMensagens } from '../api/mensagens'
import { usePedido } from '../api/pedidos'

const FECHADO = 'tino-roteiro-fechado'

/**
 * O passo a passo de quem chegou agora. O passo atual sai do que a pessoa já fez de verdade, então
 * ele acompanha mesmo quem foi por outro caminho.
 */
export function Roteiro({ copia }: { copia: string }) {
  const pode = usePode()
  const [fechado, setFechado] = useState(() => localStorage.getItem(FECHADO))
  if (!pode('editar_pedido') || fechado === copia) return null
  return (
    <Passos
      aoFechar={() => {
        localStorage.setItem(FECHADO, copia)
        setFechado(copia)
      }}
    />
  )
}

function Passos({ aoFechar }: { aoFechar: () => void }) {
  const pode = usePode()
  const ultima = useMensagens({ por_pagina: 1 })
  const mensagem = ultima.data?.itens[0]
  const pedido = usePedido(mensagem?.pedido_id ?? null).data
  // Sem os dados ainda não dá para saber o passo. É só uma ajuda, então não mostra erro.
  if (!ultima.data || (mensagem?.pedido_id && !pedido)) return null

  const item = pedido?.itens[0]
  const passos = [
    {
      feito: mensagem !== undefined,
      texto: <Link to="/mensagens/nova">Escolha uma mensagem de exemplo</Link>,
    },
    {
      feito: pedido !== undefined,
      texto: mensagem ? (
        <Link to={`/mensagens/${mensagem.id}`}>Responda o que ficou em dúvida e crie o pedido</Link>
      ) : (
        'Responda o que ficou em dúvida e crie o pedido'
      ),
    },
    {
      feito: pedido?.aprovado_em != null,
      texto: pedido ? <Link to={`/pedidos/${pedido.id}`}>Aprove o pedido</Link> : 'Aprove o pedido',
    },
    {
      feito: pedido?.status === 'entregue',
      texto: (
        <>
          {pedido?.aprovado_em && item ? (
            <>
              Veja o <Link to={`/produtos/${item.produto_id}`}>estoque reservado</Link>, separe e{' '}
              <Link to={`/pedidos/${pedido.id}`}>entregue o pedido</Link>
            </>
          ) : (
            'Veja o estoque reservado, separe e entregue o pedido'
          )}
          {!pode('mover_estoque') && '. Quem separa é o estoque: troque de perfil no topo'}
        </>
      ),
    },
  ]
  const atual = passos.findIndex((passo) => !passo.feito)

  return (
    <section aria-label="Passo a passo" className="roteiro">
      <div className="linha">
        <strong>{atual === -1 ? 'Pronto: a mensagem virou um pedido entregue.' : 'Teste em um minuto'}</strong>
        <button type="button" onClick={aoFechar}>
          Fechar
        </button>
      </div>
      {atual === -1 ? (
        <p>
          O estoque baixou e nasceu uma conta a receber. Quer ver mais?{' '}
          <Link to="/mensagens/nova">Tente a mensagem que quer enganar a IA</Link>.
        </p>
      ) : (
        <ol>
          {passos.map((passo, indice) => (
            <li
              key={indice}
              className={passo.feito ? 'feito' : undefined}
              aria-current={indice === atual ? 'step' : undefined}
            >
              {passo.texto}
              {passo.feito && <span className="so-leitor"> (feito)</span>}
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
