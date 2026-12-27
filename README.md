# Tino

Sistema de vendas para distribuidora: clientes, pedidos, estoque, compras e contas a receber, com IA que transforma a mensagem do cliente em rascunho de pedido.

**No ar: [tino-sistema-de-vendas.vercel.app](https://tino-sistema-de-vendas.vercel.app).** Dá para entrar sem cadastro, escolher um perfil e levar a mensagem de um cliente até o pedido entregue. O passo a passo aparece na tela.

![Conferência: a mensagem do cliente de um lado e os itens lidos do outro](frontend/public/imagens/conferencia.png)

Em construção. O visual do site é provisório. Já funciona:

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

- Site: http://localhost:8090 (escolha um perfil para entrar em uma distribuidora inventada, só sua)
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

Depois entre em http://localhost:8090/entrar ou por `POST /api/entrar`.

## Ligar a IA

Sem chave, tudo funciona, e as mensagens de exemplo usam uma leitura gravada. Para ler qualquer texto, crie uma chave grátis em [console.groq.com](https://console.groq.com/keys), ponha em um arquivo `.env` na raiz do projeto e suba de novo:

```
GROQ_API_KEY=sua-chave
```

No site, a leitura fica em **Mensagens**, no botão **Receber mensagem**. Em `/api/docs`, `GET /api/mensagens/exemplos` mostra cinco mensagens prontas e `POST /api/mensagens/exemplos` recebe uma delas. A leitura aparece em `GET /api/mensagens/{id}` alguns segundos depois.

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

O leitor foi melhorado olhando para 28 mensagens. O que vale são as provas: 12 mensagens guardadas, medidas uma vez só, antes de qualquer ajuste olhando para elas.

| | Segunda prova, com IA | Segunda prova, sem IA | Primeira prova, com IA | Primeira prova, sem IA |
|---|---|---|---|---|
| **Erro silencioso** | **0 de 40 itens (0%)** | 4 de 40 (10%) | 4 de 36 (11%) | 7 de 36 (19%) |
| Itens certos, sem perguntar | 28 de 35 (80%) | 25 de 35 (71%) | 27 de 31 (87%) | 22 de 31 (71%) |
| Perguntou quando devia | 5 de 5 | 2 de 5 | 5 de 5 | 2 de 5 |
| Perguntas à toa | 12 em 35 itens | 14 em 35 | 8 em 31 | 14 em 31 |

"Sem IA" é o mesmo caminho com expressões regulares no lugar do modelo.

**A primeira prova reprovou o leitor.** A meta era no máximo 2% de erro silencioso, e deu 11%. O pior caso foi um item cancelado: o cliente pediu uma caixa de pasta, no fim escreveu "pode tirar", e ela continuou no pedido sem nenhum aviso. Hoje, se o cliente volta a falar de um item que já pediu, ou diz "pode tirar" e "cancela tudo", o item vira pergunta.

**A segunda prova é com mensagens novas,** escritas sem ver o código, o prompt nem os erros da primeira, e não teve erro silencioso. O que ela mostra de ruim:

- **Pergunta demais.** Só 80% dos itens saíram certos sem perguntar, e a meta era 90%. "30 cad broxura" e "fita transparente larga", por exemplo, viraram pergunta sem precisar.
- **A amostra é pequena.** Com 40 itens, zero erro ainda permite um valor real de até 9%. Não dá para afirmar que a meta de 2% foi atingida.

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

## Como o site é organizado

| Pasta em `frontend/src` | O que tem |
|---|---|
| `api/` | Chamadas à API, uma por assunto, e os tipos gerados a partir dela |
| `paginas/` | Uma tela por arquivo; as partes de uma tela grande ficam em uma pasta com o nome dela |
| `componentes/` | O que mais de uma tela usa: listas, campos, botões, avisos |
| `testes/` | Testes das telas com uma API de mentira |

As telas não conhecem endereço nem formato da API: pedem para `api/` e mostram o que vem. Carregando, erro e "sem permissão" são de um componente só (`componentes/Consulta.tsx`), então toda tela tem os três. O menu esconde o que o perfil não pode abrir, mas quem decide é sempre a API.

Se a API estiver fora do ar, a página inicial avisa e mostra um passeio com imagens.

## Mexer no site

Com tudo no ar pelo Docker, precisa também de Node 24 ou mais novo:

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
npm run e2e                              # navegador, com tudo no ar e a IA desligada
```

Os testes nunca chamam a IA de verdade. Na API, uma IA falsa devolve o que cada teste manda, inclusive coisa inventada. No navegador, os testes usam as leituras gravadas e se recusam a rodar com a IA ligada. Se houver chave no `.env`, desligue antes com `GROQ_API_KEY= docker compose up -d --wait`.

As imagens do passeio são tiradas do próprio site. Se as telas mudarem, `npm run passeio` tira de novo.

Quando a API mudar, atualize os tipos do site. Precisa do [uv](https://docs.astral.sh/uv/):

```bash
(cd api && uv run python -m app.exportar_openapi)
(cd frontend && npm run tipos)
```
