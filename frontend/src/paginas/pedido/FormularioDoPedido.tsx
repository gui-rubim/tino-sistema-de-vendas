import { useState, type SyntheticEvent } from 'react'
import type { Medida } from '../../api/mensagens'
import { useSalvarPedido, type Pedido } from '../../api/pedidos'
import { BotaoDeAcao, ErroDaAcao } from '../../componentes/Acao'
import { Campo } from '../../componentes/Campo'
import { EscolherCliente, EscolherProduto } from '../../componentes/Escolher'

interface Props {
  /** O rascunho para mudar. Sem ele, cria um pedido. */
  pedido?: Pedido
  clienteId: string | null
  aoSalvar: (pedido: Pedido) => unknown
}

interface Linha {
  produto_id: string
  nome: string
  unidade: string
  embalagem: string
  quantidade: string
  medida: Medida
}

export function FormularioDoPedido({ pedido, clienteId, aoSalvar }: Props) {
  // Fica a versão de quando a tela abriu. Se outra pessoa mudar o pedido no meio, a API recusa em
  // vez de apagar a mudança dela.
  const [versao] = useState(pedido?.versao ?? 0)
  const [cliente, setCliente] = useState(clienteId)
  const [desconto, setDesconto] = useState(pedido?.desconto ?? '0')
  const [entrega, setEntrega] = useState(pedido?.entrega ?? '')
  const [linhas, setLinhas] = useState<Linha[]>(() =>
    (pedido?.itens ?? []).map((item) => ({ ...item, quantidade: String(item.quantidade), medida: 'unidade' })),
  )
  const salvar = useSalvarPedido(aoSalvar)

  function mudarLinha(produto_id: string, novo: Partial<Linha>) {
    setLinhas((atuais) => atuais.map((linha) => (linha.produto_id === produto_id ? { ...linha, ...novo } : linha)))
  }

  function enviar(evento: SyntheticEvent) {
    evento.preventDefault()
    if (!cliente) return
    salvar.mutate({
      id: pedido?.id,
      versao,
      cliente_id: cliente,
      desconto,
      entrega: entrega || null,
      itens: linhas.map(({ produto_id, quantidade, medida }) => ({
        produto_id,
        quantidade: Number(quantidade),
        medida,
      })),
    })
  }

  return (
    <form onSubmit={enviar}>
      <EscolherCliente
        id={cliente}
        aoEscolher={(escolhido) => {
          setCliente(escolhido?.id ?? null)
        }}
      />
      <h2>Itens</h2>
      {linhas.length === 0 && <p>Nenhum item ainda. Busque um produto.</p>}
      <ul className="lista" hidden={linhas.length === 0}>
        {linhas.map((linha) => (
          <li key={linha.produto_id} className="linha">
            <strong>{linha.nome}</strong>
            <Campo
              rotulo="Quantidade"
              aria-label={`Quantidade de ${linha.nome}`}
              type="number"
              inputMode="numeric"
              min={1}
              max={1_000_000}
              required
              value={linha.quantidade}
              onChange={(evento) => {
                mudarLinha(linha.produto_id, { quantidade: evento.target.value })
              }}
            />
            <label>
              Medida
              <select
                aria-label={`Medida de ${linha.nome}`}
                value={linha.medida}
                onChange={(evento) => {
                  mudarLinha(linha.produto_id, { medida: evento.target.value as Medida })
                }}
              >
                <option value="unidade">{linha.unidade}</option>
                <option value="embalagem">{linha.embalagem}</option>
              </select>
            </label>
            <button
              type="button"
              aria-label={`Tirar ${linha.nome}`}
              onClick={() => {
                setLinhas((atuais) => atuais.filter(({ produto_id }) => produto_id !== linha.produto_id))
              }}
            >
              Tirar
            </button>
          </li>
        ))}
      </ul>
      <EscolherProduto
        rotulo="Buscar produto para incluir"
        aoEscolher={({ id, nome, unidade, embalagem }) => {
          setLinhas((atuais) =>
            atuais.some(({ produto_id }) => produto_id === id)
              ? atuais
              : [...atuais, { produto_id: id, nome, unidade, embalagem, quantidade: '1', medida: 'unidade' }],
          )
        }}
      />
      <div className="linha">
        <Campo
          rotulo="Desconto em %"
          type="number"
          inputMode="decimal"
          min={0}
          max={100}
          step="0.01"
          required
          dica="Acima de 10%, o gerente precisa liberar."
          value={desconto}
          onChange={(evento) => {
            setDesconto(evento.target.value)
          }}
        />
        <Campo
          rotulo="Data de entrega"
          type="date"
          value={entrega}
          onChange={(evento) => {
            setEntrega(evento.target.value)
          }}
        />
      </div>
      <p>O total sai ao salvar, com o preço que este cliente paga.</p>
      <ErroDaAcao acao={salvar} />
      <BotaoDeAcao acao={salvar} principal desligado={!cliente || linhas.length === 0}>
        Salvar rascunho
      </BotaoDeAcao>
    </form>
  )
}
