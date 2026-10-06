# Experimentos de recuperação

Cada execução grava um diretório novo com `results.json` e `manifest.json`.
O manifesto contém SHA-256 do arquivo completo e das decisões sem tempos.
Somente dados públicos ou sintéticos podem ser exportados aqui. Os
`results.json` são comprimidos (`results.json.gz`) e ficam fora do git; o hash
do manifesto vale para o JSON descomprimido. Cada diretório tem um `README.md`
com a configuração, o resultado e as limitações da execução.

## Comparar políticas de recuperação

O comparador usa o mesmo coletor público do runtime, em transação somente-leitura,
com os serviços de banco, embeddings e reranker em execução:

```sh
docker compose --profile reranker up -d --no-deps reranker
docker compose run --no-deps --rm -T -v "$PWD:/workspace:ro" -v "$PWD/docs/experiments:/out" \
  -e PYTHONPATH=/workspace/backend/src:/workspace/scripts --entrypoint python api \
  /workspace/scripts/comparar_reranker.py --dataset /workspace/backend/data/eval/review_queue.json \
  --allow-draft --budgets 30 --output-dir /out/<data>-<nome>
```

O diretório de saída não pode existir: relatórios nunca são sobrescritos.
Opções da coleta e do portão: `--glossary`, `--glossary-pin`, `--glossary-meaning`,
`--glossary-approval` e `--quote-rule`. Para cada orçamento são avaliadas seis
políticas: ordenação por fusão ou por reranker, cada uma com portão lexical,
portão por trecho estrito (evita qualquer negativa da calibração) e portão por
trecho temático (bloqueia só as perguntas fora do domínio). Scores são calculados
uma vez; cada política calibra seu corte somente na partição de calibração.
As 18 perguntas antigas são exploratórias.

Em `calibrations.<política>.runtime_profile`, cada política de portão por trecho
traz o perfil pronto para `NOMOS_RERANKER_THRESHOLDS`. O campo `policy` identifica
a configuração calibrada; o runtime recusa o perfil sob qualquer outra.

Ausência de âncora produz `null` na métrica de passagem. `approved_passage`
exige a âncora na opção aprovada; `legacy_menu_and_gate` mantém a medida antiga.
Nenhum desses campos mede correção jurídica de resposta gerada.

## Medir a resposta do gerador

`scripts/avaliar_geracao.py` reconstrói, a partir de um relatório do comparador,
o mesmo top 5 e os mesmos trechos aprovados, e chama o gerador hospedado para as
perguntas que passaram o portão. Ele envia ao provedor **perguntas públicas e
texto da CF/ADCT**, nunca casos privados, e para depois de três erros seguidos
do gerador (por exemplo, cota esgotada):

```sh
docker compose run --no-deps --rm -T -v "$PWD:/workspace:ro" -v "$PWD/docs/experiments:/out" \
  -e PYTHONPATH=/workspace/backend/src:/workspace/scripts --entrypoint python api \
  /workspace/scripts/avaliar_geracao.py --report /workspace/docs/experiments/<execução>/results.json.gz \
  --policy fusion-passage-30-topical --allow-draft --output-dir /out/<data>-geracao
```

O resumo separa positivas respondidas citando o artigo e a âncora esperados das
negativas respondidas, por tipo de vocabulário. A correção jurídica das respostas
exige revisão humana.

Os dados da fila são rascunhos. Revisão humana e teste independente são necessários
antes de promover uma configuração. Não abrir o teste final com estes scripts.
