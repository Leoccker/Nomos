# Perfis de runtime da etapa 7 — 05/10/2026

Branch `melhoria/integracao-politica-chat`, commit `40b0c9e`, árvore limpa. `scripts/comparar_reranker.py --allow-draft --budgets 30 --glossary-meaning --quote-rule` sobre a fila de 150 rascunhos. Mesma configuração de [2026-10-05-portao-permissivo](../2026-10-05-portao-permissivo/README.md), agora emitindo `runtime_profile` por política.

`manifest.json`: `results_sha256=95974768…`, `decisions_sha256=8910b85d…`.

As decisões e os cortes são idênticos aos da execução anterior em todas as políticas e partições: a vinculação dos perfis à política não mudou nenhuma decisão.

## Perfis emitidos (`calibrations.<política>.runtime_profile`)

| Política | Corte | `policy` |
|---|---|---|
| reranker + trecho, estrito | 0,3206 | `552b7114bc9e045d` |
| reranker + trecho, temático | −0,9341 | `552b7114bc9e045d` |
| fusão + trecho, estrito | −0,0053 | `dae73d68346f77c0` |
| fusão + trecho, temático | −2,3839 | `dae73d68346f77c0` |

O valor de `policy` depende de ordenação, orçamento, menu, fusão, glossário (versão e hash) e regra de aspas. Ele não depende do corte nem dos escopos.

## Verificação de integração

`retrieve` real no escopo público (sem escrita no banco), com banco, embeddings e reranker locais e o ambiente da política fusão + trecho + temático (`NOMOS_RERANKER_ENABLED=true`, `NOMOS_RERANKER_PASSAGE_GATE=true`, `NOMOS_RERANKER_REORDER=false`, `NOMOS_RERANKER_SCOPES=public`, `NOMOS_GLOSSARY_ENABLED=true`, `NOMOS_GLOSSARY_MEANING=true`, `NOMOS_QUOTE_RULE=true` e o perfil acima):

- O `gate_policy` calculado do ambiente é igual ao do perfil (`dae73d68346f77c0`).
- O tempo de `retrieve` completo ficou entre 1,0 e 2,5 s por pergunta (embedding, SQL e pontuação das cinco evidências). Na política com reordenação, só o reranking levava de 6 a 7 s.
- Cinco perguntas:

| Pergunta | Resultado |
|---|---|
| cláusulas pétreas | suficiente, 12 trechos aprovados |
| expressão “livre iniciativa” | suficiente, 2 trechos (regra de aspas) |
| usucapião especial urbana | suficiente, 14 trechos |
| aviso prévio proporcional da CLT | suficiente, 1 trecho (art. 7º); o gerador decide |
| cotação do dólar | abstenção |

- Com o escopo público fora de `NOMOS_RERANKER_SCOPES`, a mesma pergunta usou o portão padrão (`lexical-semantic`).

Nenhuma alteração foi feita no `.env`; a ativação continua sendo decisão do usuário. `results.json.gz` fica fora do git.
