# Experimentos de recuperação

Cada execução grava um diretório novo com `results.json` e `manifest.json`.
O manifesto contém SHA-256 do arquivo completo e das decisões sem tempos.
Somente dados públicos ou sintéticos podem ser exportados aqui.

O comparador usa o mesmo coletor público do runtime, em transação somente-leitura:

```sh
python scripts/comparar_reranker.py --dataset backend/data/eval/review_queue.json --allow-draft --output-dir docs/experiments/execucao-unica
```

São comparadas quatro combinações de ordenação/portão para cada orçamento
10/20/30. Scores são calculados uma vez; cada variante calibra seu próprio corte
somente na partição de calibração. As 18 perguntas antigas são exploratórias.
Ausência de âncora produz `null` na métrica de passagem. `approved_passage`
exige a âncora na opção aprovada; `legacy_menu_and_gate` mantém a medida antiga.
Nenhum desses campos mede correção jurídica de resposta gerada.

Os dados da fila são rascunhos. Revisão humana e teste independente são necessários
antes de promover uma configuração. Não abrir o teste final com este comparador.
