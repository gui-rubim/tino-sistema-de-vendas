import { useEffect, useId, useState } from 'react'
import { useCliente, useClientes, type Cliente } from '../api/clientes'
import { useProdutos, type Produto } from '../api/produtos'
import { contar } from '../formatos'
import { Consulta } from './Consulta'

const MOSTRAR = 8

/** O texto depois de a pessoa parar de digitar, para não buscar a cada letra. */
function useTextoParado(texto: string): string {
  const [parado, setParado] = useState(texto)
  useEffect(() => {
    const espera = setTimeout(() => {
      setParado(texto)
    }, 300)
    return () => {
      clearTimeout(espera)
    }
  }, [texto])
  return parado
}

interface Props<Item> {
  rotulo: string
  texto: string
  aoDigitar: (texto: string) => void
  consulta: Parameters<typeof Consulta<{ itens: Item[] }>>[0]['consulta']
  descrever: (item: Item) => { nome: string; detalhe: string }
  aoEscolher: (item: Item) => void
}

function Escolher<Item extends { id: string }>(props: Props<Item>) {
  const { rotulo, texto, aoDigitar, consulta, descrever, aoEscolher } = props
  const lista = useId()
  return (
    <div className="escolher">
      <label>
        {rotulo}
        <input
          type="search"
          autoComplete="off"
          maxLength={120}
          value={texto}
          aria-controls={lista}
          onChange={(evento) => {
            aoDigitar(evento.target.value)
          }}
          onKeyDown={(evento) => {
            // Senão o Enter enviaria o formulário em volta.
            if (evento.key === 'Enter') evento.preventDefault()
          }}
        />
      </label>
      <div id={lista} aria-live="polite">
        {texto.trim() && (
          <Consulta consulta={consulta}>
            {({ itens }) =>
              itens.length === 0 ? (
                <p>Nada encontrado. Tente uma palavra só.</p>
              ) : (
                <ul>
                  {itens.map((item) => {
                    const { nome, detalhe } = descrever(item)
                    return (
                      <li key={item.id}>
                        <button
                          type="button"
                          onClick={() => {
                            aoDigitar('')
                            aoEscolher(item)
                          }}
                        >
                          {nome} <small>{detalhe}</small>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )
            }
          </Consulta>
        )}
      </div>
    </div>
  )
}

export function EscolherProduto({ rotulo, aoEscolher }: { rotulo: string; aoEscolher: (produto: Produto) => void }) {
  const [texto, setTexto] = useState('')
  const busca = useTextoParado(texto.trim())
  const consulta = useProdutos({ busca, ativo: true, por_pagina: MOSTRAR }, busca !== '')
  return (
    <Escolher
      rotulo={rotulo}
      texto={texto}
      aoDigitar={setTexto}
      consulta={consulta}
      descrever={(produto) => ({
        nome: produto.nome,
        detalhe: `${produto.codigo}, ${contar(produto.estoque.disponivel, produto.unidade)} em estoque`,
      })}
      aoEscolher={aoEscolher}
    />
  )
}

interface EscolherClienteProps {
  id: string | null
  aoEscolher: (cliente: Cliente | null) => void
}

/** Mostra o cliente escolhido. Sem nenhum, mostra a busca. */
export function EscolherCliente({ id, aoEscolher }: EscolherClienteProps) {
  const [texto, setTexto] = useState('')
  const busca = useTextoParado(texto.trim())
  const consulta = useClientes({ busca, ativo: true, por_pagina: MOSTRAR }, busca !== '')
  const escolhido = useCliente(id)
  if (id) {
    return (
      <Consulta consulta={escolhido}>
        {(cliente) => (
          <p className="linha">
            <span>
              Cliente: <strong>{cliente.nome}</strong>
            </span>
            <button
              type="button"
              onClick={() => {
                aoEscolher(null)
              }}
            >
              Trocar cliente
            </button>
          </p>
        )}
      </Consulta>
    )
  }
  return (
    <Escolher
      rotulo="Buscar cliente"
      texto={texto}
      aoDigitar={setTexto}
      consulta={consulta}
      descrever={(cliente) => ({ nome: cliente.nome, detalhe: cliente.contato })}
      aoEscolher={aoEscolher}
    />
  )
}
