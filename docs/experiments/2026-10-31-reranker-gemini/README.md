# Reranker Gemini: ligado × desligado — 31/10/2026

`scripts/comparar_reranker.py --allow-draft --budgets 30` com `NOMOS_RERANKER_PROVIDER=gemini`, commit `96c3c1d`, árvore limpa. Fila de 150 rascunhos + 18 exploratórias. Índice `gemini-embedding-2@768d` (761 trechos). Reranker `gemini-3.5-flash-lite@prompt-905af90fe066`: nota inteira de 0 a 10 por trecho, em lotes de 32.

`manifest.json`: `results_sha256=cb69be1a…`, `decisions_sha256=9b3a710f…`.

**Status:** exploratório; rascunhos sem revisão humana; corte calibrado na própria calibração. Sem glossário nem regra de aspas.

"Reranker desligado" é a política fusão + lexical, a mesma do runtime com `NOMOS_RERANKER_ENABLED=false`.

## Desenvolvimento (40 positivas, 35 negativas)

| Política | Passagem aprovada | Artigo no top 5 | Negativas liberadas | Abstenções indevidas |
|---|---|---|---|---|
| **reranker desligado** (fusão + lexical) | 16/40 | 37/40 | 7 | 23 |
| reranker só reordena (+ lexical) | 18/40 | 40/40 | 7 | 22 |
| fusão + trecho, temático | 37/40 | 37/40 | 0 | 3 |
| **reranker reordena + trecho, temático** | **39/40** | **40/40** | **0** | **0** |
| trecho, estrito (fusão ou reranker) | 0/40 | — | 0 | 40 |

Calibração: desligado 16/40 com 5 negativas liberadas; reranker + trecho temático 36/40 com 1 negativa. Exploratórias (contaminadas): 9/18 → 17/18.

## Leitura

1. O portão por trecho com o Gemini zera as liberações do desenvolvimento e quase zera as abstenções indevidas. Desligado, 7 negativas passam (5 de legislação ausente, 1 próxima, 1 fora do domínio).
2. O corte estrito não funciona na escala 0–10: uma negativa da calibração (`MVP-113`, "Quanto receberei de férias…") recebe 10 pelo inciso XVII do art. 7º, então o menor corte que a bloqueia fica acima de 10 e nada passa. Só o corte temático (5) é utilizável.
3. Corte temático: perguntas fora do domínio recebem no máximo 5; o corte fica logo acima. A única negativa liberada na calibração é `MVP-113`, que o gerador ainda precisa recusar.
4. Custo: 4,4 s de reranking por pergunta (p50 4,4 s, p95 5,0 s) para 77 trechos em 3 chamadas, contra 5,7–7,4 s do cross-encoder local nas rodadas de 05/10.

## Cuidados

- Comparação com o cross-encoder local não é direta: as rodadas de 05/10 usavam E5, e esta usa `gemini-embedding-2`. O desligado já melhorou por conta do índice (artigo no top 5: 32 → 37/40).
- Notas inteiras empatam muito (várias positivas com 10). Com temperatura 0 a variação entre execuções não foi medida.
- O perfil de runtime vale só para este modelo e este prompt; trocar qualquer um exige recalibrar.

`results.json.gz` fica fora do git.
