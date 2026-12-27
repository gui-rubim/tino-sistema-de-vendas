import { useState, type SyntheticEvent } from 'react'
import { useResponder, type ItemDaMensagem, type Medida, type ProdutoDaVenda } from '../../api/mensagens'
import { BotaoDeAcao, ErroDaAcao } from '../../componentes/Acao'
import { Campo } from '../../componentes/Campo'
import { EscolherProduto } from '../../componentes/Escolher'
import { contar, dinheiro } from '../../formatos'

interface Props {
  mensagemId: string
  item: ItemDaMensagem
  /** Só quando a pessoa abriu o formulário para corrigir. Dúvida não dá para fechar. */
  aoFechar?: () => void
}

/** O que a pessoa precisa saber para escolher entre produtos parecidos. */
type Opcao = Pick<ProdutoDaVenda, 'id' | 'nome' | 'unidade' | 'embalagem' | 'unidades_por_embalagem' | 'disponivel'> & {
  preco: string | null
}

/** Responde as dúvidas de um item ou corrige o que veio errado. */
export function FormularioDoItem({ mensagemId, item, aoFechar }: Props) {
  const [opcoes, setOpcoes] = useState<Opcao[]>(() => {
    const { produto } = item
    if (!produto || item.opcoes.some((opcao) => opcao.id === produto.id)) return item.opcoes
    return [produto, ...item.opcoes]
  })
  const [escolhida, setEscolhida] = useState(item.produto?.id ?? '')
  const [quantidade, setQuantidade] = useState(item.quantidade === null ? '' : String(item.quantidade))
  const [medida, setMedida] = useState<Medida | ''>(item.medida ?? '')
  const responder = useResponder(mensagemId, aoFechar)
  const produto = opcoes.find((opcao) => opcao.id === escolhida)

  function enviar(evento: SyntheticEvent) {
    evento.preventDefault()
    if (!produto || !medida) return
    responder.mutate({
      item_id: item.id,
      ignorar: false,
      produto_id: produto.id,
      quantidade: Number(quantidade),
      medida,
    })
  }

  return (
    <form onSubmit={enviar}>
      <fieldset>
        <legend>Produto</legend>
        {opcoes.map((opcao) => (
          <label key={opcao.id} className="opcao">
            <input
              type="radio"
              name="produto"
              required
              value={opcao.id}
              checked={opcao.id === escolhida}
              onChange={() => {
                setEscolhida(opcao.id)
              }}
            />
            <span>
              {opcao.nome}
              <small>
                {opcao.preco && `${dinheiro(opcao.preco)} por ${opcao.unidade}, `}
                {contar(opcao.disponivel, opcao.unidade)} em estoque
              </small>
            </span>
          </label>
        ))}
        <EscolherProduto
          rotulo={opcoes.length > 0 ? 'Não é nenhum destes? Busque' : 'Nenhum produto parecido. Busque'}
          aoEscolher={({ estoque, ...achado }) => {
            // O preço da busca é o padrão, e o deste cliente pode ser outro. Ele aparece ao confirmar.
            const opcao = { ...achado, preco: null, disponivel: estoque.disponivel }
            setOpcoes((atuais) => (atuais.some(({ id }) => id === opcao.id) ? atuais : [...atuais, opcao]))
            setEscolhida(opcao.id)
          }}
        />
      </fieldset>
      <div className="linha">
        <Campo
          rotulo="Quantidade"
          type="number"
          inputMode="numeric"
          min={1}
          max={1_000_000}
          required
          value={quantidade}
          onChange={(evento) => {
            setQuantidade(evento.target.value)
          }}
        />
        <label>
          Medida
          <select
            required
            value={medida}
            onChange={(evento) => {
              setMedida(evento.target.value as Medida | '')
            }}
          >
            <option value="" disabled>
              Escolha
            </option>
            <option value="unidade">{produto?.unidade ?? 'unidade'}</option>
            <option value="embalagem">
              {produto ? `${produto.embalagem} com ${produto.unidades_por_embalagem}` : 'embalagem'}
            </option>
          </select>
        </label>
      </div>
      <ErroDaAcao acao={responder} />
      <div className="linha">
        <BotaoDeAcao acao={responder} principal>
          Confirmar item
        </BotaoDeAcao>
        <BotaoDeAcao
          acao={responder}
          aoClicar={() => {
            responder.mutate({ item_id: item.id, ignorar: true })
          }}
        >
          Deixar fora do pedido
        </BotaoDeAcao>
        {aoFechar && (
          <button type="button" onClick={aoFechar}>
            Voltar
          </button>
        )}
      </div>
    </form>
  )
}
