import { useSaude } from '../api/saude'

export function Inicio() {
  return (
    <>
      <h1>Sistema de vendas para distribuidora</h1>
      <p>Clientes, pedidos e estoque em um só lugar, com IA para transformar mensagens em pedidos.</p>
      <h2>Situação do sistema</h2>
      <Situacao />
    </>
  )
}

function Situacao() {
  const saude = useSaude()

  if (saude.isPending) return <p role="status">Consultando a API…</p>

  if (saude.isError) {
    return (
      <div role="alert">
        <p>A API não respondeu. O resto do site continua funcionando.</p>
        <button type="button" onClick={() => void saude.refetch()} disabled={saude.isFetching}>
          Tentar de novo
        </button>
      </div>
    )
  }

  const hora = saude.data.hora_do_banco
  return (
    <p role="status">
      API e banco no ar.
      {hora && ` Hora do banco: ${new Date(hora).toLocaleString('pt-BR')}.`}
    </p>
  )
}
