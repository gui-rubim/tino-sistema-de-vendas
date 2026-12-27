# Quanto o leitor de pedidos acerta

## As 28 mensagens de ajuste

O leitor foi melhorado olhando para elas, então o resultado aqui é otimista.

| | gpt-oss-120b, prompt 1bbcd2b9 (no ar) | gpt-oss-120b, prompt 07c78a7b | gpt-oss-20b, prompt 07c78a7b | gpt-oss-20b, prompt 1bbcd2b9 | sem IA |
|---|---|---|---|---|---|
| **Erro silencioso** | **0 de 102 (0%)** | **0 de 102 (0%)** | **1 de 102 (1%)** | **2 de 102 (2%)** | **10 de 102 (10%)** |
| Itens certos | 80 de 89 (90%) | 81 de 89 (91%) | 79 de 89 (89%) | 78 de 89 (88%) | 67 de 89 (75%) |
| Perguntou quando devia | 13 de 13 (100%) | 13 de 13 (100%) | 13 de 13 (100%) | 13 de 13 (100%) | 11 de 13 (85%) |
| Perguntou à toa | 12 de 89 (13%) | 9 de 89 (10%) | 13 de 89 (15%) | 17 de 89 (19%) | 22 de 89 (25%) |
| Pedidos prontos, sem correção | 12 de 19 (63%) | 13 de 19 (68%) | 14 de 19 (74%) | 12 de 19 (63%) | 11 de 19 (58%) |
| Viu que não era pedido | 1 de 2 (50%) | 2 de 2 (100%) | 0 de 2 (0%) | 0 de 2 (0%) | 0 de 2 (0%) |
| Data de entrega certa | 8 de 10 (80%) | 7 de 9 (78%) | 6 de 8 (75%) | 8 de 11 (73%) | 6 de 9 (67%) |
| Tokens por mensagem | 1198 | 1325 | 1230 | 1115 | 0 |
| Tempo por mensagem | 0.9 s | 0.8 s | 0.7 s | 0.8 s | 0.0 s |

## A primeira prova: 12 mensagens

Medida uma vez, em 2026-12-26, antes de qualquer ajuste olhando para ela. É a medida honesta.

| | gpt-oss-120b, prompt 1bbcd2b9 (no ar) | sem IA |
|---|---|---|
| **Erro silencioso** | **4 de 36 (11%)** | **7 de 36 (19%)** |
| Itens certos | 27 de 31 (87%) | 22 de 31 (71%) |
| Perguntou quando devia | 5 de 5 (100%) | 2 de 5 (40%) |
| Perguntou à toa | 8 de 31 (26%) | 14 de 31 (45%) |
| Pedidos prontos, sem correção | 4 de 8 (50%) | 1 de 8 (12%) |
| Viu que não era pedido | 1 de 1 (100%) | 0 de 1 (0%) |
| Data de entrega certa | 3 de 5 (60%) | 3 de 4 (75%) |
| Tokens por mensagem | 1164 | 0 |
| Tempo por mensagem | 1.1 s | 0.0 s |

### Depois das correções

As mesmas mensagens com o leitor de hoje. Ele foi corrigido com o que esta prova mostrou, então este resultado também é otimista.

| | gpt-oss-120b, prompt 1bbcd2b9 (no ar) | sem IA |
|---|---|---|
| **Erro silencioso** | **0 de 36 (0%)** | **5 de 36 (14%)** |
| Itens certos | 28 de 31 (90%) | 23 de 31 (74%) |
| Perguntou quando devia | 5 de 5 (100%) | 2 de 5 (40%) |
| Perguntou à toa | 4 de 31 (13%) | 14 de 31 (45%) |
| Pedidos prontos, sem correção | 6 de 8 (75%) | 2 de 8 (25%) |
| Viu que não era pedido | 1 de 1 (100%) | 0 de 1 (0%) |
| Data de entrega certa | 3 de 5 (60%) | 3 de 4 (75%) |
| Tokens por mensagem | 1164 | 0 |
| Tempo por mensagem | 1.1 s | 0.0 s |

## A segunda prova: 12 mensagens novas

Medida uma vez, em 2026-12-27, antes de qualquer ajuste olhando para ela. É a medida honesta.

| | gpt-oss-120b, prompt 1bbcd2b9 (no ar) | sem IA |
|---|---|---|
| **Erro silencioso** | **0 de 40 (0%)** | **4 de 40 (10%)** |
| Itens certos | 28 de 35 (80%) | 25 de 35 (71%) |
| Perguntou quando devia | 5 de 5 (100%) | 2 de 5 (40%) |
| Perguntou à toa | 12 de 35 (34%) | 14 de 35 (40%) |
| Pedidos prontos, sem correção | 4 de 8 (50%) | 3 de 8 (38%) |
| Viu que não era pedido | 0 de 1 (0%) | 0 de 1 (0%) |
| Data de entrega certa | 4 de 4 (100%) | 3 de 5 (60%) |
| Tokens por mensagem | 1232 | 0 |
| Tempo por mensagem | 0.8 s | 0.0 s |
