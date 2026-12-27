import type { ReactNode } from 'react'

/** O título da tela e da aba do navegador. */
export function Titulo({ children, aba }: { children: ReactNode; aba: string }) {
  return (
    <>
      <title>{`${aba} · Tino`}</title>
      <h1>{children}</h1>
    </>
  )
}
