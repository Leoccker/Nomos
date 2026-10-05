# Orçamento do reranker 10/20/30 — 05/10/2026

Execução de `scripts/comparar_reranker.py --allow-draft` sobre `backend/data/eval/review_queue.json` (120 rascunhos) e as 18 perguntas exploratórias, em transação somente-leitura.
Código no commit `1521d29`, árvore limpa (o contêiner não tem `git`, por isso `git_commit` é `null` no JSON).
E5 e reranker `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@1427fd65…`; 8 CPUs x86_64; reranker com limite de 4 CPUs.

`manifest.json`: `results_sha256=aba1c7b9…`, `decisions_sha256=38c7f440…`.

**Status:** exploratório. Todos os exemplos são rascunhos sem revisão humana; o corte é calibrado na própria calibração. Não é resultado independente.

## Desenvolvimento (30 positivos, 30 negativos)

| Política | Passagem aprovada | Falsas liberações | Falsas abstenções | Artigo no top 5 |
|---|---|---|---|---|
| fusão + lexical (padrão atual) | 13/30 | 7/30 | 15 | 23/30 |
| fusão + trecho | 15/30 | 0/30 | 13 | 23/30 |
| reranker + lexical, 30 | 14/30 | 6/30 | 16 | 28/30 |
| reranker + trecho, 10 | 17/30 | 0/30 | 11 | 27/30 |
| reranker + trecho, 20 | 17/30 | 0/30 | 11 | 27/30 |
| reranker + trecho, 30 | 18/30 | 0/30 | 10 | 28/30 |

O orçamento não altera as variantes por fusão (o top 5 já está nos 10 primeiros). Entre 10 e 30 com reranker + trecho, a diferença no desenvolvimento é um exemplo (`MVP-027`, aprovado só com 30). Na calibração as três dão 16/30 sem falsas liberações.

## Custo do reranking

Medido só com 30 candidatos: média 7,43 s, p50 7,36 s, p95 9,77 s por pergunta (76,4 trechos em média).
Para 10 e 20, **estimativa** proporcional aos trechos pontuados (26,1 e 51,4): cerca de 2,5 s (−66%) e 5,0 s (−33%). Não houve medição separada por orçamento, nem concorrência ou partida a frio.

## Perdas nas 18 exploratórias (reranker + trecho, 30)

10/18 com passagem aprovada. As oito falhas:

| Pergunta | Primeira perda |
|---|---|
| 4 — direito adquirido × emenda (CF 5) | `initial`: trecho com a âncora não entra na coleta |
| 5 — cláusulas pétreas (CF 60) | `initial` |
| 14 — imunidade recíproca (CF 150) | `initial` |
| 15 — anterioridade nonagesimal (CF 150) | `initial` |
| 12 — ADI contra lei municipal (CF 102) | `reranker_input`: fora dos 30 primeiros da fusão |
| 6 — quórum de emenda (CF 60) | `gate` |
| 16 — efeito de confisco (CF 150) | `gate` |
| 17 — gestante (ADCT 10) | `gate` |

Nenhuma falha é causada por orçamento abaixo de 30: metade está na coleta inicial e três no portão. Pela regra do plano, a próxima mudança seria um experimento separado de coleta, não de orçamento.

`results.json.gz` (comprimido, fora do git) contém linhas, trilhas, menus e scores completos; o hash do manifesto vale para o JSON descomprimido.
