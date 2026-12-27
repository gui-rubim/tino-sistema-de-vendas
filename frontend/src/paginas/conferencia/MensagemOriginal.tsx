interface Props {
  texto: string
  /** O pedaço para destacar e, se ele se repete na mensagem, qual das vezes. */
  destaque: { trecho: string; vez: number } | null
}

/** A mensagem como chegou, com o trecho do item escolhido marcado. Sempre texto, nunca HTML. */
export function MensagemOriginal({ texto, destaque }: Props) {
  const inicio = destaque ? acharTrecho(texto, destaque.trecho, destaque.vez) : -1
  if (!destaque || inicio === -1) return <blockquote className="mensagem">{texto}</blockquote>
  const fim = inicio + destaque.trecho.length
  return (
    <blockquote className="mensagem">
      {texto.slice(0, inicio)}
      <mark>{texto.slice(inicio, fim)}</mark>
      {texto.slice(fim)}
    </blockquote>
  )
}

/** Onde começa a vez pedida do trecho. Se ele aparece menos vezes, fica na última. -1 se não achar. */
export function acharTrecho(texto: string, trecho: string, vez: number): number {
  let achado = texto.indexOf(trecho)
  for (let passada = 0; passada < vez; passada++) {
    const proximo = texto.indexOf(trecho, achado + trecho.length)
    if (proximo === -1) break
    achado = proximo
  }
  return achado
}
