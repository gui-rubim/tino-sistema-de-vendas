import { useNavigate } from 'react-router'
import { useCriarProduto } from '../api/produtos'
import { Titulo } from '../componentes/Titulo'
import { FormularioDoProduto } from './produto/FormularioDoProduto'

export function NovoProduto() {
  const ir = useNavigate()
  const criar = useCriarProduto((produto) => ir(`/produtos/${produto.id}`))
  return (
    <>
      <Titulo aba="Novo produto">Novo produto</Titulo>
      <FormularioDoProduto
        acao={criar}
        aoEnviar={(dados, estoque_inicial) => {
          criar.mutate({ ...dados, estoque_inicial })
        }}
      />
    </>
  )
}
