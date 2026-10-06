# Segunda barreira com o gerador hospedado — 05/10/2026

`scripts/avaliar_geracao.py` sobre o relatório [2026-10-05-portao-permissivo](../2026-10-05-portao-permissivo/README.md), partições de desenvolvimento e exploratória, gerador `gemini-3.5-flash-lite` na temperatura padrão do modelo. Para cada pergunta que passa o portão, o script reconstrói do banco (somente leitura) o mesmo top 5 e as mesmas opções aprovadas, confere o hash do texto avaliado, chama o gerador e aplica `verified_claims`. Somente perguntas públicas e texto da CF/ADCT foram enviados.

| Execução | Diretório | Código | `results_sha256` | `decisions_sha256` |
|---|---|---|---|---|
| reranker, v1 | `2026-10-05-geracao-reranker-tematico` | `e6cd3ac` | `6317d553…` | `bdbad64d…` |
| fusão, v1 | `2026-10-05-geracao-fusao-tematico` | `e6cd3ac` | `b26b5a59…` | `a71d6e99…` |
| reranker, v2 | `2026-10-05-geracao-reranker-tematico-v2` | `9d1a9e0` | `2de1af57…` | `11c977f6…` |
| fusão, v2 | `2026-10-05-geracao-fusao-tematico-v2` | `9d1a9e0` | `d19b3b7b…` | `7b79ab70…` |

A v2 muda só o gerador: o prompt pede números em algarismos como nos trechos, só claims `law` sem documento do caso e nenhuma claim sobre o que as fontes não dizem; o validador aceita "Constituição Federal de 1988". Na v1, respostas corretas eram descartadas porque o modelo escrevia números por extenso ("artigo duzentos e vinte e cinco"), que não aparecem nos trechos.

**Status:** exploratório; rascunhos; a correção jurídica das respostas exige revisão humana.

## Desenvolvimento (40 positivas, 35 negativas), ponta a ponta

| Política (portão temático + aspas + significado) | Respondidas | Citando o artigo esperado | Citando a âncora | Negativas respondidas |
|---|---|---|---|---|
| reranker, v1 | 33 | 31 | 29 | 1 |
| reranker, v2 | 35 | 34 | 32 | 0 |
| fusão, v1 | 36 | 35 | 34 | 0 |
| fusão, v2 | **36** | **36** | **36** | **0** |

Referência: com o portão estrito anterior (significado, sem aspas), no máximo 28 das 40 positivas chegavam ao gerador.

Na fusão v1, as 4 negativas que passaram o portão foram recusadas pelo gerador. A única negativa respondida (reranker v1, aviso prévio proporcional da CLT) recebeu uma resposta parcial correta: a CF garante aviso prévio proporcional de no mínimo 30 dias, nos termos da lei.

Exploratórias (contaminadas): 12–13/18 nas execuções, exceto fusão v2 (10/18). Sem temperatura fixa, a mesma entrada pode gerar respostas diferentes entre execuções; diferenças de 2 a 3 perguntas nesta escala não são conclusivas.

## Falhas restantes na fusão v2

- MVP-002 e MVP-038 ("Como se relacionam os Poderes da União?"): barradas no portão de recuperação.
- MVP-126 (imunidade recíproca) e MVP-129 (prazo na ADO): o gerador não confirmou resposta.

`results.json.gz` de cada execução fica fora do git e contém as claims para revisão.
