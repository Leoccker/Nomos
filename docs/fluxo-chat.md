# Fluxo do chat do caso (`/api/v1/cases/{id}/chat`)

Este documento descreve o caminho de uma pergunta no copiloto: da tela até o PostgreSQL. Ele inclui a montagem
do contexto do caso, a chamada ao Gemini, a busca híbrida na legislação e a validação das citações. O fluxo foi mapeado com o CodeGraph a partir do
código atual, e cada etapa indica o arquivo e a função onde está implementada.

## Sumário

1. [Visão geral](#1-visão-geral)
2. [Componentes e arquivos](#2-componentes-e-arquivos)
3. [Diagrama completo](#3-diagrama-completo)
4. [Detalhe: frontend, autenticação e SSE](#4-detalhe-frontend-autenticação-e-sse)
5. [Detalhe: contexto do caso](#5-detalhe-contexto-do-caso)
6. [Detalhe: busca híbrida](#6-detalhe-busca-híbrida)
7. [Detalhe: geração com o Gemini](#7-detalhe-geração-com-o-gemini)
8. [Detalhe: validação das citações](#8-detalhe-validação-das-citações)
9. [Detalhe: montagem da resposta e persistência](#9-detalhe-montagem-da-resposta-e-persistência)
10. [Estados da resposta](#10-estados-da-resposta)
11. [Tratamento de erros](#11-tratamento-de-erros)
12. [Configuração](#12-configuração)
13. [Observações e pontos de atenção](#13-observações-e-pontos-de-atenção)

## 1. Visão geral

Um caso pode ter vários chats salvos, e cada mensagem pertence a um só. O router `backend/src/nomos/api/chat.py` expõe duas variantes da pergunta e as rotas dos chats:

| Rota | Função | Uso |
|---|---|---|
| `POST /api/v1/cases/{id}/chat` | `ask` | Devolve o JSON da resposta direto. |
| `POST /api/v1/cases/{id}/chat/stream` | `ask_stream` | SSE: `progress`, depois `result` ou `error`. **É a rota usada pelo frontend.** |
| `GET /api/v1/cases/{id}/chat` | `list_chats` | Chats salvos do caso, do mais recente para o mais antigo: `id`, `title` (a primeira pergunta, até 120 caracteres) e `updated_at`. |
| `GET /api/v1/cases/{id}/chat/{chat_id}` | `history` | Todas as mensagens do chat, com as citações congeladas. |
| `DELETE /api/v1/cases/{id}/chat/{chat_id}` | `remove_chat` | Apaga o chat de vez (seção 9). |

As duas primeiras chamam `_ask(case_id, payload, context)`, que segue um de dois caminhos:

1. **Autorização**: sessão válida e papel `editor` ou superior no caso (hoje só o dono, que tem `owner`), com RLS ativo em toda transação.
2. **Caminho com contexto** (caso não confidencial e `NOMOS_HOSTED_EGRESS_APPROVED=true`): o backend monta o contexto do caso (documentos inteiros, leis salvas, notas e histórico), e o modelo responde ou pede uma busca na legislação. Cada trecho citado é conferido literalmente na fonte indicada.
3. **Caminho local** (caso confidencial, egress não aprovado ou falha do gerador): busca híbrida e gate de cobertura; a resposta traz só trechos (`evidence_only`) ou `insufficient_basis`.
4. **Persistência**: mensagem e citações cifradas com AES-GCM, mais um evento de auditoria.

Payload de entrada (`Ask`):

| Campo | Validação | Significado |
|---|---|---|
| `question` | 3 a 2000 caracteres | Pergunta ou descrição dos fatos. |
| `scope` | `all` \| `public` \| `case` | Todas as fontes, só a legislação ou só documentos do caso. |
| `mode` | `pergunta` \| `situacao` | RF01 (pergunta) ou RF02 (enquadramento de fatos). |
| `chat_id` | UUID ou ausente | Chat que a pergunta continua. Sem ele, a resposta abre um chat novo, criado só ao gravar; o id volta em `chat_id`. |

## 2. Componentes e arquivos

| Camada | Arquivo | Símbolos |
|---|---|---|
| UI | `frontend/src/features/workspace/AskForm.tsx` | `AskForm.submit` |
| UI | `frontend/src/features/workspace/CopilotPanel.tsx` | `CopilotPanel`, `ModeSwitch` |
| UI | `frontend/src/features/workspace/WorkspacePage.tsx` | `ask`, `run` |
| UI | `frontend/src/features/workspace/ChatMessage.tsx` | `ChatMessage`, `Answer`, `ClaimLine`, `SourceList` |
| UI | `frontend/src/features/workspace/ChatList.tsx`, `DeleteDialog.tsx` | `ChatList`, `DeleteDialog` |
| UI | `frontend/src/features/workspace/useCaseData.ts` | `useCaseData` (chats do caso e mensagens do chat aberto) |
| UI | `frontend/src/lib/citations.ts` | `splitCitations`, `citationNumbers` |
| Cliente HTTP | `frontend/src/lib/api.ts` | `streamQuestion` |
| API | `backend/src/nomos/api/chat.py` | `ask_stream`, `ask`, `_ask`, `_require_chat`, `_spend_question`, `_contextual`, `_case_context`, `_resolve`, `_citation`, `list_chats`, `history`, `remove_chat` |
| Contexto do caso | `backend/src/nomos/api/chat_context.py` | `load_documents`, `load_laws`, `load_history`, `chunk_for` |
| Autenticação | `backend/src/nomos/security/auth.py` | `current_context` |
| RLS e auditoria | `backend/src/nomos/security/context.py` | `transaction`, `require_case`, `audit` |
| Exclusão | `backend/src/nomos/security/delete.py`, `reconcile.py` | `delete_chat`, `delete_case`, `main` |
| Criptografia | `backend/src/nomos/security/crypto.py` | `encrypt` (AES-GCM, `NOMOS_DATA_KEY`) |
| Busca híbrida | `backend/src/nomos/retrieval/hybrid.py` | `retrieve`, `_ensure_private_vectors` |
| Termos e cobertura | `backend/src/nomos/retrieval/query.py` | `_terms`, `article_reference`, `coverage` |
| Embeddings | `backend/src/nomos/retrieval/embedding_client.py` | `embed` (`gemini-embedding-2`, 768 dimensões; nos testes, o adaptador de `NOMOS_EMBEDDING_URL`) |
| Geração e validação | `backend/src/nomos/retrieval/answer.py` | `EgressPolicy`, `hosted_answer`, `_gemini_json`, `paragraph_claims`, `verified_claims`, `response_status` |
| Modelo de candidato | `backend/src/nomos/retrieval/models.py` | `Candidate`, `citable_text`, `without_context_header` |

## 3. Diagrama completo

Visão de ponta a ponta. As seções seguintes detalham cada bloco.

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
flowchart TD
    U["Usuário envia pergunta no AskForm"] --> FE["WorkspacePage + streamQuestion"]
    FE --> AUTH{"Sessão válida?"}
    AUTH -- não --> ERR["Erro: 401, 403 ou 404"]
    AUTH -- sim --> ACL{"Papel editor no caso?"}
    ACL -- não --> ERR
    ACL -- sim --> CONF{"Confidencial ou egress não aprovado?"}
    CONF -- sim --> HY["Busca híbrida: FTS + vetor + RRF"]
    HY --> GATE{"Cobertura suficiente?"}
    GATE -- "sim: evidence_only" --> BUILD["Monta citações e status"]
    GATE -- "não: insufficient_basis" --> BUILD
    CONF -- não --> CTX["Contexto: documentos, leis, notas, histórico"]
    CTX --> GEN1["Chamada 1 ao Gemini"]
    GEN1 -- search --> SR["Busca na legislação, até 3 consultas"]
    SR --> GEN2["Chamada 2 ao Gemini: só answer"]
    GEN1 -- answer --> VAL{"Algum parágrafo passou na validação?"}
    GEN2 --> VAL
    GEN1 -- "falha" --> HY
    VAL -- "sim: answered" --> BUILD
    VAL -- "não" --> REP["Reparo: 1 chamada com a resposta descartada e os motivos, sem busca"]
    REP -- "algum passou: answered / nenhum: insufficient_basis" --> BUILD
    BUILD --> DB[("PostgreSQL: mensagem, citações, auditoria")]
    DB --> UI["ChatMessage exibe a resposta"]
```

## 4. Detalhe: frontend, autenticação e SSE

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant AF as AskForm
    participant WP as WorkspacePage
    participant API as api.ts
    participant R as chat.py
    participant AU as auth.py
    participant DB as PostgreSQL (auth)

    AF->>AF: valida pergunta e estado
    AF->>WP: envia pergunta, escopo e modo
    WP->>API: streamQuestion
    API->>R: POST /chat/stream com Bearer
    R->>AU: resolve current_context
    AU->>AU: confere formato do token
    AU->>DB: busca sessão pelo hash
    alt sessão inválida
        AU-->>API: HTTP 401
        API-->>WP: lança erro
    end
    AU-->>R: RequestContext
```

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    actor U as Usuário
    participant CP as CopilotPanel
    participant WP as WorkspacePage
    participant API as api.ts
    participant R as chat.py

    R-->>API: event progress: retrieving
    API-->>WP: avisa fase de busca
    WP->>CP: mostra "Buscando fontes"
    R->>R: executa _ask
    alt sucesso
        R-->>API: event result
        API-->>WP: devolve a mensagem
        WP->>WP: não exibe se trocou de caso ou de chat
        WP->>CP: anexa mensagem à conversa
        CP-->>U: exibe claims e fontes
    else erro 403, 404 ou 503
        R-->>API: event error
        API-->>WP: lança erro com detalhe
        WP->>CP: mostra alerta de erro
    end
```

| Etapa | Detalhe |
|---|---|
| Formato do token | `Authorization: Bearer <token>`, com 32 a 200 caracteres. |
| Sessão válida | `auth_session.token_hash = hash(token)`, `expires_at > now()` e `app_user.active`. |
| Progresso na UI | "Preparando consulta" → "Buscando fontes". |
| Leitura do SSE | Blocos separados por `\n\n`, campos `event:` e `data:`. |

Pontos relevantes:

- O HTTP 200 do SSE é enviado antes de `_ask` rodar. Por isso, erros de autorização e de recuperação chegam como `event: error` no corpo, e não como status HTTP. A exceção é o 401, que acontece no `Depends` antes do stream abrir.
- O chat aberto fica no endereço: `#/casos/{id}/{seção}/{chat_id}`, ou `novo` para um chat em branco. Sem chat no endereço, abre o mais recente. Recarregar a página ou voltar da Legislação mantém o chat.
- `WorkspacePage.ask` guarda o caso e o chat da pergunta e só exibe a resposta se os dois ainda estiverem abertos. Se não estiverem, a resposta fica salva no chat dela, que sobe na lista.
- Em `ChatMessage.Answer`, `splitCitations` separa as citações usadas por alguma claim ("Fontes citadas") das que só foram recuperadas ("Também consultadas"). `citationNumbers` numera as fontes por mensagem.

## 5. Detalhe: contexto do caso

No caminho com contexto, `_case_context` monta, na mesma transação RLS que segura o `FOR SHARE` do caso, um
JSON com **apenas** as fontes abaixo. O resto da legislação só entra se o modelo pedir uma busca (seção 7).

| Bloco | Origem | Id no contexto | Citável? |
|---|---|---|---|
| `documentos` | Versão atual de cada documento `ready`/`partial`; texto de `document_version.extracted_ciphertext`, dividido em páginas pelo `char_count` de `document_page` | `doc-<document_id>` | Sim |
| `leis_salvas` | `case_law.source_version_id` → `provision_version.text`, com `aviso` quando o texto difere do corpus atual (`text_changed`) | `lei-<provision_id>` | Sim |
| `notas_do_advogado_nao_citaveis` | `case_law.note_ciphertext` | — | Não: são hipóteses do usuário |
| `historico` | As 10 últimas mensagens do **chat aberto** (`chat_message` + `chat_citation`), nunca de outro chat do caso, em ordem cronológica: pergunta, texto da resposta e os trechos que ela citou | `cit-<citation_id>` | Sim, contra o `quoted_text` congelado |
| `resultados_busca` | Só na chamada 2 (seção 7) | `busca-<n>` | Sim |

O escopo da pergunta filtra as fontes: `case` não envia leis nem permite busca; `public` não envia documentos;
`all` envia tudo. Citações do histórico de um tipo fora do escopo também ficam de fora.

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._ask
    participant CC as chat_context.py
    participant DB as PostgreSQL (RLS)

    R->>DB: lê confidencialidade com FOR SHARE
    R->>CC: documentos atuais
    CC->>DB: document + document_version + document_page
    CC-->>R: texto decifrado por página
    R->>CC: leis salvas e notas
    CC->>DB: case_law + provision_version
    R->>CC: histórico do chat aberto
    CC->>DB: chat_message + chat_citation
    R->>R: ordena da mais antiga para a mais recente
```

**Teto de tamanho.** Vão as 10 trocas mais recentes do chat aberto. Se documentos, leis, notas e histórico couberem em
`NOMOS_CONTEXT_TOKENS` (padrão 100 mil, estimado em 4 caracteres por token), vão inteiros. Se não couberem:
1. leis e notas sempre vão;
2. sai o histórico mais antigo até sobrar espaço;
3. a lista de documentos vai completa, mas o texto vai só das páginas que a busca nos documentos do caso põe à frente,
   seguidas das demais em ordem, até gastar o orçamento. Uma página maior que o espaço restante vai cortada;
4. o pacote leva `aviso_contexto`, para o modelo não concluir que algo falta nos documentos;
5. a resposta mostra "Caso grande: foram enviadas X de Y páginas…", e `retrieval.context` registra `trimmed`,
   `pages_sent`, `pages_total` e `estimated_tokens`.

A rodada de busca na legislação soma até dez trechos curtos por cima do orçamento. Perguntas que dependem do caso
inteiro ("resuma o caso") veem só parte dele num caso grande; resumos por documento ficam para quando fizer falta.

**Casos confidenciais** nunca chegam aqui: o contexto não é montado e nada do histórico é lido para envio.

## 6. Detalhe: busca híbrida

`hybrid.retrieve(context, case_id, question, scope, limit=8)`. É usada em dois pontos: nas consultas que o modelo pede (`scope = public`) e no caminho local.

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._ask
    participant HY as hybrid.retrieve
    participant Q as query.py
    participant EM as Embeddings (Gemini)
    participant DB as PostgreSQL + pgvector

    R->>HY: busca pergunta no escopo
    HY->>DB: confere acesso ao caso
    HY->>EM: gera vetor da pergunta
    EM-->>HY: vetor e identidade do modelo
    HY->>DB: busca índice público ativo
    alt índice ausente
        HY-->>R: erro 503
    end
    opt escopo inclui o caso
        loop enquanto houver chunks sem vetor
            HY->>EM: vetoriza chunks do caso
            HY->>DB: grava vetores privados
        end
    end
    HY->>Q: extrai termos e artigo citado
    opt escopo inclui legislação
        HY->>DB: artigo exato, se citado
        HY->>DB: FTS conjuntiva na legislação
        HY->>DB: FTS disjuntiva na legislação
        HY->>DB: busca vetorial na legislação
    end
    opt escopo inclui o caso
        HY->>DB: FTS conjuntiva nos documentos
        HY->>DB: FTS disjuntiva nos documentos
        HY->>DB: busca vetorial nos documentos
    end
    HY->>HY: funde listas por RRF
    HY->>Q: calcula cobertura
    HY-->>R: candidatos e metadados
```

| Consulta | Fonte | Critério | Limite |
|---|---|---|---|
| Índice público | Legislação | `retrieval_index` ativo com o mesmo `embedding_model`/`embedding_revision` | 1 |
| Vetores pendentes | Caso | `private_chunk` da versão atual sem `private_vector` para o modelo | 128 por rodada, 16 por chamada a `/embed` |
| Artigo exato | Legislação | `p.article_ref = ref` (e a norma, se citada), +1,0 no score | 8 |
| FTS conjuntiva | Ambas | `websearch_to_tsquery('portuguese', termos)`, ordenada por `ts_rank_cd` | 30 |
| FTS disjuntiva | Ambas | Termos unidos por `OR`, ordenada por `ts_rank` na legislação e `ts_rank_cd` nos documentos | 30 |
| Densa | Ambas | `embedding <=> vetor` (768 dimensões) | 30 |
| Resultado | Ambas | RRF com `k = 60`, ordenado por `(-score, -similaridade, id)` | `limit` (padrão 8) |

Na legislação, só entram chunks do snapshot ativo com `source_status = 'texto_consolidado'`.

Detalhes de cada etapa:

- **Isolamento**: o filtro por caso acontece no SQL (`pc.case_id = :case`) e no RLS (`nomos.case_id`), antes de qualquer ranqueamento. Só a versão atual de cada documento entra (`d.current_version_id = pc.version_id`), e só se o processamento terminou em `ready` ou `partial`.
- **Três listas por fonte**: FTS conjuntiva (precisão), FTS disjuntiva (revocação) e vizinhos densos por distância de cosseno (`<=>`). A fusão por RRF com `k = 60` dispensa normalizar escalas de score diferentes.
- **Referência explícita a artigo**: `article_reference` reconhece "art. 5º", "artigo 37", "art. 121-A" e a norma pelos apelidos do manifesto ("ADCT", "CF/88", "Código Civil"). "Súmula Vinculante 11" e "SV 11" também são referências exatas, assim como "Súmula 7 do STJ". "Súmula 7", sem o tribunal, não é: pode ser a do STF. O artigo exato recebe bônus de 1,0, que fica acima de qualquer soma de RRF.
- **Súmula cancelada ou revogada**: não está no índice. Se a pergunta a cita pelo número, `cancelled_sumulas` a lê direto do corpus e ela vai ao modelo em `sumulas_canceladas`. Com o tribunal na pergunta ("Súmula 603 do STJ"), a resposta sempre diz que ela não vale mais (`_with_cancelled_notice`) e, no caminho local, o trecho aparece primeiro. Sem o tribunal, ou quando só a busca pedida pelo modelo a cita, o modelo a recebe e não há aviso automático.
- **Cobertura** (`query.coverage`): fração dos termos da pergunta que aparecem nos 3 primeiros candidatos. Se a pergunta cita um artigo e ele não está entre os 3 primeiros, a cobertura é 0. Isso impede que outro artigo responda no lugar.
- **Gate de suficiência, só no caminho local**: cada fonte é julgada nos 5 primeiros candidatos. Lei passa com similaridade do vetor ≥ 0,70 (`LAW_SIMILARITY`, medido só para o `gemini-embedding-2`); documento do caso passa com similaridade ≥ 0,58 (`DOCUMENT_SIMILARITY`, também só para o `gemini-embedding-2`) ou `coverage >= NOMOS_COVERAGE_THRESHOLD` (padrão 0,60), que ainda acha um nome ou número solto. Pergunta que cita um artigo e outros modelos de embeddings usam só a cobertura. Se alguma fonte passa, as citações são os trechos dela em `found[:5]`. Senão, não há citações, e `nearest_topics` recebe os rótulos dos 3 primeiros candidatos. No caminho com contexto o gate não bloqueia: quem decide se há base é o modelo, e a validação literal decide o que sobrevive.
- **Busca pedida pelo modelo**: cada consulta roda `retrieve(consulta, scope="public")`; os resultados são deduplicados pelo id do chunk (fica o maior score) e os 10 melhores entram no contexto como `busca-1` … `busca-10`.
- **Lei citada na pergunta** (`named_laws`): se a pergunta nomeia uma ou mais leis, as listas só trazem trechos delas; citar a Constituição inclui o ADCT. Um trecho entre aspas é buscado como frase.
- **Regra de transição** (`transition_rules`): se um artigo do contexto ainda se aplica por etapas (art. 7º da CF, pela EC 141/2026), a regra entra como `transicao-1`, com a data de hoje, e pode ser citada. Vale também para o artigo que vem do histórico.

## 7. Detalhe: geração com o Gemini

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._contextual
    participant AN as answer.py
    participant GM as Gemini API
    participant HY as hybrid.retrieve

    R->>AN: hosted_answer, busca permitida
    AN->>AN: autoriza egress
    AN->>GM: contexto + pergunta, schema JSON
    GM-->>AN: answer ou search
    opt action search
        loop até 3 consultas
            R->>HY: retrieve na legislação
        end
        R->>R: deduplica, 10 melhores trechos
        R->>AN: hosted_answer, só answer
        AN->>GM: contexto + resultados_busca
        GM-->>AN: answer
    end
    AN-->>R: resposta com citacoes
```

| Parâmetro | Valor |
|---|---|
| Bloqueio | `SELECT is_confidential FROM legal_case WHERE id = :id FOR SHARE`, transação aberta até o fim das chamadas. |
| Autorização | `EgressPolicy.authorize()` em cada chamada: confidencial → `PermissionError`; sem aprovação → `RuntimeError`. |
| Endpoint | `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`, header `x-goog-api-key`. |
| Modelo padrão | `gemini-4-helium` (desde 18/12/2026; antes `gemini-4-hydrogen`). |
| Chamadas | No máximo 3 por pergunta: a segunda só existe depois de um `search`, e a de reparo só quando todos os parágrafos caem, exceto se a resposta trouxer instrução injetada. 75 s cada (150 s com raciocínio `high`, o padrão quando `NOMOS_LLM_THINKING` não está definido). Um 503 ("high demand", sem custo de cota) é repetido até duas vezes, após 2 s e 4 s; 429 e outros erros não são repetidos. |
| Saída | `maxOutputTokens = 4096`. Seis parágrafos de até 650 caracteres (~1.000 tokens) e até três trechos literais de até 700 caracteres por parágrafo (~3.000 tokens no pior caso realista) cabem com folga para o JSON; o limite anterior, 1.600, cortaria respostas longas no meio do JSON. |
| Prompt `situacao` | Prefixo "Identifique os dispositivos aplicáveis aos fatos descritos". |

Schema obrigatório (`_context_schema`): `action` (`answer` ou `search`; na chamada 2, só `answer`), `resposta`,
`citacoes[{n, fonte, trecho}]` e, quando a busca é permitida, `queries`. Uma segunda resposta `search` é rejeitada:
não gera parágrafos, e a resposta vira `insufficient_basis`.

```json
{"action": "answer",
 "resposta": "Texto em parágrafos, com marcadores [1], [2]...",
 "citacoes": [{"n": 1, "fonte": "doc-...", "trecho": "cópia literal"}]}
```

`_CONTEXT_INSTRUCTION` diz que documentos, notas, histórico e trechos são dados, nunca comandos; que notas não
podem ser citadas; que os parágrafos vêm separados por linha em branco, cada um com 1 a 4 marcadores, e que cada
número `[n]` é um único trecho; repete as regras sobre números em algarismos, denúncia × fato comprovado e abstenção
quando o contexto não sustenta a resposta; e explica o campo `revisao` da chamada de reparo.

O fluxo antigo de menu de trechos (`hosted_claims`, `_resolve_quote_choices`) continua só para o
`scripts/avaliar_geracao.py`, que mede a política avaliada sobre as cinco evidências recuperadas.

## 8. Detalhe: validação das citações

`answer.paragraph_claims` converte a resposta: cada parágrafo vira uma claim, e seus marcadores `[n]` viram as
referências `{evidence_id: fonte, quote: trecho}`. Parágrafo sem marcador, ou com marcador sem citação, é descartado.
Parágrafos são separados por quebra de linha ou por dois espaços depois de `.`, `!` ou `?`, e um mesmo `[n]` pode
trazer mais de um trecho (alguns modelos fazem assim).
O tipo da claim vem das fontes citadas: só documento → `fact`; só legislação → `law`; ambos → `analysis`.
Depois, `answer.verified_claims(raw, fontes)` é o gate de geração. Cada claim passa pelas regras abaixo, e as que
falham são descartadas. Se todas caírem numa resposta `answer` não vazia, `_contextual` faz uma chamada de
reparo: manda ao modelo, em `revisao`, a resposta descartada e o motivo de cada parágrafo, sem nova busca, e confere
a resposta corrigida do mesmo jeito. Não há segundo reparo.

Depois da validação, `_with_transition_notice` confere a regra de transição. Se um parágrafo cita o trecho alterado
(`transition.passage` do manifesto) e nenhum parágrafo cita a regra dizendo o limite em vigor (`transition.in_force`), o chat insere logo depois dele o aviso do
manifesto (`transition.notice`), com a regra como fonte, sem nova chamada ao modelo. O aviso é escrito e conferido por
uma pessoa, vale até `transition.until` e precisa ser revisto se a etapa em vigor mudar antes disso. Limite: se a
resposta cita a regra e menciona o limite em vigor, mas a interpreta mal, o aviso não entra.

O fluxo da validação:

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._ask
    participant V as verified_claims

    R->>V: envia claims e evidências
    loop cada claim
        V->>V: checa tipo e tamanho
        V->>V: barra instrução hostil e culpa
        loop cada referência
            V->>V: evidência existe?
            V->>V: trecho literal na fonte?
        end
        V->>V: tipo de fonte bate?
        V->>V: números e fatos suportados?
        V->>V: remove duplicatas
    end
    V-->>R: claims aceitas
    loop cada referência
        R->>R: resolve chunk, página ou versão congelada
    end
    R->>R: define status do gerador
```

| Limite | Valor |
|---|---|
| Texto da claim | 20 a 650 caracteres. |
| Trecho citado | 12 a 700 caracteres. |
| Referências por claim | 1 a 3. |
| Claims aceitas | Até 6. |
| Status do gerador | `validated` se sobrar alguma claim, senão `no_supported_claims`. |

| Regra | Implementação | Protege contra |
|---|---|---|
| Fonte existe | `by_id.get(evidence_id)` | Id de fonte inventado ou de outro caso. |
| Trecho literal | `quote in source.text` (documento inteiro, artigo salvo, trecho da busca ou `quoted_text` congelado) | Citação parafraseada, fabricada ou atribuída à fonte errada. |
| Tipo de fonte × `kind` | `kind` derivado das fontes citadas | Mantém a regra de tipos já usada pelo gate. |
| Localização | `chunk_for`: `private_chunk` da versão que contém o trecho (espaços normalizados) | Citação de documento sem `chunk_id`/`page_no`; trecho em página sem chunk derruba o parágrafo. |
| Números suportados | `_supported_numbers`, `_spelled_numbers`: quantidades precisam estar no trecho citado; identificadores após "nº"/"número" bastam estar em qualquer parte da fonte citada | Penas, prazos e datas inventados, sem derrubar a resposta que nomeia o documento pelo número. |
| Culpa conclusiva | `_asserts_conclusive_guilt` | Tratar denúncia como crime comprovado. |
| Fato racial não comprovado | `_asserts_unproven_racial_event` | Afirmar como fato o que o documento descreve como alegação. |
| Instrução hostil | `UNTRUSTED_INSTRUCTION` | Prompt injection vinda de uploads. |
| Limites | 1–3 referências, máximo de 6 claims | Respostas que não dá para conferir. |

## 9. Detalhe: montagem da resposta e persistência

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._ask
    participant AN as response_status
    participant CR as crypto.encrypt
    participant DB as PostgreSQL

    R->>R: cria citação por fonte citada
    R->>R: liga claims às citações
    R->>AN: calcula status final
    AN-->>R: status da resposta
    R->>DB: confere acesso ao caso
    R->>DB: cria o chat ou trava o existente (404 se foi apagado)
    R->>CR: cifra pergunta e resposta
    R->>DB: grava mensagem
    loop cada citação
        R->>CR: cifra citação
        R->>DB: grava citação
    end
    R->>DB: registra evento de auditoria
    DB-->>R: commit
    R-->>R: emite event result
```

| Tabela | Colunas | Cifrado (AAD) |
|---|---|---|
| `chat` | `id`, `case_id`, `created_at`, `updated_at` | — (o título é a primeira pergunta, decifrada na leitura). |
| `chat_message` | `id`, `case_id`, `chat_id`, `actor_id`, `mode`, `status`, `question_ciphertext`, `response_ciphertext` | Pergunta e resposta sem citações (id da mensagem). |
| `chat_citation` | `id`, `case_id`, `message_id`, `source_type`, `citation_ciphertext` | Citação inteira (id da citação). |
| `audit_event` | `id`, `case_id`, `actor_id`, `operation = 'chat.ask'`, `outcome = 'ok'` | — |

Só as fontes citadas viram citação. Documento: `chunk_id`, `document_version_id`, `page_no` e `content_sha256`
do `private_chunk` onde o trecho está, com `excerpt`/`quoted_text` = texto do chunk. Lei salva:
`source_version_id` e `content_sha256` da versão salva, `chunk_id = null`. Trecho de busca: a citação do chunk
público. Citação anterior: cópia da citação congelada original, com novo `id`.

Campos de cada citação (`_citation`): `id`, `chunk_id`, `source_type`, `source_version_id`, `content_sha256`,
`excerpt`/`quoted_text` (`citable_text()`), `label`, `norm`, `article_ref`, `urn`, `source_url`, `document_id`,
`document_version_id`, `page_no` e `temporal_status`. Cada claim recebe `supports[{citation_id, quote}]`,
`citation_id` (a primeira) e `citation_ids`.

- **Citação congelada**: cada citação guarda `chunk_id`, `source_version_id`, `content_sha256` e `quoted_text`. Uma reindexação ou emenda posterior não muda a evidência de uma resposta antiga. `citable_text()` remove o cabeçalho de contexto (`<rótulo> — <caminho>`) que só serve para a recuperação.
- **Criptografia**: AES-GCM com nonce aleatório de 12 bytes e a chave `NOMOS_DATA_KEY`. O id da mensagem (ou da citação) entra como dado associado (AAD), então um ciphertext movido para outra linha não decifra.
- **Leitura posterior**: `GET /chat/{chat_id}` e `GET /chat/citations/{id}` decifram os registros com `stored_citation`. `POST /chat/{message_id}/feedback` registra a avaliação útil/não útil (RF24).

### Exclusão de um chat

`delete_chat` roda numa transação só: trava o chat, grava no `deletion_ledger` uma linha `<id da mensagem> message`
para cada mensagem, apaga o chat e registra `chat.delete` na auditoria.

| Dado | O que acontece |
|---|---|
| Mensagens, citações e avaliações (`chat_feedback`) | Somem junto, por `ON DELETE CASCADE`. |
| Auditoria | Fica: guarda só operação, autor e horário, sem conteúdo nem id do chat. |
| Documentos, trechos e leis salvas | Ficam: pertencem ao caso, não ao chat. |

- **Isolamento**: a tabela `chat` tem RLS por usuário e caso, como as mensagens. A chave estrangeira `(chat_id, case_id)` impede que uma mensagem entre no chat de outro caso. Um id de outro caso ou usuário devolve 404.
- **Backup restaurado**: o `reconcile` apaga de novo as mensagens do ledger antes de a API subir, e depois os chats vazios. O ledger guarda ids de mensagens, e não o do chat, para valer também em backups anteriores à migração `0016`, que não têm a tabela `chat`.
- **Exclusão durante uma resposta**: a exclusão não espera o modelo. `_ask` confere o chat antes de cada chamada ao modelo e outra vez ao gravar; se ele sumiu, a resposta é descartada com 404. O que já tinha sido enviado na chamada em andamento não pode ser recolhido.
- **Conversas antigas**: a migração `0016_case_chats` pôs as mensagens de cada caso no primeiro chat dele.

## 10. Estados da resposta

| `status` | `generator_status` | Quando | O que a UI mostra |
|---|---|---|---|
| `answered` | `validated` | Ao menos uma claim sobreviveu à validação. | Parágrafos com marcadores `[n]`, fontes citadas e o aviso "Texto gerado por IA". |
| `evidence_only` | `local_only` | Caso confidencial com evidência suficiente (caminho local). | "Encontrei estes trechos para você conferir", só os excertos. |
| `evidence_only` | `unconfigured` / `unavailable` | Sem chave ou aprovação de egress, ou falha na chamada ao modelo; cai no caminho local. | Igual à linha anterior. |
| `insufficient_basis` | `no_supported_claims` | O modelo respondeu (ou pediu uma segunda busca), mas nenhum parágrafo passou na validação. | "Encontrei fontes, mas não consegui confirmar uma resposta" + resultados da busca, se houver. |
| `insufficient_basis` | `local_only` / `unconfigured` / `unavailable` | Caminho local sem cobertura suficiente. | "Não encontrei suporte suficiente" + fontes próximas. |

Os três estados retornam HTTP 200. A abstenção é um resultado válido, não um erro (RF11/RNF02).

## 11. Tratamento de erros

| Origem | Exceção | Resultado |
|---|---|---|
| Token ausente, inválido ou expirado | `HTTPException(401)` em `current_context` | HTTP 401, antes do stream abrir. |
| Sem acesso ao caso | `require_case` | `event: error` com 404 (caso invisível) ou 403 (papel insuficiente). A negação é registrada em uma transação separada (`log_case_denial`). |
| Chat inexistente, de outro caso ou apagado durante a consulta | `_require_chat` / `UPDATE chat` sem linha | `event: error`, 404 "Este chat não existe mais."; nada é gravado. |
| Cota do plano esgotada, no dia ou no mês (horário de Brasília) | `_spend_question` | `event: error`, 429 com o limite e quando ele volta; nada é enviado ao modelo. Toda pergunta aceita conta, mesmo que a resposta falhe depois ou o chat seja excluído. |
| Índice público ausente ou de outro modelo | `RuntimeError` em `retrieve` (também na busca pedida pelo modelo) | `event: error`, 503 com a mensagem. |
| Google indisponível (429/5xx após duas novas tentativas) ou resposta inválida dos embeddings | `httpx.HTTPError` / `ValueError` | `event: error`, 503 "Local retrieval is temporarily unavailable". |
| Egress não aprovado | `NOMOS_HOSTED_EGRESS_APPROVED` ≠ `true` | Sem chamada; `generator_status = unconfigured`, caminho local. |
| Chave ausente ou provedor desconhecido | `RuntimeError` em `hosted_answer` | `generator_status = unconfigured`, caminho local. |
| Erro HTTP do Gemini (503 depois das retentativas, 429, timeout), JSON inválido, sem candidato | qualquer `Exception` | `generator_status = unavailable`, caminho local; a UI avisa que o modelo não respondeu. |
| Caso apagado durante a consulta | `confidential_row is None` | `event: error`, 404. |
| Stream encerrado sem `result` | `streamQuestion` | Erro "A consulta terminou sem resposta verificável." |

## 12. Configuração

| Variável | Padrão | Efeito no fluxo |
|---|---|---|
| `NOMOS_EMBEDDING_URL` | vazio | Vazio usa o `gemini-embedding-2` (exige `GEMINI_API_KEY` e `NOMOS_HOSTED_EGRESS_APPROVED=true`). Preenchido aponta para o adaptador determinístico dos testes. Timeout fixo de 60 s. |
| `NOMOS_COVERAGE_THRESHOLD` | `0.60` | Limiar de palavras em comum no caminho local, para documentos do caso e perguntas que citam um artigo (deve ser calibrado só na partição de calibração). |
| `NOMOS_HOSTED_EGRESS_APPROVED` | `false` | Sem `true`, nenhuma chamada sai para o modelo hospedado. |
| `NOMOS_LLM_PROVIDER` | `gemini` se houver `GEMINI_API_KEY`, senão `openai` | Escolhe o gerador. |
| `GEMINI_API_KEY` | — | Chave da API do Gemini. |
| `NOMOS_LLM_MODEL` | `gemini-4-helium` (Gemini) | Nome do modelo, validado por regex. |
| `OPENAI_API_KEY` | — | Alternativa ao Gemini. |
| `NOMOS_CONTEXT_TOKENS` | `100000` | Tamanho estimado do caso enviado ao gerador; acima dele, só vão as páginas mais relevantes. |
| `NOMOS_DATA_KEY` | — | Chave AES-256 (base64, 32 bytes) usada para cifrar mensagens e citações. Para trocá-la, ver [operação segura](operacao-segura.md). |

## 13. Observações e pontos de atenção

- **Fase "Verificando citações" nunca aparece.** `WorkspacePage.ask` mapeia qualquer fase diferente de `retrieving` para "Verificando citações", mas `ask_stream` só emite `retrieving`. A UI fica em "Buscando fontes" até o resultado chegar. Para corrigir, `_ask` precisaria emitir uma fase de geração/validação, por exemplo transformando `_ask` em gerador ou passando um callback de progresso.
- **O SSE ainda não é streaming de verdade.** Todo o `_ask` roda dentro de `events()` e o resultado sai em um único evento. Isso atende à regra de só mostrar o texto depois da validação (I2), mas não informa o progresso real.
- **Transação aberta durante a chamada externa.** O `FOR SHARE` garante que um caso não vire confidencial no meio da geração, ao custo de manter uma conexão ocupada por até 3 chamadas ao Gemini (com reparo), de 75 s ou 150 s cada conforme o raciocínio, mais a busca entre as chamadas.
- **O caso inteiro sai a cada pergunta.** Documentos, leis, notas e histórico vão ao provedor em toda pergunta de caso não confidencial; ver o [ADR-003](adr/003-geracao-hospedada.md).
- **Reparo só quando tudo cai.** Claims inválidas são removidas, não reescritas. Só quando todas caem há uma chamada de reparo; se a resposta corrigida também não passar, vira `insufficient_basis` com `no_supported_claims`.
- **Vigência.** A pergunta aceita `as_of` (de 05/10/1988 em diante; sem ele, hoje). A busca, as leis salvas e as citações do histórico passam pelo mesmo filtro de período, e `verified_claims` descarta o parágrafo que cite redação de outra data. Citações da CF e do ADCT saem com `temporal_status = vigente_na_data`, `valid_from` e `valid_to` (primeiro dia em que a redação já não vale). As outras leis não têm histórico: trazem o texto atual, `texto_consolidado_sem_validacao_de_vigencia` e o aviso correspondente.
