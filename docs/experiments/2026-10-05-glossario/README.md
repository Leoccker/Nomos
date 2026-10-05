# Glossário doutrinário, rascunho 1 — 05/10/2026

Mesma execução de [2026-10-05-orcamento](../2026-10-05-orcamento/README.md), com `--glossary --budgets 30`. Código no commit `4c43cec`, árvore limpa; glossário `backend/data/glossary/cf.json` versão `2026-10-05-draft-1` (47 entradas, todas rascunho, sem fonte conferida, peso 1). Corte calibrado idêntico ao da execução sem glossário (0,3206).

`manifest.json`: `results_sha256=7b3d82e0…`, `decisions_sha256=ae126bad…`.

**Status:** exploratório e contaminado nas exploratórias. Os termos "cláusulas pétreas", "anterioridade nonagesimal", "imunidade recíproca" e "ADI" foram incluídos conhecendo as falhas dessas perguntas.

## Cobertura do conjunto

Das 120 perguntas da fila, só uma aciona o glossário (`MVP-112`, negativa, "FGTS"); ela continua abstendo-se. Desenvolvimento e calibração ficaram idênticos em todas as políticas. O conjunto atual não mede o efeito do glossário: faltam perguntas com vocabulário doutrinário escritas sem olhar o glossário.

## Exploratórias (18), sem → com glossário

| Política | Passagem aprovada | Artigo no top 5 | Falsas abstenções |
|---|---|---|---|
| fusão + lexical | 10 → 10 | 12 → 15 | 8 → 8 |
| fusão + trecho | 10 → 11 | 12 → 15 | 7 → 6 |
| reranker + trecho | 10 → 10 | 14 → 14 | 7 → 7 |

Primeira perda com reranker + trecho:

| Pergunta | Sem | Com |
|---|---|---|
| 5 — cláusulas pétreas | `initial` | `top5` |
| 14 — imunidade recíproca | `initial` | `top5` |
| 15 — anterioridade nonagesimal | `initial` | `top5` |
| 12 — ADI contra lei municipal | `reranker_input` | `gate` |

O glossário resolve a coleta: os trechos certos agora entram. Mas o reranker os empurra para fora do top 5, porque o cross-encoder também não liga o termo doutrinário à redação da lei ("cláusulas pétreas" × "Não será objeto de deliberação…"). Com fusão + trecho, que não reordena, o artigo chega ao top 5 e uma pergunta passa a ser aprovada.

Próximo passo indicado: dar ao reranker o significado do termo (consulta expandida com uma definição na linguagem da lei) ou preservar no top 5 os trechos vindos do glossário. Medir separadamente, com perguntas novas.

`results.json.gz` (comprimido) não está no git; o hash do manifesto vale para o JSON descomprimido.
