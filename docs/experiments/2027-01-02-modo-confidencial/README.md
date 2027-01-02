# Trechos no modo sem geração ("Somente evidências") — 02/01/2027

`scripts/avaliar_confidencial.py` sobre `backend/data/eval/confidential_cases.json`: dois casos fictícios reunidos num só (24 trechos de documentos), 36 perguntas com a passagem esperada, 12 sobre o caso que os documentos não respondem e 10 de assunto alheio. Embeddings `gemini-embedding-2@768d`; índice com as 26 normas (9.147 trechos).

**Status:** exploratório. Perguntas escritas junto com os documentos, sem revisão jurídica, e o corte foi escolhido nelas mesmas.

## O problema era o portão, não a ordem

| 36 perguntas com resposta nos documentos | Antes | Depois |
|---|---|---|
| Página certa mostrada, só documentos | 8 | 30 |
| Página certa mostrada, leis e documentos | 7 | 29 |
| Página certa entre as 5 primeiras da busca, só documentos | 31 | 32 |

| Mostra documentos sem que eles respondam, só documentos | Antes | Depois |
|---|---|---|
| Pergunta sobre o caso, sem resposta nos documentos (12) | 3 | 10 |
| Assunto alheio (10) | 1 | 1 |

- A busca já achava a página certa, mas o portão exigia que 60% das palavras da pergunta estivessem nos trechos, e a tela dizia "Base insuficiente".
- Agora o documento também passa com similaridade ≥ 0,58. A regra das palavras ficou porque um nome ou número solto ("LX 400") tem similaridade baixa.
- O custo é a segunda tabela: quando os documentos não respondem, a tela mostra os mais próximos. Nenhum sinal testado separa esses dois casos.
- O cartão mostrava os 130 primeiros caracteres da página, onde a passagem certa estava em 2 de 36. Sem resposta redigida, agora traz o trecho inteiro.
- Empate no RRF é decidido pela similaridade, e não mais pelo id, que é aleatório.
- O desempate também vale para as leis: nas 127 perguntas de `retrieval_codes.json`, o artigo certo em 1º passou de 74 para 79, e entre os 5 primeiros, de 116 para 117.
- Os números variam uma ou duas perguntas entre execuções, porque a busca textual ainda desempata pelo id.

## Reranqueador local: testado e não adotado

| Só documentos, 36 perguntas | 1ª | 5 primeiras | Pico de memória | Tempo por pergunta |
|---|---|---|---|---|
| RRF (atual) | 19 | 31 | — | — |
| `mmarco-mMiniLMv2-L12` | 16 | 30 | 0,9 GB | 3,5 s (125 passagens) |
| `bge-reranker-v2-m3` (8 melhores por vetor) | 23 | 34 | 5,4 GB | 3,8 s (39 passagens) |
| Só o vetor, sem reranqueador | 22 | 33 a 34 | — | — |

- Tempos com 4 threads num Core i5-1135G7. A VPS não foi medida.
- O `bge` empata com a ordem só pelo vetor, e as notas dos dois modelos também não separam as perguntas sem resposta nos documentos.

## Limitações

- Casos pequenos e fictícios, com uma passagem esperada por pergunta. Num caso de centenas de páginas a ordem pesa mais, e um reranqueador pode voltar a fazer sentido.
- Não mede OCR ruim nem peças longas.
