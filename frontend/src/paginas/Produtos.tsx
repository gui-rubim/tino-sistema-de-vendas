import { Link } from 'react-router'
import { usePode } from '../api/acesso'
import { useProdutos } from '../api/produtos'
import { Consulta } from '../componentes/Consulta'
import { Etiqueta } from '../componentes/Etiqueta'
import { useFiltros } from '../componentes/filtros'
import { Busca, FiltroDeOpcoes, Pagina, POR_PAGINA, Tabela } from '../componentes/Lista'
import { Titulo } from '../componentes/Titulo'
import { dinheiro, inteiro, nasDuasMedidas } from '../formatos'
import { seExistir } from '../nomes'

const FALTANDO = { sim: 'Só os que faltam' }

export function Produtos() {
  const pode = usePode()
  const filtros = useFiltros()
  const { busca, pagina } = filtros
  const faltando = seExistir(FALTANDO, filtros.ler('faltando'))
  const produtos = useProdutos({ busca, pagina, por_pagina: POR_PAGINA, faltando: faltando === 'sim' })
  const vePreco = pode('ver_clientes_e_precos')
  return (
    <>
      <Titulo aba="Produtos">Produtos e estoque</Titulo>
      {pode('editar_cadastros') && (
        <p>
          <Link to="/produtos/novo" className="botao">
            Novo produto
          </Link>
        </p>
      )}
      <div className="linha filtros">
        <Busca filtros={filtros} rotulo="Buscar por nome ou código" />
        <FiltroDeOpcoes
          filtros={filtros}
          nome="faltando"
          rotulo="Mostrar"
          todas="Todos"
          opcoes={FALTANDO}
          valor={faltando}
        />
      </div>
      <Consulta consulta={produtos}>
        {(dados) => (
          <Pagina
            pagina={dados}
            filtros={filtros}
            vazio={<p>{faltando ? 'Nada para repor.' : 'Nenhum produto cadastrado.'}</p>}
          >
            {(itens) => (
              <Tabela
                titulo="Produtos"
                colunas={['Produto', 'Disponível', 'Reservado', 'No estoque', ...(vePreco ? ['Preço'] : [])]}
              >
                {itens.map((produto) => (
                  <tr key={produto.id}>
                    <td>
                      <Link to={`/produtos/${produto.id}`}>{produto.nome}</Link>
                      <small>{produto.codigo}</small>
                    </td>
                    <td>
                      {nasDuasMedidas(produto.estoque.disponivel, produto.estoque.disponivel_em_embalagens, produto)}{' '}
                      {!produto.ativo && <Etiqueta tom="ruim">Desativado</Etiqueta>}
                      {produto.ativo && produto.estoque.disponivel < produto.estoque_de_seguranca && (
                        <Etiqueta tom="atencao">Repor</Etiqueta>
                      )}
                    </td>
                    <td className="numero">{inteiro(produto.estoque.reservado)}</td>
                    <td className="numero">{inteiro(produto.estoque.fisico)}</td>
                    {vePreco && <td className="numero">{produto.preco && dinheiro(produto.preco)}</td>}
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
