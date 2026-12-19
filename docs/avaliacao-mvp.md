# Avaliação e fechamento do MVP CF/ADCT

**Atualização de 30/11/2026:** desde 15/10/2026 os embeddings usam o `gemini-embedding-2` ([ADR-002](adr/002-embeddings-mvp.md)), e o Gemini gera respostas em casos normais desde 27/09/2026 ([ADR-003](adr/003-geracao-hospedada.md)). As medições de latência e calibração abaixo são do E5 local e precisam ser repetidas com o modelo atual.

**Estado em 25/09/2026:** os ensaios automáticos de isolamento, ingestão, recuperação e recuperação após restauração foram executados. A revisão jurídica dos gabaritos, o teste final independente e as tarefas humanas permanecem pendentes. Nenhum resultado desta página deve ser apresentado como eficácia jurídica validada.

## Evidência automática disponível

- Corpus fixado pelo SHA-256 `c7ac5d4894a3f910700f5a0acd0c66c090233ca9008163d88a80da6e6b5464ff`: CF e ADCT; 761 trechos de 411 artigos consolidados indexados.
- Até 15/10/2026: modelo local E5 pequeno, 384 dimensões e pgvector. A medição exploratória inicial de seis consultas teve recall@8 de 6/6, mediana 557 ms e p95 761 ms. Repetida nesta etapa com índice aquecido, teve 6/6, mediana **384 ms** e p95 **810 ms**. O alvo provisório de busca p95 < 500 ms **não foi alcançado** em nenhuma das duas execuções. A calibração separada de seis perguntas classificou 6/6 com limiar de cobertura 0,60 (também 6/6 com 0,80 nesta repetição). Essas amostras não estimam qualidade geral.
- `scripts/smoke_stage6.py` restaurou um `pg_dump` real e arquivos privados de um backup cifrado de teste. O ledger de exclusões, mantido fora do backup, foi reaplicado antes de reabrir a API; o caso excluído não reapareceu. O ensaio também excluiu um caso enquanto o worker processava seu arquivo, conferiu remoção de linhas/vetores/blobs e rejeitou uma instrução hostil copiada de um documento.
- Com E5 real e índice pgvector aquecido, `scripts/benchmark_mvp.py` fez 15 consultas por nível no mesmo computador (Intel Core i5-1135G7, 8 CPUs lógicas, 15 GiB RAM). Com 1 cliente: primeiro evento SSE p50 **5 ms** / p95 **19 ms**, resultado local p50 **453 ms** / p95 **648 ms**. Com 5 clientes: primeiro evento p50 **12 ms** / p95 **33 ms**, resultado p50 **943 ms** / p95 **1250 ms**. As 30 consultas terminaram em `evidence_only`; nenhuma usou gerador externo. O primeiro evento só sinaliza progresso, não uma resposta. A amostra pequena e sequências de cinco perguntas repetidas não representam tráfego real.
- Geração hospedada e custo por consulta externa: **não medidos**. O Gemini está integrado para casos normais. Só as comparações exploratórias de [30/11/2026](experiments/2026-11-30-comparar-modelos/README.md) e [18/12/2026](experiments/2026-12-18-helium-vs-hydrogen/README.md) mediram latência e custo de geração: o `gemini-4-helium`, padrão desde 18/12, teve mediana de 4 s e cerca de US$ 0,007 por pergunta, contra 6 s e US$ 0,009 do `gemini-4-hydrogen`, em perguntas em rascunho. O custo dos embeddings hospedados não foi medido. Uso de CPU, energia e armazenamento também não foi contabilizado.

## Revisão do conjunto de perguntas

O arquivo [`backend/data/eval/review_queue.json`](../backend/data/eval/review_queue.json) contém 150 exemplos (75 de desenvolvimento e 75 de calibração, 30 com vocabulário doutrinário), com artigo e âncora verificados automaticamente no snapshot. Todos têm `review_status: draft` porque a pertinência jurídica e a redação da pergunta exigem sua revisão.

Para cada linha, confira se a pergunta tem resposta no dispositivo apontado, se a âncora sustenta a resposta e se um usuário real faria essa pergunta. Corrija ou retire itens ambíguos. Marque os aprovados com `review_status: approved`, `reviewed_by` e `reviewed_at`. Mantenha variantes quase iguais na mesma partição.

A pré-revisão de 30/11/2026 trocou expressões que apareciam em mais de um artigo, corrigiu rótulos e substituiu 22 variantes com prefixo por perguntas sobre artigos novos. Cada partição tem agora 40 positivas sobre 27 artigos. Dois campos opcionais completam o gabarito:
- `alternative_refs`, numa positiva: outros artigos que também respondem a pergunta e contam como acerto;
- `partial_refs`, numa negativa: artigos que respondem só parte da pergunta.

Os relatórios de geração classificam cada resposta como `acerto`, `parcial` (negativa respondida com a citação de `partial_refs`), `abstencao`, `erro` ou `falha` (erro técnico). A contagem e a taxa de abstenção saem separadas para positivas, negativas e negativas parciais.

Crie **ao menos dez** perguntas finais novas em um arquivo privado **fora do repositório**, seguindo [`final_test_template.json`](../backend/data/eval/final_test_template.json). O assistente que ajustar ranking, prompt ou limiar não deve ver esse arquivo. O conjunto final deve incluir consultas positivas, negativas fora da CF/ADCT e paráfrases. Revise e aprove essas perguntas antes de qualquer execução final.

Quando as três partições estiverem revisadas, congele-as uma vez:

```sh
export NOMOS_EVAL_LOCK_KEY="$(python3 -c 'import base64,secrets;print(base64.b64encode(secrets.token_bytes(32)).decode())')"
python3 scripts/freeze_eval.py \
  --reviewed backend/data/eval/review_queue.json \
  --final /caminho/privado/final_test.json \
  --output backend/data/eval/locked-v1
```

Guarde a chave fora do repositório. O comando rejeita rascunhos, âncoras ausentes, perguntas duplicadas, artigos repartidos entre partições e final armazenado dentro do projeto; grava SHA-256 e cifra a partição final. Não rode avaliação final até fixar modelo, prompt, índice e limiar. O teste da ferramenta com exemplos sintéticos passou; **nenhum conjunto humano foi congelado**.

## Roteiro de tarefas humanas

Execute em uma instância descartável, sem documentos reais de clientes. Registre participante, papel, dispositivo, início/fim, sucesso sem ajuda, erro observado e comentário. Um teste feito apenas pelo autor é útil para encontrar defeitos, mas não substitui usuários independentes.

1. Entrar, criar um caso confidencial e reconhecer que ele mostra somente evidências locais.
2. Navegar na CF e no ADCT, localizar o art. 5º de cada norma e distinguir suas referências.
3. Enviar TXT e PDF, identificar quando cada versão está pronta ou parcial e abrir o texto extraído.
4. Fazer pergunta sobre documento do caso, abrir a citação e conferir trecho, versão e origem.
5. Perguntar algo fora do corpus, reconhecer a abstenção e enviar feedback.
6. Criar segundo caso, trocar entre casos e confirmar que documento/histórico não aparecem no outro.
7. Em celular de 375 px, repetir citação e auditoria usando toque e teclado; testar Escape no leitor.

Use esta linha por tarefa: `participante | tarefa | dispositivo/largura | início | fim | sucesso sem ajuda? | erros | observações`. Não inclua conteúdo privado no registro. Após a revisão, anote taxas de sucesso, tempo por tarefa, problemas de teclado/contraste e correções realizadas.

## Critério para marcar a etapa 6 como encerrada

O conjunto revisado e o teste final devem estar congelados antes do primeiro resultado final. A revisão será feita posteriormente pelo responsável pelo projeto; por isso, a etapa 6 ainda não está encerrada. Registre recall@5/@10, abstenções indevidas, respostas indevidas, alegações sem suporte, p95 de busca/SSE/resposta, uso de memória/custo, acessibilidade e tarefas humanas. Falhas e metas não alcançadas permanecem no relatório. O Gemini integrado retornou uma citação válida em ensaio sintético após atualizar a chave do contêiner. A qualidade jurídica e a taxa de respostas fundamentadas em casos reais ainda não foram medidas.
