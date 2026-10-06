# Fixação do glossário no top 5 — 06/10/2026

`scripts/comparar_reranker.py --allow-draft --budgets 30 --glossary-meaning --quote-rule --glossary-approval --glossary-pin`, commit `ff8bb10` (main). **Só a partição de calibração** (75 perguntas) e as 18 exploratórias, a pedido do usuário para encurtar a execução; não há métricas de desenvolvimento.

`manifest.json`: `results_sha256=6c651e00…`, `decisions_sha256=5f90974b…`.

Motivação: no escopo "Todas as fontes", os documentos do caso ocupam as primeiras posições da fusão, e o trecho do glossário (ex.: art. 150 na pergunta sobre imunidade recíproca) ficava em 8º lugar, fora das cinco evidências em que a aprovação pela âncora vale.

Resultado em fusão + trecho, temático: mesmo corte (−2,3839) e mesma calibração da execução sem fixação (33/40 aprovadas, 5 negativas chegando ao gerador). Perfil de runtime: `policy` `2fd10ec8331ff012`. Conferido no caso [`demo/caso-tributos-autarquia`](../../../demo/caso-tributos-autarquia/README.md) nos escopos público e "Todas as fontes".

`results.json.gz` fica fora do git.
