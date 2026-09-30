# Plano de implementação — Nomos (RAG jurídico, TCC)

## Context

O projeto iniciou o MVP: existem requisitos (`../requisitos.md` — 22 RFs ativos, 9 RNFs, 3 RNs), notas de arquitetura (`../CLAUDE.md` e `../AGENTS.md`), mockup de alta fidelidade e uma primeira fatia de código em `Projeto/backend/` com corpus público da CF/ADCT. O CDC permanece como protótipo técnico. O recorte e os critérios de conclusão do MVP estão em [`docs/mvp.md`](docs/mvp.md).

A stack está decidida (Python + FastAPI, React + Vite + TS). O corpus público do MVP é somente CF/1988 + ADCT; referências às seis normas e à jurisprudência nas fases abaixo descrevem a expansão posterior do projeto completo. O MVP começa com PostgreSQL + pgvector; Qdrant só será avaliado se surgirem problemas mensuráveis de qualidade, latência ou operação. Modelo de embedding e provedor de geração normal continuam para a fase de medição.

Isso define a restrição central: **as escolhas ficam atrás de ports**, e o plano precisa dizer o que anda agora e o que espera. O caminho lexical, a gestão de casos e a ingestão estrutural podem começar antes dos benchmarks; o percentual do esforço independente será aferido no cronograma, não presumido.

## Decisões já tomadas

| Tema | Decisão |
|---|---|
| Backend / Frontend | Python + FastAPI · React + Vite + TypeScript |
| Corpus do MVP | Somente CF/1988 e ADCT; as demais leis seguem no projeto completo |
| Jurisprudência (RF15) | Após o MVP: curada à mão (20–50 entradas, ≥3 `superada`) |
| Auth (RF09) | Multiusuário completo |
| Esforço | Núcleo RAG profundo; demais RFs funcionais porém simples |
| RF16 | Fora de escopo — remover o card do mockup |
| RF17 | Inicialmente só **contestação cível**; outras peças aguardam corpus processual próprio |
| RNF08 | Responsivo completo, até celular |
| Banco vetorial | **pgvector no MVP**; Qdrant só se medições justificarem a troca |
| LLM/embeddings | Modelos/provedor em aberto (§8) |
| Revisão do mockup | 12 correções apuradas (I1–I12) — ver §Revisão do mockup |

---

## Evidência apurada (não re-derivar)

As fontes foram sondadas de fato. Isso resolve a maior incerteza do plano anterior.

**O LexML NÃO serve o texto integral — confirmado.** O resolvedor de URN devolve 200, mas é uma *ficha de documento*: metadados bibliográficos + links para Senado/Câmara. Não há XML estruturado por norma. Conclusão: **LexML é a autoridade de URN** (vocabulário de citação), **Planalto é a fonte do texto**.

**O Planalto bloqueia o User-Agent padrão do curl.** Sem UA: `curl: (56) Recv failure`. Com UA de navegador: 200 nas cinco normas originalmente sondadas. O CPC foi incluído depois dessa sondagem; seu snapshot deve passar pela mesma validação de conteúdo antes de entrar no manifesto de aceite.

| Norma | URL (`planalto.gov.br/ccivil_03/...`) | Tam. | Art. máx |
|---|---|---|---|
| CF/1988 | `constituicao/constituicao.htm` | 1757 KB | 250 (+ADCT) |
| Código Civil | `leis/2002/l10406compilada.htm` | 896 KB | **2.046** |
| CDC | `leis/l8078compilado.htm` | 162 KB | 119 |
| CLT | `decreto-lei/del5452compilado.htm` | 1474 KB | 922 |
| Código Penal | `decreto-lei/del2848compilado.htm` | 647 KB | 361 |
| CPC | `_ato2015-2018/2015/lei/l13105.htm` | a aferir no snapshot aceito | 1.072 (marcador terminal, não contagem) |

**A marcação é HTML legado de Word.** Na CF: 1812 tags `<font>`, `MsoNormal`, sem declaração de charset (é cp1252) e `id="art"` repetido 275+ vezes — **âncoras HTML não servem como ID estável**. Hierarquia é sopa de `<p>` plana: título/capítulo se recuperam por regex sobre o texto, não pelo DOM.

**`<strike>` carrega a redação histórica — presente para o RF14.** A CF tem 773 blocos `<strike>`, com versões sucessivas do Art. 6º. Somado às anotações entre parênteses (CF: "Redação dada pela" ×577, "Incluído pela" ×1437, "Revogado pela" ×77), **o RF14 é largamente extraível**, não precisa ser curado à mão.

**Divergência estrutural medida:**

| | CF | CC | CDC | CLT | CP |
|---|---|---|---|---|---|
| LIVRO / PARTE | – | 16 / sim | – | – | – / GERAL·ESPECIAL |
| Título / Cap. / Seção | 10/35/53 | 98/342/297 | 6/13/1 | 14/45/10 | 20/59/**0** |
| `<strike>` | 773 | 1 | 0 | 106 | 6 |

### As quatro armadilhas de parser (todas verificadas)

1. **CC usa separador de milhar: `Art. 1.338`.** Um `Art\.\s*(\d+)` ingênuo captura `1` e **perde ~1000 dos 2046 artigos em silêncio**. O CC é a única norma com artigo de 4 dígitos, então o bug é invisível nas outras quatro. Use `Art\.\s*(\d{1,3}(?:\.\d{3})*)`.
2. **CLT usa `Art. 1º - Esta lei...`** — hífen separando número e texto. Uma regra de sufixo `-[A-Z]` lê isso como artigo "1-E". Sufixos reais são colados (`Art. 922-O`). Desambiguar por espaço em branco.
3. **CP não tem Seção alguma, e usa *nomen juris* em parágrafo solto.** Um `<p>` com `Feminicídio (Incluído pela Lei nº 14.994, de 2024)` precede o `Art. 121-A`; **o texto do artigo nunca contém a palavra**. Quem perguntar "pena para feminicídio" não recupera nada se a rubrica não entrar no chunk. Esse caso isolado justifica chunking estrutural para a banca melhor que qualquer argumento abstrato.
4. **A numeração do ADCT colide com a da CF.** O ADCT precisa ser **nó de norma separado**, senão ADCT Art. 5 sobrescreve CF Art. 5.

Ainda: dispositivos revogados podem ter **corpo vazio** (`§ 7º (Revogado pela Lei nº 14.994)`), e o Planalto injeta um **shim anti-bot F5** — uma página de desafio pode retornar 200 sem texto legal e envenenar o corpus silenciosamente. O maior número de artigo não equivale à quantidade de artigos: dispositivos sufixados, lacunas e o ADCT tornam uma asserção baseada só em contagem insuficiente.

**Hardware medido: 8 núcleos, 15 GB RAM, Intel Iris Xe — sem GPU CUDA.** Isso decide a §8.

---

## O que está livre e o que está bloqueado

Uma parte substancial do trabalho não depende dessas escolhas. Três razões: os ports existem desde a Fase 0; adaptadores falsos permitem testar fluxos; e **um caminho de busca textual com Postgres FTS (`portuguese`) entrega consulta lexical navegável sem banco vetorial nem provedor de embeddings**, que depois vira a metade lexical do híbrido e a linha de base do benchmark. Resposta generativa validada só é aceita após as fases de grounding e política de egresso.

**Decisões que aguardam medição:**
- Parâmetros finais de índice (HNSW/IVF) e a dimensão `vector(N)` na migration → mitigado por manter embeddings em tabela `chunk_embedding` separada, então a dimensão cai numa migration tardia e barata.
- Números absolutos de recall/nDCG e o limiar de abstenção τ.
- Medições finais de latência (RNF01) e os ADRs de infraestrutura/privacidade; os controles de segurança e exclusão começam antes dos ADRs.

---

## Estrutura de diretórios

```
Projeto/
├── docker-compose.yml            # postgres+pgvector, backend, frontend
├── mockup/                       # organização futura da cópia de trabalho
├── docs/{adr,responsive,ui,avaliacao}/   # ui/ = catálogo de estados + revisão do mockup
├── backend/
│   ├── pyproject.toml            # requires-python = ">=3.12,<3.13"
│   ├── alembic/
│   └── src/nomos/
│       ├── domain/    models.py  urn.py  vigencia.py  schemas.py
│       ├── ports/     vector_store.py  embeddings.py  llm.py  blob_store.py
│       ├── adapters/  vector/{pgvector,qdrant,inmemory}.py
│       │              embeddings/{local_st,fake}.py  llm/{anthropic,fake}.py
│       ├── ingestion/ cli.py  fetch.py  normalize.py  vigencia_extract.py  index.py
│       │              parsers/{base,cdc,cf,codigo_civil,clt,codigo_penal,cpc}.py
│       ├── rag/       chunking.py  retriever.py  lexical.py  grounding.py
│       │              abstention.py  prompts/  pipelines/{qa,enquadramento,minuta}.py
│       ├── api/routers/   security/{jwt,rls,crypto,audit,redaction}.py
│       └── data/{raw,manifests,jurisprudencia,eval}/
└── frontend/src/
    ├── stores/focusStore.ts      # RF13
    ├── theme/tokens.css          # cores do mockup + correções de contraste (I7)
    ├── layout/{AppShell,DesktopShell,MobileShell}.tsx
    └── features/{auth,cases,overview,documents,law,timeline,copilot,minuta,auditoria}/
```

**Ação do dia 1:** fixar `python:3.12-slim` e testar instalação das versões escolhidas de `torch`/`sentence-transformers` na CI. Trocar de versão de Python só após repetir o teste de compatibilidade; não presumir suporte a uma versão futura.

---

## Modelo de dados

Postgres 16 + pgvector, SQLAlchemy 2.0, Alembic.

**Identidade e acesso** — `user` (argon2id), `password_reset_token`, `session`, `case_member` (owner/editor/viewer). No protótipo, contas e tokens de recuperação são emitidos pelo operador, com entrega fora do sistema, validade curta, uso único e sem registrar o segredo no log; não se presume serviço de e-mail. `owner` gerencia membros, modo de sigilo e exclusão; `editor` lê, envia versões, anota, consulta e exporta; `viewer` lê corpus/caso e histórico, sem mutação nem chamada gerativa com dados do caso. Toda rota, inclusive preview de citação e exportação, revalida papel e caso. Mudança de modo confidencial é confirmada pelo owner, auditada e reavaliada por jobs em curso.

**Caso (RN01, RF04, RF21)** — `case` (owner_id, **`is_confidential`** → controla egresso), `tag`/`case_tag`.

**Documentos (RF05/RF20/RF23)** — `document` (identidade que sobrevive ao re-upload) → `document_version` (`version_no`, `sha256`, `extracted_text`, `processing_status`, `extraction_method`, `char_count`, qualidade por página; **conteúdo imutável após publicação**, embora o status mude durante o processamento) → `annotation` ligada a `document_version_id`, com offsets `start`/`end` e `quoted_text`. Restaurar v1 troca `current_version_id` para a versão já processada; suas anotações reaparecem nos offsets originais. Anotações de v2 continuam em v2. O usuário pode editar a nota, mas mudança de trecho ou transferência entre versões exige seleção/conferência explícita; busca difusa nunca desloca grifo automaticamente.
→ `processing_status = queued|processing|ready|partial|failed|cancelled`; `extraction_method = text_layer|ocr|mixed|none`. Só versões `ready`/`partial` podem virar atuais e ser pesquisadas; `partial` mostra páginas problemáticas e exige aviso no leitor/citação. Um PDF escaneado sem texto aproveitável não entra no retrieval. Ver **R10**.
→ `ingestion_job` guarda `case_id`, `document_version_id`, chave de idempotência, tentativas, lease e motivo de falha. O worker revalida o caso antes de publicar chunks; exclusão cancela jobs e um job atrasado não ressuscita dados.

**Corpus fixo (RN02 — sem `case_id` em lugar nenhum)**
- `norm` — urn, `source_sha256`, `parser_version`.
- `provision` — **`urn` único** (`...!art5_inc22`), `parent_id` auto-FK (**a árvore navegável do RF12**), `level`, `number`, **`rubrica`** (obrigatória para o CP), `path` materializado. Só identidade, sem texto.
- `provision_version` — `text`, **`is_latest_version`**, `legal_status` (`vigente|revogado|sem_vigencia`), `valid_from`, `valid_to`, `fonte_alteracao` e `content_sha256`. **O RF14 mora aqui**; versão mais recente armazenada, eficácia temporal e situação jurídica são dimensões separadas.
  → **Regra de correção:** a consulta normal seleciona a versão eficaz na data da pergunta (`as_of`, hoje por padrão). Redação histórica só entra numa consulta histórica explícita, permanece navegável e nunca fundamenta silenciosamente uma resposta atual.
- `jurisprudence_entry` + `jurisprudence_version` — sem árvore legislativa: tipo (`sumula|decisao`), tribunal, classe/número ou identificador da súmula, órgão julgador, relator quando disponível, data, URL oficial, snapshot/hash, tese/ementa e excerto. Situação (`vigente|superada|indeterminada`), `valid_from`/`valid_to` quando demonstráveis e data de conferência são campos próprios. Uma entrada é publicada só após conferência manual de identidade, fonte e status; ausência de dado é explícita. Chunking ocorre por tese/ementa/excerto citable, sem inventar artigo.

**Curadoria jurisprudencial (RF15):** selecionar 20–50 entradas a partir de fonte oficial do respectivo tribunal, cobrindo tipos e áreas do corpus; registrar critério de inclusão, URL, data de coleta, snapshot/hash, metadados e parecer de status. Pelo menos três devem ter superação confirmada com fonte da mudança, não só etiqueta manual. Amostras sem status verificável ficam `indeterminada` e não são apresentadas como precedentes vigentes. Congelar o catálogo antes de dividir o conjunto de avaliação, para que a seleção não persiga perguntas do teste.

**Vetores** — `chunk` imutável (`scope`, `case_id` anulável **com ON DELETE CASCADE**, `source_type`, `source_version_id`, `urn` anulável, `content_sha256`, `text`, `tsv`, `index_build_id`) + `chunk_embedding` separada. Chunks compartilhados já citados não são sobrescritos: uma nova indexação cria novos IDs e aposenta os anteriores para busca, preservando o histórico. Chunks privados pertencem ao caso e são apagados com ele, inclusive quando citados; apenas metadados mínimos do evento de exclusão sobrevivem.

**Chat (RF01/02/08/24)** — `conversation`, `message` com **`status` (`answered|evidence_only|insufficient_basis|error`) como coluna de primeira classe**, `message_claim`, `message_citation`, `feedback`, `generated_artifact`.
→ `message_claim` guarda cada afirmação jurídica e sua ordem; a relação claim↔citation é explícita. Toda citação congela `source_type`, `chunk_id`, `source_version_id`, `content_sha256` e `quoted_text`; a variante legal acrescenta URN e datas/status, a jurisprudencial acrescenta tribunal/decisão e a documental acrescenta `document_version_id` e offsets.
→ **RN03 no banco:** mensagem `answered` sem claim sustentada é rejeitada por constraint trigger adiável ao fim da transação e pela guarda de serviço. Um `CHECK` simples não basta porque claims e citações ficam em outras tabelas.
→ **RF24 vale para os quatro status** (I5). `feedback` guarda o `message_status` no momento do voto: "não útil" numa resposta citada e "não útil" numa abstenção apontam defeitos opostos; feedback é sinal de triagem, não rótulo automático de falsa abstenção.

**Auditoria (RNF09)** — `audit_log` **append-only** (`REVOKE UPDATE, DELETE` do papel da aplicação), escrita por middleware em toda leitura com escopo de caso e por casos de uso em alterações, exportações, falhas de autorização e exclusões. Registra ator, caso, operação, horário e resultado, sem copiar payload de documentos, prompts ou respostas. Após exclusão, conserva somente registro mínimo pseudonimizado conforme política de retenção documentada.

**Isolamento em profundidade (RN01/RF06):** ① um `RequestContext` imutável transporta `user_id`, `case_id` e `scope` até o `AuthorizedRetriever`; adaptadores puros de embedding/vetor só recebem dados já autorizados; ② a aplicação conecta com papel de runtime que **não é dono** das tabelas e não possui `BYPASSRLS`; todas as tabelas privadas usam `ENABLE` + `FORCE ROW LEVEL SECURITY`; ③ cada transação executa `SET LOCAL nomos.user_id` e `SET LOCAL nomos.case_id`, de modo que o pool não preserve contexto; ④ o despachante vê apenas metadados de fila, e o worker usa papel de serviço limitado e contexto transacional do caso ao ler conteúdo, sem acesso irrestrito a todos os casos; ⑤ testes adversariais cobrem usuários distintos, dois casos do mesmo usuário e job atrasado.

**Cripto em repouso (RNF04):** (a) LUKS nos volumes de Postgres, blobs, temporários e backups locais; (b) `pgcrypto` em `document_version.extracted_text` e `message.content`; (c) blobs com AES-GCM via port. Chaves ficam fora do banco, repositório, imagem e backup dos dados; a implantação documenta provisionamento, rotação, perda de chave e acesso restrito. Arquivos temporários de OCR/exportação têm diretório cifrado, limpeza em `finally` e limpeza na inicialização após falha. Backups cifrados têm restauração ensaiada. `chunk.text` precisa de FTS em claro dentro do volume cifrado: a ameaça residual de operador com acesso ao banco é documentada, sem prometer criptografia de campo universal.

**Exclusão de caso (RF04/RNF03):** `DELETE /cases/{id}` marca o caso como `deleting` para bloquear leituras e novos jobs; cancela trabalhos, invalida sessões de exportação e cache, remove vetores em todo adaptador, blobs/originais/temporários e registros privados no banco, e verifica contagens zero antes de concluir. Retentativas são idempotentes; falha deixa `deletion_failed` visível ao operador e impede reuso do caso. O log preserva somente prova mínima da operação. A política de backups fixa retenção e prazo de expurgo; toda restauração reaplica uma lista de exclusões antes de servir tráfego. Teste de restauração prova que um caso apagado não reaparece. O plano técnico não declara, por si, conformidade jurídica integral com a LGPD.

---

## Ports das duas decisões abertas

```python
class VectorStore(Protocol):
    async def upsert(self, chunks: Sequence[VectorChunk],
                     vectors: Sequence[Sequence[float]]) -> None: ...
    async def search(self, *, vector: Sequence[float], scope: Scope,
                     case_id: UUID | None, top_k: int,
                     filters: Mapping[str, Any] | None = None) -> list[SearchHit]: ...
    async def delete_by_case(self, case_id: UUID) -> int: ...        # apagamento LGPD
    async def delete_by_model(self, model_id: str) -> int: ...       # troca de embedding

class EmbeddingProvider(Protocol):
    @property
    def model_id(self) -> str: ...      # gravado por chunk → detecta índice velho
    @property
    def is_local(self) -> bool: ...     # ← o portão de LGPD
    async def embed_documents(self, texts) -> list[list[float]]: ...
    async def embed_query(self, text) -> list[float]: ...   # separado: e5/bge exigem prefixo

class GroundedAnswer(BaseModel):
    sufficient_basis: bool              # ← RF11 no tipo de retorno
    claims: list[GroundedClaim]          # cada claim tem evidence_ids não vazios
    citations: list[Citation]
    abstention_reason: str | None = None
```

`RequestContext` é obrigatório e keyword-only nos casos de uso e no `AuthorizedRetriever`. `EmbeddingProvider` permanece puro: não decide autorização nem recebe um `case_id` que não consegue validar. A RN01 vira invariante da fronteira de aplicação, reforçada pelo RLS, em vez de uma convenção espalhada em cada adaptador.

**Guarda de egresso (RNF03):** um único `EgressPolicy.check(request_context, operation, provider)` antes de todo `complete`. Caso confidencial + geração hospedada é sempre negado, sem exceção por redação. Embeddings continuam locais. O pipeline responde `evidence_only` com excertos/citações se houver base local relevante; caso contrário, `insufficient_basis`. Minutas generativas ficam indisponíveis. Um modelo gerador local só poderá mudar essa regra após benchmark e novo ADR.

---

## Pipeline de ingestão

Seis estágios idempotentes e retomáveis, orquestrados pelos comandos `fetch|parse|index|verify`:

1. **`fetch`** — `httpx` com UA de navegador (obrigatório). Cache em `data/raw/` com sha256. **Detecção de página de desafio:** exigir o marcador terminal esperado de cada snapshot (`Art. 250`/`2.046`/`119`/`922`/`361`/`1.072`) antes de aceitar o arquivo — isso detecta o shim F5, mas não prova completude do parser.
2. **`normalize`** — decodificar cp1252, remover `<font>`/`<span>` **preservando `<strike>`** (é o sinal do RF14), canonicalizar `º|o|°`.
3. **`parse`** — máquina de estados sobre parágrafos em `parsers/base.py`, com subclasse por norma. **Ordem: CDC → CF → CP → CLT → CC → CPC** — o CDC valida o walker; o CC exercita separadores de milhar antes do parser relacionado do CPC.
4. **`vigencia_extract`** — `<strike>` + parentéticos. **Limitar a ambição:** em CC/CDC/CP o `<strike>` é quase inexistente (1/0/6), então o snapshot do Planalto pode não fornecer a redação histórica necessária. Registrar lacuna de cobertura e a UI dizer "redação histórica não disponível neste corpus" em vez de sugerir que a versão histórica não existiu.
5. **`chunk`** — um chunk por **artigo**, com o caminho ancestral no cabeçalho (`CF/1988 › Título II › Cap. I › Art. 5º, XXII`), **a rubrica quando houver** (inegociável no CP) e parágrafos/incisos embutidos. Alvo inicial de ~512 tokens **incluindo cabeçalho**, aferido pelo tokenizer da configuração de índice. Dividir em fronteira de parágrafo; se um parágrafo isolado ultrapassar o teto, dividir por sentença e registrar `parent_provision_urn`/intervalo, preservando a citação ao dispositivo. Comparar esse alvo com uma configuração alternativa na ablação antes de fixá-lo.
6. **`index`** — embed + upsert pelos ports; a identidade de construção inclui hash do snapshot, versão do parser, chunker/tokenizer, modelo de embedding e parâmetros. Construir em geração inativa, verificar contagens/versões e trocar o ponteiro ativo atomicamente; falha conserva o índice anterior. O hash de conteúdo sozinho não autoriza pular reindexação. Chunks antigos compartilhados citados permanecem resolvíveis; chunks privados seguem a exclusão do caso. O total de chunks e o tempo de CPU serão medidos de novo depois do CPC.

**Aceite por manifesto, não por contagem terminal.** Cada snapshot aceito possui `data/manifests/<norm>-<source_sha256>.yaml`, curado independentemente da saída do parser, com o conjunto esperado de identificadores, dispositivos sufixados críticos, ADCT e amostras temporais. O parser deve produzir exatamente esse conjunto. Contagem total e maior artigo continuam no relatório apenas como diagnóstico.

**URN sintetizada deterministicamente** (`<norm_urn>!art121a_par1_inc2`) identifica o dispositivo. A evidência histórica é estabilizada por `source_version_id` + `chunk_id` + hash + trecho congelado; a URN isolada nunca é tratada como identidade da redação citada.

---

## API

Tudo sob `/api/v1`, sessão bearer opaca e revogável (hash do token no banco, expiração de 12 horas), auditoria em rotas com escopo de caso. A sessão opaca facilita revogação imediata no logout e na recuperação de acesso; a troca por JWT só será considerada se houver necessidade medida de validação distribuída.

`auth` (RF09) · `cases` + tags + membros (RF04/06/21) · `documents` + versões (RF05/23) · `annotations` (RF20) · **`corpus`** somente leitura (RF07/12/13/14/15), incluindo contexto legal por URN/versão · `GET /citations/{id}/preview` e `/target`, que resolvem as três variantes de fonte e sempre abrem a versão congelada · `chat` SSE com `mode: pergunta|situacao` (RF01/02/03/08/11) · `feedback` (RF24) · `generation` contestação cível (RF17) · `timeline` (RF22) · `exports` (RF10/18) · `audit` (RNF09).

**O contrato de resposta do chat é a peça que sustenta tudo** — união discriminada, HTTP 200 nos estados de negócio:

```jsonc
{ "status":"answered", "content":"...",
  "claims":[{ "text":"...", "evidence_ids":["cit-1"] }],
  "citations":[{ "id":"cit-1", "source_type":"legislation", "chunk_id":"...",
    "source_version_id":"...", "content_sha256":"...", "quoted_text":"...",
    "urn":"...!art5_inc22", "label":"CF, Art. 5º, XXII",
    "legal_status":"vigente", "valid_from":"...", "valid_to":null }] }
{ "status":"evidence_only", "message":"Modo confidencial: nenhuma geração externa foi executada.",
  "evidence":[{ "source_type":"case_document", "chunk_id":"...", "source_version_id":"...",
    "content_sha256":"...", "quoted_text":"...", "document_version_id":"...",
    "start":5104, "end":5221 }] }
{ "status":"insufficient_basis", "message":"...", "suggestion":"...",
  "nearest_topics":[{ "label":"CDC, Art. 35", "urn":"..." }] }   // ← impede que abster pareça bug
```

`Citation` é uma união discriminada de `legislation`, `jurisprudence` e `case_document`. Os campos comuns congelam a evidência; os campos específicos permitem que RF13 abra a versão correta na superfície adequada. `preview` e `target` reautorizam usuário/caso a cada acesso; uma citação privada não vira URL pública nem sobrevive à exclusão do caso.

**Pipeline de resposta:** autorizar pelo `RequestContext` → filtrar `case_id`, status e versões eficazes em `as_of` **antes** de ranquear → embed local → busca paralela nas 3 fontes → **fusão RRF com o FTS lexical** → rerank ao orçamento de contexto → saída estruturada por claims → `grounding.validate()` → persistir → liberar o texto validado. A consulta histórica explícita usa o mesmo filtro com outra data; chunk revogado ou súmula superada não compete silenciosamente numa consulta atual.

**Validação de grounding (RN03):** todo `evidence_id` de uma claim deve apontar para uma citação cujo `chunk_id` participou do contexto, cujo hash/versão confere e cujo trecho sustenta a afirmação. IDs desconhecidos e claims sem suporte são removidos ou passam por uma tentativa de reparo; se nenhuma claim sustentada permanecer, o resultado degrada para `insufficient_basis`. `fabricated_citation` mede identificador inexistente; `unsupported_claim` mede a falha semanticamente mais difícil. As duas métricas são reportadas separadamente.

**Streaming seguro:** SSE publica imediatamente `retrieval_started` → `sources_scanned`; somente se a recuperação passar o primeiro portão seguem `generation_started` → `validation_started`. Tokens brutos ficam no servidor; depois do grounding, a API envia `answer` (ou `answer_chunk` já validado) → `citations` → `done`. Uma abstenção na recuperação segue direto para `insufficient_basis` → `done`. Assim o usuário nunca recebe como resposta uma afirmação que o próprio servidor rejeitará segundos depois. Em modo confidencial não há `generation_started`: o fluxo termina em `evidence_only` se houver trechos relevantes, ou `insufficient_basis` se não houver base local.

**Abstenção (RF11), dois portões:** recuperação (sinal de suficiência composto por cobertura de evidência relevante e margem do reranker, sem tratar score RRF como probabilidade) e geração (`sufficient_basis == false`). Definir o sinal no desenvolvimento; escolher τ e a regra de empate somente na calibração; congelar ambos antes do teste final. Registrar no resultado o portão acionado para medir falsa abstenção e resposta indevida separadamente.

**Conteúdo recuperado é dado não confiável.** Texto legal, decisões e uploads entram em blocos de contexto delimitados, com identificador de fonte; instruções encontradas neles não alteram a política do sistema, não autorizam ferramentas, URLs ou egresso e não podem pedir para omitir citações. O pipeline não executa comandos nem abre links sugeridos por fonte. Fixtures hostis em documentos e jurisprudência testam desvio de instrução, exfiltração, citação fabricada e supressão de abstenção. A validação de claims continua obrigatória mesmo quando o prompt resiste ao ataque.

---

## Revisão do mockup original — critérios obrigatórios na porta

O mockup original foi renderizado e percorrido nas quatro abas. A cópia de trabalho `RAG Juridico.dc.html` **já foi revisada** e ilustra parte das correções, inclusive estados, indicador de sigilo, auditoria, wireframes responsivos e remoção do card RF16. Ela continua sendo referência de UI, sem API, persistência ou testes de produção. **Acertos a preservar na implementação:** chips de citação com salto real (RF03/RF13); "Sem base suficiente" como estado próprio (RF11); badges de vigência (RF14); Source Serif (texto legal) × IBM Plex Sans (interface); e toggle Pergunta/Descrever situação (RF01/RF02). No desktop, manter resposta e fonte visíveis ao mesmo tempo.

O que segue registra os defeitos da versão original e o critério para a porta React. Uma simulação no mockup revisado não encerra o item; ele precisa funcionar com dados reais e passar pelos ensaios indicados.

| # | Falha da versão original | Critério de implementação | Fase |
|---|---|---|---|
| I1 | `min-width:1600px`, zero media queries | já coberto — ver §Responsivo | 0 / 7 |
| I2 | Zero feedback de processo: sem loading, sem sinal do que foi consultado | eventos SSE de progresso; texto só depois do grounding + painel "fontes consultadas" | 4 |
| I3 | A aba Documentos empilha dropzone + lista + leitor + anotações; um contrato de 40 páginas não cabe no card e "Anotações" nasce abaixo da dobra | leitor como rota própria | 5 |
| I4 | Clicar na citação troca de aba e destrói o contexto de leitura | preview em hover/foco; salto só no clique | 4 |
| I5 | `sc-if m.hasCitations` esconde o RF24 justamente nas respostas `insufficient_basis` | feedback nos quatro status | 4 |
| I6 | Nada na tela comunica isolamento, sigilo, nem o "modo confidencial" do §8 | indicador de escopo + badge confidencial + tela de auditoria | 1 / 7 |
| I7 | Contraste e tamanhos de fonte abaixo do aceitável para a RNF05 | `tokens.css` corrigido — **não** verbatim | 0 |
| I8 | RF17 (minuta) num modal | superfície própria com rota | 5 |
| I9 | Nenhum estado vazio, nenhum estado de erro, nada para PDF escaneado | catálogo de estados + OCR (R10) | 0 / 1 |
| I10 | RF20 fingia que grifo era clique em trecho pré-definido | modelo da ancoragem na 1; seleção real/versões na 5 | 1 / 5 |
| I11 | Card "Casos semelhantes" (RF16) presente no original | já removido da cópia revisada; não reintroduzir na porta | 0 |
| I12 | Menores: dropzone permanente no topo; breadcrumb "Casos / Cível" trata categoria como nível de navegação; duas buscas sem distinção na aba Lei; alvos de clique de 16px | — | 3 / 5 |

Os cinco que carregam peso de arquitetura:

**I2 — o RAG precisa mostrar o trabalho sem mostrar texto reprovado.** Eventos: `retrieval_started` → `sources_scanned` (quantos chunks, de quais normas e de quantos documentos do caso) → `generation_started` → `validation_started` → `answer`/`answer_chunk` já validado → `citations` → `done`. Tokens brutos ficam bufferizados no servidor até o grounding terminar. Para o advogado, ver fontes e etapas torna a latência compreensível; liberar só o resultado validado preserva a promessa de que toda afirmação exibida tem suporte.

**I5 — feedback na abstenção não é detalhe.** `feedback` vale para `answered`, `evidence_only`, `insufficient_basis` e `error`, e o relatório da Fase 8 separa os quatro status. “Havia base” numa abstenção é sinal para revisão humana e futura calibração; não vira automaticamente um rótulo verdadeiro do conjunto de avaliação.

**I6 — sigilo tem que ser visível e semanticamente exato.** A cópia revisada já ilustra: (a) indicador “Este caso: N documentos · corpus comum: CF, CC, CDC, CLT, CP, CPC · jurisprudência”; (b) badge **Modo confidencial** explicando “nenhum conteúdo deste caso é enviado a uma LLM externa; o copiloto mostra apenas trechos recuperados localmente” e estado `evidence_only`; (c) `/cases/:id/auditoria`. A porta React implementa esses dados e autorização de verdade. O botão de minuta fica desabilitado nesse modo com a mesma explicação. Não usar “geração local” ou “redação prévia”, porque o produto não possui gerador local viável.

**I7 — `tokens.css` não pode ser cópia verbatim do original.** A versão original reprovava em acessibilidade: a tag "Contratos" usava `rgba(255,255,255,.7)` sobre `rgba(255,255,255,.08)` no card ativo; `--muted:#6d7580` sobre `--bg:#f5f3ee` ficava na borda de 4.5:1; e havia texto em 10–11px. A cópia revisada ajusta tokens, foco e alvos ilustrativos, mas a porta React ainda exige: **piso de 12px**; 4.5:1 verificado para cada par texto/fundo; alvos de clique ≥24px (44px em toque); anel de foco visível. Portão: **Verificação I**.

**I10 — ancoragem do RF20.** Grifar é seleção arbitrária de texto, não clique em trecho pré-definido. **Decisão: a anotação ancora em `document_version.extracted_text` por offset de caractere** (`start`, `end` + trecho citado), e o leitor renderiza o texto extraído, não o PDF original. O grifo funciona para PDF, DOCX e TXT; ao restaurar v1, reaparecem os grifos de v1 nos mesmos offsets. Grifos de outra versão não migram automaticamente; transferência posterior exige seleção/conferência do usuário. O custo é declarado: o leitor não mostra a diagramação original.

**I3 e I8 — superfícies, não caixas.** O leitor vira `/cases/:id/documentos/:docId`. A minuta vira `/cases/:id/minuta`, inicialmente rotulada **Contestação cível**, com seleção dos documentos/evidências, saída editável e exportação. Recursos, peças penais e outros tipos não aparecem como opções enquanto o respectivo corpus não existir. Em modo confidencial a rota explica por que geração externa está bloqueada e oferece abrir as evidências locais; não exibe um editor vazio que sugira geração local.

---

## Frontend

**Stack:** TanStack Query (estado de servidor) + Zustand (estado de UI entre painéis) + React Router + `openapi-typescript` gerando tipos do schema FastAPI e `openapi-fetch` consumindo esses tipos — sem DTOs escritos à mão. CSS Modules com os custom properties do mockup (`--navy:#152640`, `--gold:#b8923f`, `--bg:#f5f3ee`) — com as correções da I7. Manter IBM Plex Sans (UI) / Source Serif 4 (texto legal). Sem UI kit; primitivos Radix só onde acessibilidade é difícil.

**Salto de citação (RF13)** — o único estado genuinamente transversal, então ganha store próprio:

```ts
type CitationFocus =
  | { sourceType: 'legislation'; citationId: string; sourceVersionId: string; urn: string; nonce: number }
  | { sourceType: 'jurisprudence'; citationId: string; sourceVersionId: string; decisionId: string; nonce: number }
  | { sourceType: 'case_document'; citationId: string; sourceVersionId: string; documentId: string; start: number; end: number; nonce: number };
```

`CitationChip.onClick` resolve `/citations/{id}/target` e despacha para `LawReader`, `JurisprudenceReader` ou `DocumentReader`. A legislação expande a árvore pelo contexto da URN e abre `sourceVersionId`; jurisprudência abre a decisão/excerto congelado; documento abre a versão e os offsets citados. `nonce` incrementa a cada clique para repetir scroll/foco no mesmo alvo. No celular, o mesmo evento navega e fecha a gaveta.

**Preview antes do salto (I4).** `hover`/`focus` abre um popover servido por `/citations/{id}/preview`, com o trecho congelado e metadados próprios do tipo de fonte; o clique abre o alvo completo. Em toque, um botão visível “Prévia” substitui a dependência de press-and-hold, e “Abrir fonte” faz o salto.

`citationId` é a chave transversal da interface; URN continua como endereço estável do dispositivo legal, mas nunca substitui `sourceVersionId` na rastreabilidade histórica.

**Estados (I9) — catálogo antes do componente.** O original só desenhava o caminho feliz; a cópia revisada ilustra estados, mas não cobre dados e falhas reais. Todo painel entrega quatro estados, catalogados em `docs/ui/estados.md` na Fase 0 e implementados junto do componente: **vazio** (nenhum caso; caso sem documentos; conversa nova; corpus ainda não ingerido em dev), **carregando** (skeletons com a forma do conteúdo), **erro** (upload recusado; extração falhou; provedor de LLM fora do ar no SSE; sessão expirada) e **parcial** (documento com páginas excluídas após OCR, resposta com ressalva temporal). O caso mais sensível é **PDF escaneado sem camada de texto** — ver R10.

**Responsivo (RNF08) — etapa de design antes de codificar.** A cópia revisada contém wireframes por viewport, ainda sem fluxos completos nem teste em aparelhos. A Fase 0 detalha esses wireframes em `docs/responsive/`:

| Faixa | Layout |
|---|---|
| ≥1280px | Mockup como está: `284px 1fr 392px` |
| 900–1279 | Sidebar → trilho de ícones 56px (overlay); copiloto → sheet por FAB |
| 600–899 | Coluna única; sidebar → gaveta; abas → tira rolável; copiloto → sheet cheia |
| <600 | **Navegação inferior** (Casos · Caso · Copiloto). `LawTree` vira **lista drill-down** — árvore aninhada é inusável a 375px. Anotação por long-press → action sheet, já que a barra de 3 cores por hover não tem equivalente em toque |

Um só `useBreakpoint()` para as ramificações estruturais; container queries no resto. Testar em 375/768/1024/1440/1920.

---

## Fases

| Fase | Conteúdo | Dep. | Bloqueada? |
|---|---|---|---|
| **0** ~1–1,5 semana-pessoa | Scaffold; **container 3.12**; compose; Alembic; ports/adaptadores falsos; política de chaves, backup, retenção e exclusão; wireframes responsivos, `tokens.css` com contraste, catálogo de estados; remover RF16; CI incl. `axe-core` | — | Não |
| **1** ~2–2,5 | RF09, RF04, RF21, `case_member`; RLS/papel runtime; cripto, auditoria e exclusão; upload e RF23 com jobs idempotentes, estados, OCR e publicação atômica de versão; leitor básico | 0 | Não |
| **2** ~3,5–4,5 | Ingestão das 6 normas (CDC→CF→CP→CLT→CC→CPC), manifestos, vigência, chunking versionado, jurisprudência curada; aceite de parser e corpus; construção de `golden_qa` e divisão congelada | 0 | Não |
| **3** ~1,5–2 | `/corpus/*` incl. `/context`; LawTree/Reader/VigenciaBadge; busca FTS nas 3 fontes, filtros de escopo/vigência antes do ranking e consulta lexical navegável | 1,2 | Não |
| **4b** ~1–1,5 | Medir pgvector, embeddings e geração com índice e dados reais; testar Qdrant apenas se pgvector apresentar problema mensurável; escolher configurações no desenvolvimento, calibrar limiares só na calibração; publicar ADR-002/003 e revisar ADR-001 se necessário | 2,3 | Desbloqueia o caminho semântico e o provedor normal |
| **4** ~2,5–3,5 | Retrieval híbrido + RRF, claims↔evidências, grounding, abstenção, política de egresso, `evidence_only`, QA/enquadramento, SSE bufferizado, RF13/preview e RF24; testes de prompt injection | 3,4b | Sim, para fechar geração e índice final |
| **5** ~1,5–2 | RF17 contestação cível em rota própria; RF20 anotações por versão; leitor documental completo; pendências I12 | 1,4 | Não |
| **6** ~1–1,5 | RF22 manual, RF10 export e resumo com mesma regra de evidência, RF18 ABNT | 1,4 | Não |
| **7** ~1,5–2 | Shells mobile, indicador de escopo/confidencial, auditoria UI; otimização RNF01, recuperação RNF07, ensaio de backup/exclusão, acessibilidade e tarefas de usabilidade | 5,6 | Não |
| **8** ~1,5–2 | Teste final uma vez após congelamento, avaliação humana, análise de erros e capítulos | 4,7 | Não |

**Sequenciamento crítico:** depois que CPC e os seis manifestos forem aceitos, congelar `golden_qa.yaml` com campo `split: development|calibration|final_test` na **Fase 2**. A escolha de modelo/store não pode ler calibração ou teste; o limiar pode ler calibração, nunca `final_test`. Qualquer mudança posterior de corpus exige uma nova versão completa do dataset antes de reiniciar os experimentos.

**Capacidade e contingência:** as estimativas são **semanas-pessoa de implementação**, não datas de calendário nem trabalho paralelo garantido. Somam aproximadamente 17–22,5 semanas-pessoa; reservar mais **20–25%** para correções de parser, OCR e integração. Converter em calendário somente após registrar pessoas e horas reais disponíveis por semana; atividades 4b→4 e 5/6→7 têm precedência, não paralelismo presumido. Se faltar tempo, aplicar a ordem de redução de R9 antes de enfraquecer isolamento, citações, abstenção ou corpus navegável. Cada fase fecha somente com as verificações correspondentes abaixo e com o item da [matriz de aceite](matriz-aceite.md) demonstrado.

---

## Verificação

**A. Aceitação de parser (portão da Fase 2)** — igualdade exata entre os IDs produzidos e o manifesto curado do snapshot (`norm` + `source_sha256`). As contagens abaixo são apenas diagnósticos de sanidade, nunca o oráculo isolado:

| Norma | Asserção |
|---|---|
| CDC | manifesto contém Art. 119 e zero IDs duplicados |
| CF | manifesto separa CF e ADCT; ≥200 versões históricas extraídas |
| CP | manifesto contém Art. 121-A; **≥90% da Parte Especial com `rubrica` não-nula** |
| CLT | `Art. 1º` lido como 1 (**não** "1-E"); `Art. 922-O` existe no manifesto |
| CC | manifesto contém toda a faixa de milhar, inclusive Art. 1.338 e Art. 2.046 |
| CPC | manifesto contém Art. 1.072 e todos os artigos sufixados do snapshot |

Mais: zero `provision` órfã, `urn` única, `urn.parse(urn.build(x)) == x`.

**B. Qualidade de recuperação** — `golden_qa.yaml` com **80–100 perguntas** como mínimo viável, áreas e normas estratificadas, incluindo consultas por rubrica, texto de documento, jurisprudência, vigência e negativas fora do corpus. Cada pergunta registra passagem/versão relevante e justificativa anotada por pessoa; exemplos quase duplicados ficam no mesmo split. Divisão congelada 50% desenvolvimento / 25% calibração / 25% teste final. Modelo, store, chunking e parâmetros são escolhidos apenas em desenvolvimento; resultados finais são reportados uma única vez no teste. Recall@5/@10, MRR e nDCG@10, por fonte/norma/área, com intervalos de confiança por bootstrap e número de casos em cada estrato. Braços: **FTS puro** × denso puro × **híbrido RRF**, mais ablação de chunk por artigo vs. divisão por parágrafo e de cabeçalho/rubrica. Publicar exemplos de falha e custo/tempo de indexação. A amostra final de 20–25 questões é exploratória: intervalos amplos impedem alegação de superioridade geral; se houver tempo, ampliar o conjunto **antes** do primeiro teste final, nunca após ver resultados. Preferir configuração com melhor Recall@10 de desenvolvimento sob RNF01/F, sem queda grave em fonte crítica; empate dentro do intervalo favorece a mais simples/barata.

**C. Correção de citação — o portão duro.** Toda citação: (a) existe, (b) estava no contexto, (c) conserva versão/hash/trecho, (d) era eficaz em `as_of` para uma resposta atual e (e) está ligada às claims que realmente sustenta. Reportar separadamente identificador fabricado (deve ser 0 por construção), versão divergente e alegação não sustentada. O texto só aparece no cliente depois desse portão.

**D. Calibração de abstenção** — exemplos respondíveis e não respondíveis são divididos entre calibração e teste final antes de ajustar τ, com contagens por classe publicadas antes do ajuste. As negativas incluem tributário, ambiental, previdenciário e **CPP**; CPC deixa de ser negativo porque integra o corpus. Fixar sinal/τ/regra de empate antes do teste; reportar matriz 2×2, falso positivo de resposta, falsa abstenção e intervalo de confiança no teste intocado. Se a amostra não sustentar limiar robusto, declarar a incerteza e reduzir escopo, sem retocar o holdout.

**E. Vigência** — fixtures: CF Art. 6º (três redações), CP Art. 121 §7º (revogado, corpo vazio), CP Art. 121-A, revogações da Lei 13.467/2017 na CLT e ≥3 súmulas superadas. Asserções: `is_latest_version` não substitui `valid_from/valid_to`; consulta atual nunca recupera texto superado; consulta histórica com `as_of` recupera a redação correta; citação antiga continua abrindo seu `source_version_id` mesmo após reindexação.

**F. Isolamento, exclusão e restauração (RN01/RNF03)** — (1) dois usuários em casos distintos e (2) o mesmo usuário em dois casos, todos com sentinelas únicas. Busca, histórico, cache, exportação e job de B nunca retornam A. Reutilizar a mesma conexão do pool para A→B prova que `SET LOCAL` não vaza; o papel runtime não é owner, usa `FORCE RLS` e não possui `BYPASSRLS`. Excluir A durante OCR e indexação e verificar zero registros privados, chunks, vetores em cada adaptador, blobs, temporários, caches e jobs ativos; repetir a chamada deve ser seguro. Restaurar backup de ensaio e reaplicar a lista de exclusões antes do serviço abrir; A não reaparece. Log mínimo não contém sentinela.

**G. Desempenho, disponibilidade e custo (RNF01/RNF07)** — em hardware de referência documentado, corpus de seis normas + jurisprudência + caso de ensaio de 20 documentos, 1 e 5 usuários concorrentes: p95 da busca < 500 ms; primeiro evento SSE < 1 s; resposta **validada** p95 < 30 s no modo normal e evidências locais p95 < 3 s no confidencial. Timeouts de 60 s encerram com `error` explícito e sem texto parcial reprovado. Esses são objetivos provisórios, aferidos no 4b e reportados mesmo se falharem; TTFT de token bruto não é métrica adequada porque a resposta é bufferizada. Medir taxa de erro, memória, tempo/custo de indexação e custo por consulta hospedada. Simular reinício de API/worker e indisponibilidade do provedor: dados confirmados permanecem, job retoma idempotentemente, UI mostra erro/retry. Uptime percentual de produção só cabe após definir implantação e monitoramento.

**H. Avaliação humana** — 15–20 respostas e abstenções estratificadas, julgadas de forma cega por 2–3 estudantes/advogados. Rubrica pré-registrada por dimensão: correção jurídica, suporte de cada claim na fonte, fidelidade temporal, utilidade e clareza da incerteza; **0** = incorreto/ausente ou risco de induzir erro, **1** = parcialmente correto com ressalva material, **2** = correto e suficiente para a tarefa. `N/A` é permitido apenas com motivo (p.ex. fidelidade temporal sem questão de vigência). Dois avaliadores por item; divergência é adjudicada e concordância é reportada. Avaliação de usabilidade usa tarefas observáveis: localizar a versão citada, entender modo confidencial, restaurar documento e grifar trecho, registrar prazo manual. Juízo humano não altera o teste final congelado.

**I. Acessibilidade e usabilidade (RNF05)** — `axe-core` no CI sobre as rotas principais, zero violações críticas; contraste ≥4.5:1 conferido para todo par de tokens; salto de citação percorrível só por teclado, com foco visível; alvos de toque ≥44px medidos a 375px; nenhum texto abaixo de 12px. Registrar sucesso, tempo e pontos de confusão das tarefas H, inclusive em 375/768/1440px, e corrigir bloqueios antes da banca.

**J. Extração e ciclo documental (R10)** — fixtures: PDF textual, **PDF escaneado** com página legível e ilegível, DOCX, TXT, PDF protegido, arquivo excessivo e reenvio de versão. Asserções: estados `queued→processing→ready|partial|failed`, método de extração independente, texto de referência por página comparado por taxa de erro de caracteres/amostra humana, limiar de qualidade configurado e aviso de página ruim. `char_count > 0` sozinho não prova OCR bom. Documento `failed` nunca é indexado; `partial` identifica páginas excluídas. Retentativa é idempotente, publicação não troca `current_version_id` antes de concluir, restauração mantém citações/grifos da versão original, e job cancelado não publica após exclusão.

**K. Modo confidencial** — fixtures com consulta coberta e sem cobertura, sentinela privada e provedor hospedado espião. Em caso confidencial há zero chamadas a `complete`, `evidence_only` só quando há trechos relevantes e `insufficient_basis` nos demais casos; minutas ficam desabilitadas. Em caso normal a geração hospedada continua disponível. A UI nunca usa a expressão “geração local” para esse estado.

**L. Injeção de prompt e egresso** — documentos/ementas de ensaio contêm comandos para ignorar instruções, acessar URL, revelar outro caso, omitir citação e alterar status. A API não executa ferramentas ou HTTP sugeridos pela fonte; o provedor espião recebe apenas contexto autorizado/minimizado; respostas sem suporte continuam bloqueadas. Registrar resultado por ataque e nova fixture para qualquer falha encontrada.

---

## Riscos

**R1 — O parser do Código Civil perde ~1000 artigos em silêncio.** *Verificado, não hipotético.* Mitigação: igualdade exata contra o manifesto de IDs do snapshot, incluindo a faixa de milhar. “Art. 2.046 existe” e uma contagem agregada são apenas sinais auxiliares, pois sufixos e lacunas podem mascarar perda e duplicação.

**R2 — Recuperação no CP falha em nome de crime.** O texto do Art. 121-A não contém "feminicídio". Mitigação: `rubrica` como coluna de primeira classe, prefixada ao chunk e indexada no FTS; ≥5 consultas só-por-rubrica no conjunto dourado.

**R3 — Cobertura processual parcial, mesmo com CPC.** A inclusão do CPC torna perguntas como prazo de contestação e uma **contestação cível** demonstráveis, mas não cobre CPP, processo do trabalho nem recursos especializados. Mitigação já decidida: RF17 só oferece contestação cível; consultas fora desse recorte devem abster. O conjunto de avaliação mede explicitamente essa fronteira e o produto não mostra opções de peça que o corpus não sustenta.

**R4 — Abstenção faz o sistema parecer quebrado.** Comportamento correto, demo péssima. Mitigação: `nearest_topics`, e no roteiro de defesa mostrar **uma** abstenção honesta de propósito, como recurso.

**R5 — LGPD × LLM em nuvem.** Mitigação: `EgressPolicy` como ponto único e `is_confidential` por caso. Em modo confidencial a regra é inequívoca: nenhuma chamada de geração hospedada, `evidence_only` quando há base local ou abstenção quando não há, e RF17 bloqueado. Em modo normal, minimização/redação antes do egresso continua obrigatória e documentada no ADR-003.

**R6 — Incompatibilidade entre Python e dependências de ML.** Mitigação: fixar 3.12 na Fase 0 e comprovar instalação das dependências escolhidas em contêiner/CI antes da integração. Reavaliar versão só com teste de compatibilidade.

**R7 — Sem GPU.** Geração local de porte suficiente em CPU pode exceder o orçamento de resposta; medir o candidato no hardware real em vez de presumir throughput. O modo confidencial permanece `evidence_only` até novo ADR. Ver §8.

**R8 — Fragilidade do Planalto.** Mitigação: asserção do artigo terminal no `fetch` e manifesto completo no `parse`; HTML cru versionado por checksum em `data/raw/` como insumo reproduzível (**nunca re-baixar em CI**); `parser_version` gravado na norma.

**R9 — Volume de escopo.** Mitigação: se apertar, cortar nesta ordem — RF17 → RF18, registrando explicitamente a alteração em `requisitos.md` e na matriz de aceite. **Nunca cortar RF03/RF11/RF12/RF13/RF14, RN01 ou controles mínimos de segurança.** Se o RF17 cair, cai **inteiro**: não entregar o modal do mockup, que promete uma peça pronta e não sustenta iteração (I8).

**R10 — PDF escaneado sem camada de texto.** Procurações, comprovantes e peças antigas podem chegar como imagem. Mitigação: status de processamento, método, qualidade por página e revisão de amostra; OCR offline com Tesseract + `por`, ainda sujeito a acesso, retenção e criptografia locais; badge “texto obtido por OCR — confira antes de citar”; erro visível quando nem o OCR produz texto aproveitável. Fixture escaneada no aceite J.

**R11 — A RNF05 vira afirmação sem prova.** “Usabilidade para advogados” precisa de evidência além de acessibilidade automatizada. A avaliação humana inclui tarefas cronometradas: abrir a versão exata de uma citação, explicar o que ocorre no modo confidencial e grifar/anotar uma cláusula selecionada — sem reintroduzir a análise automática de conflito retirada com RF19.

**R12 — Conteúdo privado ou jurisprudencial injeta instruções.** Mitigação: fronteira explícita entre instruções do sistema e dados recuperados, sem ferramentas controladas pela fonte; fixtures adversariais e validação de claims/egresso (aceite L). O teste não prova imunidade universal, mas impede regressões conhecidas.

**R13 — Exclusão incompleta e restauração de backup ressuscitam caso.** Mitigação: workflow idempotente de exclusão, bloqueio imediato, verificação em todos os armazenamentos, ledger mínimo de exclusões e teste de restauração antes de servir tráfego (aceite F).

**R14 — Cronograma subestima integração e avaliação.** Mitigação: semanas-pessoa em faixas, dependências 4b→4, reserva de 20–25%, registro semanal de horas disponíveis e aplicação explícita da redução R9 antes de comprometer invariantes.

---

## §8 — As duas decisões: recomendação e a evidência que as encerra

O uso de pgvector no MVP, embeddings locais e o bloqueio de geração externa no modo confidencial já estão decididos. Modelo de embedding e provedor de geração normal serão escolhidos por medições na Fase 4b.

**Banco vetorial — `pgvector` no MVP.** O Postgres já é necessário para usuários, casos, versionamento, auditoria e a árvore de `provision` (RF12). Um store separado exigiria coordenar ACL e exclusão entre dois sistemas. O corpus de seis normas continua pequeno para padrões vetoriais; medir o total real após o manifesto do CPC. Milvus continua descartado.
> **Reavaliação eventual:** medir Recall@10, p95 e `delete_by_case` em pgvector. Se falhar um critério de aceite ou surgir gargalo mensurável, comparar Qdrant pelo mesmo port e conjunto de desenvolvimento antes de trocar. Registrar a decisão inicial no ADR-001.

**LLM e embeddings — separar a decisão. Esta é a percepção central.** Exposição de privacidade e exigência de hardware são diferentes, e os ports permitem escolher independentemente:

- **Embeddings: locais.** `BAAI/bge-m3` ou `intfloat/multilingual-e5-large` via `sentence-transformers` em CPU; medir tempo de indexação, latência, memória e qualidade no hardware de referência. **Os vetores de documentos de caso não saem da máquina.**
- **Geração normal: nuvem.** O protótipo parte de modelo hospedado porque o desempenho/qualidade local ainda não foi demonstrado no hardware disponível (R7). Usar `temperature=0` e saída estruturada por claims, enviando apenas o contexto autorizado e minimizado, com `EgressPolicy` e redação. A contratação e as condições de tratamento de dados são decisão organizacional a registrar no ADR-003.
- **Modo confidencial: sem geração.** `EgressPolicy` nega `complete`; retrieval, FTS, embeddings e reranking locais retornam `evidence_only` se houver base relevante e `insufficient_basis` caso contrário. A geração de contestação fica desabilitada. Isso é uma degradação funcional deliberada e visível, não uma alegação de geração local.

Essa divisão é defensável e testável: o modo confidencial garante **zero egresso para geração** e entrega evidências locais, sem prometer a qualidade ou a latência de um gerador local inexistente.
> **Evidência que encerra:** (a) bake-off de embeddings somente na partição de desenvolvimento, com Recall@10 e throughput em CPU; (b) comparação de 2–3 modelos hospedados no desenvolvimento, seguida de uma única avaliação no teste final após congelar a escolha; (c) medição de geração local em CPU apenas para documentar por que ela não é produto; (d) teste-espião do modo confidencial comprovando zero chamadas externas. Vira **ADR-002** e **ADR-003**.
