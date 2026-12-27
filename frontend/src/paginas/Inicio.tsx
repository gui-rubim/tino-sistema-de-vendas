import { Link, useLocation, useNavigate } from 'react-router'
import { useEntrarNaDemonstracao, useEu, type Papel } from '../api/acesso'
import { ErroDaAcao } from '../componentes/Acao'
import { Etiqueta } from '../componentes/Etiqueta'
import { Titulo } from '../componentes/Titulo'
import { PAPEIS } from '../nomes'
import { EXEMPLO } from './inicio/exemplo'
import { Imagens } from './Passeio'

const O_QUE_FAZ: Record<Papel, string> = {
  gerente: 'Vê e faz tudo. É o melhor para começar.',
  vendedor: 'Recebe mensagens, monta e aprova pedidos.',
  estoque: 'Separa, entrega e ajusta o estoque. Não vê preço de venda.',
  financeiro: 'Acompanha e recebe as contas.',
}

/** A porta de entrada. Abre mesmo com a API fora do ar. */
export function Inicio() {
  const local = useLocation()
  const entrou = Boolean(useEu().data)
  const mandadoParaCa = Boolean((local.state as { precisaEntrar?: boolean } | null)?.precisaEntrar)
  return (
    <>
      <Titulo aba="Início">Sistema de vendas para distribuidora</Titulo>
      <p>
        O cliente manda o pedido do jeito dele. A IA lê, o sistema confere produto, preço, estoque e crédito, e uma
        pessoa aprova.
      </p>
      {mandadoParaCa && !entrou && (
        <p role="alert" className="aviso">
          Entre para abrir aquela tela. Se você já tinha entrado, a demonstração ou a sessão venceu.
        </p>
      )}
      <p>
        <a href="#testar" className="botao principal">
          Testar sem cadastro
        </a>
      </p>
      <AntesEDepois />
      <div id="testar">
        <Entrada />
      </div>
    </>
  )
}

function AntesEDepois() {
  return (
    <div className="lado-a-lado">
      <section>
        <h2>O que chega</h2>
        <small>De {EXEMPLO.cliente}</small>
        <blockquote className="mensagem">{EXEMPLO.mensagem}</blockquote>
      </section>
      <section>
        <h2>O que a pessoa confere</h2>
        <ul className="lista">
          {EXEMPLO.itens.map(({ produto, quantidade }) => (
            <li key={produto}>
              <strong>{produto}</strong>
              <br />
              {quantidade ?? <Etiqueta tom="atencao">Quanto o cliente quer?</Etiqueta>}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

function Entrada() {
  const ir = useNavigate()
  const eu = useEu()
  const entrar = useEntrarNaDemonstracao(() => ir('/painel'))

  if (eu.isError) {
    return (
      <section>
        <div role="alert" className="aviso erro">
          <p>O servidor não respondeu, então a demonstração não abre agora. Abaixo, o sistema em imagens.</p>
          <button type="button" onClick={() => void eu.refetch()} disabled={eu.isFetching}>
            {eu.isFetching ? 'Aguarde…' : 'Tentar de novo'}
          </button>
        </div>
        <Imagens />
      </section>
    )
  }
  if (eu.data && !eu.data.empresa.demonstracao) {
    return (
      <p>
        <Link to="/painel" className="botao principal">
          Abrir o painel
        </Link>
      </p>
    )
  }
  return (
    <section>
      <h2>Escolha um perfil</h2>
      {eu.data ? (
        <p>
          Sua demonstração continua aberta. <Link to="/painel">Voltar para o painel</Link> ou trocar de perfil:
        </p>
      ) : (
        <p>
          Você recebe uma cópia só sua de uma distribuidora inventada, com 90 dias de vendas. Ela some em 24 horas.
        </p>
      )}
      <ErroDaAcao acao={entrar} />
      <ul className="cartoes entradas">
        {Object.entries(PAPEIS).map(([papel, nome]) => (
          <li key={papel} className="cartao">
            <button
              type="button"
              className={papel === 'gerente' ? 'principal' : undefined}
              disabled={entrar.isPending}
              onClick={() => {
                entrar.mutate(papel as Papel)
              }}
            >
              {entrar.isPending && entrar.variables === papel ? 'Abrindo…' : `Entrar como ${nome.toLowerCase()}`}
            </button>
            <small>{O_QUE_FAZ[papel as Papel]}</small>
          </li>
        ))}
      </ul>
      {entrar.isError ? (
        <Imagens />
      ) : (
        <p>
          Sem tempo? <Link to="/passeio">Veja em imagens</Link>. Tem conta de uma empresa?{' '}
          <Link to="/entrar">Entre com senha</Link>.
        </p>
      )}
    </section>
  )
}
