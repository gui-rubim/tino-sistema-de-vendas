import type { Cliente, DadosDoCliente } from '../../api/clientes'
import { BotaoDeAcao, ErroDaAcao } from '../../componentes/Acao'
import { Campo, CampoDeDinheiro, CampoLongo } from '../../componentes/Campo'
import { lerCampos } from '../../componentes/formularios'

interface Props {
  /** Os dados de agora. Sem eles, é um cliente novo. */
  cliente?: Cliente
  acao: { isPending: boolean; error: Error | null }
  aoEnviar: (dados: DadosDoCliente) => void
}

export function FormularioDoCliente({ cliente, acao, aoEnviar }: Props) {
  return (
    <form
      onSubmit={(evento) => {
        const campo = lerCampos(evento)
        aoEnviar({
          nome: campo('nome'),
          contato: campo('contato'),
          limite_de_credito: campo('limite_de_credito'),
          prazo_em_dias: Number(campo('prazo_em_dias')),
          observacao: campo('observacao'),
        })
      }}
    >
      <Campo rotulo="Nome" name="nome" required maxLength={120} defaultValue={cliente?.nome} />
      <Campo rotulo="Contato" name="contato" maxLength={120} defaultValue={cliente?.contato} />
      <div className="linha">
        <CampoDeDinheiro
          rotulo="Limite de crédito"
          name="limite_de_credito"
          required
          defaultValue={cliente?.limite_de_credito ?? '0'}
        />
        <Campo
          rotulo="Prazo para pagar, em dias"
          name="prazo_em_dias"
          type="number"
          min={0}
          max={365}
          required
          defaultValue={cliente?.prazo_em_dias ?? 0}
        />
      </div>
      <CampoLongo rotulo="Observação" name="observacao" rows={3} maxLength={1000} defaultValue={cliente?.observacao} />
      <ErroDaAcao acao={acao} />
      <BotaoDeAcao acao={acao} principal>
        Salvar
      </BotaoDeAcao>
    </form>
  )
}
