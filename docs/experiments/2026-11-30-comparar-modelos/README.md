# Comparação de geradores — 30/11/2026

**Objetivo:** escolher o modelo padrão de geração entre `gemini-4-hydrogen`, `gemini-4-argon`, `gemini-3.8-flash` e `gemini-3.5-flash-lite`. Todos rodaram com raciocínio `low`.

**Configuração:**
- `scripts/comparar_modelos.py` chama `nomos.api.chat._contextual`, o mesmo caminho do chat em casos normais. Cada pergunta roda numa transação revertida, sem histórico do chat, e as perguntas são intercaladas entre os modelos.
- **Parte pública:** as 75 perguntas da partição de desenvolvimento de `review_queue.json` (40 respondíveis e 35 sem base), ainda em rascunho, num caso esvaziado (sem documentos, leis ou histórico). O modelo precisa pedir a busca na CF/ADCT.
- **Parte do caso:** as 10 perguntas de `demo/caso-tributos-autarquia/README.md`, sobre os três documentos fictícios, comparadas com o resultado esperado da tabela.
- Embeddings `gemini-embedding-2`, código da branch `experimento/comparar-modelos`, que inclui a conferência de trechos com quebra de linha reescrita.
- Preços do plano pago Standard, lidos em `aistudio.google.com/docs/pricing` em 30/11/2026. O raciocínio é cobrado como saída. Nenhuma chamada usou cache.

**Resultado:**

| Medida | hydrogen | 3.8-flash | argon | 3.5-flash-lite |
|---|---|---|---|---|
| Respondíveis respondidas citando o artigo esperado (de 40) | 39 | 39 | 38 | 31 |
| … citando também a âncora | 37 | 39 | 36 | 29 |
| Sem base respondidas (de 35; ideal 0) | 0 | 0 | 0 | 2 |
| Caso fictício conforme o esperado (de 10) | 10 | 8 | 2 | 3 |
| Tempo por pergunta, mediana / p95 | 7,1 / 19,6 s | 9,2 / 28,7 s | 13,3 / 32,0 s | 4,0 / 9,6 s |
| Custo por pergunta, preço anunciado | US$ 0,010 | US$ 0,0046 (a partir de 01/2027) | US$ 0,015 (a partir de 01/12/2026) | US$ 0,0011 |
| Erros | 0 | 0 | 1 (503) | 0 |

**Leitura dos resultados:**
- **hydrogen:** o único sem erro no caso fictício. Gastou 54 mil tokens de raciocínio mesmo com `low`, o que explica o custo.
- **3.8-flash:** empatou nas perguntas públicas, mas falhou no prazo de 30 dias e na data de publicação da lei.
- **argon e 3.5-flash-lite:** no caso fictício, quase todas as respostas perderam as afirmações na conferência literal. O relatório não guarda a resposta bruta, então a causa não foi confirmada.

**Decisão:** `gemini-4-hydrogen` passa a ser o padrão.

**Limitações:**
- As perguntas são rascunhos e o caso fictício tem só 10 perguntas.
- Houve uma única rodada sem temperatura fixa, então diferenças de 1 ou 2 acertos estão dentro do ruído.
- "Citar o artigo esperado" não mede correção jurídica.

A escolha deve ser repetida no conjunto revisado antes do teste final. `results.json` fica fora do git; `manifest.json` guarda os hashes.
