import type { ReactNode } from 'react'
import { Route, Routes } from 'react-router'
import type { Permissao } from './api/acesso'
import { Estrutura, Exige, SoLogado } from './componentes/Estrutura'
import { Cliente } from './paginas/Cliente'
import { Clientes } from './paginas/Clientes'
import { ComoFunciona } from './paginas/ComoFunciona'
import { Conferencia } from './paginas/Conferencia'
import { Contas } from './paginas/Contas'
import { EditarPedido, NovoPedido } from './paginas/EditarPedido'
import { Entrar } from './paginas/Entrar'
import { Historico } from './paginas/Historico'
import { Inicio } from './paginas/Inicio'
import { Mensagens } from './paginas/Mensagens'
import { NaoEncontrada } from './paginas/NaoEncontrada'
import { NovaMensagem } from './paginas/NovaMensagem'
import { NovoCliente } from './paginas/NovoCliente'
import { NovoProduto } from './paginas/NovoProduto'
import { Painel } from './paginas/Painel'
import { Passeio } from './paginas/Passeio'
import { Pedido } from './paginas/Pedido'
import { Pedidos } from './paginas/Pedidos'
import { Produto } from './paginas/Produto'
import { Produtos } from './paginas/Produtos'

const so = (permissao: Permissao, tela: ReactNode) => <Exige permissao={permissao}>{tela}</Exige>

export function App() {
  return (
    <Routes>
      <Route element={<Estrutura />}>
        <Route index element={<Inicio />} />
        <Route path="entrar" element={<Entrar />} />
        <Route path="passeio" element={<Passeio />} />
        <Route path="como-funciona" element={<ComoFunciona />} />
        <Route element={<SoLogado />}>
          <Route path="painel" element={<Painel />} />
          <Route path="mensagens" element={so('editar_pedido', <Mensagens />)} />
          <Route path="mensagens/nova" element={so('editar_pedido', <NovaMensagem />)} />
          <Route path="mensagens/:id" element={so('editar_pedido', <Conferencia />)} />
          <Route path="pedidos" element={<Pedidos />} />
          <Route path="pedidos/novo" element={so('editar_pedido', <NovoPedido />)} />
          <Route path="pedidos/:id" element={<Pedido />} />
          <Route path="pedidos/:id/editar" element={so('editar_pedido', <EditarPedido />)} />
          <Route path="clientes" element={so('ver_clientes_e_precos', <Clientes />)} />
          <Route path="clientes/novo" element={so('editar_cadastros', <NovoCliente />)} />
          <Route path="clientes/:id" element={so('ver_clientes_e_precos', <Cliente />)} />
          <Route path="produtos" element={<Produtos />} />
          <Route path="produtos/novo" element={so('editar_cadastros', <NovoProduto />)} />
          <Route path="produtos/:id" element={<Produto />} />
          <Route path="contas" element={so('contas_e_cobranca', <Contas />)} />
          <Route path="historico" element={so('historico_e_usuarios', <Historico />)} />
        </Route>
        <Route path="*" element={<NaoEncontrada />} />
      </Route>
    </Routes>
  )
}
