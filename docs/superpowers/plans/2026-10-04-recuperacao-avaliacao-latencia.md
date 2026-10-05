# Recuperação, avaliação e latência — plano de implementação

> **Para execução:** usar `superpowers:executing-plans` para executar este plano tarefa por tarefa. Os passos usam checkboxes. Este documento é uma proposta; sua criação não inicia implementação nem ativa experimentos.

**Objetivo:** melhorar evidências entregues ao chat e reduzir latência com avaliação reproduzível, sem enfraquecer isolamento e citações.

**Arquitetura:** compartilhar a coleta pública entre runtime e avaliação; tornar menu e scores por trecho rastreáveis; separar seleção, suficiência e validação. Medir cada mudança antes de habilitar uma política por escopo.

**Tecnologias:** Python 3.12, FastAPI, SQLAlchemy, PostgreSQL/pgvector, HTTPX, modelo local existente, unittest e Docker Compose.

**Especificação:** [proposta de desenho](../specs/2026-10-04-recuperacao-avaliacao-latencia-design.md).

**Base:** commit `4a7826d`, branch `experimento/reranker-por-trecho`. Escopo confirmado pelo usuário: recuperação, avaliação e latência do chat. Sem estimativa de ganho garantido.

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

`1 → 2 → 3 → 4 → 5 → 6 → 7`. Preparação de exemplos humanos pode prosseguir enquanto a instrumentação é implementada. A tarefa 5 começa por diagnóstico e só modifica a etapa apontada pelos resultados.

Cada tarefa deve terminar com revisão do diff, testes específicos e commit próprio. Não modificar arquitetura ou corpus por conveniência durante a implementação. Não criar subagentes automaticamente.

## Tarefa 1 — Dataset e métricas sem ambiguidade (prioridade P0)

**Arquivos:** criar `backend/src/nomos/retrieval/eval_dataset.py` e `backend/tests/test_eval_dataset.py`; modificar `backend/src/nomos/retrieval/evaluate.py`, `scripts/comparar_reranker.py`, `backend/tests/test_retrieval_evaluate.py`, `scripts/freeze_eval.py`, `backend/tests/test_eval_freeze.py` e `backend/data/eval/review_queue.json`.

**Contratos:** `load_eval_examples(path: Path, *, allow_draft: bool = False) -> list[EvalExample]`. `EvalExample` carrega `id`, `split`, `question`, `supported`, `scope`, `vocabulary`, `group_id`, `review_status`, norma/artigo e âncora opcionais para compatibilidade histórica. Aceitar a fixture histórica, a fila revisada e as listas de desenvolvimento/calibração emitidas por `freeze_eval.py`. Rejeitar `final_test` e `.enc` nesse carregador.

- [ ] Criar testes: exemplo histórico sem âncora tem `passage_hit=None`; não entra no denominador de passagem; positivo novo aprovado exige âncora; negativo não recebe acerto por artigo; rascunho requer opção explícita; partição final é rejeitada.
- [ ] Executar `PYTHONPATH=backend/src python3 -m unittest discover -s backend/tests -p 'test_eval_dataset.py' -v`; confirmar falhas dos contratos novos antes de implementá-los.
- [ ] Implementar carregador/normalização; preservar os resultados históricos sob rótulos corretos. Dar IDs estáveis aos exemplos antigos na normalização, sem reescrever a fixture original.
- [ ] Estender validação de congelamento para `group_id` quando presente, mantendo a separação existente por dispositivo e compatibilidade do formato antigo. Testar que paráfrases do mesmo grupo não cruzam partições.
- [ ] Preparar fila pública de 60 exemplos de desenvolvimento e 60 de calibração, 30 positivos/30 negativos por partição, sem marcar aprovação automática. Distribuir positivos entre formulação literal, paráfrase e vocabulário técnico; negativos entre fora do domínio, legislação ausente e assunto constitucional próximo sem resposta suficiente. Reconciliar com os 24 exemplos existentes; preservar IDs e revisão.
- [ ] Validar âncoras no snapshot e produzir lista de pendências para revisão humana. As seis negativas jurídicas existentes continuam rascunhos até revisão; não inventar resultados de suporte.
- [ ] Rodar testes de dataset, avaliação e congelamento; revisar e fazer commit `feat(eval): distinguish article and passage metrics`.

**Aceite:** `5/6` histórico identificado como artigo; denominadores por passagem explícitos; nenhum rascunho apresentado como validado. Falta de revisão humana impede promoção, não impede implementar as tarefas técnicas seguintes.

## Tarefa 2 — Coleta pública compartilhada e trilha de perdas (P0)

**Arquivos:** criar `backend/src/nomos/retrieval/public_candidates.py`, `backend/src/nomos/retrieval/trace.py`, `backend/tests/test_public_candidates.py` e `backend/tests/test_retrieval_trace.py`; modificar `hybrid.py`, `scripts/comparar_embeddings.py`, `scripts/comparar_reranker.py` e `backend/tests/test_hybrid.py`.

**Contratos:** `collect_public(conn: Connection, question: str, *, index_id: str, vector: list[float], config: RetrievalConfig) -> PublicCandidates`; `PublicCandidates` contém listas `exact`, `conjunctive`, `lexical`, `dense`. `RetrievalTrace` registra etapas com IDs ordenados, hashes e tempos; `retrieve(..., trace: RetrievalTrace | None = None)` mantém retorno e comportamento atuais quando omitido.

- [ ] Criar teste de paridade: mesmos registros SQL e configuração produzem listas, fusão e decisão iguais no avaliador e runtime. Testar que `require_case` continua antes da inferência e que consultas privadas continuam sob RLS.
- [ ] Rodar os testes novos e observar a falha por ausência do contrato; extrair SQL público sem alterar filtros, limites, desempate ou conversão de similaridade.
- [ ] Adaptar os dois comparadores para a coleta compartilhada; manter transação pública somente-leitura. A normalização não pode depender de `.env` para decidir o baseline.
- [ ] Registrar união inicial, ordem pós-fusão, entrada do reranker, saída do reranker, top 5, menu e decisão. Tempos separados: embedding, SQL, fusão, menu, reranking e suficiência. Não inserir diagnóstico completo no JSON público do chat.
- [ ] Testar perdas distintas com fixtures: âncora ausente da união; fora dos 30; presente nos 30 mas fora do top 5; presente no chunk mas fora do menu; presente no menu mas bloqueada. Resultado sem âncora permanece indeterminado.
- [ ] Executar testes específicos e `test_hybrid.py`; registrar paridade real em banco descartável antes do commit `refactor(retrieval): share public candidate collection and trace stages`.

**Aceite:** refatoração preserva IDs/ordem/decisão para entradas fixas; cada falha das 18 perguntas pode receber uma etapa comprovada, sem inferir ausência inicial apenas pelo top 5.

## Tarefa 3 — Menu único e scores por opção literal (P0)

**Arquivos:** criar `backend/src/nomos/retrieval/evidence_menu.py` e `backend/tests/test_evidence_menu.py`; modificar `models.py`, `answer.py`, `reranker.py`, `ranking.py`, `backend/tests/test_answer.py`, `backend/tests/test_reranker.py` e `backend/tests/test_ranking.py`.

**Contratos:** `QuoteOption(index: int, text: str, sha256: str)` e `EvidenceMenu(candidate_id: str, source_version_id: str, options: tuple[QuoteOption, ...])`; `build_menu(candidate: Candidate) -> EvidenceMenu` preserva inicialmente as regras atuais de seis opções. `PassageScore(candidate_id: str, quote_index: int, quote_sha256: str, score: float, model: str, revision: str)` identifica exatamente o trecho pontuado. Manter os campos agregados antigos de `Candidate` durante a migração.

- [ ] Testar que menu enviado ao modelo, menu do gerador e resolução de `quote_index` são idênticos. Testar hash/versão divergente, menu vazio, fragmento curto, opção após a sexta posição e mesmo texto em dois documentos distintos.
- [ ] Executar `test_evidence_menu.py` para confirmar falha; extrair a construção de opções para o módulo sem importar `answer.py` de volta. Manter `literal_options` como adaptador compatível para consumidores existentes.
- [ ] Preservar todos os scores e índices, sem mutar candidatos originais. O resumo pode continuar exibindo o máximo, mas a decisão detalhada identifica as opções aprovadas.
- [ ] Implementar decisão experimental por trecho que devolve `approved_quotes` e motivo de abstenção; artigos explícitos filtram elegibilidade antes do score. A métrica exige que a âncora esteja em uma opção aprovada, além de manter a métrica histórica de presença + portão aberto separadamente.
- [ ] Para geração experimental, manter índices estáveis e restringir opções elegíveis ao conjunto aprovado. Resolver as citações contra o menu original e rejeitar seleção de opção não aprovada. Não alterar o caminho padrão desligado.
- [ ] Testar que score alto de opção errada não dá crédito à opção esperada de score baixo; número correto de artigo com tema errado não passa sem score elegível. Rodar testes de menu, resposta, ranking e reranker; commit `feat(retrieval): track scored and approved quote options`.

**Aceite:** qualquer passagem contabilizada como aprovada pode ser rastreada ao texto, versão, índice e score que justificaram a decisão. A decisão continua sendo relevância, não prova de interpretação jurídica.

## Tarefa 4 — Comparação controlada e artefatos duráveis (P0)

**Arquivos:** criar `backend/src/nomos/retrieval/experiments.py`, `backend/tests/test_retrieval_experiments.py` e `docs/experiments/README.md`; modificar `scripts/comparar_reranker.py`, `reranker_evaluate.py` e `backend/tests/test_reranker.py`.

**Contratos:** `ExperimentPolicy(ordering: Literal['fusion','reranker'], gate: Literal['lexical','passage'], candidate_limit: int)`; `evaluate_policy(example: EvalExample, candidates: list[Candidate], *, policy: ExperimentPolicy, config: RetrievalConfig) -> dict`. `write_report(report: dict, output_dir: Path) -> Path` gera JSON e manifesto sem sobrescrever uma execução anterior.

- [ ] Criar testes das quatro ablações, reaproveitando a mesma coleta e os mesmos scores. Testar que modo `fusion/passage` preserva a ordem da fusão e só avalia os trechos das cinco evidências selecionadas.
- [ ] Rodar testes novos para confirmar falha; implementar a matriz fusão/lexical, reranker/lexical, fusão/trecho e reranker/trecho. Calibrar apenas na calibração; nunca ajustar a partir de desenvolvimento ou das 18 perguntas dentro do algoritmo de limiar.
- [ ] Preservar o critério explícito de `choose_threshold`: minimizar falsas liberações, depois falsas abstenções, depois limiar. Publicar distribuição de scores, negativos mais próximos e distância ao corte. Não adicionar uma margem arbitrária como se fosse calibrada.
- [ ] Acrescentar `--dataset`, `--output-dir` e `--allow-draft` ao comparador. Identificar resultados com rascunhos como exploratórios. Para orçamento alterado, recalibrar e registrar novo fingerprint.
- [ ] Salvar em `docs/experiments/<run-id>/` apenas experimentos públicos/sintéticos: commit e indicador de árvore suja, SHA-256 do manifesto e do snapshot em campos distintos, índice, chunker, modelos/revisões, dataset, política/menu, hardware/threads, tempos, scores, ganhos e perdas por pergunta. Hash canônico de conteúdo determinístico exclui tempos e data.
- [ ] Testar que relatório sem âncora não infla recall, que nenhuma opção não aprovada conta como aprovada e que repetir a execução com entradas fixas preserva decisões/hashes determinísticos. Proibir exportação pública de casos reais.
- [ ] Executar testes, produzir um relatório sintético completo e commit `feat(eval): compare ranking and gate independently`.

**Aceite:** quatro políticas comparáveis; dados brutos persistentes; calibração rotulada como ajuste. Não reconstruir ficticiamente o JSON histórico perdido de `/tmp`.

## Tarefa 5 — Corrigir perdas comprovadas na seleção (P1)

**Arquivos principais:** `ranking.py`, `reranker.py`, `public_candidates.py`, `.env.example`, `docker-compose.yml`, `backend/tests/test_ranking.py`, `backend/tests/test_hybrid.py` e `backend/tests/test_reranker.py`. `evidence_menu.py` só muda se houver perda de menu demonstrada. `chunking.py`/`index_corpus.py` não mudam nesta entrega.

**Contrato:** adicionar `reranker_candidate_limit: int = 30` a `RetrievalConfig`, validado inicialmente em 10, 20 e 30 para os ensaios; o valor participa da identidade. Manter seis opções completas por candidato.

- [ ] Gerar uma tabela das seis falhas exploratórias restantes com sua primeira etapa de perda e trecho esperado. Se o gabarito for ambíguo, registrar necessidade de revisão em vez de alterar ranking para satisfazê-lo.
- [ ] Criar testes de orçamento: limite respeitado, ordem determinística, artigo explícito preservado e nenhum candidato além do orçamento recebe score fictício. Rodar para confirmar falha e implementar o parâmetro.
- [ ] Comparar 10/20/30 candidatos no desenvolvimento e recalibrar os cortes por variante. Publicar recall na entrada do reranker, no top 5/menu e aprovação correta, junto com custo.
- [ ] Se a perda ocorrer antes do reranker, preparar um experimento separado de limite de coleta ou diversidade, mudando um fator por rodada. Se ocorrer no menu, criar primeiro um teste com a âncora omitida e comparar uma política alternativa de extração mantendo literalidade e índices coerentes. Não aplicar as duas alterações juntas.
- [ ] Se a evidência exigir mudança de chunking, encerrar esta tarefa com diagnóstico e um plano separado de índice sombra/rollback; não reindexar o corpus ativo.
- [ ] Selecionar somente uma variante com benefício medido ou manter o padrão. Registrar os casos que pioraram, rodar os testes afetados e commit `feat(retrieval): make reranking budget measurable`.

**Aceite:** cada mudança comportamental tem uma perda demonstrada, um teste de regressão e comparação pareada. É aceitável concluir que reduzir o orçamento não compensa.

## Tarefa 6 — Deadline, fila e otimização de CPU (P1)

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

**Arquivos:** `ranking.py`, `hybrid.py`, `api/chat.py`, `.env.example`, `docker-compose.yml`, `backend/tests/test_hybrid.py`, `backend/tests/test_contextual.py`, `backend/tests/test_answer.py`, `scripts/smoke_stage45.py`, `.github/workflows/mvp.yml`, `docs/ajuste-recuperacao.md` e `docs/avaliacao-mvp.md`.

**Contrato:** `NOMOS_RERANKER_SCOPES=public,case,all` preserva escopos historicamente abrangidos quando a flag já existe; permitir seleção explícita `public` para ensaio gradual. `NOMOS_RERANKER_ENABLED=false` continua default. Escopo selecionado sem perfil válido resulta em abstenção; escopo não selecionado usa política padrão identificada nos metadados. Perfis novos precisam incluir a identidade da política/menu/orçamento além de modelo/revisão/escopo; perfis antigos não são promovidos automaticamente para uma política diferente.

- [ ] Testar flag desligada, escopo não selecionado, perfil ausente, revisão divergente e erro de serviço. Confirmar que documentos privados de outro caso nunca alcançam inferência nem artefatos.
- [ ] Testar perguntas diretas e contextuais separadamente. Preservar as regras contextuais atuais e declarar a política aplicada nos metadados; não fazê-las depender inadvertidamente de um perfil público. Uma mudança de suficiência contextual exige avaliação própria antes de ativar.
- [ ] Integrar apenas a política escolhida pelas tarefas 4–6, mantendo métricas/experimentos fora do caminho normal. Testar compatibilidade das citações antigas e novos índices, confidencialidade e validação das afirmações.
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

Este plano foi produzido por inspeção de código, testes e documentos. Nenhuma inferência, benchmark, teste final ou suíte completa foi executada para criar o plano. As metas de amostra e latência são propostas de trabalho, não resultados alcançados.
