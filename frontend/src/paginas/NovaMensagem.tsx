import { useState, type SyntheticEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { useEu } from '../api/acesso'
import { useExemplos, useReceberExemplo, useReceberMensagem, useReceberPdf, type Mensagem } from '../api/mensagens'
import { BotaoDeAcao, ErroDaAcao } from '../componentes/Acao'
import { Campo, CampoLongo } from '../componentes/Campo'
import { Consulta } from '../componentes/Consulta'
import { EscolherCliente } from '../componentes/Escolher'
import { Titulo } from '../componentes/Titulo'

const MAIOR_TEXTO = 4_000

/** De onde vem o pedido: um exemplo pronto, um texto colado ou um PDF. */
export function NovaMensagem() {
  const demonstracao = useEu().data?.empresa.demonstracao ?? true
  const ir = useNavigate()
  const abrir = (mensagem: Mensagem) => ir(`/mensagens/${mensagem.id}`)
  return (
    <>
      <Titulo aba="Receber mensagem">Receber mensagem</Titulo>
      <Exemplos depois={abrir} />
      <TextoColado depois={abrir} demonstracao={demonstracao} />
      {!demonstracao && <Pdf depois={abrir} />}
      <p>
        Prefere sem IA? <Link to="/pedidos/novo">Monte o pedido à mão</Link>.
      </p>
    </>
  )
}

type Depois = (mensagem: Mensagem) => unknown

function Exemplos({ depois }: { depois: Depois }) {
  const exemplos = useExemplos()
  const receber = useReceberExemplo(depois)
  return (
    <Consulta consulta={exemplos}>
      {(exemplos) =>
        exemplos.length > 0 && (
          <section>
            <h2>Escolha um exemplo</h2>
            <ErroDaAcao acao={receber} />
            <ul className="lista">
              {exemplos.map(({ exemplo, titulo, cliente, texto }) => (
                <li key={exemplo}>
                  <h3>{titulo}</h3>
                  <small>De {cliente}</small>
                  <blockquote>{texto}</blockquote>
                  <button
                    type="button"
                    disabled={receber.isPending}
                    aria-label={`Usar o exemplo: ${titulo}`}
                    onClick={() => {
                      receber.mutate(exemplo)
                    }}
                  >
                    {receber.isPending && receber.variables === exemplo ? 'Aguarde…' : 'Usar este exemplo'}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )
      }
    </Consulta>
  )
}

function TextoColado({ depois, demonstracao }: { depois: Depois; demonstracao: boolean }) {
  const [cliente, setCliente] = useState<string | null>(null)
  const [texto, setTexto] = useState('')
  const receber = useReceberMensagem(depois)
  function enviar(evento: SyntheticEvent) {
    evento.preventDefault()
    if (cliente) receber.mutate({ cliente_id: cliente, texto })
  }
  return (
    <section>
      <h2>Ou cole uma mensagem</h2>
      {demonstracao && (
        <p className="aviso">
          O texto vai para uma IA de fora, a Groq. Não cole dados de clientes de verdade. São 3 leituras por visitante a
          cada 24 horas.
        </p>
      )}
      <form onSubmit={enviar}>
        <EscolherCliente
          id={cliente}
          aoEscolher={(escolhido) => {
            setCliente(escolhido?.id ?? null)
          }}
        />
        <CampoLongo
          rotulo="Mensagem"
          rows={6}
          required
          maxLength={MAIOR_TEXTO}
          value={texto}
          onChange={(evento) => {
            setTexto(evento.target.value)
          }}
        />
        <ErroDaAcao acao={receber} />
        <BotaoDeAcao acao={receber} principal desligado={!cliente || !texto.trim()}>
          Ler mensagem
        </BotaoDeAcao>
        {!cliente && <small>Escolha o cliente para poder ler.</small>}
      </form>
    </section>
  )
}

function Pdf({ depois }: { depois: Depois }) {
  const [cliente, setCliente] = useState<string | null>(null)
  const receber = useReceberPdf(depois)
  function enviar(evento: SyntheticEvent<HTMLFormElement>) {
    evento.preventDefault()
    const arquivo = new FormData(evento.currentTarget).get('arquivo')
    if (!cliente || !(arquivo instanceof File)) return
    receber.mutate({ cliente_id: cliente, nome: arquivo.name, modificado: arquivo.lastModified, arquivo })
  }
  return (
    <section>
      <h2>Ou envie um PDF</h2>
      <form onSubmit={enviar}>
        <EscolherCliente
          id={cliente}
          aoEscolher={(escolhido) => {
            setCliente(escolhido?.id ?? null)
          }}
        />
        <Campo
          rotulo="Arquivo"
          type="file"
          name="arquivo"
          accept="application/pdf"
          required
          dica="Precisa ter texto. Foto e página escaneada não funcionam."
        />
        <ErroDaAcao acao={receber} />
        <BotaoDeAcao acao={receber} principal desligado={!cliente}>
          Ler PDF
        </BotaoDeAcao>
        {!cliente && <small>Escolha o cliente para poder ler.</small>}
      </form>
    </section>
  )
}
