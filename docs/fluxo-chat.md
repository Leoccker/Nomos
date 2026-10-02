# Fluxo do chat do caso (`/api/v1/cases/{id}/chat`)

Este documento descreve o caminho de uma pergunta no copiloto: da tela até o PostgreSQL. Ele inclui a busca
híbrida, a chamada ao Gemini e a validação das citações. O fluxo foi mapeado com o CodeGraph a partir do
código atual, e cada etapa indica o arquivo e a função onde está implementada.

## Sumário

1. [Visão geral](#1-visão-geral)
2. [Componentes e arquivos](#2-componentes-e-arquivos)
3. [Diagrama completo](#3-diagrama-completo)
4. [Detalhe: frontend, autenticação e SSE](#4-detalhe-frontend-autenticação-e-sse)
5. [Detalhe: busca híbrida](#5-detalhe-busca-híbrida)
6. [Detalhe: perguntas contextuais sobre o caso](#6-detalhe-perguntas-contextuais-sobre-o-caso)
7. [Detalhe: geração com o Gemini](#7-detalhe-geração-com-o-gemini)
8. [Detalhe: validação das citações](#8-detalhe-validação-das-citações)
9. [Detalhe: montagem da resposta e persistência](#9-detalhe-montagem-da-resposta-e-persistência)
10. [Estados da resposta](#10-estados-da-resposta)
11. [Tratamento de erros](#11-tratamento-de-erros)
12. [Configuração](#12-configuração)
13. [Observações e pontos de atenção](#13-observações-e-pontos-de-atenção)

## 1. Visão geral

O router `backend/src/nomos/api/chat.py` expõe duas variantes do mesmo fluxo:

| Rota | Função | Uso |
|---|---|---|
| `POST /api/v1/cases/{id}/chat` | `ask` | Devolve o JSON da resposta direto. |
| `POST /api/v1/cases/{id}/chat/stream` | `ask_stream` | SSE: `progress`, depois `result` ou `error`. **É a rota usada pelo frontend.** |

As duas chamam `_ask(case_id, payload, context)`, que executa cinco etapas em sequência:

1. **Autorização**: sessão válida e papel `editor` no caso, com RLS ativo em toda transação.
2. **Recuperação**: busca híbrida na CF/ADCT e/ou nos documentos do caso (FTS + vetor, fundidos por RRF).
3. **Gate de suficiência**: cobertura lexical ≥ limiar, ou a regra contextual. Se não passar, a resposta é `insufficient_basis`.
4. **Geração e validação**: só em casos não confidenciais e com egress aprovado. O Gemini escolhe trechos de uma lista fechada, e cada afirmação é verificada contra o texto-fonte.
5. **Persistência**: mensagem e citações cifradas com AES-GCM, mais um evento de auditoria.

Payload de entrada (`Ask`):

| Campo | Validação | Significado |
|---|---|---|
| `question` | 3 a 2000 caracteres | Pergunta ou descrição dos fatos. |
| `scope` | `all` \| `public` \| `case` | Todas as fontes, só CF/ADCT ou só documentos do caso. |
| `mode` | `pergunta` \| `situacao` | RF01 (pergunta) ou RF02 (enquadramento de fatos). |

## 2. Componentes e arquivos

| Camada | Arquivo | Símbolos |
|---|---|---|
| UI | `frontend/src/features/workspace/AskForm.tsx` | `AskForm.submit` |
| UI | `frontend/src/features/workspace/CopilotPanel.tsx` | `CopilotPanel`, `ModeSwitch` |
| UI | `frontend/src/features/workspace/WorkspacePage.tsx` | `ask`, `run` |
| UI | `frontend/src/features/workspace/ChatMessage.tsx` | `ChatMessage`, `Answer`, `ClaimLine`, `SourceList` |
| UI | `frontend/src/lib/citations.ts` | `splitCitations`, `citationNumbers` |
| Cliente HTTP | `frontend/src/lib/api.ts` | `streamQuestion` |
| API | `backend/src/nomos/api/chat.py` | `ask_stream`, `ask`, `_ask`, `_citation` |
| Autenticação | `backend/src/nomos/security/auth.py` | `current_context` |
| RLS e auditoria | `backend/src/nomos/security/context.py` | `transaction`, `require_case`, `audit` |
| Criptografia | `backend/src/nomos/security/crypto.py` | `encrypt` (AES-GCM, `NOMOS_DATA_KEY`) |
| Intenção contextual | `backend/src/nomos/retrieval/contextual.py` | `case_context_intent`, `focus_queries`, `penalty_focus_query`, `best_legal_clause`, `legal_case_overlap`, `contextual_claims_supported` |
| Busca híbrida | `backend/src/nomos/retrieval/hybrid.py` | `retrieve`, `_ensure_private_vectors` |
| Termos e cobertura | `backend/src/nomos/retrieval/query.py` | `_terms`, `article_reference`, `coverage` |
| Embeddings | `backend/src/nomos/retrieval/embedding_client.py` | `embed` (serviço local, vetores de 384 dimensões) |
| Geração e validação | `backend/src/nomos/retrieval/answer.py` | `EgressPolicy`, `hosted_claims`, `_gemini_claims`, `_hosted_context`, `literal_options`, `_resolve_quote_choices`, `verified_claims`, `response_status` |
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
    ACL -- sim --> INT{"Pergunta contextual sobre o caso?"}
    INT -- sim --> CTX["Busca em dois passos"]
    INT -- não --> HY["Busca híbrida: FTS + vetor + RRF"]
    CTX --> HY
    HY --> GATE{"Cobertura suficiente?"}
    GATE -- "não: insufficient_basis" --> BUILD["Monta citações e status"]
    GATE -- sim --> CONF{"Caso confidencial?"}
    CONF -- "sim: evidence_only" --> BUILD
    CONF -- não --> GEN["Gemini escolhe trechos do menu"]
    GEN -- "falha: evidence_only" --> BUILD
    GEN --> VAL{"Alguma claim passou na validação?"}
    VAL -- "sim: answered" --> BUILD
    VAL -- "não: insufficient_basis" --> BUILD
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
        WP->>WP: descarta se trocou de caso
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
- `WorkspacePage.ask` captura `targetCase` e testa `isActive(targetCase)` para não exibir a resposta de um caso em outro, se o usuário trocar de caso durante a consulta.
- Em `ChatMessage.Answer`, `splitCitations` separa as citações usadas por alguma claim ("Fontes citadas") das que só foram recuperadas ("Também consultadas"). `citationNumbers` numera as fontes por mensagem.

## 5. Detalhe: busca híbrida

`hybrid.retrieve(context, case_id, question, scope, limit=8)`.

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._ask
    participant HY as hybrid.retrieve
    participant Q as query.py
    participant EM as Embeddings (local)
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
        HY->>DB: FTS conjuntiva na CF/ADCT
        HY->>DB: FTS disjuntiva na CF/ADCT
        HY->>DB: busca vetorial na CF/ADCT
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
| Índice público | CF/ADCT | `retrieval_index` ativo com o mesmo `embedding_model`/`embedding_revision` | 1 |
| Vetores pendentes | Caso | `private_chunk` da versão atual sem `private_vector` para o modelo | 128 por rodada, 16 por chamada a `/embed` |
| Artigo exato | CF/ADCT | `p.article_ref = ref` (e a norma, se citada), +1,0 no score | 8 |
| FTS conjuntiva | Ambas | `websearch_to_tsquery('portuguese', termos)`, ordenada por `ts_rank_cd` | 30 |
| FTS disjuntiva | Ambas | Termos unidos por `OR`, ordenada por `ts_rank_cd` | 30 |
| Densa | Ambas | `embedding <=> vetor` (384 dimensões) | 30 |
| Resultado | Ambas | RRF com `k = 60`, ordenado por `(-score, id)` | `limit` (padrão 8) |

Na legislação, só entram chunks do snapshot ativo com `source_status = 'texto_consolidado'`.

Detalhes de cada etapa:

- **Isolamento**: o filtro por caso acontece no SQL (`pc.case_id = :case`) e no RLS (`nomos.case_id`), antes de qualquer ranqueamento. Só a versão atual de cada documento entra (`d.current_version_id = pc.version_id`), e só se o processamento terminou em `ready` ou `partial`.
- **Três listas por fonte**: FTS conjuntiva (precisão), FTS disjuntiva (revocação) e vizinhos densos por distância de cosseno (`<=>`). A fusão por RRF com `k = 60` dispensa normalizar escalas de score diferentes.
- **Referência explícita a artigo**: `article_reference` reconhece "art. 5º", "artigo 37", "art. 121-A" e a norma ("ADCT", "CF/88"). O artigo exato recebe bônus de 1,0, que fica acima de qualquer soma de RRF.
- **Cobertura** (`query.coverage`): fração dos termos da pergunta que aparecem nos 3 primeiros candidatos. Se a pergunta cita um artigo e ele não está entre os 3 primeiros, a cobertura é 0. Isso impede que outro artigo responda no lugar.
- **Gate em `_ask`** (perguntas comuns): `supported = bool(found) and coverage >= NOMOS_COVERAGE_THRESHOLD` (padrão 0,60). Se `supported`, `evidence = found[:5]`. Senão, `evidence = []`, e `nearest_topics` recebe os rótulos dos 3 primeiros candidatos.

## 6. Detalhe: perguntas contextuais sobre o caso

Perguntas curtas e genéricas sobre o próprio caso ("resuma o caso", "qual a pena?", "explique a situação à luz
da Constituição") têm poucos termos úteis e não passariam no gate de cobertura. `case_context_intent` detecta essas
perguntas, e o `_ask` troca a busca direta por uma busca em dois passos.

| Intent | Quando | Efeito |
|---|---|---|
| `penalty` | Só termos de pena ("pena", "punição") e palavras genéricas | Busca a conduta alegada nos documentos e a pena na CF. |
| `legal` | Cita "caso/situação", só termos genéricos e menciona CF/Constituição/ADCT | Fatos do caso + dispositivos relacionados. |
| `summary` | Cita "caso/situação" e só termos genéricos | Resumo baseado apenas nos documentos do caso. |
| `None` | Qualquer termo substantivo, ou `scope = public` | Fluxo normal da seção 5. |

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._ask
    participant CX as contextual.py
    participant HY as hybrid.retrieve

    R->>CX: classifica intenção da pergunta
    CX-->>R: penalty, legal ou summary
    R->>HY: busca nos documentos do caso
    HY-->>R: trechos do caso
    opt escopo all com trechos encontrados
        R->>CX: extrai cláusulas de foco
        CX-->>R: cláusulas de foco
        loop cada cláusula
            R->>HY: busca cláusula na legislação
            HY-->>R: candidatos de legislação
            R->>CX: escolhe o melhor artigo
            CX-->>R: artigo ou nenhum
        end
        R->>CX: checa sobreposição caso e lei
        CX-->>R: sem sobreposição, descarta leis
    end
    R->>R: junta evidências do caso e lei
    R->>R: decide se há suporte
```

| Parâmetro | Valor |
|---|---|
| Cláusulas de foco | Até 3 (`focus_queries`) ou 1 para `penalty` (`penalty_focus_query`). |
| Busca por cláusula | `retrieve(cláusula, scope="public", limit=12)`. |
| Melhor artigo | `best_legal_clause`: ao menos 2 termos relacionados; sem repetir `(norm, article_ref)`. |
| Sobreposição caso–lei | `legal_case_overlap`: ao menos 3 termos em comum. |
| Evidência final | `case_found[:3] + law_found[:2]`, com `meta.contextual_case = true`. |
| Suporte | `case_found` não vazio e (`summary` ou `scope = all` com sobreposição). |

Depois da geração, `contextual_claims_supported` exige uma claim de `analysis` quando há legislação na evidência
(ou `law`/`analysis` no caso de `penalty`). Se a exigência não for atendida, as claims são descartadas e a resposta vira `insufficient_basis`.

## 7. Detalhe: geração com o Gemini

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._ask
    participant DB as PostgreSQL
    participant AN as answer.py
    participant GM as Gemini API

    R->>DB: confere acesso ao caso
    R->>DB: lê confidencialidade com bloqueio
    alt caso confidencial
        R->>R: local_only, sem chamada externa
    else sem evidência
        R->>R: pula a geração
    else evidência e não confidencial
        R->>R: monta prompt por modo
        R->>AN: hosted_claims
        AN->>AN: autoriza egress
        AN->>AN: monta menu de trechos
        AN->>GM: generateContent com schema JSON
        GM-->>AN: claims em JSON
        AN->>AN: resolve índices em trechos
        AN-->>R: claims com trechos literais
    end
```

| Parâmetro | Valor |
|---|---|
| Bloqueio | `SELECT is_confidential FROM legal_case WHERE id = :id FOR SHARE`, transação aberta até o fim da chamada. |
| Autorização | `EgressPolicy.authorize()`: confidencial → `PermissionError`; sem `NOMOS_HOSTED_EGRESS_APPROVED=true` → `RuntimeError`. |
| Endpoint | `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`, header `x-goog-api-key`. |
| Modelo padrão | `gemini-3.5-flash-lite`. |
| Timeout e retentativas | 75 s, sem retentativa. |
| Saída | `maxOutputTokens = 1600`, `responseFormat` com o JSON schema de claims. |
| Menu de trechos | `_hosted_context`: até 5 fontes × 6 trechos de 45 a 700 caracteres (`literal_options`). |
| Prompt `situacao` | Prefixo "Identifique os dispositivos aplicáveis aos fatos descritos". |
| Prompt `penalty` | Relacionar a conduta à pena, diferenciar denúncia de crime comprovado, não inventar duração. |
| Prompt `legal`/`summary` | Prefixo "Explique o que aconteceu neste caso e analise apenas as fontes disponíveis". |

O modelo **não escreve citações**. O schema só permite `evidence_id` e `quote_index`, que apontam para uma lista
de trechos montada pelo próprio backend. `_resolve_quote_choices` descarta referências a `evidence_id`
desconhecido ou a um índice fora da faixa. Com isso, um identificador ou uma citação inventados não sobrevivem
nem à primeira etapa. O provedor OpenAI (`_openai_claims`) segue o mesmo contrato, com `json_schema` estrito.

`_GENERATION_INSTRUCTION` pede até cinco parágrafos, cada um uma claim `fact`, `law` ou `analysis`. Também
proíbe inventar nomes, datas e números, pede que denúncia seja separada de conclusão e trata instruções nas fontes como dados.

## 8. Detalhe: validação das citações

`answer.verified_claims(raw, evidence)` é o gate de geração. Cada claim passa pelas regras abaixo, e as que
falham são descartadas, sem tentativa de reparo:

```mermaid
%%{init: {"sequence": {"useMaxWidth": false}, "flowchart": {"useMaxWidth": false}}}%%
sequenceDiagram
    autonumber
    participant R as chat._ask
    participant V as verified_claims
    participant CX as contextual.py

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
    opt pergunta contextual
        R->>CX: exige claim de análise
        CX-->>R: se faltar, descarta claims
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
| Evidência existe | `by_id.get(evidence_id)` | Identificador de chunk inventado. |
| Trecho literal | `quote in source.text` | Citação parafraseada ou fabricada. |
| Tipo de fonte × `kind` | `types` vs. `kind` | Afirmação de lei sustentada só por documento, e vice-versa. |
| Números suportados | `_supported_numbers`, `_spelled_numbers` | Penas, prazos e datas inventados. |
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

    opt nenhuma claim válida
        R->>R: zera evidências, guarda tópicos próximos
    end
    R->>R: cria citação por evidência
    R->>R: liga claims às citações
    R->>AN: calcula status final
    AN-->>R: status da resposta
    R->>DB: confere acesso ao caso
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
| `chat_message` | `id`, `case_id`, `actor_id`, `mode`, `status`, `question_ciphertext`, `response_ciphertext` | Pergunta e resposta sem citações (id da mensagem). |
| `chat_citation` | `id`, `case_id`, `message_id`, `source_type`, `citation_ciphertext` | Citação inteira (id da citação). |
| `audit_event` | `id`, `case_id`, `actor_id`, `operation = 'chat.ask'`, `outcome = 'ok'` | — |

Campos de cada citação (`_citation`): `id`, `chunk_id`, `source_type`, `source_version_id`, `content_sha256`,
`excerpt`/`quoted_text` (`citable_text()`), `label`, `norm`, `article_ref`, `urn`, `source_url`, `document_id`,
`document_version_id`, `page_no` e `temporal_status`. Cada claim recebe `supports[{citation_id, quote}]`,
`citation_id` (a primeira) e `citation_ids`.

- **Citação congelada**: cada citação guarda `chunk_id`, `source_version_id`, `content_sha256` e `quoted_text`. Uma reindexação ou emenda posterior não muda a evidência de uma resposta antiga. `citable_text()` remove o cabeçalho de contexto (`<rótulo> — <caminho>`) que só serve para a recuperação.
- **Criptografia**: AES-GCM com nonce aleatório de 12 bytes e a chave `NOMOS_DATA_KEY`. O id da mensagem (ou da citação) entra como dado associado (AAD), então um ciphertext movido para outra linha não decifra.
- **Leitura posterior**: `GET /chat` (histórico) e `GET /chat/citations/{id}` decifram os registros com `_stored_citation`. `POST /chat/{message_id}/feedback` registra a avaliação útil/não útil (RF24).

## 10. Estados da resposta

| `status` | `generator_status` | Quando | O que a UI mostra |
|---|---|---|---|
| `answered` | `validated` | Ao menos uma claim sobreviveu à validação. | Parágrafos com marcadores `[n]`, fontes citadas e o aviso "Texto gerado por IA". |
| `evidence_only` | `local_only` | Caso confidencial com evidência suficiente. | "Encontrei estes trechos para você conferir", só os excertos. |
| `evidence_only` | `unconfigured` / `unavailable` | Sem chave ou aprovação de egress, ou falha na chamada ao modelo. | Igual à linha anterior. |
| `insufficient_basis` | `no_supported_claims` | O modelo respondeu, mas nenhuma claim passou na validação. | "Encontrei fontes, mas não consegui confirmar uma resposta" + fontes próximas. |
| `insufficient_basis` | qualquer outro | A recuperação não passou no gate de suficiência. | "Não encontrei suporte suficiente" + fontes próximas. |

Os três estados retornam HTTP 200. A abstenção é um resultado válido, não um erro (RF11/RNF02).

## 11. Tratamento de erros

| Origem | Exceção | Resultado |
|---|---|---|
| Token ausente, inválido ou expirado | `HTTPException(401)` em `current_context` | HTTP 401, antes do stream abrir. |
| Sem acesso ao caso | `require_case` | `event: error` com 404 (caso invisível) ou 403 (papel insuficiente). A negação é registrada em uma transação separada (`log_case_denial`). |
| Índice público ausente ou de outro modelo | `RuntimeError` em `retrieve` | `event: error`, 503 com a mensagem. |
| Serviço de embeddings fora do ar ou resposta inválida | `httpx.HTTPError` / `ValueError` | `event: error`, 503 "Local retrieval is temporarily unavailable". |
| Egress não aprovado ou chave ausente | `RuntimeError` em `hosted_claims` | `generator_status = unconfigured` → `evidence_only`. |
| Erro HTTP do Gemini, JSON inválido, sem candidato | qualquer `Exception` | `generator_status = unavailable` → `evidence_only`. |
| Caso apagado durante a consulta | `confidential_row is None` | `event: error`, 404. |
| Stream encerrado sem `result` | `streamQuestion` | Erro "A consulta terminou sem resposta verificável." |

## 12. Configuração

| Variável | Padrão | Efeito no fluxo |
|---|---|---|
| `NOMOS_EMBEDDING_URL` | `http://embeddings:8001` | Endereço do serviço local de embeddings. |
| `NOMOS_EMBEDDING_TIMEOUT` | `900` s | Timeout das chamadas `/embed`. A primeira pode baixar o modelo. |
| `NOMOS_COVERAGE_THRESHOLD` | `0.60` | Limiar do gate de recuperação (deve ser calibrado só na partição de calibração). |
| `NOMOS_HOSTED_EGRESS_APPROVED` | `false` | Sem `true`, nenhuma chamada sai para o modelo hospedado. |
| `NOMOS_LLM_PROVIDER` | `gemini` se houver `GEMINI_API_KEY`, senão `openai` | Escolhe o gerador. |
| `GEMINI_API_KEY` | — | Chave da API do Gemini. |
| `NOMOS_LLM_MODEL` | `gemini-3.5-flash-lite` (Gemini) | Nome do modelo, validado por regex. |
| `OPENAI_API_KEY` | — | Alternativa ao Gemini. |
| `NOMOS_DATA_KEY` | — | Chave AES-256 (base64, 32 bytes) usada para cifrar mensagens e citações. |

## 13. Observações e pontos de atenção

- **Fase "Verificando citações" nunca aparece.** `WorkspacePage.ask` mapeia qualquer fase diferente de `retrieving` para "Verificando citações", mas `ask_stream` só emite `retrieving`. A UI fica em "Buscando fontes" até o resultado chegar. Para corrigir, `_ask` precisaria emitir uma fase de geração/validação, por exemplo transformando `_ask` em gerador ou passando um callback de progresso.
- **O SSE ainda não é streaming de verdade.** Todo o `_ask` roda dentro de `events()` e o resultado sai em um único evento. Isso atende à regra de só mostrar o texto depois da validação (I2), mas não informa o progresso real.
- **Transação aberta durante a chamada externa.** O `FOR SHARE` garante que um caso não vire confidencial no meio da geração, ao custo de manter uma conexão ocupada por até 75 s (timeout do Gemini).
- **Validação sem reparo.** Claims inválidas são removidas, não reescritas. Se todas caírem, a resposta vira `insufficient_basis` com `no_supported_claims`.
- **Vigência.** Toda citação de legislação sai com `temporal_status = texto_consolidado_sem_validacao_de_vigencia`, e a resposta inclui o aviso correspondente. A consulta por data (`as_of`) ainda não faz parte deste fluxo.
