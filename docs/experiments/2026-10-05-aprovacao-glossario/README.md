# Aprovação pela âncora do glossário — 05/10/2026

Branch `melhoria/integracao-politica-chat`, commit `5c5fa90`, árvore limpa. `scripts/comparar_reranker.py --allow-draft --budgets 30 --glossary-meaning --quote-rule --glossary-approval`. Referência: [2026-10-05-perfis-runtime](../2026-10-05-perfis-runtime/README.md), mesma configuração sem a regra.

`manifest.json`: `results_sha256=139c2f7a…`, `decisions_sha256=cdb2f8ee…`.

**Regra:** se a pergunta usa um termo do glossário e uma opção literal contém a âncora desse termo no artigo que o glossário indica, a opção é aprovada pelo portão, qualquer que seja a nota do reranker. A motivação foi um teste manual no app: em "Como funciona a noventena na cobrança de tributos?", o trecho certo do art. 150 chegou em 1º lugar, mas a alínea "c" está num bloco de 661 caracteres junto com a alínea "b" e recebeu −4,37, abaixo do corte −2,38.

## Resultado

| Política | Desenvolvimento (aprovadas / negativas que chegam ao gerador) | Calibração |
|---|---|---|
| fusão + trecho, temático | 37/40 / 4 → 37/40 / 4 (igual) | 33/40 / 4 → 33/40 / 5 |
| reranker + trecho, temático | 35/40 / 2 (igual) | 26/40 → 28/40, 3 negativas (igual) |
| fusão + trecho, estrito | 31/40 → 32/40, 0 negativas | 25/40 → 28/40, 0 → 1 negativa |
| reranker + trecho, estrito | 31/40 → 32/40, 0 negativas | 24/40 → 27/40, 0 negativas |

Na política escolhida (fusão + temático), o conjunto de avaliação não muda nas positivas: o corte temático já é baixo e o caso do bloco misturado não aparece nas perguntas atuais. A negativa a mais é `MVP-112` ("saldo atual da minha conta do FGTS"): o termo "FGTS" aprova o inciso do art. 7º e a pergunta segue para o gerador, que deve se abster. Termos que são só nomes de institutos aprovam perguntas sobre detalhes que a CF não traz; a segunda barreira continua necessária.

Verificação no runtime com o perfil novo (`policy` `2eca44fc00fac254`, corte −2,3839): noventena passa com 1 opção aprovada (a da âncora), IPVA da autarquia passa, saldo do FGTS chega ao gerador e cotação do dólar se abstém.

`results.json.gz` fica fora do git.
