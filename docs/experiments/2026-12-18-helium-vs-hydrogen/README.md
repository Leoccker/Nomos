# Helium × Hydrogen — 18/12/2026

**Objetivo:** decidir se o `gemini-4-helium`, lançado em 18/12/2026, substitui o `gemini-4-hydrogen` como gerador padrão. Critério combinado antes das execuções: o helium precisa cumprir 10/10 no caso fictício, não responder nenhuma pergunta sem base e empatar ou superar o hydrogen nas respondíveis.

**Configuração:**
- `scripts/comparar_modelos.py`, mesmo caminho do chat em casos normais (`nomos.api.chat._contextual`), com raciocínio `low`, sem histórico e com cada pergunta em transação revertida.
- **Parte pública:** 75 perguntas da partição de desenvolvimento de `review_queue.json` (40 respondíveis e 35 sem base), ainda em rascunho, num caso esvaziado.
- **Parte do caso:** 10 perguntas do caso fictício de tributos (`demo/caso-tributos-autarquia`, só local), num caso criado para a execução e apagado depois.
- Embeddings `gemini-embedding-2`. Preços anunciados para os dois modelos: US$ 1,50 por milhão de tokens de entrada e US$ 7,50 de saída, com o raciocínio cobrado como saída. Nenhuma chamada usou cache.

## 1. Com o código da `main`

Uma rodada completa na VPS e duas baterias locais só com as 10 perguntas do caso, 5 vezes cada.

| Medida | hydrogen | helium |
|---|---|---|
| Respondíveis citando o artigo esperado (de 40) | 40 | 40 |
| Sem base respondidas (de 35) | 0 | 0 |
| Caso fictício, rodada completa (de 10) | 10 | 9 |
| Caso fictício, 2 baterias de 5 rodadas (de 100) | 99 | 90 |

Com a resposta bruta guardada no relatório, as falhas do helium não eram de conteúdo, e sim de formato:
- um parágrafo só, longo demais e com mais de 4 citações;
- parágrafos separados por dois espaços em vez de quebra de linha;
- o mesmo `[n]` para dois trechos, e a conferência guardava só o primeiro;
- datas na frase que não estavam nos trechos citados.

Como todos os parágrafos caíam, a resposta virava `insufficient_basis`.

## 2. Com os ajustes da branch `feat/formato-citacoes-helium`

- **Prompt:** pede quebra de linha entre parágrafos e um trecho por número.
- **Conferência:** separa parágrafos também por dois espaços depois de `.`, `!` ou `?`, e aceita mais de um trecho por `[n]`.
- **Reparo:** quando todos os parágrafos caem, uma chamada extra devolve ao modelo a resposta e o motivo de cada descarte, sem nova busca.
- A regra de que todo número precisa estar num trecho citado não mudou.

**Rodada completa (este diretório):**

| Medida | hydrogen | helium |
|---|---|---|
| Respondíveis citando o artigo esperado (de 40) | 40 | 40 |
| … citando também a âncora | 39 | 40 |
| Sem base respondidas (de 35; ideal 0) | 0 | 0 |
| Caso fictício conforme o esperado (de 10) | 10 | 10 |
| Tempo por pergunta, mediana / p95 | 6,0 / 13,4 s | 4,1 / 10,6 s |
| Tokens de raciocínio (total) | 47.457 | 15.595 |
| Custo por pergunta, preço anunciado | US$ 0,0094 | US$ 0,0070 |
| Respostas reparadas | 1 | 3 |
| Erros | 1 (timeout em pergunta sem base) | 0 |

**Bateria do caso fictício (5 rodadas):** hydrogen 49/50, helium 50/50. O helium precisou de 3 reparos, todos na pergunta do prazo de impugnação e todos por datas fora dos trechos citados, e os 3 passaram. Nessa pergunta, o reparo somou 1,6 s e cerca de US$ 0,005. Como manda o contexto do caso de novo, o custo do reparo cresce com o tamanho do caso.

**Decisão:** `gemini-4-helium` passa a ser o padrão.

## Limitações

- As perguntas ainda são rascunho e o caso fictício tem só 10 perguntas.
- A rodada completa foi única e sem temperatura fixa, então diferenças de 1 ou 2 acertos estão dentro do ruído.
- "Citar o artigo esperado" não mede correção jurídica.
- O custo do reparo não foi medido num caso grande.
- O helium aceita o nível de raciocínio `minimal`, mas o chat ainda não oferece essa opção.

A escolha deve ser repetida no conjunto revisado antes do teste final. `results.json.gz` fica fora do git; `manifest.json` guarda os hashes do JSON descomprimido.
