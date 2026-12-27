import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, pedir, type Esquema } from './cliente'
import { useAcao } from './consultas'

export type Mensagem = Esquema<'MensagemVista'>
export type ItemDaMensagem = Esquema<'ItemDaMensagemVisto'>
export type ProdutoDaVenda = Esquema<'ProdutoDaVenda'>
export type Medida = Esquema<'Medida'>

// A leitura leva cerca de 1 segundo quando não há fila.
const OLHAR_DE_NOVO = 1_500

export function useMensagens(filtros: { busca?: string; pagina?: number; por_pagina?: number }) {
  return useQuery({
    queryKey: ['mensagens', filtros],
    queryFn: () => pedir(api.GET('/api/mensagens', { params: { query: filtros } })),
    refetchInterval: (consulta) =>
      consulta.state.data?.itens.some((mensagem) => mensagem.status === 'na_fila') ? OLHAR_DE_NOVO : false,
  })
}

/** Enquanto a IA lê, pergunta de novo sozinho. */
export function useMensagem(id: string) {
  return useQuery({
    queryKey: ['mensagem', id],
    queryFn: () => pedir(api.GET('/api/mensagens/{mensagem_id}', { params: { path: { mensagem_id: id } } })),
    refetchInterval: (consulta) => (consulta.state.data?.leitura.status === 'na_fila' ? OLHAR_DE_NOVO : false),
  })
}

export function useExemplos() {
  return useQuery({
    queryKey: ['exemplos'],
    queryFn: () => pedir(api.GET('/api/mensagens/exemplos')),
    staleTime: Infinity,
  })
}

export function useReceberExemplo(depois: (mensagem: Mensagem) => unknown) {
  return useAcao(
    (exemplo: string, chave) =>
      pedir(
        api.POST('/api/mensagens/exemplos', {
          params: { header: { 'Idempotency-Key': chave } },
          body: { exemplo },
        }),
      ),
    depois,
  )
}

export function useReceberMensagem(depois: (mensagem: Mensagem) => unknown) {
  return useAcao(
    (dados: Esquema<'MensagemNova'>, chave) =>
      pedir(api.POST('/api/mensagens', { params: { header: { 'Idempotency-Key': chave } }, body: dados })),
    depois,
  )
}

/** O nome e a data vão junto só para um arquivo diferente ganhar uma chave nova. */
export interface PdfRecebido {
  cliente_id: string
  nome: string
  modificado: number
  arquivo: File
}

export function useReceberPdf(depois: (mensagem: Mensagem) => unknown) {
  return useAcao(
    ({ cliente_id, arquivo }: PdfRecebido, chave) =>
      pedir(
        api.POST('/api/mensagens/pdf', {
          params: { query: { cliente_id }, header: { 'Idempotency-Key': chave } },
          headers: { 'Content-Type': 'application/pdf' },
          // O tipo gerado diz texto, mas o que vai é o arquivo.
          body: '',
          bodySerializer: () => arquivo,
        }),
      ),
    depois,
  )
}

/** As ações que devolvem a mensagem como ela ficou, para a tela mudar na hora. */
function useAtualizarMensagem() {
  const consultas = useQueryClient()
  return (mensagem: Mensagem) => consultas.setQueryData(['mensagem', mensagem.id], mensagem)
}

export function useLerDeNovo() {
  return useAcao(
    (id: string) => pedir(api.POST('/api/mensagens/{mensagem_id}/ler', { params: { path: { mensagem_id: id } } })),
    useAtualizarMensagem(),
  )
}

export function useResponder(id: string, depois?: () => unknown) {
  const atualizar = useAtualizarMensagem()
  return useAcao(
    (resposta: Esquema<'RespostaDoItem'>) =>
      pedir(
        api.POST('/api/mensagens/{mensagem_id}/respostas', {
          params: { path: { mensagem_id: id } },
          body: { respostas: [resposta] },
        }),
      ),
    (mensagem) => {
      atualizar(mensagem)
      return depois?.()
    },
  )
}

/** O rascunho nasce com a data de entrega que foi lida na mensagem. */
export function useCriarPedidoDaMensagem(depois: (pedido: Esquema<'PedidoVisto'>) => unknown) {
  return useAcao(
    (id: string, chave) =>
      pedir(
        api.POST('/api/mensagens/{mensagem_id}/pedido', {
          params: { path: { mensagem_id: id }, header: { 'Idempotency-Key': chave } },
          body: {},
        }),
      ),
    depois,
  )
}
