import type { DadosDoProduto, Produto } from '../../api/produtos'
import { BotaoDeAcao, ErroDaAcao } from '../../componentes/Acao'
import { Campo, CampoDeDinheiro } from '../../componentes/Campo'
import { lerCampos } from '../../componentes/formularios'

const MAIOR_SALDO = 1_000_000_000

interface Props {
  /** Os dados de agora. Sem eles, é um produto novo, e dá para informar o estoque inicial. */
  produto?: Produto
  acao: { isPending: boolean; error: Error | null }
  aoEnviar: (dados: DadosDoProduto, estoqueInicial: number) => void
}

export function FormularioDoProduto({ produto, acao, aoEnviar }: Props) {
  return (
    <form
      onSubmit={(evento) => {
        const campo = lerCampos(evento)
        const dados = {
          codigo: campo('codigo'),
          nome: campo('nome'),
          unidade: campo('unidade'),
          embalagem: campo('embalagem'),
          unidades_por_embalagem: Number(campo('unidades_por_embalagem')),
          preco: campo('preco'),
          custo: campo('custo'),
          estoque_de_seguranca: Number(campo('estoque_de_seguranca')),
        }
        aoEnviar(dados, Number(campo('estoque_inicial')))
      }}
    >
      <Campo
        rotulo="Código"
        name="codigo"
        required
        maxLength={30}
        pattern="[a-zA-Z0-9]+([\-.\/][a-zA-Z0-9]+)*"
        title="Letras e números, separados por hífen, ponto ou barra"
        defaultValue={produto?.codigo}
      />
      <Campo rotulo="Nome" name="nome" required maxLength={120} defaultValue={produto?.nome} />
      <div className="linha">
        <Campo rotulo="Unidade" name="unidade" required maxLength={20} defaultValue={produto?.unidade ?? 'unidade'} />
        <Campo
          rotulo="Embalagem"
          name="embalagem"
          required
          maxLength={20}
          defaultValue={produto?.embalagem ?? 'caixa'}
        />
        <Campo
          rotulo="Unidades por embalagem"
          name="unidades_por_embalagem"
          type="number"
          min={1}
          max={1000}
          required
          defaultValue={produto?.unidades_por_embalagem ?? 1}
        />
      </div>
      <div className="linha">
        <CampoDeDinheiro rotulo="Preço por unidade" name="preco" min="0.01" required defaultValue={produto?.preco ?? ''} />
        <CampoDeDinheiro rotulo="Custo por unidade" name="custo" required defaultValue={produto?.custo ?? ''} />
        <Campo
          rotulo="Estoque de segurança"
          name="estoque_de_seguranca"
          type="number"
          min={0}
          max={MAIOR_SALDO}
          required
          defaultValue={produto?.estoque_de_seguranca ?? 0}
          dica="Abaixo disto, aparece para repor."
        />
        {!produto && (
          <Campo
            rotulo="Estoque inicial"
            name="estoque_inicial"
            type="number"
            min={0}
            max={MAIOR_SALDO}
            required
            defaultValue={0}
          />
        )}
      </div>
      <ErroDaAcao acao={acao} />
      <BotaoDeAcao acao={acao} principal>
        Salvar
      </BotaoDeAcao>
    </form>
  )
}
