# Quanto o leitor de pedidos acerta

## As 28 mensagens de ajuste

O leitor foi melhorado olhando para elas, então o resultado aqui é otimista.

| | gpt-oss-120b, prompt 1bbcd2b9 (no ar) | gpt-oss-120b, prompt 07c78a7b | gpt-oss-20b, prompt 07c78a7b | gpt-oss-20b, prompt 1bbcd2b9 | sem IA |
|---|---|---|---|---|---|
| **Erro silencioso** | **0 de 102 (0%)** | **1 de 102 (1%)** | **2 de 102 (2%)** | **5 de 102 (5%)** | **11 de 102 (11%)** |
| Itens certos | 80 de 89 (90%) | 81 de 89 (91%) | 79 de 89 (89%) | 78 de 89 (88%) | 67 de 89 (75%) |
| Perguntou quando devia | 13 de 13 (100%) | 13 de 13 (100%) | 13 de 13 (100%) | 13 de 13 (100%) | 11 de 13 (85%) |
| Perguntou à toa | 12 de 89 (13%) | 8 de 89 (9%) | 12 de 89 (13%) | 14 de 89 (16%) | 21 de 89 (24%) |
| Pedidos prontos, sem correção | 12 de 19 (63%) | 13 de 19 (68%) | 14 de 19 (74%) | 12 de 19 (63%) | 11 de 19 (58%) |
| Viu que não era pedido | 1 de 2 (50%) | 2 de 2 (100%) | 0 de 2 (0%) | 0 de 2 (0%) | 0 de 2 (0%) |
| Data de entrega certa | 8 de 10 (80%) | 7 de 9 (78%) | 6 de 8 (75%) | 8 de 11 (73%) | 6 de 9 (67%) |
| Tokens por mensagem | 1198 | 1325 | 1230 | 1115 | 0 |
| Tempo por mensagem | 0.9 s | 0.8 s | 0.7 s | 0.8 s | 0.0 s |
