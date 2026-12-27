import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { useCriarPedidoDaMensagem, useLerDeNovo, useMensagem, type ItemDaMensagem, type Mensagem } from '../api/mensagens'
import { BotaoDeAcao, ErroDaAcao } from '../componentes/Acao'
import { Consulta } from '../componentes/Consulta'
import { Titulo } from '../componentes/Titulo'
import { dataComDia, dataEHora, deCentavos, emCentavos } from '../formatos'
import { Item } from './conferencia/Item'
import { MensagemOriginal } from './conferencia/MensagemOriginal'

/** A mensagem de um lado e o que foi lido dela do outro. */
export function Conferencia() {
  const { id = '' } = useParams()
  const mensagem = useMensagem(id)
  return (
    <>
      <Titulo aba="Conferir mensagem">Conferir mensagem</Titulo>
      {/* A chave limpa o que estava aberto ao ir de uma mensagem para outra. */}
      <Consulta consulta={mensagem}>{(mensagem) => <Conferir key={mensagem.id} mensagem={mensagem} />}</Consulta>
    </>
  )
}

function Conferir({ mensagem }: { mensagem: Mensagem }) {
  const [escolhido, setEscolhido] = useState<string | null>(null)
  const { leitura, itens, pedido_id } = mensagem
  const item = itens.find(({ id }) => id === escolhido)
  return (
    <div className="lado-a-lado">
      <section aria-label="Mensagem do cliente" className="fica-na-tela">
        <h2>{mensagem.cliente}</h2>
        <small>
          {mensagem.origem === 'pdf' ? 'PDF recebido' : 'Recebida'} em {dataEHora(mensagem.recebida_em)}
        </small>
        <MensagemOriginal
          texto={mensagem.texto}
          destaque={item ? { trecho: item.trecho, vez: qualVez(itens, item) } : null}
        />
        {mensagem.repetida_de && (
          <p className="aviso">
            Este cliente já mandou <Link to={`/mensagens/${mensagem.repetida_de}`}>a mesma mensagem</Link> hoje. Confira
            se não é repetida.
          </p>
        )}
      </section>
      <section aria-label="O que foi lido">
        {leitura.status === 'na_fila' && <p role="status">A IA está lendo. Costuma levar poucos segundos…</p>}
        {leitura.status === 'falhou' && <NaoFoiLida mensagem={mensagem} />}
        {leitura.status === 'pronta' && (
          <>
            <h2>O que foi lido</h2>
            <SobreALeitura leitura={leitura} />
            {itens.length === 0 ? (
              <NadaLido mensagem={mensagem} />
            ) : (
              <ul className="lista">
                {itens.map((item) => (
                  <Item
                    key={item.id}
                    mensagemId={mensagem.id}
                    item={item}
                    destacado={item.id === escolhido}
                    aoDestacar={() => {
                      setEscolhido(item.id)
                    }}
                    fechado={pedido_id !== null}
                  />
                ))}
              </ul>
            )}
            {pedido_id ? (
              <p className="aviso">
                Esta mensagem já virou pedido. <Link to={`/pedidos/${pedido_id}`}>Abrir o pedido</Link>
              </p>
            ) : (
              itens.length > 0 && <CriarPedido mensagem={mensagem} />
            )}
          </>
        )}
      </section>
    </div>
  )
}

/** O mesmo trecho pode aparecer duas vezes, uma para cada item. */
function qualVez(itens: ItemDaMensagem[], item: ItemDaMensagem): number {
  const iguais = itens.filter(({ trecho }) => trecho === item.trecho)
  return iguais.indexOf(item)
}

function SobreALeitura({ leitura }: { leitura: Mensagem['leitura'] }) {
  return (
    <>
      {leitura.gravada && (
        <p className="aviso">
          Resposta gravada. A IA está sem cota ou desligada agora, então este exemplo usa uma leitura que ela fez antes.
          Produto, preço e estoque são conferidos na hora.
        </p>
      )}
      {leitura.entrega_pedida && (
        <p>
          Entrega: “{leitura.entrega_pedida}”
          {leitura.entrega ? `, que é ${dataComDia(leitura.entrega)}` : '. Não deu para saber o dia'}. Dá para mudar no
          rascunho.
        </p>
      )}
      {leitura.observacao && <p>Observação do cliente: “{leitura.observacao}”</p>}
      {leitura.descartados.length > 0 && (
        <p className="aviso">
          A IA devolveu isto, que não está na mensagem, e foi descartado: {leitura.descartados.join('; ')}.
        </p>
      )}
    </>
  )
}

function NaoFoiLida({ mensagem }: { mensagem: Mensagem }) {
  return (
    <div role="alert" className="aviso erro">
      <p>{mensagem.leitura.erro}</p>
      <Alternativas mensagem={mensagem} />
    </div>
  )
}

function NadaLido({ mensagem }: { mensagem: Mensagem }) {
  return (
    <div className="vazio">
      <p>Nenhum item de pedido nesta mensagem.</p>
      <Alternativas mensagem={mensagem} />
    </div>
  )
}

function Alternativas({ mensagem }: { mensagem: Mensagem }) {
  const ler = useLerDeNovo()
  return (
    <>
      <ErroDaAcao acao={ler} />
      <div className="linha">
        <BotaoDeAcao
          acao={ler}
          aoClicar={() => {
            ler.mutate(mensagem.id)
          }}
        >
          Ler de novo
        </BotaoDeAcao>
        <Link to={`/pedidos/novo?cliente=${mensagem.cliente_id}`}>Montar o pedido à mão</Link>
      </div>
    </>
  )
}

function CriarPedido({ mensagem }: { mensagem: Mensagem }) {
  const ir = useNavigate()
  const criar = useCriarPedidoDaMensagem((pedido) => ir(`/pedidos/${pedido.id}`))
  const itens = mensagem.itens.filter((item) => !item.ignorado)
  const duvidas = itens.filter((item) => item.duvidas.length > 0).length
  const total = itens.reduce((soma, { produto, unidades }) => {
    return produto && unidades !== null ? soma + emCentavos(produto.preco) * unidades : soma
  }, 0)
  return (
    <div className="fechar">
      <p>
        {duvidas > 0 ? 'Total até agora' : 'Total'}: <strong>{deCentavos(total)}</strong>
      </p>
      <p role="status">
        {duvidas > 0 && `Falta responder ${duvidas === 1 ? '1 item' : `${duvidas} itens`} para criar o pedido.`}
        {itens.length === 0 && 'Todos os itens ficaram fora do pedido.'}
      </p>
      <ErroDaAcao acao={criar} />
      <BotaoDeAcao
        acao={criar}
        principal
        desligado={duvidas > 0 || itens.length === 0}
        aoClicar={() => {
          criar.mutate(mensagem.id)
        }}
      >
        Criar pedido
      </BotaoDeAcao>
    </div>
  )
}
