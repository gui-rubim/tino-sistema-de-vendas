# Tino

Sistema de vendas para distribuidora: clientes, pedidos, estoque, compras e contas a receber, com IA que transforma a mensagem do cliente em rascunho de pedido.

Em construção: por enquanto há só a base, com site, API e banco conversando.

## Rodar

Precisa de Docker.

```bash
docker compose up -d --build --wait
```

- Site: http://localhost:8090
- API: http://localhost:8000/api/docs

Se uma porta estiver ocupada, use outra: `PORTA=8091 PORTA_API=8001 docker compose up -d --build --wait`.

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
