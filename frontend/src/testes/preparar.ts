import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

beforeEach(() => {
  // O jsdom não tem rolagem nem janela de confirmação.
  vi.stubGlobal('scrollTo', vi.fn())
  vi.stubGlobal('confirm', vi.fn(() => true))
  // O passo a passo faz buscas próprias, que só atrapalham aqui. Ele é testado no navegador.
  localStorage.setItem('tino-roteiro-fechado', 'demonstracao-1')
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  localStorage.clear()
})
