import type { ComponentProps, ReactNode } from 'react'

interface Extras {
  rotulo: string
  dica?: ReactNode
}

export function Campo({ rotulo, dica, ...resto }: Extras & ComponentProps<'input'>) {
  return (
    <label>
      {rotulo}
      <input {...resto} />
      {dica && <small>{dica}</small>}
    </label>
  )
}

export function CampoLongo({ rotulo, dica, ...resto }: Extras & ComponentProps<'textarea'>) {
  return (
    <label>
      {rotulo}
      <textarea {...resto} />
      {dica && <small>{dica}</small>}
    </label>
  )
}

/** Dinheiro. O envio é em texto, para a API guardar o valor exato. */
export function CampoDeDinheiro(props: Extras & ComponentProps<'input'>) {
  return <Campo type="number" inputMode="decimal" step="0.01" min="0" max="9999999999.99" {...props} />
}
