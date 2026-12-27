import type { ReactNode } from 'react'

export type Tom = 'neutro' | 'bom' | 'atencao' | 'ruim'

export function Etiqueta({ children, tom = 'neutro' }: { children: ReactNode; tom?: Tom }) {
  return <span className={`etiqueta ${tom}`}>{children}</span>
}
