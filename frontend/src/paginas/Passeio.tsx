import { Link } from 'react-router'
import { Titulo } from '../componentes/Titulo'

// As imagens são tiradas do sistema de verdade: npm run passeio.
const PASSOS = [
  {
    imagem: 'conferencia',
    altura: 800,
    titulo: '1. A mensagem é lida',
    texto: 'De um lado, o que o cliente escreveu. Do outro, os itens que o sistema achou. O que ficou em dúvida vira pergunta.',
  },
  {
    imagem: 'pedido',
    altura: 800,
    titulo: '2. A pessoa aprova',
    texto: 'O pedido usa o preço do sistema, confere o crédito do cliente e reserva o estoque.',
  },
  {
    imagem: 'estoque',
    altura: 1250,
    titulo: '3. O estoque acompanha',
    texto: 'Cada reserva, entrega e ajuste fica anotado. A soma das movimentações é o saldo.',
  },
  {
    imagem: 'painel',
    altura: 800,
    titulo: '4. O painel mostra o dia',
    texto: 'Pedidos por etapa, o que falta repor, vendas e contas vencidas. Cada perfil vê só a parte dele.',
  },
]

export function Passeio() {
  return (
    <>
      <Titulo aba="O sistema em imagens">O sistema em imagens</Titulo>
      <Imagens />
      <p>
        <Link to="/">Voltar e testar de verdade</Link>
      </p>
    </>
  )
}

/** Também aparece no início quando a API não responde. */
export function Imagens() {
  return (
    <ol className="passeio">
      {PASSOS.map(({ imagem, altura, titulo, texto }) => (
        <li key={imagem}>
          <h3>{titulo}</h3>
          <p>{texto}</p>
          <img src={`/imagens/${imagem}.png`} alt={`Tela do sistema: ${texto}`} width={1200} height={altura} loading="lazy" />
        </li>
      ))}
    </ol>
  )
}
