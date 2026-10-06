# Regra de expressão citada e portão temático — 05/10/2026

Branch `experimento/portao-permissivo`, commit `94cf625`, árvore limpa. `scripts/comparar_reranker.py --allow-draft --budgets 30 --glossary-meaning --quote-rule` sobre a fila de 150 rascunhos e as 18 exploratórias. Referência: [2026-10-05-doutrina-significado](../2026-10-05-doutrina-significado/README.md) (mesma configuração, sem a regra de aspas).

`manifest.json`: `results_sha256=8a5c2c62…`, `decisions_sha256=d6295f56…`.

**Status:** exploratório; rascunhos sem revisão humana.

## O que mudou

- **Regra de expressão citada** (`quote_rule`): se a pergunta traz uma expressão entre aspas e uma opção literal a contém (sem acento/caixa, palavra inteira), o candidato vai para o top 5 e a opção é aprovada pelo portão, qualquer que seja a nota do reranker. Mesmo espírito da regra de "art. X" já existente. Sem parâmetro.
- **Portão temático** (`-topical`): segundo corte, calibrado para barrar apenas as perguntas `out_of_domain` da calibração (o menor corte que bloqueia todas). Perguntas próximas do corpus passam para o gerador, cuja resposta vazia (`no_supported_claims`) é a segunda barreira. O corte usa só as negativas fora do domínio da calibração; as positivas da calibração não influenciam a escolha.

Cortes: estrito 0,3206 (reranker) e temático −0,9341 (reranker) / −2,3839 (fusão).

## Desenvolvimento (40 positivas, 35 negativas)

| Política | Passagem aprovada | Chega ao gerador sem base | Abstenções indevidas |
|---|---|---|---|
| referência (significado, estrito) | 24/40 | 0 | 12 |
| reranker + trecho, estrito, + aspas | 31/40 | 0 | 5 |
| reranker + trecho, **temático**, + aspas | 35/40 | 2 (legislação ausente) | 1 |
| fusão + trecho, estrito, + aspas | 31/40 | 0 | 7 |
| fusão + trecho, **temático**, + aspas | 37/40 | 4 (3 legislação ausente, 1 próxima) | 2 |

## Calibração (40 positivas, 35 negativas)

| Política | Passagem aprovada | Chega ao gerador sem base | Abstenções indevidas |
|---|---|---|---|
| referência | 21/40 | 0 | 19 |
| reranker, estrito, + aspas | 24/40 | 0 | 16 |
| reranker, temático, + aspas | 26/40 | 3 | 12 |
| fusão, temático, + aspas | 33/40 | 4 | 4 |

Exploratórias: 12/18 → 14/18 nas duas variantes temáticas, sem liberação.

## Leitura

1. A regra de aspas é ganho sem custo: +7 aprovadas no desenvolvimento e +3 na calibração, sem nenhuma liberação. Ela corrige as perguntas "Em que dispositivo aparece a expressão …?", em que o reranker dava nota baixa ou tirava o trecho do top 5.
2. O portão temático reduz as abstenções indevidas no desenvolvimento de 5 para 1–2. Em troca, de 2 a 4 negativas por partição chegam ao gerador, nenhuma fora do domínio. São perguntas sobre temas que a CF menciona, mas não resolve: aviso prévio proporcional (CLT), usucapião extraordinária (CC), recurso ordinário (CLT), prazo de julgamento de habeas corpus. O resultado final depende de o gerador se abster ou responder só a parte constitucional. Isso ainda não foi medido; o script `scripts/avaliar_geracao.py` faz essa medição.
3. Fusão + trecho + temático tem o maior número de aprovadas e é a variante mais barata: o reranker só pontua as opções do top 5 da fusão (13,3 em média, contra 76,8 no top 30). Por proporção, isso dá cerca de 1/6 do custo de reranking. É uma estimativa, não uma medição.
4. As falhas restantes no reranker temático se concentram em três temas repetidos por modelos de pergunta (férias, anistia, revisão constitucional) e em termos fora do glossário (inafastabilidade, nemo tenetur).

## Cuidados

- O corte temático depende dos rótulos `out_of_domain`, que ainda são rascunhos. Há pelo menos um rótulo errado: `MVP-023` (prazo de contestação do CPC) está como fora do domínio, mas é legislação ausente. Aqui ele não define o corte, mas a revisão dos rótulos é necessária antes de qualquer promoção.
- O tempo medido de reranking nesta execução (11,3 s) foi afetado por testes rodando em paralelo e não é comparável com as execuções anteriores.

`results.json.gz` fica fora do git.
