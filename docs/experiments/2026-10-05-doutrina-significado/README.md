# Significado do glossário no reranker — 05/10/2026

`scripts/comparar_reranker.py --allow-draft --budgets 30 --glossary-meaning` sobre a fila de 150 rascunhos, commit `534b460`, árvore limpa. Quando a pergunta contém um termo do glossário `2026-10-05-draft-1`, o reranker pontua a pergunta acrescida das âncoras desse termo (redação literal da CF). Coleta, fusão e embeddings usam a pergunta original. As âncoras foram escritas antes das perguntas `MVP-121`–`MVP-150`.

`manifest.json`: `results_sha256=0cc40aa8…`, `decisions_sha256=ccd50e53…`. Comparação contra [2026-10-05-doutrina-glossario](../2026-10-05-doutrina-base/README.md) (glossário sem significado). Corte calibrado inalterado: 0,3206.

## Reranker + trecho, 30 candidatos

| Partição | Passagem aprovada | Falsas liberações | Falsas abstenções |
|---|---|---|---|
| desenvolvimento | 23/40 → 24/40 | 0 → 0 | 15 → 12 |
| calibração | 21/40 → 21/40 | 0 → 0 | 19 → 19 |
| exploratórias (contaminadas) | 10/18 → 12/18 | 0 → 0 | 7 → 4 |

## Perguntas doutrinárias que acionam o glossário

| Pergunta | Partição | Nota sem → com | Resultado com significado |
|---|---|---|---|
| MVP-140 usucapião especial urbana | dev | −1,98 → 3,42 | aprovada com o trecho certo |
| MVP-126 imunidade recíproca | dev | −1,06 → 0,86 | portão abre, mas por outro trecho |
| MVP-127 anterioridade nonagesimal | dev | −1,59 → 2,71 | portão abre, mas por outro trecho |
| MVP-133 inelegibilidade reflexa | dev | −1,61 → −0,14 | ainda abaixo do corte |
| MVP-123 intranscendência da pena | cal | −4,37 → −0,82 | ainda abaixo do corte |
| MVP-134 teto remuneratório | cal | −1,83 → −0,44 | ainda abaixo do corte |
| MVP-135 hora extra | cal | −1,68 → −1,58 | ainda abaixo do corte |

As que já passavam (reserva de plenário, ADO, cláusulas pétreas, anualidade eleitoral) continuam aprovadas. A única negativa que aciona o glossário (`MVP-112`, FGTS) continua bloqueada (−3,64).

## Leitura

O significado sobe a nota do trecho certo em todas as perguntas que acionam o glossário e não libera nenhuma negativa. Reduz três falsas abstenções no desenvolvimento, mas só uma vira passagem aprovada com o trecho exato: em duas, o portão abre por outro trecho do mesmo artigo, o que precisa de conferência jurídica. Quatro continuam logo abaixo do corte. Perguntas cujo termo não está no glossário (inafastabilidade, nemo tenetur, escusa de consciência, estabilidade da gestante) não mudam.

`results.json.gz` fica fora do git.
