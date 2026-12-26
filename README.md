# Tino

Sistema de vendas para distribuidora: clientes, pedidos, estoque, compras e contas a receber, com IA que transforma a mensagem do cliente em rascunho de pedido.

Em construção. O site ainda é só uma página de teste, e o sistema está sendo feito primeiro pela API. Já funciona:

- várias empresas no mesmo sistema, sem uma ver os dados da outra
- entrada com senha e quatro perfis: vendedor, estoque, financeiro e gerente
- produtos, clientes, preço por cliente e estoque, com caixa e unidade
- pedidos do rascunho à entrega, com limite de crédito, desconto e liberação do gerente
- contas a receber e painel do dia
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

O roteiro faz o caminho completo, do pedido ao pagamento, e mostra cada passo. Ele usa só a API, então também roda contra o site publicado:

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

Quando a API mudar, atualize os tipos do site. Precisa do [uv](https://docs.astral.sh/uv/):

```bash
(cd api && uv run python -m app.exportar_openapi)
(cd frontend && npm run tipos)
```
