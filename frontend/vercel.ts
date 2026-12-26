// Lido pela Vercel ao montar o site. O endereço da API fica só nas variáveis de lá.
const api = process.env.API_ORIGEM
if (!api) throw new Error('Defina API_ORIGEM nas variáveis do projeto na Vercel.')

export const config = {
  framework: 'vite',
  rewrites: [
    // Mesmo endereço para site e API, para o cookie de sessão não precisar de exceção.
    { source: '/api/:path*', destination: `${api}/api/:path*` },
    { source: '/(.*)', destination: '/index.html' },
  ],
}
