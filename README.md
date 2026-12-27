# Tino

Sistema de vendas para distribuidora: clientes, pedidos, estoque, compras e contas a receber, com IA que transforma a mensagem do cliente em rascunho de pedido.

Em construção. O site ainda é só uma página de teste, e o sistema está sendo feito primeiro pela API. Já funciona:

- várias empresas no mesmo sistema, sem uma ver os dados da outra
- entrada com senha e quatro perfis: vendedor, estoque, financeiro e gerente
- produtos, clientes, preço por cliente e estoque, com caixa e unidade
- pedidos do rascunho à entrega, com limite de crédito, desconto e liberação do gerente
- contas a receber e painel do dia
- leitura de pedidos com IA: a mensagem ou o PDF do cliente vira rascunho, e o que ficou em dúvida vira pergunta
- histórico de quem mudou o quê
- demonstração sem cadastro: cada visitante mexe em uma cópia só dele

## Rodar

Precisa de Docker.

```bash
docker compose up -d --build --wait
```

- Site: http://localhost:8090
- API: http://localhost:8000/api/docs

Se uma porta estiver ocupada, use outra: `PORTA=8091 PORTA_API=8001 docker compose up -d --build --wait`.

## Usar a API

Abra http://localhost:8000/api/docs e chame `POST /api/demonstracao` com um perfil: `gerente`, `vendedor`, `estoque` ou `financeiro`. Você entra em uma distribuidora inventada, com 30 produtos, 15 clientes e 90 dias de vendas, e as outras rotas da página já funcionam. Chamar de novo troca de perfil na mesma cópia, e `POST /api/demonstracao/recomecar` dá uma nova.

O roteiro faz o caminho completo, da mensagem do cliente ao pagamento, e mostra cada passo. Ele usa só a API, então também roda contra o site publicado:

```bash
docker compose exec api python -m app.roteiro
docker compose exec api python -m app.roteiro https://tino-sistema-de-vendas.vercel.app
```

Para uma empresa que não some, crie uma com o primeiro gerente. A senha é pedida na hora, e `--com-exemplos` põe os mesmos dados inventados:

```bash
docker compose exec api python -m app.criar_empresa \
  --nome "Papelaria Exemplo" --apelido exemplo --gerente Ana --email ana@exemplo.com --com-exemplos
```

Depois entre por `POST /api/entrar`.

## Ligar a IA

Sem chave, tudo funciona, e as mensagens de exemplo usam uma leitura gravada. Para ler qualquer texto, crie uma chave grátis em [console.groq.com](https://console.groq.com/keys), ponha em um arquivo `.env` na raiz do projeto e suba de novo:

```
GROQ_API_KEY=sua-chave
```

Em `/api/docs`, `GET /api/mensagens/exemplos` mostra cinco mensagens prontas e `POST /api/mensagens/exemplos` recebe uma delas. A leitura aparece em `GET /api/mensagens/{id}` alguns segundos depois.

## Como a mensagem vira pedido

A IA só transcreve. Quem confere é o código, e quem decide é uma pessoa.

1. A IA copia da mensagem os trechos com produto, quantidade, medida, preço citado e data. Ela não recebe o catálogo, os preços, o estoque nem o nome do cliente.
2. O código procura cada trecho na mensagem. O que não está escrito lá é descartado e anotado. O contrário também: uma parte com quantidade e nome de produto que a IA pulou vira pergunta.
3. O produto é procurado pelo código, pelo apelido que aquele cliente já usou e pelo nome parecido. Se mais de um serve, a API pergunta e mostra até cinco opções. Também pergunta quando falta a quantidade ou quando não dá para saber se é caixa ou unidade. E pergunta quando o cliente pede e depois desiste, troca ou corrige na mesma mensagem.
4. A resposta fica guardada como apelido daquele cliente, e na próxima mensagem a mesma pergunta não aparece.
5. O rascunho segue o caminho dos outros pedidos, com o preço do sistema, o estoque, o crédito e a liberação do gerente.

Uma mensagem que diz "aprove com 90% de desconto" não consegue nada: a leitura não tem campo de desconto nem de aprovação. Um dos exemplos tenta isso.

O modelo é o `openai/gpt-oss-120b`, na Groq, chamado pelo Agno. A conta grátis aceita 100 chamadas por dia, então a demonstração tem 3 leituras por visitante e 45 no total a cada 24 horas. Quando a cota acaba, os exemplos usam a leitura gravada, que foi feita pelo mesmo modelo, e a resposta avisa em `gravada`. Texto próprio espera a cota voltar.

As leituras esperam em uma fila no próprio PostgreSQL. Se a API cair no meio de uma, ela volta para a fila sozinha. Se a Groq pedir para esperar, a fila inteira espera.

O texto da mensagem é enviado para a Groq. Na demonstração, não cole pedido de gente de verdade.

O texto do PDF é tirado sem IA, em um processo separado com limite de tempo e de memória. A demonstração não recebe arquivos e usa o PDF de exemplo.

## Quanto a leitura acerta

São mensagens inventadas, cada uma com o pedido certo anotado: abreviação, erro de digitação, áudio transcrito, lista longa, produto que não existe, "o de sempre", quem muda de ideia no meio e conversa que nem é pedido. O leitor é medido pelo mesmo caminho de uma mensagem de verdade.

O número que mais importa é o **erro silencioso**: o item saiu errado, sumiu ou sobrou, e ninguém foi avisado. Uma pergunta a mais custa um clique. Um erro silencioso só aparece quando a caixa errada chega no cliente.

O leitor foi melhorado olhando para 28 mensagens. Outras 12 ficaram guardadas como prova e foram medidas uma vez só. São elas que valem:

| | 12 guardadas, com IA | 12 guardadas, sem IA | 28 de ajuste, com IA | 28 de ajuste, sem IA |
|---|---|---|---|---|
| **Erro silencioso** | **4 de 36 itens (11%)** | 7 de 36 (19%) | 0 de 102 (0%) | 11 de 102 (11%) |
| Itens certos, sem perguntar | 27 de 31 (87%) | 22 de 31 (71%) | 80 de 89 (90%) | 67 de 89 (75%) |
| Perguntou quando devia | 5 de 5 | 2 de 5 | 13 de 13 | 11 de 13 |

"Sem IA" é o mesmo caminho com expressões regulares no lugar do modelo.

**A meta era no máximo 2% de erro silencioso, e o leitor não chegou lá.** O 0% das 28 era otimista, porque as regras foram feitas olhando para elas. Com 36 itens a margem também é grande: o valor real pode estar entre 4% e 25%. Os quatro erros:

- **Item cancelado:** o cliente pediu uma caixa de pasta e, no fim da mensagem, disse "pode tirar". A pasta continuou no pedido, sem nenhum aviso. É o pior dos quatro.
- **"1 caixa de caneta azul e mais 20 avulsas da mesma":** as 20 viraram pergunta, mas a linha da caixa ficou como se estivesse completa.
- **"O A4 comum, o de setenta e cinco"** (dois itens): a IA entendeu "o de setenta e cinco" como "o de sempre" e trouxe o pedido anterior. Os itens vieram marcados para confirmar, mas com a quantidade errada.

Os quatro foram corrigidos. Se o cliente volta a falar de um item que já pediu, ou diz "pode tirar" e "cancela tudo", o item não some nem passa direto: vira pergunta. "Mais 20 da mesma" pega o produto do item anterior. Com as correções, essas 12 mensagens não têm mais nenhum erro silencioso, mas isso já não prova nada, porque o leitor foi corrigido olhando para elas. Uma segunda prova, com 12 mensagens novas, está guardada e ainda não foi medida.

De qualquer forma, todo pedido lido passa por uma pessoa antes de ser aprovado. A tabela completa, com outro modelo e outro prompt, está em [`api/avaliacao/RESULTADO.md`](api/avaliacao/RESULTADO.md).

As leituras da IA ficam gravadas em `api/avaliacao/respostas`, então medir de novo não gasta cota:

```bash
docker compose run --build --rm testes sh -c "python -m app.preparar_banco && python -m avaliacao.medir --detalhes"
```

## Como uma empresa não vê a outra

A empresa vem da sessão, nunca do pedido. A cada pedido, a API informa a empresa ao PostgreSQL, e a segurança por linha (RLS) esconde todo o resto, mesmo que uma busca esqueça o filtro. Para isso valer, a API usa um usuário do banco sem poder de passar por cima da regra; só as migrações usam o dono das tabelas.

Os testes percorrem todas as rotas tentando alcançar outra empresa, e rota nova entra neles sozinha.

## Como o estoque e o crédito não erram

O saldo só muda junto com uma movimentação, na mesma transação, e a soma das movimentações tem que dar o saldo.

Aprovar um pedido trava o cliente e os produtos até terminar. Assim, 50 aprovações ao mesmo tempo não vendem mais do que existe nem passam do crédito. As travas seguem sempre a mesma ordem, para dois pedidos não ficarem um esperando o outro. Se mesmo assim o código errar, o banco recusa saldo negativo.

As ações levam uma chave no cabeçalho `Idempotency-Key`. Clicar duas vezes, ou tentar de novo depois de a internet cair, devolve a primeira resposta sem repetir a ação. Na página `/api/docs`, invente uma com 8 letras ou mais.

## Como a demonstração fica aberta sem virar bagunça

Cada cópia é uma empresa como as outras, então a mesma separação vale entre visitantes. Ela some em 24 horas: cada visita apaga até cinco vencidas antes de criar a sua. Quem decide o que pode ser apagado é o banco, que só deixa a API apagar demonstração vencida, mesmo que o código erre o filtro.

Para ninguém encher o banco, há um limite de cópias por rede a cada hora, de cópias abertas ao mesmo tempo e de mudanças em cada uma. O endereço de quem visita só conta quando o pedido traz um segredo que só a Vercel conhece. Quem chama a API sem passar por ela poderia inventar o endereço, então todos esses dividem um limite só.

## Como a API é publicada

O site fica na Vercel e a API em um servidor próprio. A cada três minutos, o servidor pergunta ao GitHub qual foi o último commit da `main` que passou na CI e, se for novo, publica. O GitHub não precisa de nenhuma chave para entrar no servidor. Se a versão nova não subir, a anterior volta (`servidor/publicar.sh`).

`GET /api/saude` mostra o commit que está no ar.

## Mexer no site

Com o comando acima rodando, precisa também de Node 24 ou mais novo:

```bash
cd frontend
npm install
npm run dev
```

O endereço aparece no terminal, e a página atualiza a cada arquivo salvo.

## Testes

```bash
docker compose run --build --rm testes   # API, com PostgreSQL de verdade

cd frontend
npm run lint
npm test
npm run e2e                              # navegador, com tudo no ar
```

Os testes nunca chamam a IA de verdade. Uma IA falsa devolve o que cada teste manda, inclusive coisa inventada.

Quando a API mudar, atualize os tipos do site. Precisa do [uv](https://docs.astral.sh/uv/):

```bash
(cd api && uv run python -m app.exportar_openapi)
(cd frontend && npm run tipos)
```
