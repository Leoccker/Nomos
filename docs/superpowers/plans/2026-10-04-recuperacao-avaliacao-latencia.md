# Recuperação, avaliação e latência — plano de implementação

> **Para execução:** usar `superpowers:executing-plans` para executar este plano tarefa por tarefa. Os passos usam checkboxes. Execução autorizada pelo usuário em 05/10/2026. Implementação parcial na branch abaixo; experimentos continuam desligados por padrão.

**Objetivo:** melhorar evidências entregues ao chat e reduzir latência com avaliação reproduzível, sem enfraquecer isolamento e citações.

**Arquitetura:** compartilhar a coleta pública entre runtime e avaliação; tornar menu e scores por trecho rastreáveis; separar seleção, suficiência e validação. Medir cada mudança antes de habilitar uma política por escopo.

**Tecnologias:** Python 3.12, FastAPI, SQLAlchemy, PostgreSQL/pgvector, HTTPX, modelo local existente, unittest e Docker Compose.

**Especificação:** [proposta de desenho](../specs/2026-10-04-recuperacao-avaliacao-latencia-design.md).

**Base do planejamento:** commit `4a7826d`, branch `experimento/reranker-por-trecho`. **Base da implementação:** merge `45a1ecb` da `main`. **Branch de trabalho:** `melhoria/recuperacao-avaliacao-latencia`. Escopo confirmado pelo usuário: recuperação, avaliação e latência do chat. Sem estimativa de ganho garantido.

## Progresso registrado em 05/10/2026

Este registro distingue código implementado de aceite completo. **As sete etapas ainda não estão concluídas.** Existem quatro commits locais; ainda faltam verificações das etapas 1–4, implementação das etapas 5–7 e medições reais. Nenhum push ou merge desta branch foi feito.

| Etapa | Estado atual | Commit | Pendência principal |
|---|---|---|---|
| 1 — Dataset e métricas | Base implementada e testada | `8e09477` | Completar integração/rotulagem dos avaliadores e revisão humana dos 120 rascunhos |
| 2 — Coleta e diagnóstico | Base implementada e testada | `f833a42` | Provar paridade completa entre avaliador/runtime e executar em banco descartável |
| 3 — Menu e scores | Componentes implementados e testados | `04a3af6` | Ligar opções aprovadas ao fluxo real do chat na etapa 7 e completar cobertura |
| 4 — Experimentos e artefatos | Comparador implementado; testes unitários aprovados | `2d35848` | Testar a matriz completa e produzir relatórios persistentes com execução real |
| 5 — Orçamento e perdas | Parâmetro de orçamento implementado e testado (111 testes) | `1521d29`, `2c29ff6` | Concluída: 30 candidatos mantidos; perdas exploratórias concentradas na coleta e no portão |
| 5B — Glossário doutrinário | Código e rascunho de 47 termos; primeira medição | `4c43cec` | Fonte doutrinária, perguntas novas com vocabulário doutrinário e significado para o reranker |
| 6 — Latência e operação | Não iniciada | — | Deadline, fila, deduplicação, readiness e benchmarks |
| 7 — Integração e aceite | Não iniciada | — | Escopos, perfis por política, integração, documentação final e revisão |

### Evidência disponível

- Baseline: **93 testes** aprovados em contêiner Python 3.12.
- Etapa 1: **11 testes específicos** de dataset, congelamento e comparação aprovados. Fila ampliada para **120 rascunhos**, com 60 por partição e 30 positivos/30 negativos em cada; âncoras positivas verificadas no snapshot. Isso não constitui revisão jurídica.
- Após a etapa 2: **100 testes** na suíte completa aprovados.
- Após a etapa 3: **103 testes** na suíte completa aprovados.
- Após a etapa 4: **106 testes** na suíte completa aprovados. Esta é a última suíte completa verde executada, anterior ao teste novo da etapa 5.
- Etapa 5: `backend/tests/test_reranker_budget.py` existe apenas localmente, sem commit. Foi executado e falhou por `RetrievalConfig` ainda não aceitar `reranker_candidate_limit`. A implementação seguinte foi interrompida antes de alterar os arquivos. Portanto, a árvore atual contém um teste que ainda falha; não declarar a suíte atual verde.
- Não foram executados nesta branch: inferência real, benchmark de latência, paridade real em banco descartável, smoke integrado das alterações, revisão final independente ou teste final privado. Não há ganho de qualidade ou velocidade novo demonstrado.
- `.env` e serviços de aplicação não foram alterados para ativar experimentos. Os testes usaram contêineres temporários; o reranker permanece desligado por padrão.

### Ponto de retomada

1. Ler as pendências por etapa abaixo e preservar os quatro commits existentes.
2. Retomar o teste local `test_reranker_budget.py`: implementar orçamento em configuração, reranker, runtime, identidade e Compose; executar o teste e a suíte completa antes de registrar a etapa 5.
3. Implementar etapas 6 e 7; completar a cobertura e integrações pendentes das etapas 1–4.
4. Executar avaliação/benchmarks e registrar resultados duráveis. Promover uma política somente com evidência suficiente; revisão humana e teste independente continuam pendentes.

Os checkboxes marcados indicam apenas passos comprovadamente executados. Passos que combinam trabalho feito com uma verificação ainda ausente permanecem abertos, com a distinção descrita em cada etapa.

## Restrições globais

- Python 3.12; manter FastAPI, PostgreSQL/pgvector, unittest e Docker Compose existentes.
- Corpus público limitado a CF/ADCT; nenhuma reindexação do banco ativo nesta fase.
- Manter E5 e reranker nas revisões fixadas durante comparações.
- Preservar RLS, autorização antes de inferência, versões correntes, modo confidencial e zero egresso nesse modo.
- Manter até cinco evidências e seis opções por evidência no menu de geração inicial.
- Reranker desligado por padrão; não editar `.env` para ativá-lo durante implementação.
- Não abrir teste final privado, fabricar aprovação humana ou usar calibração como resultado independente.
- Não registrar perguntas/documentos privados, tokens ou segredos em logs ou artefatos públicos.
- Mudança de menu, orçamento, modelo ou política exige nova identidade e recalibração do perfil afetado.

## Pontos de revisão

1. Pergunta cita artigo existente, mas o tema não está nele: citação explícita não basta para aprovar (tarefas 3 e 4).
2. Trecho correto fica fora das primeiras seis opções ou é muito curto: separar falha de menu de falha de busca (tarefas 2 e 3).
3. Modelo muda, retorna NaN ou a conexão quebra entre lotes: nenhuma evidência parcialmente pontuada deve ser aprovada (tarefa 6).
4. Dois casos têm texto igual e versões diferentes: deduplicação de inferência não mistura identidades ou autorização (tarefas 3, 6 e 7).
5. Cinco clientes concorrentes e partida a frio: limitar fila/deadline e registrar erros, sem apresentar rejeições como ganho de latência (tarefa 6).

## Ordem e entregas

`1 → 2 → 3 → 4 → 5 → 5B → 6 → 7`. A 5B não depende da 6 e pode correr em paralelo a ela. Preparação de exemplos humanos pode prosseguir enquanto a instrumentação é implementada. A tarefa 5 começa por diagnóstico e só modifica a etapa apontada pelos resultados.

Cada tarefa deve terminar com revisão do diff, testes específicos e commit próprio. Não modificar arquitetura ou corpus por conveniência durante a implementação. Não criar subagentes automaticamente.

## Tarefa 1 — Dataset e métricas sem ambiguidade (prioridade P0)

**Situação em 05/10:** commit `8e09477`. Implementados `EvalExample`, carregamento de formatos histórico/revisão/lista, rejeição de partição final, controle de rascunhos, validação de grupos e métricas com `passage_hit=None` sem âncora. `freeze_eval.py` usa validação de grupos. Os 24 IDs antigos foram preservados na fila ampliada.

**Falta para fechar:** conferir integração do carregador também na entrada de `evaluate.py` (o novo comparador já o usa); tornar inequívocos todos os rótulos legados por artigo; testar denominadores agregados e congelamento com grupo cruzando partições; produzir uma lista de revisão por exemplo e obter revisão humana. As âncoras foram verificadas automaticamente, mas todos os exemplos continuam rascunhos.

**Arquivos:** criar `backend/src/nomos/retrieval/eval_dataset.py` e `backend/tests/test_eval_dataset.py`; modificar `backend/src/nomos/retrieval/evaluate.py`, `scripts/comparar_reranker.py`, `backend/tests/test_retrieval_evaluate.py`, `scripts/freeze_eval.py`, `backend/tests/test_eval_freeze.py` e `backend/data/eval/review_queue.json`.

**Contratos:** `load_eval_examples(path: Path, *, allow_draft: bool = False) -> list[EvalExample]`. `EvalExample` carrega `id`, `split`, `question`, `supported`, `scope`, `vocabulary`, `group_id`, `review_status`, norma/artigo e âncora opcionais para compatibilidade histórica. Aceitar a fixture histórica, a fila revisada e as listas de desenvolvimento/calibração emitidas por `freeze_eval.py`. Rejeitar `final_test` e `.enc` nesse carregador.

- [ ] Criar testes: exemplo histórico sem âncora tem `passage_hit=None`; não entra no denominador de passagem; positivo novo aprovado exige âncora; negativo não recebe acerto por artigo; rascunho requer opção explícita; partição final é rejeitada.
- [x] Executar `PYTHONPATH=backend/src python3 -m unittest discover -s backend/tests -p 'test_eval_dataset.py' -v`; confirmar falhas dos contratos novos antes de implementá-los.
- [x] Implementar carregador/normalização; preservar os resultados históricos sob rótulos corretos. Dar IDs estáveis aos exemplos antigos na normalização, sem reescrever a fixture original.
- [ ] Estender validação de congelamento para `group_id` quando presente, mantendo a separação existente por dispositivo e compatibilidade do formato antigo. Testar que paráfrases do mesmo grupo não cruzam partições.
- [x] Preparar fila pública de 60 exemplos de desenvolvimento e 60 de calibração, 30 positivos/30 negativos por partição, sem marcar aprovação automática. Distribuir positivos entre formulação literal, paráfrase e vocabulário técnico; negativos entre fora do domínio, legislação ausente e assunto constitucional próximo sem resposta suficiente. Reconciliar com os 24 exemplos existentes; preservar IDs e revisão.
- [ ] Validar âncoras no snapshot e produzir lista de pendências para revisão humana. As seis negativas jurídicas existentes continuam rascunhos até revisão; não inventar resultados de suporte.
- [x] Rodar testes de dataset, avaliação e congelamento; revisar e fazer commit `feat(eval): distinguish article and passage metrics`.

**Aceite:** `5/6` histórico identificado como artigo; denominadores por passagem explícitos; nenhum rascunho apresentado como validado. Falta de revisão humana impede promoção, não impede implementar as tarefas técnicas seguintes.

## Tarefa 2 — Coleta pública compartilhada e trilha de perdas (P0)

**Situação em 05/10:** commit `f833a42`. `collect_public` reúne as consultas públicas; runtime e comparadores E5 o utilizam. `RetrievalTrace` registra etapas, tempos e primeira perda sem exportar o texto-fonte na serialização. Testes novos cobrem coleta e classificação de perdas; testes anteriores de autorização e ordenação continuam passando.

**Falta para fechar:** teste explícito de paridade fim a fim entre runtime e avaliador sobre as mesmas entradas; execução de paridade em banco descartável; diagnóstico real das perguntas. O commit foi feito antes da verificação real prevista: essa verificação permanece pendente, não foi substituída pelos testes com conexões simuladas.

**Arquivos:** criar `backend/src/nomos/retrieval/public_candidates.py`, `backend/src/nomos/retrieval/trace.py`, `backend/tests/test_public_candidates.py` e `backend/tests/test_retrieval_trace.py`; modificar `hybrid.py`, `scripts/comparar_embeddings.py`, `scripts/comparar_reranker.py` e `backend/tests/test_hybrid.py`.

**Contratos:** `collect_public(conn: Connection, question: str, *, index_id: str, vector: list[float], config: RetrievalConfig) -> PublicCandidates`; `PublicCandidates` contém listas `exact`, `conjunctive`, `lexical`, `dense`. `RetrievalTrace` registra etapas com IDs ordenados, hashes e tempos; `retrieve(..., trace: RetrievalTrace | None = None)` mantém retorno e comportamento atuais quando omitido.

- [ ] Criar teste de paridade: mesmos registros SQL e configuração produzem listas, fusão e decisão iguais no avaliador e runtime. Testar que `require_case` continua antes da inferência e que consultas privadas continuam sob RLS.
- [x] Rodar os testes novos e observar a falha por ausência do contrato; extrair SQL público sem alterar filtros, limites, desempate ou conversão de similaridade.
- [x] Adaptar os dois comparadores para a coleta compartilhada; manter transação pública somente-leitura. A normalização não pode depender de `.env` para decidir o baseline.
- [x] Registrar união inicial, ordem pós-fusão, entrada do reranker, saída do reranker, top 5, menu e decisão. Tempos separados: embedding, SQL, fusão, menu, reranking e suficiência. Não inserir diagnóstico completo no JSON público do chat.
- [x] Testar perdas distintas com fixtures: âncora ausente da união; fora dos 30; presente nos 30 mas fora do top 5; presente no chunk mas fora do menu; presente no menu mas bloqueada. Resultado sem âncora permanece indeterminado.
- [ ] Executar testes específicos e `test_hybrid.py`; registrar paridade real em banco descartável antes do commit `refactor(retrieval): share public candidate collection and trace stages`.

**Aceite:** refatoração preserva IDs/ordem/decisão para entradas fixas; cada falha das 18 perguntas pode receber uma etapa comprovada, sem inferir ausência inicial apenas pelo top 5.

## Tarefa 3 — Menu único e scores por opção literal (P0)

**Situação em 05/10:** commit `04a3af6`. Criados menu imutável, identidade/hash, scores por opção, portão experimental `passage_gate` e `approved_quotes`. Os helpers de geração/resolução respeitam `approved_quote_indices` quando informado. Testes cobrem opção aprovada, índice preservado, rejeição de opção não aprovada, menu desatualizado e limites de extração.

**Falta para fechar:** o chat ainda não transfere automaticamente `approved_quotes` para `approved_quote_indices`; essa ligação é da etapa 7. Completar testes de âncora correta com nota baixa e outra opção com nota alta, artigo explícito com tema errado no portão novo e identidades distintas com texto igual. O portão legado continua disponível; perfis vinculados à nova política ainda não foram implementados.

**Arquivos:** criar `backend/src/nomos/retrieval/evidence_menu.py` e `backend/tests/test_evidence_menu.py`; modificar `models.py`, `answer.py`, `reranker.py`, `ranking.py`, `backend/tests/test_answer.py`, `backend/tests/test_reranker.py` e `backend/tests/test_ranking.py`.

**Contratos:** `QuoteOption(index: int, text: str, sha256: str)` e `EvidenceMenu(candidate_id: str, source_version_id: str, options: tuple[QuoteOption, ...])`; `build_menu(candidate: Candidate) -> EvidenceMenu` preserva inicialmente as regras atuais de seis opções. `PassageScore(candidate_id: str, quote_index: int, quote_sha256: str, score: float, model: str, revision: str)` identifica exatamente o trecho pontuado. Manter os campos agregados antigos de `Candidate` durante a migração.

- [ ] Testar que menu enviado ao modelo, menu do gerador e resolução de `quote_index` são idênticos. Testar hash/versão divergente, menu vazio, fragmento curto, opção após a sexta posição e mesmo texto em dois documentos distintos.
- [x] Executar `test_evidence_menu.py` para confirmar falha; extrair a construção de opções para o módulo sem importar `answer.py` de volta. Manter `literal_options` como adaptador compatível para consumidores existentes.
- [x] Preservar todos os scores e índices, sem mutar candidatos originais. O resumo pode continuar exibindo o máximo, mas a decisão detalhada identifica as opções aprovadas.
- [x] Implementar decisão experimental por trecho que devolve `approved_quotes` e motivo de abstenção; artigos explícitos filtram elegibilidade antes do score. A métrica exige que a âncora esteja em uma opção aprovada, além de manter a métrica histórica de presença + portão aberto separadamente.
- [ ] Para geração experimental, manter índices estáveis e restringir opções elegíveis ao conjunto aprovado. Resolver as citações contra o menu original e rejeitar seleção de opção não aprovada. Não alterar o caminho padrão desligado.
- [ ] Testar que score alto de opção errada não dá crédito à opção esperada de score baixo; número correto de artigo com tema errado não passa sem score elegível. Rodar testes de menu, resposta, ranking e reranker; commit `feat(retrieval): track scored and approved quote options`.

**Aceite:** qualquer passagem contabilizada como aprovada pode ser rastreada ao texto, versão, índice e score que justificaram a decisão. A decisão continua sendo relevância, não prova de interpretação jurídica.

## Tarefa 4 — Comparação controlada e artefatos duráveis (P0)

**Situação em 05/10:** commit `2d35848`. Implementados `ExperimentPolicy`, `evaluate_policy`, agregação de métricas, escrita sem sobrescrita e hashes dos relatórios. O CLI aceita dataset, diretório de saída, rascunhos e orçamentos; usa somente a calibração para escolher cortes. Testes conferem independência de ordenação no portão por trecho, ausência de âncora, imutabilidade e hash sem tempos.

**Falta para fechar:** cobertura explícita das quatro combinações, crédito por opção aprovada e identidade de configuração por orçamento; executar o CLI completo, produzir relatório sintético persistente e relatório real em `docs/experiments/<run-id>/`; conferir metadados completos de hardware/threads, ganhos e perdas. A escrita foi testada em diretório temporário, mas ainda não há relatório persistente de execução desta branch. A suíte verde não comprova que o CLI completo com serviços reais passou.

**Arquivos:** criar `backend/src/nomos/retrieval/experiments.py`, `backend/tests/test_retrieval_experiments.py` e `docs/experiments/README.md`; modificar `scripts/comparar_reranker.py`, `reranker_evaluate.py` e `backend/tests/test_reranker.py`.

**Contratos:** `ExperimentPolicy(ordering: Literal['fusion','reranker'], gate: Literal['lexical','passage'], candidate_limit: int)`; `evaluate_policy(example: EvalExample, candidates: list[Candidate], *, policy: ExperimentPolicy, config: RetrievalConfig) -> dict`. `write_report(report: dict, output_dir: Path) -> Path` gera JSON e manifesto sem sobrescrever uma execução anterior.

- [ ] Criar testes das quatro ablações, reaproveitando a mesma coleta e os mesmos scores. Testar que modo `fusion/passage` preserva a ordem da fusão e só avalia os trechos das cinco evidências selecionadas.
- [x] Rodar testes novos para confirmar falha; implementar a matriz fusão/lexical, reranker/lexical, fusão/trecho e reranker/trecho. Calibrar apenas na calibração; nunca ajustar a partir de desenvolvimento ou das 18 perguntas dentro do algoritmo de limiar.
- [ ] Preservar o critério explícito de `choose_threshold`: minimizar falsas liberações, depois falsas abstenções, depois limiar. Publicar distribuição de scores, negativos mais próximos e distância ao corte. Não adicionar uma margem arbitrária como se fosse calibrada.
- [ ] Acrescentar `--dataset`, `--output-dir` e `--allow-draft` ao comparador. Identificar resultados com rascunhos como exploratórios. Para orçamento alterado, recalibrar e registrar novo fingerprint.
- [ ] Salvar em `docs/experiments/<run-id>/` apenas experimentos públicos/sintéticos: commit e indicador de árvore suja, SHA-256 do manifesto e do snapshot em campos distintos, índice, chunker, modelos/revisões, dataset, política/menu, hardware/threads, tempos, scores, ganhos e perdas por pergunta. Hash canônico de conteúdo determinístico exclui tempos e data.
- [ ] Testar que relatório sem âncora não infla recall, que nenhuma opção não aprovada conta como aprovada e que repetir a execução com entradas fixas preserva decisões/hashes determinísticos. Proibir exportação pública de casos reais.
- [ ] Executar testes, produzir um relatório sintético completo e commit `feat(eval): compare ranking and gate independently`.

**Aceite:** quatro políticas comparáveis; dados brutos persistentes; calibração rotulada como ajuste. Não reconstruir ficticiamente o JSON histórico perdido de `/tmp`.

## Tarefa 5 — Corrigir perdas comprovadas na seleção (P1)

**Situação em 05/10:** `reranker_candidate_limit` (10/20/30, padrão 30) adicionado a `RetrievalConfig`, `from_env` (`NOMOS_RERANKER_CANDIDATE_LIMIT`), `rerank(..., limit=)`, `hybrid.retrieve`, trilha, `comparar_embeddings.py`, `.env.example` e Compose. A identidade mantém a chave histórica `reranker_candidates`, então o fingerprint padrão não muda. Candidatos além do orçamento são descartados, sem score. `test_reranker_budget.py` cobre limite, ordem determinística, artigo explícito, identidade e env. Suíte completa: **111 testes** aprovados em contêiner Python 3.12. Commit `feat(retrieval): make reranking budget measurable`; comparação real 10/20/30 e diagnóstico das falhas executados em [docs/experiments/2026-10-05-orcamento](../../experiments/2026-10-05-orcamento/README.md): reranker + trecho aprova 17/30 (10 e 20) e 18/30 (30) no desenvolvimento, sem falsas liberações; custo estimado de 2,5 s com 10 contra 7,4 s medidos com 30. As oito falhas exploratórias estão na coleta (4), no portão (3) e além dos 30 (1), não no orçamento. Decisão do usuário em 05/10: manter 30 candidatos (padrão) para os testes seguintes; 10 fica como alternativa a medir na etapa 6.

**Falta:** nada nesta tarefa. As quatro perdas na coleta inicial seguem para a tarefa 5B; as três no portão ficam para a avaliação ponta a ponta da tarefa 7.

**Arquivos principais:** `ranking.py`, `reranker.py`, `public_candidates.py`, `.env.example`, `docker-compose.yml`, `backend/tests/test_ranking.py`, `backend/tests/test_hybrid.py` e `backend/tests/test_reranker.py`. `evidence_menu.py` só muda se houver perda de menu demonstrada. `chunking.py`/`index_corpus.py` não mudam nesta entrega.

**Contrato:** adicionar `reranker_candidate_limit: int = 30` a `RetrievalConfig`, validado inicialmente em 10, 20 e 30 para os ensaios; o valor participa da identidade. Manter seis opções completas por candidato.

- [x] Gerar uma tabela das seis falhas exploratórias restantes com sua primeira etapa de perda e trecho esperado. Se o gabarito for ambíguo, registrar necessidade de revisão em vez de alterar ranking para satisfazê-lo.
- [x] Criar testes de orçamento: limite respeitado, ordem determinística, artigo explícito preservado e nenhum candidato além do orçamento recebe score fictício. Rodar para confirmar falha e implementar o parâmetro.
- [x] Comparar 10/20/30 candidatos no desenvolvimento e recalibrar os cortes por variante. Publicar recall na entrada do reranker, no top 5/menu e aprovação correta, junto com custo.
- [ ] Se a perda ocorrer antes do reranker, preparar um experimento separado de limite de coleta ou diversidade, mudando um fator por rodada. Se ocorrer no menu, criar primeiro um teste com a âncora omitida e comparar uma política alternativa de extração mantendo literalidade e índices coerentes. Não aplicar as duas alterações juntas.
- [ ] Se a evidência exigir mudança de chunking, encerrar esta tarefa com diagnóstico e um plano separado de índice sombra/rollback; não reindexar o corpus ativo.
- [x] Selecionar somente uma variante com benefício medido ou manter o padrão. Registrar os casos que pioraram, rodar os testes afetados e commit `feat(retrieval): make reranking budget measurable`.

**Aceite:** cada mudança comportamental tem uma perda demonstrada, um teste de regressão e comparação pareada. É aceitável concluir que reduzir o orçamento não compensa.

## Tarefa 5B — Glossário doutrinário para a coleta (P1)

**Situação em 05/10:** código implementado (`glossary.py`, lista `glossary` na coleta e na fusão, flag e peso na configuração, identidade inalterada com a flag desligada, trilha e `--glossary` no comparador). Rascunho `cf.json` com 47 termos, âncoras validadas contra o snapshot, sem fonte. Suíte: **119 testes** aprovados. Medição em [docs/experiments/2026-10-05-glossario](../../experiments/2026-10-05-glossario/README.md): só 1 das 120 perguntas da fila aciona o glossário, então desenvolvimento e calibração não mudam. Nas exploratórias (contaminadas), três perdas passam de `initial` para `top5`: o trecho entra na coleta, mas o reranker o tira do top 5. Fusão + trecho ganha uma aprovação.

**Motivação:** metade das falhas exploratórias da tarefa 5 ocorre antes da fusão: o trecho com a âncora não entra em nenhuma das quatro listas. A causa provável é vocabulário. Advogados perguntam com o termo da doutrina e a CF usa outra redação: "cláusulas pétreas" (art. 60, § 4º: "não será objeto de deliberação"), "anterioridade nonagesimal" (art. 150, III, c: "noventa dias"), "imunidade recíproca" (art. 150, VI, a: "uns dos outros"). Nenhum ajuste de portão ou orçamento recupera um trecho ausente da coleta.

**Abordagem:** um glossário curado, versionado e determinístico que liga termos doutrinários a dispositivos. Quando a pergunta contém um termo, os chunks dos dispositivos mapeados entram como lista própria na fusão. Funciona sem modelo hospedado, portanto também no modo confidencial. Reescrita da pergunta por LLM fica fora desta tarefa; pode ser comparada depois como alternativa.

**Arquivos:** criar `backend/data/glossary/cf.json`, `backend/src/nomos/retrieval/glossary.py` e `backend/tests/test_glossary.py`; modificar `public_candidates.py`, `ranking.py`, `trace.py`, `scripts/comparar_reranker.py`, `backend/tests/test_public_candidates.py` e `backend/tests/test_hybrid.py`.

**Contratos:**
- Entrada do glossário: `term`, `variants` (lista), `provisions` (identificadores do manifesto, ex. `cf!art60_par4`), `source` (obra ou critério doutrinário que justifica o vínculo) e `review_status`. O arquivo carrega `version` e SHA-256.
- `match_terms(question: str, glossary: Glossary) -> list[GlossaryHit]`: comparação sem acento e sem caixa, por palavra inteira; o termo mais longo prevalece quando há sobreposição.
- `PublicCandidates` ganha a lista `glossary`. Na fusão ela entra com peso próprio `glossary_weight`, como as demais listas RRF; não recebe o bônus fixo dos artigos explícitos.
- `RetrievalConfig` ganha `glossary_enabled: bool = False` e `glossary_weight: float = 1.0`. A versão e o hash do glossário entram na identidade apenas quando habilitado, preservando o fingerprint padrão.

**Restrições específicas:**
- As entradas não podem ser escritas a partir das perguntas de avaliação. Fonte primária: índice remissivo de manual ou lista doutrinária independente, citada em `source`. Termos sugeridos pelas falhas exploratórias podem entrar somente se constarem dessa fonte, e esses exemplos ficam marcados como "motivaram a entrada" no relatório.
- Toda entrada aponta para dispositivo existente no manifesto do snapshot; teste falha se não apontar.
- Somente escopo `public`. O glossário não toca documentos privados nem altera a busca de caso.
- Termos ambíguos (que a doutrina usa para mais de um instituto) apontam para todos os dispositivos ou ficam fora; nunca escolher um sentido por conveniência.

- [ ] Criar testes: normalização (acento, caixa, plural simples), palavra inteira ("pétreas" não casa dentro de outra palavra), sobreposição de termos, pergunta sem termo mantém candidatos idênticos, flag desligada mantém identidade e resultado idênticos, entrada com dispositivo inexistente é rejeitada, trilha registra a etapa `glossary`. Rodar para confirmar falha.
- [x] Implementar carregador, validação contra o manifesto e `match_terms`.
- [x] Integrar a lista `glossary` em `collect_public` e na fusão, com o mesmo SQL de busca por dispositivo já usado para artigos explícitos, sem duplicar consultas.
- [ ] Redigir a primeira versão do glossário (alvo inicial: 40–80 termos da CF/ADCT), cada entrada com fonte. Marcar como rascunho até revisão humana.
- [ ] Comparar com e sem glossário, mantendo E5, fusão, orçamento 30 e portão fixos: recall na coleta inicial, artigo no top 5, passagem aprovada, falsas liberações e falsas abstenções, por partição. Calibrar `glossary_weight` só na calibração. Publicar ganhos e perdas pareados, incluindo perguntas que pioraram por candidatos irrelevantes.
- [x] Rodar testes afetados e suíte completa; commit `feat(retrieval): add doctrinal glossary to public collection`.

- [x] (05/10: 30 perguntas geradas por IA externa sem contexto, `MVP-121`–`MVP-150`, âncoras validadas; fila passa a 150 rascunhos, 75 por partição, 40 positivas/35 negativas em cada; revisão jurídica pendente.) Escrever perguntas novas de desenvolvimento e calibração com vocabulário doutrinário, sem consultar o glossário (idealmente pelo usuário), e incluir negativas com termos doutrinários sem dispositivo na CF.
- [ ] (05/10: medido em [docs/experiments/2026-10-05-doutrina-base](../../experiments/2026-10-05-doutrina-base/README.md). Glossário e fixação não mudam nada nas 30 perguntas doutrinárias: o artigo já chega ao top 5 em 20/20; 9 das 10 falhas param no portão, com notas do reranker abaixo do corte. Significado medido em [docs/experiments/2026-10-05-doutrina-significado](../../experiments/2026-10-05-doutrina-significado/README.md): falsas abstenções no desenvolvimento 15 → 12, aprovadas 23 → 24, nenhuma negativa liberada; quatro perguntas ficam logo abaixo do corte. Portão mais permissivo continua pendente.) (Código da segunda opção pronto: `glossary_pin`/`--glossary-pin` mantém os trechos do glossário à frente das notas do reranker; medição aguarda as perguntas novas, cujo prompt está em `backend/data/eval/prompt-perguntas-doutrinarias.md`.) Testar o significado do termo no reranker (pergunta expandida com definição na linguagem da lei) contra preservar trechos do glossário no top 5, um fator por rodada.

**Aceite:** as perdas na coleta inicial diminuem sem aumentar falsas liberações; cada entrada é rastreável à sua fonte. É aceitável concluir que o ganho não compensa e manter a flag desligada.

## Experimento paralelo — portão permissivo (branch `experimento/portao-permissivo`)

**Motivação (05/10):** o usuário considera ruim abster-se em perguntas que a CF responde; a abstenção deveria ocorrer quando nenhum documento trata do assunto. As falhas restantes eram quase todas de portão.

**Implementado:** regra determinística de expressão citada (`quote_rule`/`NOMOS_QUOTE_RULE`); calibração temática (`topical_threshold`), que barra só perguntas fora do domínio e deixa as próximas do corpus para o gerador; políticas `-topical` no comparador; falsas liberações por vocabulário no relatório; `scripts/avaliar_geracao.py` para medir a segunda barreira (gerador hospedado) só em perguntas públicas.

**Resultado:** [docs/experiments/2026-10-05-portao-permissivo](../../experiments/2026-10-05-portao-permissivo/README.md). No desenvolvimento, a regra de aspas leva as aprovadas de 24 para 31/40 sem liberações; o portão temático leva a 35–37/40, com 2–4 negativas próximas do corpus chegando ao gerador.

- [x] Medir a segunda barreira com `avaliar_geracao.py`, autorizado pelo usuário em 05/10 ([resultado](../../experiments/2026-10-05-geracao-fusao-tematico-v2/README.md)): fusão + temático responde 36/40 positivas do desenvolvimento citando o artigo e a âncora esperados, sem responder nenhuma das 35 negativas. Ajustes no prompt e no validador de números (v2) recuperaram respostas descartadas por números por extenso.
- [ ] Ligar o portão por trecho, a ordenação escolhida, a regra de aspas e as opções aprovadas ao chat real (tarefa 7); hoje o runtime não lê `passage_gate` do ambiente nem tem ordenação por fusão com reranker no portão.
- [ ] Revisar os rótulos `out_of_domain`, dos quais o corte temático depende.
- [ ] Decidir entre reranker e fusão como ordenação do portão temático, incluindo medição real de latência pontuando só o top 5.

## Tarefa 6 — Deadline, fila e otimização de CPU (P1)

**Situação em 05/10:** não iniciada. Nenhum deadline total, deduplicação, limite de fila, readiness novo ou benchmark foi implementado nesta branch.

**Correção do diagnóstico:** a leitura completa de `_ask` mostrou que o código já captura `httpx.HTTPError` e `ValueError` depois de `RuntimeError`. A análise inicial, baseada em saída truncada, omitiu esse trecho. Os testes devem comprovar o contrato existente e cobrir payloads malformados e normalização; não partir da premissa de que todo erro HTTP hoje vira 500.

**Arquivos:** `reranker.py`, `reranker_service.py`, `api/chat.py`, `.env.example`, `docker-compose.yml`, `scripts/benchmark_mvp.py`, `backend/tests/test_reranker.py`, `backend/tests/test_reranker_service.py`; criar `backend/tests/test_chat_retrieval_errors.py` e `backend/tests/test_benchmark_mvp.py`.

**Contratos:** `RerankerUnavailable(RuntimeError)` normaliza falhas do serviço; `score_passages(..., *, deadline: float)` recebe instante monotônico de expiração comum a todos os lotes. Parâmetros propostos: `NOMOS_RERANKER_DEADLINE_SECONDS=30`, `NOMOS_RERANKER_QUEUE_WAIT_SECONDS=2`, `NOMOS_RERANKER_MAX_WAITERS=4`. Uma inferência ativa por processo. Readiness em `/health/ready` só aprova após carregar modelo/revisão esperados.

- [ ] Criar testes com relógio/transporte controlados: timeout acumulado entre lotes, conexão recusada, HTTP inválido, JSON inválido, cardinalidade errada, NaN e troca de revisão. Todos produzem erro controlado, sem evidência parcial e sem fallback permissivo.
- [ ] Confirmar falhas; converter erros esperados na fronteira para `RerankerUnavailable`, preservando a causa internamente e mensagem pública sem conteúdo da pergunta. Testar POST com HTTP 503 e SSE com evento de erro; não esperar status 503 depois de headers SSE enviados.
- [ ] Implementar deadline total e timeouts por chamada limitados ao tempo restante; verificar deadline após resposta também. Não adicionar retentativas automáticas. Falhas de configuração local continuam distinguíveis de indisponibilidade operacional nos diagnósticos internos.
- [ ] Deduplicar trechos idênticos apenas dentro da mesma pergunta; redistribuir cada score para todas as identidades originais. Não criar cache entre usuários/casos. Testar duas versões com mesmo texto e preservação de índices.
- [ ] Implementar admissão limitada, espera de fila com timeout e readiness com carregamento único. Medir espera separadamente de inferência; requisição expirada na fila não inicia cálculo. Documentar que timeout do cliente não interrompe uma inferência já iniciada e manter o trabalho abandonado limitado.
- [ ] Medir lotes de 8 e 16 com mesma entrada; só ampliar o limite do protocolo se o perfil indicar benefício e houver teste de memória/latência. Não presumir que transporte é o gargalo.
- [ ] Estender benchmark com `--output`, corpus de perguntas configurável, aquecimento explícito e contagem de sucessos/erros/timeouts. Preservar o requisito de caso confidencial para benchmark local. Executar no mínimo 100 consultas por política/nível de concorrência, com um e cinco clientes, além de ensaio frio separado. Comparar mesmas perguntas/hardware/modelos.
- [ ] Registrar p50/p95 por etapa, tempo total, throughput, memória e indisponibilidade. Meta proposta: reduzir média de reranking em 50% frente ao baseline reproduzido, sem piorar qualidade; se falhar, manter experimental. Rodar testes de serviço/cliente/chat/benchmark e commit `perf(reranker): bound latency and reuse duplicate passage scores`.

**Aceite:** carga limitada e falhas previsíveis mesmo que a meta de velocidade não seja atingida. Não usar apenas tempo do primeiro evento SSE como tempo de resposta.

## Tarefa 7 — Integração por escopo, validação e documentação (P1)

**Situação em 05/10 (branch `melhoria/integracao-politica-chat`):** implementados `NOMOS_RERANKER_SCOPES`, `NOMOS_RERANKER_PASSAGE_GATE` e `NOMOS_RERANKER_REORDER` (ordem da fusão, pontuando só as cinco evidências); perfis do portão por trecho no formato `{threshold, policy}`, em que `policy = gate_policy(config)` vincula o corte à política calibrada (ordenação, orçamento, menu, fusão, glossário, aspas); perfis numéricos antigos e perfis de outra política fazem o escopo abster-se; `retrieve` restringe as evidências às opções aprovadas antes da geração; o caminho contextual força o portão padrão; metadados `retrieval_policy`, `gate_policy` e `calibrated_profile`. O comparador emite `runtime_profile` por política. Suíte: **139 testes**. Perfis no formato novo emitidos e verificação de integração com serviços reais em [docs/experiments/2026-10-05-perfis-runtime](../../experiments/2026-10-05-perfis-runtime/README.md): decisões idênticas às anteriores; `retrieve` completo em 1,0–2,5 s com a política fusão + trecho. Regra de aprovação pela âncora do glossário (`NOMOS_GLOSSARY_APPROVAL`) medida em [docs/experiments/2026-10-05-aprovacao-glossario](../../experiments/2026-10-05-aprovacao-glossario/README.md): sem mudança nas positivas da política escolhida, corrige o caso manual da noventena e deixa uma negativa a mais chegar ao gerador na calibração. Pendentes: serviço simulado de reranker na CI, congelamento e decisão de promoção.

**Falta:** todos os passos abaixo. Documentos históricos de resultados não foram atualizados com ganhos novos, pois nenhuma medição real nova existe. A atualização atual registra progresso do plano e do desenho, não substitui o relatório final de implementação.

**Arquivos:** `ranking.py`, `hybrid.py`, `api/chat.py`, `.env.example`, `docker-compose.yml`, `backend/tests/test_hybrid.py`, `backend/tests/test_contextual.py`, `backend/tests/test_answer.py`, `scripts/smoke_stage45.py`, `.github/workflows/mvp.yml`, `docs/ajuste-recuperacao.md` e `docs/avaliacao-mvp.md`.

**Contrato:** `NOMOS_RERANKER_SCOPES=public,case,all` preserva escopos historicamente abrangidos quando a flag já existe; permitir seleção explícita `public` para ensaio gradual. `NOMOS_RERANKER_ENABLED=false` continua default. Escopo selecionado sem perfil válido resulta em abstenção; escopo não selecionado usa política padrão identificada nos metadados. Perfis novos precisam incluir a identidade da política/menu/orçamento além de modelo/revisão/escopo; perfis antigos não são promovidos automaticamente para uma política diferente.

- [x] Testar flag desligada, escopo não selecionado, perfil ausente, revisão divergente e erro de serviço. Confirmar que documentos privados de outro caso nunca alcançam inferência nem artefatos.
- [x] Testar perguntas diretas e contextuais separadamente. Preservar as regras contextuais atuais e declarar a política aplicada nos metadados; não fazê-las depender inadvertidamente de um perfil público. Uma mudança de suficiência contextual exige avaliação própria antes de ativar.
- [x] Integrar apenas a política escolhida pelas tarefas 4–6, mantendo métricas/experimentos fora do caminho normal. Testar compatibilidade das citações antigas e novos índices, confidencialidade e validação das afirmações.
- [ ] Adicionar serviço simulado determinístico de reranker ao ensaio descartável se necessário; a CI valida integração/erro/isolamento sem baixar modelos ou alegar qualidade de ranking. Executar suíte completa e ensaio de integração apropriado.
- [ ] Atualizar documentação distinguindo histórico v2/v3, nova política, resultados reproduzidos e metas não atingidas. Corrigir estado “sem commits”; separar hashes de manifesto/snapshot e publicar caminho durável dos artefatos. Não substituir números históricos por resultados não executados.
- [ ] Preparar avaliação de respostas com perguntas públicas ou casos sintéticos: citações estruturais, resposta indevida, afirmação sem suporte e abstenção indevida em campos separados. Rodar geração hospedada somente com egresso autorizado; revisão jurídica continua humana.
- [ ] Congelar configuração escolhida e perfis antes da avaliação independente. O responsável pelo conjunto final usa o fluxo existente de congelamento/avaliação fora do ajuste; o implementador não abre o teste privado para corrigir resultados.
- [ ] Fazer commit `feat(chat): select evaluated retrieval policy by scope`. Ativação operacional ocorre apenas se os critérios forem atendidos e houver decisão de promoção; rollback desliga a flag e recria a API, sem reindexar.

**Aceite:** política selecionada e identificável, isolamento/citações preservados, relatório de qualidade e latência com limitações. Se revisão ou evidência forem insuficientes, entregar o código com flag desligada e registrar exatamente a pendência.

## Verificação e limites deste plano

Comandos a partir da raiz, no Python 3.12 com dependências instaladas:

```bash
PYTHONPATH=backend/src python3 -m unittest discover -s backend/tests -v
git diff --check
```

Executar `scripts/smoke_stage45.py --project <projeto-descartavel>` após preparar o Compose isolado com embeddings simulados; nunca reaproveitar volumes de trabalho para ensaios destrutivos. Validar Compose sem imprimir segredos. Rodar `npm run build` em `frontend/` se o contrato consumido pela interface mudar. A CI existente inclui testes de etapas 2/3/6; preservá-los.

Não executar testes com inferência real para aprovar uma refatoração pura se a paridade determinística já foi verificada; usar modelos reais nas comparações de qualidade e latência. O pipeline simulado comprova funcionamento, não relevância.

O planejamento original foi feito por inspeção. Na execução parcial de 05/10/2026, foram rodados os testes registrados no início deste documento. Nenhuma inferência real, benchmark novo ou teste final foi executado nesta branch. A fila de 120 rascunhos foi preparada; as metas de qualidade e latência não foram demonstradas.
