import createClient from 'openapi-fetch'
import type { paths } from './tipos'

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (pedido) => fetch(pedido),
})
