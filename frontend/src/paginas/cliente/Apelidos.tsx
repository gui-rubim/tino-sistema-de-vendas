import { useApagarApelido, useApelidos } from '../../api/clientes'
import { ErroDaAcao } from '../../componentes/Acao'
import { Consulta } from '../../componentes/Consulta'

/** O que o leitor aprendeu com as respostas das pessoas. */
export function Apelidos({ clienteId }: { clienteId: string }) {
  const apelidos = useApelidos(clienteId)
  const apagar = useApagarApelido(clienteId)
  return (
    <section>
      <h2>Como este cliente chama os produtos</h2>
      <p>Cada resposta dada na conferência fica guardada aqui. Apagar faz o leitor perguntar de novo.</p>
      <ErroDaAcao acao={apagar} />
      <Consulta consulta={apelidos}>
        {(apelidos) =>
          apelidos.length === 0 ? (
            <p className="vazio">Nada aprendido ainda.</p>
          ) : (
            <ul className="lista">
              {apelidos.map((apelido) => (
                <li key={apelido.id} className="linha">
                  <span>
                    “{apelido.texto}” é {apelido.produto}
                  </span>
                  <button
                    type="button"
                    aria-label={`Apagar o apelido ${apelido.texto}`}
                    disabled={apagar.isPending}
                    onClick={() => {
                      apagar.mutate(apelido.id)
                    }}
                  >
                    Apagar
                  </button>
                </li>
              ))}
            </ul>
          )
        }
      </Consulta>
    </section>
  )
}
