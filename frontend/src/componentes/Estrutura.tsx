import { useEffect, useRef, type ReactNode } from 'react'
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { useEntrarNaDemonstracao, useEu, usePode, useRecomecar, useSair, type Eu, type Papel, type Permissao } from '../api/acesso'
import { dataEHora } from '../formatos'
import { PAPEIS } from '../nomes'
import { BotaoDeAcao, ErroDaAcao } from './Acao'
import { Consulta, SemPermissao } from './Consulta'
import { Roteiro } from './Roteiro'
import { Titulo } from './Titulo'

const MENU: { para: string; nome: string; permissao?: Permissao }[] = [
  { para: '/painel', nome: 'Painel' },
  { para: '/mensagens', nome: 'Mensagens', permissao: 'editar_pedido' },
  { para: '/pedidos', nome: 'Pedidos' },
  { para: '/clientes', nome: 'Clientes', permissao: 'ver_clientes_e_precos' },
  { para: '/produtos', nome: 'Produtos' },
  { para: '/contas', nome: 'Contas a receber', permissao: 'contas_e_cobranca' },
  { para: '/historico', nome: 'Histórico', permissao: 'historico_e_usuarios' },
]

/** O que envolve toda tela: topo, menu e conteúdo. */
export function Estrutura() {
  const conteudo = useConteudoDaTela()
  const eu = useEu().data
  return (
    <>
      <a href="#conteudo" className="pular">
        Ir para o conteúdo
      </a>
      <header>
        <Link to="/" className="marca">
          Tino
        </Link>
        {eu && <Menu />}
        <Link to="/como-funciona">Como funciona</Link>
        {eu && <Pessoa eu={eu} />}
      </header>
      {eu?.empresa.demonstracao && <Demonstracao eu={eu} />}
      <main id="conteudo" ref={conteudo} tabIndex={-1}>
        <Outlet />
      </main>
    </>
  )
}

/** Ao trocar de tela, volta para o topo e avisa o leitor de tela, como um site comum faz. */
function useConteudoDaTela() {
  const conteudo = useRef<HTMLElement>(null)
  const { pathname } = useLocation()
  const anterior = useRef(pathname)
  useEffect(() => {
    if (anterior.current === pathname) return
    anterior.current = pathname
    window.scrollTo(0, 0)
    conteudo.current?.focus({ preventScroll: true })
  }, [pathname])
  return conteudo
}

function Menu() {
  const pode = usePode()
  return (
    <nav aria-label="Principal">
      {MENU.filter(({ permissao }) => !permissao || pode(permissao)).map(({ para, nome }) => (
        <NavLink key={para} to={para}>
          {nome}
        </NavLink>
      ))}
    </nav>
  )
}

function Pessoa({ eu }: { eu: Eu }) {
  const ir = useNavigate()
  const sair = useSair(() => ir('/'))
  return (
    <div className="linha pessoa">
      <span>
        {eu.nome}, {PAPEIS[eu.papel].toLowerCase()}
      </span>
      <BotaoDeAcao
        acao={sair}
        aoClicar={() => {
          sair.mutate()
        }}
      >
        Sair
      </BotaoDeAcao>
    </div>
  )
}

/** Os avisos da demonstração, a troca de perfil e o recomeço. */
function Demonstracao({ eu }: { eu: Eu }) {
  const ir = useNavigate()
  const trocar = useEntrarNaDemonstracao()
  const recomecar = useRecomecar(() => ir('/painel'))
  return (
    <aside aria-label="Demonstração" className="demonstracao">
      <p>
        Demonstração com dados inventados. Nada é enviado de verdade.
        {eu.empresa.vence_em && ` Esta cópia é só sua e some em ${dataEHora(eu.empresa.vence_em)}.`}
      </p>
      <div className="linha">
        <div role="group" aria-label="Ver como" className="linha perfis">
          {Object.entries(PAPEIS).map(([papel, nome]) => (
            <button
              key={papel}
              type="button"
              aria-pressed={papel === eu.papel}
              disabled={trocar.isPending}
              onClick={() => {
                if (papel !== eu.papel) trocar.mutate(papel as Papel)
              }}
            >
              {nome}
            </button>
          ))}
        </div>
        <BotaoDeAcao
          acao={recomecar}
          aoClicar={() => {
            if (window.confirm('Apagar tudo o que você fez e começar com uma cópia nova?')) recomecar.mutate()
          }}
        >
          Recomeçar
        </BotaoDeAcao>
      </div>
      <ErroDaAcao acao={trocar} />
      <ErroDaAcao acao={recomecar} />
    </aside>
  )
}

/** As telas de dentro: só para quem entrou. */
export function SoLogado() {
  const eu = useEu()
  return (
    <Consulta consulta={eu}>
      {(eu) =>
        eu === null ? (
          <Navigate to="/" replace state={{ precisaEntrar: true }} />
        ) : (
          <>
            {eu.empresa.demonstracao && <Roteiro copia={eu.empresa.apelido} />}
            <Outlet />
          </>
        )
      }
    </Consulta>
  )
}

/** Quem abre um endereço que o perfil não alcança vê o motivo, e não uma tela quebrada. */
export function Exige({ permissao, children }: { permissao: Permissao; children: ReactNode }) {
  const pode = usePode()
  if (pode(permissao)) return children
  return (
    <>
      <Titulo aba="Sem permissão">Sem permissão</Titulo>
      <SemPermissao />
    </>
  )
}
