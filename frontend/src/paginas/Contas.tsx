import { Link } from 'react-router'
import { useCliente } from '../api/clientes'
import { useContas, usePagarConta, type Conta, type Situacao } from '../api/contas'
import { ErroDaAcao } from '../componentes/Acao'
import { Consulta } from '../componentes/Consulta'
import { Etiqueta, type Tom } from '../componentes/Etiqueta'
import { useFiltros } from '../componentes/filtros'
import { Busca, FiltroDeOpcoes, Pagina, POR_PAGINA, Tabela } from '../componentes/Lista'
import { Titulo } from '../componentes/Titulo'
import { contar, data, dataEHora, dinheiro } from '../formatos'
import { seExistir, SITUACOES } from '../nomes'

const TONS: Record<Situacao, Tom> = { a_vencer: 'neutro', vencida: 'ruim', paga: 'bom' }

export function Contas() {
  const filtros = useFiltros()
  const { busca, pagina } = filtros
  const situacao = seExistir(SITUACOES, filtros.ler('situacao'))
  const cliente = filtros.ler('cliente')
  const contas = useContas({ busca, situacao, cliente_id: cliente ?? undefined, pagina, por_pagina: POR_PAGINA })
  const pagar = usePagarConta()

  function receber(conta: Conta) {
    const frase = `Confirmar que ${conta.cliente} pagou ${dinheiro(conta.valor)}? Não dá para desfazer.`
    if (window.confirm(frase)) pagar.mutate(conta.id)
  }

  return (
    <>
      <Titulo aba="Contas a receber">Contas a receber</Titulo>
      {cliente && (
        <SoDoCliente
          id={cliente}
          aoTirar={() => {
            filtros.mudar({ cliente: '' })
          }}
        />
      )}
      <div className="linha filtros">
        <Busca filtros={filtros} rotulo="Buscar por cliente" />
        <FiltroDeOpcoes
          filtros={filtros}
          nome="situacao"
          rotulo="Situação"
          todas="Todas"
          opcoes={SITUACOES}
          valor={situacao}
        />
      </div>
      <ErroDaAcao acao={pagar} />
      <Consulta consulta={contas}>
        {(dados) => (
          <Pagina
            pagina={dados}
            filtros={filtros}
            vazio={<p>{situacao || cliente ? 'Nenhuma conta assim.' : 'Nenhuma conta ainda. Elas nascem na entrega do pedido.'}</p>}
          >
            {(itens) => (
              <Tabela titulo="Contas" colunas={['Cliente', 'Pedido', 'Valor', 'Vencimento', 'Situação', 'Receber']}>
                {itens.map((conta) => (
                  <tr key={conta.id}>
                    <td>
                      <Link to={`/clientes/${conta.cliente_id}`}>{conta.cliente}</Link>
                    </td>
                    <td>
                      <Link to={`/pedidos/${conta.pedido_id}`}>Nº {conta.pedido}</Link>
                    </td>
                    <td className="numero">{dinheiro(conta.valor)}</td>
                    <td>{data(conta.vencimento)}</td>
                    <td>
                      <Etiqueta tom={TONS[conta.situacao]}>{SITUACOES[conta.situacao]}</Etiqueta>
                      {conta.dias_de_atraso > 0 && <small>há {contar(conta.dias_de_atraso, 'dia')}</small>}
                      {conta.paga_em && <small>em {dataEHora(conta.paga_em)}</small>}
                    </td>
                    <td>
                      {conta.situacao !== 'paga' && (
                        <button
                          type="button"
                          disabled={pagar.isPending}
                          aria-label={`Marcar como paga a conta do pedido ${conta.pedido}`}
                          onClick={() => {
                            receber(conta)
                          }}
                        >
                          Marcar como paga
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </Tabela>
            )}
          </Pagina>
        )}
      </Consulta>
    </>
  )
}

function SoDoCliente({ id, aoTirar }: { id: string; aoTirar: () => void }) {
  const cliente = useCliente(id)
  return (
    <p className="linha">
      <span>Só de {cliente.data?.nome ?? 'um cliente'}</span>
      <button type="button" onClick={aoTirar}>
        Ver de todos
      </button>
    </p>
  )
}
