import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { App } from './App'
import './estilo.css'

const raiz = document.getElementById('raiz')
if (!raiz) throw new Error('Falta o elemento #raiz no index.html.')

const consultas = new QueryClient({ defaultOptions: { queries: { retry: 1 } } })

createRoot(raiz).render(
  <StrictMode>
    <QueryClientProvider client={consultas}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
