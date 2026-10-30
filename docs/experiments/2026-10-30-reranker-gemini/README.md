# Reranker Gemini ligado e desligado — 30/10/2026

Execução de `scripts/comparar_reranker.py --allow-draft --budgets 30` sobre `backend/data/eval/review_queue.json` (150 rascunhos) e as 18 perguntas exploratórias, em transação somente-leitura.
Código no commit `96c3c1d` (branch `claude/epic-knuth-57airu`), árvore limpa. Embeddings `gemini-embedding-2@768d`; reranker `gemini-3.5-flash-lite@prompt-905af90fe066` (`NOMOS_RERANKER_PROVIDER=gemini`, notas inteiras de 0 a 10, 30 trechos por pergunta).
Postgres pelo `docker compose up -d db`; migração, importação, indexação e comparador rodaram num venv no host com `NOMOS_HOSTED_EGRESS_APPROVED=true`.

`manifest.json`: `results_sha256=a39a30dd…`, `decisions_sha256=648fffa5…`.

**Status:** exploratório. Rascunhos sem revisão humana; o corte é calibrado na própria calibração.

## Desenvolvimento (40 positivas, 35 negativas)

| Política | Passagem aprovada | Artigo no top 5 | Falsas liberações | Falsas abstenções |
|---|---|---|---|---|
| fusão + lexical (reranker desligado) | 17/40 | 37 | 7 | 22 |
| fusão + trecho estrito | 0/40 | 37 | 0 | 40 |
| fusão + trecho temático | 37/40 | 37 | 0 | 3 |
| reranker + lexical | 15/40 | 39 | 3 | 25 |
| reranker + trecho estrito | 0/40 | 39 | 0 | 40 |
| reranker + trecho temático | **39/40** | 39 | 0 | 0 |

Na calibração (40/35), as mesmas políticas dão 15, 0, 36, 15, 0 e 38 aprovadas, com 4, 0, 1, 3, 0 e 2 falsas liberações.
Nas 18 exploratórias: fusão + lexical 9/18, fusão + temático 15/18, reranker + lexical 10/18, reranker + temático 17/18.

### Por que o portão estrito zera

As notas do Gemini são inteiras. Duas negativas da calibração recebem nota 10 (`MVP-113`, férias no contrato de trabalho; `MVP-118`, autoridade que assinou uma portaria), então o corte estrito fica acima de 10 e nada passa.
O corte temático fica logo acima de 5 (nota máxima das fora do domínio), ou seja, **exige nota 10**. Todas as positivas da calibração com reranker têm nota 10. As duas negativas com nota 10 passam o portão e dependem da abstenção do gerador.

## Comparação com o cross-encoder local

Números antigos de `2026-10-05-doutrina-base` (mesma fila de 150, desenvolvimento) e `2026-10-05-orcamento` (fila antiga de 120; aqui só as exploratórias e o tempo). Os antigos usavam embeddings E5 e só tinham o portão estrito, então a linha de base também mudou.

| Desenvolvimento | Cross-encoder (05/10) | Gemini (30/10) |
|---|---|---|
| fusão + lexical | 16/40, 7 falsas liberações, artigo 32 | 17/40, 7 falsas liberações, artigo 37 |
| fusão + trecho | 20/40, 0 (estrito) | 37/40, 0 (temático) |
| reranker + trecho | 23/40, 0 (estrito) | 39/40, 0 (temático) |
| reranker: artigo no top 5 | 38/40 | 39/40 |
| 30 doutrinárias, positivas aprovadas | 10/20 | 20/20 |
| 30 doutrinárias, negativas liberadas | 0/10 | 0/10 |
| exploratórias, reranker + trecho | 10/18 | 17/18 |
| tempo de reranking por pergunta | 5,7–7,4 s (76 trechos) | 4,8 s, p95 5,5 s (30 candidatos) |

O ganho está no portão, não na ordenação: o artigo no top 5 com reranker quase não muda (38 → 39), mas a aprovação do trecho certo sobe de 23 para 39. As nove doutrinárias que o cross-encoder barrava no portão agora recebem nota 10. Parte do ganho da fusão + lexical no artigo (32 → 37) vem da troca E5 → `gemini-embedding-2`, não do reranker.

## Perdas restantes (reranker + temático)

| Exemplo | Primeira perda |
|---|---|
| `MVP-040` — proteção ao meio ambiente (desenvolvimento) | `top5`: nota 10, mas a âncora não está no top 5 |
| `MVP-046`, `MVP-060` — manifestação do pensamento (calibração) | `gate`: nota 10, opção com a âncora não aprovada |
| exploratória 4 — direito adquirido × emenda | `gate`: nota 5 |
| `MVP-113`, `MVP-118` (negativas próximas, calibração) | liberadas com nota 10 |

## Limitações

- Corte calibrado na própria calibração, com notas de 3 valores na prática (0, 5, 10). O perfil vale só para este prompt (`prompt-905af90fe066`).
- Cada pergunta envia a pergunta e 30 trechos públicos da CF/ADCT ao Google e gasta cota; o modelo hospedado pode mudar sem aviso. Temperatura 0 não garante notas idênticas entre execuções.
- Não mede a resposta do gerador nem a correção jurídica.

`results.json.gz` (comprimido, fora do git) contém linhas, trilhas, menus e scores completos; o hash do manifesto vale para o JSON descomprimido.
