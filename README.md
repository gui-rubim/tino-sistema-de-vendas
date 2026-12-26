# Tino

Sistema de vendas para distribuidora: clientes, pedidos, estoque, compras e contas a receber, com IA que transforma a mensagem do cliente em rascunho de pedido.

Em construção. O site ainda é só uma página de teste, e o sistema está sendo feito primeiro pela API. Já funciona:

- várias empresas no mesmo sistema, sem uma ver os dados da outra
- entrada com senha e quatro perfis: vendedor, estoque, financeiro e gerente
- produtos, clientes, preço por cliente e estoque, com caixa e unidade
- pedidos do rascunho à entrega, com limite de crédito, desconto e liberação do gerente
- contas a receber e painel do dia
- histórico de quem mudou o quê

## Rodar

Precisa de Docker.

```bash
docker compose up -d --build --wait
```

- Site: http://localhost:8090
- API: http://localhost:8000/api/docs

Se uma porta estiver ocupada, use outra: `PORTA=8091 PORTA_API=8001 docker compose up -d --build --wait`.

## Usar a API

O roteiro faz o caminho completo na API que está no ar e mostra cada passo:

```bash
docker compose exec api python -m app.roteiro
```

Para usar você mesmo, crie uma empresa com o primeiro gerente. A senha é pedida na hora, e `--com-exemplos` já põe 30 produtos, 15 clientes e 90 dias de vendas inventadas:

```bash
docker compose exec api python -m app.criar_empresa \
  --nome "Papelaria Exemplo" --apelido exemplo --gerente Ana --email ana@exemplo.com --com-exemplos
```

Depois abra http://localhost:8000/api/docs, entre por `POST /api/entrar` e chame as outras rotas pela mesma página.

## Como uma empresa não vê a outra

A empresa vem da sessão, nunca do pedido. A cada pedido, a API informa a empresa ao PostgreSQL, e a segurança por linha (RLS) esconde todo o resto, mesmo que uma busca esqueça o filtro. Para isso valer, a API usa um usuário do banco sem poder de passar por cima da regra; só as migrações usam o dono das tabelas.

Os testes percorrem todas as rotas tentando alcançar outra empresa, e rota nova entra neles sozinha.

## Como o estoque e o crédito não erram

O saldo só muda junto com uma movimentação, na mesma transação, e a soma das movimentações tem que dar o saldo.

Aprovar um pedido trava o cliente e os produtos até terminar. Assim, 50 aprovações ao mesmo tempo não vendem mais do que existe nem passam do crédito. As travas seguem sempre a mesma ordem, para dois pedidos não ficarem um esperando o outro. Se mesmo assim o código errar, o banco recusa saldo negativo.

As ações levam uma chave no cabeçalho `Idempotency-Key`. Clicar duas vezes, ou tentar de novo depois de a internet cair, devolve a primeira resposta sem repetir a ação. Na página `/api/docs`, invente uma com 8 letras ou mais.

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
