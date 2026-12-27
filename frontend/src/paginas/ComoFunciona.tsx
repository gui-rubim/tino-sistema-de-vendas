import { Tabela } from '../componentes/Lista'
import { Titulo } from '../componentes/Titulo'

const REPOSITORIO = 'https://github.com/gui-rubim/tino-sistema-de-vendas'

// Da segunda prova, que já foi medida e não muda: api/avaliacao/provas/prova-2.md.
const RESULTADO = [
  ['Erro silencioso', '0 de 40 (0%)', '4 de 40 (10%)'],
  ['Itens certos, sem perguntar', '28 de 35 (80%)', '25 de 35 (71%)'],
  ['Perguntou quando devia', '5 de 5', '2 de 5'],
  ['Perguntas à toa', '12 em 35 itens', '14 em 35 itens'],
]

export function ComoFunciona() {
  return (
    <>
      <Titulo aba="Como funciona">Como funciona</Titulo>
      <section>
        <h2>Da mensagem ao pedido</h2>
        <ol>
          <li>A IA copia da mensagem os trechos com produto, quantidade, medida, preço e data. É só isso que ela faz.</li>
          <li>O código procura cada trecho na mensagem. O que não está escrito lá é descartado.</li>
          <li>O código acha o produto pelo código, pelo jeito que aquele cliente já chamou ou pelo nome parecido.</li>
          <li>Se mais de um produto serve, ou falta a quantidade, o sistema pergunta em vez de chutar.</li>
          <li>Uma pessoa responde, cria o pedido e aprova. O preço é sempre o do sistema.</li>
        </ol>
        <p>
          A IA não recebe o catálogo, os preços nem o nome do cliente, e não consegue aprovar nem dar desconto. Um dos
          exemplos da demonstração tenta isso.
        </p>
      </section>
      <section>
        <h2>Quanto a leitura acerta</h2>
        <p>
          Medido uma vez, em 12 mensagens inventadas que ficaram guardadas durante o desenvolvimento. Erro silencioso é
          quando o item sai errado e ninguém é avisado.
        </p>
        <Tabela titulo="Resultado da avaliação" colunas={['', 'Com IA', 'Sem IA']}>
          {RESULTADO.map(([nome, comIa, semIa]) => (
            <tr key={nome}>
              <th scope="row">{nome}</th>
              <td>{comIa}</td>
              <td>{semIa}</td>
            </tr>
          ))}
        </Tabela>
        <ul>
          <li>
            A amostra é pequena: com 40 itens, zero erro ainda permite um valor real de até 9%. Por isso todo pedido
            passa por uma pessoa.
          </li>
          <li>O sistema pergunta demais. A meta era 90% de itens certos sem perguntar, e deu 80%.</li>
          <li>
            Uma prova anterior, com outras 12 mensagens, deu 11% de erro silencioso. O leitor foi corrigido depois
            dela.
          </li>
        </ul>
      </section>
      <section>
        <h2>Limites</h2>
        <ul>
          <li>A conta da IA é grátis: são 45 leituras por dia no total e 3 por visitante.</li>
          <li>Quando a cota acaba, os exemplos usam uma leitura gravada, com aviso. O resto continua funcionando.</li>
          <li>O leitor só entende texto. Foto, áudio e PDF escaneado não funcionam.</li>
          <li>Não há nota fiscal, boleto, pagamento nem envio de mensagem de verdade.</li>
          <li>A API roda em um servidor de casa. Se ele cair, esta parte do site continua abrindo.</li>
        </ul>
      </section>
      <section>
        <h2>O que protege os dados</h2>
        <ul>
          <li>Cada visitante tem uma empresa só dele, e o próprio banco esconde os dados das outras.</li>
          <li>Dois pedidos ao mesmo tempo não vendem a mesma unidade nem passam juntos do limite de crédito.</li>
          <li>Clicar duas vezes não repete a ação.</li>
          <li>Tudo o que muda fica no histórico, que ninguém consegue editar.</li>
        </ul>
      </section>
      <p>
        <a href={REPOSITORIO}>Ver o código no GitHub</a>
      </p>
    </>
  )
}
