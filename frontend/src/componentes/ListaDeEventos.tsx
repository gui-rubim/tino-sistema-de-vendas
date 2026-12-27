import { Link } from 'react-router'
import { useHistorico, type Evento } from '../api/historico'
import { dataEHora, dinheiro, porcentagem } from '../formatos'
import { ACOES, ALVOS, CAMPOS, MOTIVOS_DA_LIBERACAO, PAPEIS, STATUS_DO_PEDIDO } from '../nomes'
import { BotaoDeAcao } from './Acao'
import { Consulta } from './Consulta'

/** Quem fez o quê e quando. Com um alvo, só o que aconteceu com ele. */
export function ListaDeEventos({ alvo }: { alvo?: string }) {
  const historico = useHistorico(alvo)
  return (
    <Consulta consulta={historico}>
      {({ pages }) => {
        const eventos = pages.flat()
        if (eventos.length === 0) return <p className="vazio">Nada aconteceu ainda.</p>
        return (
          <>
            <ul className="lista">
              {eventos.map((evento) => (
                <li key={evento.id}>
                  <Frase evento={evento} comLink={!alvo} />
                  <Mudancas evento={evento} />
                  <small>{dataEHora(evento.criado_em)}</small>
                </li>
              ))}
            </ul>
            {historico.hasNextPage && (
              <BotaoDeAcao
                acao={{ isPending: historico.isFetchingNextPage, error: null }}
                aoClicar={() => void historico.fetchNextPage()}
              >
                Mostrar mais
              </BotaoDeAcao>
            )}
          </>
        )
      }}
    </Consulta>
  )
}

/** "Ana Prado aprovou o pedido 128". */
function Frase({ evento, comLink }: { evento: Evento; comLink: boolean }) {
  const alvo = ALVOS[evento.alvo]
  const numero = evento.depois?.numero
  const nome = `${alvo?.nome ?? evento.alvo}${typeof numero === 'number' ? ` ${numero}` : ''}`
  const endereco = comLink ? alvo?.endereco?.(evento.alvo_id) : undefined
  return (
    <p>
      <strong>{evento.quem ?? 'Sistema'}</strong> {ACOES[evento.acao] ?? evento.acao}{' '}
      {endereco ? <Link to={endereco}>{nome}</Link> : nome}
    </p>
  )
}

function Mudancas({ evento: { antes, depois } }: { evento: Evento }) {
  const campos = Object.keys({ ...antes, ...depois }).filter((campo) => campo !== 'numero')
  if (campos.length === 0) return null
  return (
    <ul className="mudancas">
      {campos.map((campo) => {
        const [velho, novo] = [antes?.[campo], depois?.[campo]]
        return (
          <li key={campo}>
            {CAMPOS[campo] ?? campo.replaceAll('_', ' ')}: {velho !== undefined && velho !== novo && `${mostrar(campo, velho)} → `}
            {mostrar(campo, novo === undefined ? velho : novo)}
          </li>
        )
      })}
    </ul>
  )
}

const DINHEIRO = ['total', 'valor', 'preco', 'custo', 'limite_de_credito']

/** Os valores do histórico vêm sem formato definido, porque cada ação guarda os seus. */
function mostrar(campo: string, valor: unknown): string {
  if (valor === null || valor === undefined || valor === '') return 'vazio'
  if (typeof valor === 'boolean') return valor ? 'sim' : 'não'
  if (Array.isArray(valor)) return valor.map((cada) => MOTIVOS_DA_LIBERACAO[String(cada)] ?? String(cada)).join(', ')
  if (typeof valor !== 'string' && typeof valor !== 'number') return JSON.stringify(valor)
  const texto = String(valor)
  if (DINHEIRO.includes(campo)) return dinheiro(texto)
  if (campo === 'desconto') return porcentagem(texto)
  if (campo === 'status') return STATUS_DO_PEDIDO[texto as keyof typeof STATUS_DO_PEDIDO]
  if (campo === 'papel') return PAPEIS[texto as keyof typeof PAPEIS]
  return texto
}
