# Perguntas doutrinárias: sem glossário, com glossário e com fixação — 05/10/2026

Três execuções de `scripts/comparar_reranker.py --allow-draft --budgets 30` sobre a fila de 150 rascunhos (inclui `MVP-121`–`MVP-150`, geradas por IA externa sem contexto). Código no commit `fe147d8`, árvore limpa. Glossário `2026-10-05-draft-1`, peso 1.

| Execução | Diretório | `results_sha256` | `decisions_sha256` |
|---|---|---|---|
| sem glossário | `2026-10-05-doutrina-base` | `a5a5c884…` | `ed732ef6…` |
| `--glossary` | `2026-10-05-doutrina-glossario` | `cf18814b…` | `ea83809a…` |
| `--glossary-pin` | `2026-10-05-doutrina-pin` | `2d33efac…` | `bcc6274b…` |

**Status:** exploratório; rascunhos sem revisão humana; corte calibrado na própria calibração (0,3206 nas três).

## Desenvolvimento (40 positivas, 35 negativas)

| Política | Passagem aprovada | Artigo no top 5 | Falsas liberações | Falsas abstenções |
|---|---|---|---|---|
| fusão + lexical | 16/40 | 32 | 7 | 22 |
| fusão + trecho | 20/40 | 32 | 0 | 18 |
| reranker + trecho | 23/40 | 38 | 0 | 15 |

As três execuções deram números idênticos no desenvolvimento. Na calibração, só fusão + lexical muda (uma falsa abstenção a mais com glossário).

## As 30 perguntas doutrinárias (reranker + trecho)

- Positivas: 10/20 aprovadas, com o artigo certo no top 5 em 20/20, nas três execuções.
- Negativas: 0/10 liberadas.
- Das 10 positivas que falham, 9 param no **portão** e 1 no top 5. As notas do reranker para o trecho certo ficam entre −4,4 e −0,6, abaixo do corte 0,32. Sete delas acionam o glossário, mas o trecho já estava na coleta.

## Conclusão

Nestas perguntas a busca já encontra o artigo: elas trazem palavras da própria redação ("opiniões, palavras e votos", "noventa dias"). O glossário e a fixação não mudam nada porque não há perda na coleta. A perda está no portão: o cross-encoder não reconhece o trecho como relevante para a pergunta formulada em vocabulário doutrinário.

Próximos candidatos, um fator por rodada: pergunta expandida com o significado do termo antes do reranker, ou portão da busca mais permissivo com decisão final do gerador. As quatro perdas na coleta das exploratórias continuam sendo o único caso em que o glossário ajuda.

Tempo médio de reranking: 5,7–5,8 s por pergunta. `results.json.gz` de cada execução fica fora do git.
