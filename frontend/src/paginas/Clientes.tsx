import { Link } from 'react-router'
import { usePode } from '../api/acesso'
import { useClientes } from '../api/clientes'
import { Consulta } from '../componentes/Consulta'
import { Etiqueta } from '../componentes/Etiqueta'
import { useFiltros } from '../componentes/filtros'
import { Busca, Pagina, POR_PAGINA, Tabela } from '../componentes/Lista'
import { Titulo } from '../componentes/Titulo'
import { contar, dinheiro } from '../formatos'

export function Clientes() {
  const pode = usePode()
  const filtros = useFiltros()
  const { busca, pagina } = filtros
  const clientes = useClientes({ busca, pagina, por_pagina: POR_PAGINA })
  return (
    <>
      <Titulo aba="Clientes">Clientes</Titulo>
      {pode('editar_cadastros') && (
        <p>
          <Link to="/clientes/novo" className="botao">
            Novo cliente
          </Link>
        </p>
      )}
      <Busca filtros={filtros} rotulo="Buscar por nome ou contato" />
      <Consulta consulta={clientes}>
        {(dados) => (
          <Pagina pagina={dados} filtros={filtros} vazio={<p>Nenhum cliente cadastrado.</p>}>
            {(itens) => (
              <Tabela titulo="Clientes" colunas={['Nome', 'Contato', 'Limite de crédito', 'Prazo']}>
                {itens.map((cliente) => (
                  <tr key={cliente.id}>
                    <td>
                      <Link to={`/clientes/${cliente.id}`}>{cliente.nome}</Link>{' '}
                      {!cliente.ativo && <Etiqueta tom="ruim">Desativado</Etiqueta>}
                    </td>
                    <td>{cliente.contato}</td>
                    <td className="numero">{dinheiro(cliente.limite_de_credito)}</td>
                    <td>{contar(cliente.prazo_em_dias, 'dia')}</td>
                  </tr>
                ))}
              </Tabela>
            )}
          </Pagina>
        )}
      </Consulta>
    </>
  )
}
