import { useState } from 'react'
import { useParams } from 'react-router'
import { usePode } from '../api/acesso'
import { useMudarProduto, useProduto, type Produto as UmProduto } from '../api/produtos'
import { BotaoDeAcao, ErroDaAcao } from '../componentes/Acao'
import { CartaoDeNumero } from '../componentes/CartaoDeNumero'
import { Consulta } from '../componentes/Consulta'
import { Etiqueta } from '../componentes/Etiqueta'
import { Titulo } from '../componentes/Titulo'
import { contar, dinheiro, inteiro, nasDuasMedidas } from '../formatos'
import { AjustarEstoque } from './produto/AjustarEstoque'
import { FormularioDoProduto } from './produto/FormularioDoProduto'
import { Movimentacoes } from './produto/Movimentacoes'

export function Produto() {
  const { id = '' } = useParams()
  const pode = usePode()
  const produto = useProduto(id)
  return (
    <Consulta consulta={produto}>
      {(produto) => (
        <>
          <Titulo aba={produto.nome}>
            {produto.nome} {!produto.ativo && <Etiqueta tom="ruim">Desativado</Etiqueta>}
          </Titulo>
          <section>
            <h2>Estoque</h2>
            <ul className="cartoes">
              <CartaoDeNumero
                nome="Disponível"
                valor={inteiro(produto.estoque.disponivel)}
                detalhe={nasDuasMedidas(
                  produto.estoque.disponivel,
                  produto.estoque.disponivel_em_embalagens,
                  produto,
                )}
              />
              <CartaoDeNumero
                nome="Reservado"
                valor={inteiro(produto.estoque.reservado)}
                detalhe="em pedidos aprovados"
              />
              <CartaoDeNumero nome="No estoque" valor={inteiro(produto.estoque.fisico)} detalhe="o que está na prateleira" />
            </ul>
          </section>
          <Dados key={produto.id} produto={produto} />
          {pode('mover_estoque') && (
            <>
              <AjustarEstoque produto={produto} />
              <Movimentacoes produtoId={produto.id} />
            </>
          )}
        </>
      )}
    </Consulta>
  )
}

function Dados({ produto }: { produto: UmProduto }) {
  const pode = usePode()
  const [editando, setEditando] = useState(false)
  const mudar = useMudarProduto(produto.id)
  if (editando) {
    return (
      <section>
        <h2>Editar cadastro</h2>
        <FormularioDoProduto
          produto={produto}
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
      <h2>Cadastro</h2>
      <dl>
        <dt>Código</dt>
        <dd>{produto.codigo}</dd>
        <dt>Embalagem</dt>
        <dd>
          {produto.embalagem} com {contar(produto.unidades_por_embalagem, produto.unidade)}
        </dd>
        {produto.preco && (
          <>
            <dt>Preço por unidade</dt>
            <dd>{dinheiro(produto.preco)}</dd>
          </>
        )}
        {produto.custo && (
          <>
            <dt>Custo por unidade</dt>
            <dd>{dinheiro(produto.custo)}</dd>
          </>
        )}
        <dt>Estoque de segurança</dt>
        <dd>{contar(produto.estoque_de_seguranca, produto.unidade)}</dd>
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
              mudar.mutate({ ativo: !produto.ativo })
            }}
          >
            {produto.ativo ? 'Desativar' : 'Ativar de novo'}
          </BotaoDeAcao>
        </div>
      )}
    </section>
  )
}
