import { useMovimentacoes } from '../../api/produtos'
import { BotaoDeAcao } from '../../componentes/Acao'
import { Consulta } from '../../componentes/Consulta'
import { Tabela } from '../../componentes/Lista'
import { dataEHora, inteiro } from '../../formatos'
import { MOVIMENTACOES } from '../../nomes'

const comSinal = (valor: number) => (valor > 0 ? `+${inteiro(valor)}` : inteiro(valor))

/** Tudo o que mudou o saldo. A soma destas linhas dá o estoque de agora. */
export function Movimentacoes({ produtoId }: { produtoId: string }) {
  const movimentacoes = useMovimentacoes(produtoId)
  return (
    <section>
      <h2>Movimentações</h2>
      <Consulta consulta={movimentacoes}>
        {({ pages }) => {
          const linhas = pages.flat()
          if (linhas.length === 0) return <p className="vazio">Nenhuma movimentação ainda.</p>
          return (
            <>
              <Tabela titulo="Movimentações" colunas={['Quando', 'O que foi', 'No estoque', 'Reservado', 'Quem']}>
                {linhas.map((linha) => (
                  <tr key={linha.id}>
                    <td>{dataEHora(linha.criada_em)}</td>
                    <td>
                      {MOVIMENTACOES[linha.tipo]}
                      {linha.pedido !== null && `, pedido nº ${inteiro(linha.pedido)}`}
                      {linha.motivo && <small>{linha.motivo}</small>}
                    </td>
                    <td className="numero">{comSinal(linha.fisico)}</td>
                    <td className="numero">{comSinal(linha.reservado)}</td>
                    <td>{linha.quem ?? 'Sistema'}</td>
                  </tr>
                ))}
              </Tabela>
              {movimentacoes.hasNextPage && (
                <BotaoDeAcao
                  acao={{ isPending: movimentacoes.isFetchingNextPage, error: null }}
                  aoClicar={() => void movimentacoes.fetchNextPage()}
                >
                  Mostrar mais
                </BotaoDeAcao>
              )}
            </>
          )
        }}
      </Consulta>
    </section>
  )
}
