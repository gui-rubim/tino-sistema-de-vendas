import { useRef } from 'react'
import { useAjustarEstoque, type Produto } from '../../api/produtos'
import type { Medida } from '../../api/mensagens'
import { BotaoDeAcao, ErroDaAcao } from '../../componentes/Acao'
import { Campo } from '../../componentes/Campo'
import { lerCampos } from '../../componentes/formularios'

/** Para o que o sistema não viu: quebra, perda ou contagem que não bateu. */
export function AjustarEstoque({ produto }: { produto: Produto }) {
  const formulario = useRef<HTMLFormElement>(null)
  const ajustar = useAjustarEstoque(produto.id, () => {
    formulario.current?.reset()
  })
  return (
    <section>
      <h2>Ajustar o estoque</h2>
      <form
        ref={formulario}
        onSubmit={(evento) => {
          const campo = lerCampos(evento)
          const quanto = Number(campo('quantidade'))
          ajustar.mutate({
            quantidade: campo('sentido') === 'tirar' ? -quanto : quanto,
            medida: campo('medida') as Medida,
            motivo: campo('motivo'),
          })
        }}
      >
        <div className="linha">
          <label>
            O que fazer
            <select name="sentido">
              <option value="tirar">Tirar</option>
              <option value="por">Pôr</option>
            </select>
          </label>
          <Campo rotulo="Quantidade" name="quantidade" type="number" min={1} max={1_000_000} required />
          <label>
            Medida
            <select name="medida">
              <option value="unidade">{produto.unidade}</option>
              <option value="embalagem">
                {produto.embalagem} com {produto.unidades_por_embalagem}
              </option>
            </select>
          </label>
        </div>
        <Campo rotulo="Motivo" name="motivo" required maxLength={120} placeholder="Caixa molhada" />
        <ErroDaAcao acao={ajustar} />
        <BotaoDeAcao acao={ajustar}>Ajustar</BotaoDeAcao>
      </form>
    </section>
  )
}
