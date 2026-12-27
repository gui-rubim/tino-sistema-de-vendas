import { useState } from 'react'
import { useResponder, type ItemDaMensagem } from '../../api/mensagens'
import { BotaoDeAcao, ErroDaAcao } from '../../componentes/Acao'
import { Etiqueta } from '../../componentes/Etiqueta'
import { contar, deCentavos, dinheiro, emCentavos } from '../../formatos'
import { ACHADO_POR, DUVIDAS } from '../../nomes'
import { FormularioDoItem } from './FormularioDoItem'

interface Props {
  mensagemId: string
  item: ItemDaMensagem
  destacado: boolean
  aoDestacar: () => void
  /** A mensagem já virou pedido: só dá para ver. */
  fechado: boolean
}

export function Item({ mensagemId, item, destacado, aoDestacar, fechado }: Props) {
  const [corrigindo, setCorrigindo] = useState(false)
  const emDuvida = item.duvidas.length > 0
  return (
    <li className={destacado ? 'item destacado' : 'item'} onFocus={aoDestacar}>
      <div className="linha">
        <button type="button" className="trecho" aria-pressed={destacado} onClick={aoDestacar}>
          “{item.trecho}”
        </button>
        {item.ignorado && <Etiqueta>Fora do pedido</Etiqueta>}
        {emDuvida && <Etiqueta tom="atencao">Dúvida</Etiqueta>}
      </div>
      {item.preco_diferente && item.preco_citado && (
        <p className="aviso">
          O cliente falou em {dinheiro(item.preco_citado)}, e o preço dele é outro. No pedido vale o do sistema.
        </p>
      )}
      {emDuvida && (
        <ul className="duvidas">
          {item.duvidas.map((duvida) => (
            <li key={duvida}>{DUVIDAS[duvida]}</li>
          ))}
        </ul>
      )}
      {!emDuvida && !item.ignorado && !corrigindo && <Lido item={item} />}
      {!fechado && (emDuvida || corrigindo) && (
        <FormularioDoItem
          mensagemId={mensagemId}
          item={item}
          aoFechar={
            emDuvida
              ? undefined
              : () => {
                  setCorrigindo(false)
                }
          }
        />
      )}
      {!fechado && item.ignorado && <PorDeVolta mensagemId={mensagemId} item={item} />}
      {!fechado && !emDuvida && !item.ignorado && !corrigindo && (
        <button
          type="button"
          aria-label={`Corrigir: ${item.trecho}`}
          onClick={() => {
            setCorrigindo(true)
          }}
        >
          Corrigir
        </button>
      )}
    </li>
  )
}

/** O item como vai entrar no pedido. */
function Lido({ item: { produto, unidades, achado_por } }: { item: ItemDaMensagem }) {
  if (!produto || unidades === null) return null
  const caixas = Math.floor(unidades / produto.unidades_por_embalagem)
  const inteiras = produto.unidades_por_embalagem > 1 && caixas > 0 && unidades % produto.unidades_por_embalagem === 0
  return (
    <>
      <p>
        <strong>{produto.nome}</strong>
        <br />
        {contar(unidades, produto.unidade)}
        {inteiras && ` (${contar(caixas, produto.embalagem)})`} a {dinheiro(produto.preco)}:{' '}
        {deCentavos(emCentavos(produto.preco) * unidades)}
        {achado_por && <small>{ACHADO_POR[achado_por]}</small>}
      </p>
      {unidades > produto.disponivel && (
        <p className="aviso">Só há {contar(produto.disponivel, produto.unidade)} em estoque agora.</p>
      )}
    </>
  )
}

function PorDeVolta({ mensagemId, item }: { mensagemId: string; item: ItemDaMensagem }) {
  const responder = useResponder(mensagemId)
  return (
    <>
      <ErroDaAcao acao={responder} />
      <BotaoDeAcao
        acao={responder}
        aoClicar={() => {
          responder.mutate({ item_id: item.id, ignorar: false })
        }}
      >
        Pôr de volta no pedido
      </BotaoDeAcao>
    </>
  )
}
