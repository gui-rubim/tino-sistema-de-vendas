import { Link } from 'react-router'
import { useMensagens } from '../api/mensagens'
import { Consulta } from '../componentes/Consulta'
import { Etiqueta } from '../componentes/Etiqueta'
import { useFiltros } from '../componentes/filtros'
import { Busca, Pagina, POR_PAGINA } from '../componentes/Lista'
import { Titulo } from '../componentes/Titulo'
import { dataEHora } from '../formatos'
import { STATUS_DA_LEITURA } from '../nomes'
import type { Esquema } from '../api/cliente'

/** A caixa de entrada: o que chegou e em que pé está. */
export function Mensagens() {
  const filtros = useFiltros()
  const { busca, pagina } = filtros
  const mensagens = useMensagens({ busca, pagina, por_pagina: POR_PAGINA })
  return (
    <>
      <Titulo aba="Mensagens">Mensagens</Titulo>
      <p>
        <Link to="/mensagens/nova" className="botao principal">
          Receber mensagem
        </Link>
      </p>
      <Busca filtros={filtros} rotulo="Buscar por cliente" />
      <Consulta consulta={mensagens}>
        {(dados) => (
          <Pagina
            pagina={dados}
            filtros={filtros}
            vazio={
              <p>
                Nenhuma mensagem ainda. <Link to="/mensagens/nova">Comece por um exemplo</Link>.
              </p>
            }
          >
            {(itens) => (
              <ul className="lista">
                {itens.map((mensagem) => (
                  <li key={mensagem.id}>
                    <div className="linha">
                      <Link to={`/mensagens/${mensagem.id}`}>{mensagem.cliente}</Link>
                      <Situacao mensagem={mensagem} />
                    </div>
                    <p className="cortado">{mensagem.comeco}</p>
                    <small>{dataEHora(mensagem.recebida_em)}</small>
                  </li>
                ))}
              </ul>
            )}
          </Pagina>
        )}
      </Consulta>
    </>
  )
}

function Situacao({ mensagem }: { mensagem: Esquema<'MensagemNaLista'> }) {
  if (mensagem.pedido_id) return <Etiqueta tom="bom">Virou pedido</Etiqueta>
  if (mensagem.status === 'falhou') return <Etiqueta tom="ruim">{STATUS_DA_LEITURA.falhou}</Etiqueta>
  if (mensagem.duvidas > 0) {
    return <Etiqueta tom="atencao">{mensagem.duvidas === 1 ? '1 dúvida' : `${mensagem.duvidas} dúvidas`}</Etiqueta>
  }
  return <Etiqueta>{STATUS_DA_LEITURA[mensagem.status]}</Etiqueta>
}
