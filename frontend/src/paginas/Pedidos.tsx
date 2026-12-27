import { Link } from 'react-router'
import { usePode } from '../api/acesso'
import { usePedidos } from '../api/pedidos'
import { Consulta } from '../componentes/Consulta'
import { useFiltros } from '../componentes/filtros'
import { Busca, FiltroDeOpcoes, Pagina, POR_PAGINA } from '../componentes/Lista'
import { TabelaDePedidos } from '../componentes/TabelaDePedidos'
import { Titulo } from '../componentes/Titulo'
import { seExistir, STATUS_DO_PEDIDO } from '../nomes'

export function Pedidos() {
  const pode = usePode()
  const filtros = useFiltros()
  const { busca, pagina } = filtros
  const status = seExistir(STATUS_DO_PEDIDO, filtros.ler('status'))
  const pedidos = usePedidos({ busca, status, pagina, por_pagina: POR_PAGINA })
  return (
    <>
      <Titulo aba="Pedidos">Pedidos</Titulo>
      {pode('editar_pedido') && (
        <p>
          <Link to="/pedidos/novo" className="botao">
            Novo pedido
          </Link>
        </p>
      )}
      <div className="linha filtros">
        <Busca filtros={filtros} rotulo="Buscar por número ou cliente" />
        <FiltroDeOpcoes
          filtros={filtros}
          nome="status"
          rotulo="Etapa"
          todas="Todas"
          opcoes={STATUS_DO_PEDIDO}
          valor={status}
        />
      </div>
      <Consulta consulta={pedidos}>
        {(dados) => (
          <Pagina pagina={dados} filtros={filtros} vazio={<p>Nenhum pedido {status ? 'nesta etapa' : 'ainda'}.</p>}>
            {(itens) => <TabelaDePedidos pedidos={itens} />}
          </Pagina>
        )}
      </Consulta>
    </>
  )
}
