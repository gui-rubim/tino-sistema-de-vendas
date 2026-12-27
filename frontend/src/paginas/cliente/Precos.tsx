import { useState } from 'react'
import { usePode } from '../../api/acesso'
import { useMudarPreco, usePrecos } from '../../api/clientes'
import { BotaoDeAcao, ErroDaAcao } from '../../componentes/Acao'
import { CampoDeDinheiro } from '../../componentes/Campo'
import { Consulta } from '../../componentes/Consulta'
import { Etiqueta } from '../../componentes/Etiqueta'
import { useFiltros } from '../../componentes/filtros'
import { lerCampos } from '../../componentes/formularios'
import { Busca, Pagina, POR_PAGINA, Tabela } from '../../componentes/Lista'
import { dinheiro } from '../../formatos'
import type { Esquema } from '../../api/cliente'

type Preco = Esquema<'PrecoVisto'>

/** Quanto este cliente paga em cada produto. O gerente pode mudar. */
export function Precos({ clienteId }: { clienteId: string }) {
  const pode = usePode()
  const filtros = useFiltros()
  const { busca, pagina } = filtros
  const precos = usePrecos(clienteId, { busca, ativo: true, pagina, por_pagina: POR_PAGINA })
  const [editando, setEditando] = useState<string | null>(null)
  const muda = pode('editar_cadastros')
  return (
    <section>
      <h2>Preços</h2>
      <Busca filtros={filtros} rotulo="Buscar produto" />
      <Consulta consulta={precos}>
        {(dados) => (
          <Pagina pagina={dados} filtros={filtros} vazio={<p>Nenhum produto cadastrado.</p>}>
            {(itens) => (
              <Tabela titulo="Preços" colunas={['Produto', 'Paga', 'Preço padrão', ...(muda ? ['Mudar'] : [])]}>
                {itens.map((preco) => (
                  <tr key={preco.produto_id}>
                    <td>
                      {preco.nome}
                      <small>{preco.codigo}</small>
                    </td>
                    <td>
                      {dinheiro(preco.preco)} {preco.proprio && <Etiqueta tom="bom">Preço próprio</Etiqueta>}
                    </td>
                    <td>{dinheiro(preco.preco_padrao)}</td>
                    {muda && (
                      <td>
                        {editando === preco.produto_id ? (
                          <MudarPreco
                            clienteId={clienteId}
                            preco={preco}
                            aoFechar={() => {
                              setEditando(null)
                            }}
                          />
                        ) : (
                          <button
                            type="button"
                            aria-label={`Mudar o preço de ${preco.nome}`}
                            onClick={() => {
                              setEditando(preco.produto_id)
                            }}
                          >
                            Mudar
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </Tabela>
            )}
          </Pagina>
        )}
      </Consulta>
    </section>
  )
}

function MudarPreco({ clienteId, preco, aoFechar }: { clienteId: string; preco: Preco; aoFechar: () => void }) {
  const mudar = useMudarPreco(clienteId, aoFechar)
  return (
    <form
      onSubmit={(evento) => {
        mudar.mutate({ produto_id: preco.produto_id, preco: lerCampos(evento)('preco') })
      }}
    >
      <CampoDeDinheiro rotulo="Preço deste cliente" name="preco" min="0.01" required defaultValue={preco.preco} />
      <ErroDaAcao acao={mudar} />
      <div className="linha">
        <BotaoDeAcao acao={mudar} principal>
          Salvar
        </BotaoDeAcao>
        {preco.proprio && (
          <BotaoDeAcao
            acao={mudar}
            aoClicar={() => {
              mudar.mutate({ produto_id: preco.produto_id, preco: null })
            }}
          >
            Usar o padrão
          </BotaoDeAcao>
        )}
        <button type="button" onClick={aoFechar}>
          Voltar
        </button>
      </div>
    </form>
  )
}
