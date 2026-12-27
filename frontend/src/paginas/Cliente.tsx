import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { usePode } from '../api/acesso'
import { useCliente, useMudarCliente, type Cliente as UmCliente } from '../api/clientes'
import { usePedidos } from '../api/pedidos'
import { BotaoDeAcao, ErroDaAcao } from '../componentes/Acao'
import { Consulta } from '../componentes/Consulta'
import { Etiqueta } from '../componentes/Etiqueta'
import { TabelaDePedidos } from '../componentes/TabelaDePedidos'
import { Titulo } from '../componentes/Titulo'
import { contar } from '../formatos'
import { Apelidos } from './cliente/Apelidos'
import { FormularioDoCliente } from './cliente/FormularioDoCliente'
import { Precos } from './cliente/Precos'
import { SituacaoDoCredito } from './cliente/SituacaoDoCredito'

export function Cliente() {
  const { id = '' } = useParams()
  const pode = usePode()
  const cliente = useCliente(id)
  return (
    <Consulta consulta={cliente}>
      {(cliente) => (
        <>
          <Titulo aba={cliente.nome}>
            {cliente.nome} {!cliente.ativo && <Etiqueta tom="ruim">Desativado</Etiqueta>}
          </Titulo>
          <Dados key={cliente.id} cliente={cliente} />
          <section>
            <h2>Crédito</h2>
            <SituacaoDoCredito clienteId={cliente.id} />
            {pode('contas_e_cobranca') && (
              <p>
                <Link to={`/contas?cliente=${cliente.id}`}>Ver as contas deste cliente</Link>
              </p>
            )}
          </section>
          <UltimosPedidos clienteId={cliente.id} />
          {pode('editar_pedido') && <Apelidos clienteId={cliente.id} />}
          <Precos clienteId={cliente.id} />
        </>
      )}
    </Consulta>
  )
}

function Dados({ cliente }: { cliente: UmCliente }) {
  const pode = usePode()
  const [editando, setEditando] = useState(false)
  const mudar = useMudarCliente(cliente.id)
  if (editando) {
    return (
      <section>
        <h2>Editar cadastro</h2>
        <FormularioDoCliente
          cliente={cliente}
          acao={mudar}
          aoEnviar={(dados) => {
            mudar.mutate(dados, {
              onSuccess: () => {
                setEditando(false)
              },
            })
          }}
        />
        <button
          type="button"
          onClick={() => {
            setEditando(false)
          }}
        >
          Voltar sem salvar
        </button>
      </section>
    )
  }
  return (
    <section>
      <dl>
        <dt>Contato</dt>
        <dd>{cliente.contato || 'Sem contato'}</dd>
        <dt>Prazo para pagar</dt>
        <dd>{contar(cliente.prazo_em_dias, 'dia')}</dd>
        <dt>Observação</dt>
        <dd>{cliente.observacao || 'Nenhuma'}</dd>
      </dl>
      <ErroDaAcao acao={mudar} />
      {pode('editar_cadastros') && (
        <div className="linha">
          <button
            type="button"
            onClick={() => {
              setEditando(true)
            }}
          >
            Editar cadastro
          </button>
          <BotaoDeAcao
            acao={mudar}
            aoClicar={() => {
              mudar.mutate({ ativo: !cliente.ativo })
            }}
          >
            {cliente.ativo ? 'Desativar' : 'Ativar de novo'}
          </BotaoDeAcao>
        </div>
      )}
    </section>
  )
}

function UltimosPedidos({ clienteId }: { clienteId: string }) {
  const pedidos = usePedidos({ cliente_id: clienteId, por_pagina: 5 })
  return (
    <section>
      <h2>Últimos pedidos</h2>
      <Consulta consulta={pedidos}>
        {({ itens }) =>
          itens.length === 0 ? (
            <p className="vazio">Este cliente ainda não fez pedidos.</p>
          ) : (
            <TabelaDePedidos pedidos={itens} comCliente={false} />
          )
        }
      </Consulta>
    </section>
  )
}
