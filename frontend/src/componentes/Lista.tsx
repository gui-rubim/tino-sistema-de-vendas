import { useState, type ReactNode } from 'react'
import type { Filtros } from './filtros'

export const POR_PAGINA = 20

export function Busca({ filtros, rotulo }: { filtros: Filtros; rotulo: string }) {
  const [texto, setTexto] = useState(filtros.busca)
  // Voltar no navegador muda a busca do endereço, e o campo acompanha.
  const [doEndereco, setDoEndereco] = useState(filtros.busca)
  if (doEndereco !== filtros.busca) {
    setDoEndereco(filtros.busca)
    setTexto(filtros.busca)
  }
  return (
    <form
      role="search"
      className="linha"
      onSubmit={(evento) => {
        evento.preventDefault()
        filtros.mudar({ busca: texto.trim() })
      }}
    >
      <label>
        {rotulo}
        <input
          type="search"
          maxLength={120}
          value={texto}
          onChange={(evento) => {
            setTexto(evento.target.value)
          }}
        />
      </label>
      <button type="submit">Buscar</button>
    </form>
  )
}

interface OpcoesProps<Valor extends string> {
  filtros: Filtros
  nome: string
  rotulo: string
  todas: string
  opcoes: Record<Valor, string>
  valor: Valor | undefined
}

export function FiltroDeOpcoes<Valor extends string>(props: OpcoesProps<Valor>) {
  const { filtros, nome, rotulo, todas, opcoes, valor } = props
  return (
    <label>
      {rotulo}
      <select
        value={valor ?? ''}
        onChange={(evento) => {
          filtros.mudar({ [nome]: evento.target.value })
        }}
      >
        <option value="">{todas}</option>
        {Object.entries<string>(opcoes).map(([valor, texto]) => (
          <option key={valor} value={valor}>
            {texto}
          </option>
        ))}
      </select>
    </label>
  )
}

interface PaginaProps<Item> {
  pagina: { itens: Item[]; total: number }
  filtros: Filtros
  /** O que mostrar quando não há nada para listar. */
  vazio: ReactNode
  children: (itens: Item[]) => ReactNode
}

/** Os itens de uma página, com o total e os botões de ir e voltar. */
export function Pagina<Item>({ pagina: { itens, total }, filtros, vazio, children }: PaginaProps<Item>) {
  const ultima = Math.max(1, Math.ceil(total / POR_PAGINA))
  const ir = (para: number) => () => {
    filtros.mudar({ pagina: String(para) })
  }
  if (total === 0) return <div className="vazio">{filtros.busca ? <p>Nada encontrado.</p> : vazio}</div>
  return (
    <>
      {children(itens)}
      <nav aria-label="Páginas" className="linha paginas">
        <button type="button" onClick={ir(filtros.pagina - 1)} disabled={filtros.pagina === 1}>
          Anterior
        </button>
        <span>
          Página {filtros.pagina} de {ultima}, {total} no total
        </span>
        <button type="button" onClick={ir(filtros.pagina + 1)} disabled={filtros.pagina >= ultima}>
          Próxima
        </button>
      </nav>
    </>
  )
}

/** No celular, a tabela rola para o lado dentro desta caixa, e não a página inteira. */
export function Tabela({ titulo, colunas, children }: { titulo: string; colunas: string[]; children: ReactNode }) {
  return (
    <div className="tabela" role="region" aria-label={titulo} tabIndex={0}>
      <table>
        <thead>
          <tr>
            {colunas.map((coluna) => (
              <th key={coluna} scope="col">
                {coluna}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}
