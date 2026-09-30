# Caminho até o MVP do Nomos

**Estado:** em desenvolvimento. Este documento define um recorte entregável do produto; `../plano-implementacao.md` e `../../requisitos.md` continuam sendo as referências para o projeto completo. Não há datas de calendário nesta sequência.

## O que significa “MVP completo”

Uma pessoa autorizada consegue entrar, criar um caso, consultar a Constituição e o ADCT, enviar ao menos um documento PDF/DOCX/TXT, fazer uma pergunta e conferir uma resposta com cada afirmação jurídica ligada à versão e ao trecho da fonte. Se faltar base, o sistema se abstém. Em caso confidencial, mostra apenas evidências locais, sem chamar um gerador externo. Um segundo caso do mesmo usuário não contamina busca, conversa ou documentos do primeiro.

O corpus público do MVP completo contém **somente a Constituição Federal de 1988 e o ADCT**. O CDC permanece no repositório como protótipo inicial, mas não entra na importação padrão nem nas buscas do MVP. As demais leis e a jurisprudência curada continuam no planejamento do projeto completo.

Ficam para depois do MVP: geração de contestação cível, exportações PDF/DOCX e ABNT, anotações e grifos, linha do tempo e tags. Permanecem nos requisitos do projeto; a ausência deles no MVP não os cancela. RF16 e RF19 seguem fora do escopo.

## Sequência de entregas

### 0. Base executável — concluída localmente

- [x] API FastAPI em Python 3.12, PostgreSQL 16 com pgvector, migração inicial e papéis separados para migração e aplicação.
- [x] Rotas `/health/live` e `/health/ready`; construção da imagem, migração e respostas verificadas em contêineres temporários.
- [x] Validar `docker compose up --build` em ambiente com Compose e executar a verificação automatizada de subida (Docker Compose com Docker Engine local; `scripts/smoke.sh`).
- [x] Preparar configuração por ambiente, CI e organização modular do backend/frontend.

**Aceite:** uma pessoa nova sobe os serviços pelas instruções do README, aplica migrações uma vez e recebe `ready` sem executar comandos manuais no banco.

### 1. Corpus público navegável e busca lexical — concluída tecnicamente

- [x] Congelar o snapshot oficial da CF/1988 e do ADCT em `backend/data/raw/`, com URL, data e SHA-256; validar marcadores e hash antes da importação.
- [x] Definir o manifesto de 276 identificadores da CF e 148 do ADCT, incluindo sufixos e artigos revogados; verificar esses conjuntos contra o snapshot.
- [x] Separar CF e ADCT, extrair artigos e hierarquia, excluir redações riscadas do texto consolidado e preservar hash e origem da versão.
- [x] Criar tabelas e migrações para norma, dispositivo, versão e busca textual; expor lista, detalhe e busca em `/api/v1/corpus` para CF e ADCT.
- [x] Adaptar a tela funcional de consulta à linguagem visual da aba de legislação do mockup revisado, com índice, leitor e origem responsivos.
- [x] Executar o teste integrado do Compose, incluindo importação repetida, navegação, busca e ausência do CDC nas rotas padrão.

**Aceite:** buscar “dignidade da pessoa humana” encontra a CF, Art. 1º; abrir CF e ADCT, Art. 5º, mostra textos e URNs distintos, versão e origem. Revogações são sinalizadas e não aparecem na busca padrão. Repetir a ingestão mantém 276 artigos da CF e 148 do ADCT. O HTML original fica guardado para trabalho futuro de redações históricas; `source_status=texto_consolidado` não afirma vigência jurídica em uma data específica. A revisão jurídica da interpretação de vigência permanece necessária antes da recuperação temporal e da geração de respostas.

### 2. Contas e casos isolados — concluída tecnicamente na API

- [x] Implementar login, sessão e recuperação de acesso operada pelo administrador; criar/listar/renomear/excluir casos.
- [x] Aplicar papéis `owner/editor/viewer` e RLS por usuário **e caso**, com contexto `SET LOCAL` a cada transação.
- [x] Registrar auditoria sem conteúdo de documentos ou perguntas; definir exclusão idempotente e reaplicação de exclusões antes da API após restauração.
- [x] Testar dois usuários e dois casos do **mesmo** usuário, inclusive conexão reutilizada do pool.

**Aceite:** nenhuma rota privada aceita acesso sem autorização; buscas, histórico e dados de um caso não aparecem no outro. Só depois desse portão serão admitidos documentos privados.

**Evidência local:** `scripts/smoke_stage23.py` cobre login, recuperação de acesso, papéis, negação entre usuários/casos, pool reutilizado, auditoria, exclusão repetida e simulação de restauração de linha e blob removidos pelo `reconcile`. Histórico de conversa ainda não existe e será incluído no teste de isolamento da etapa 4. A operação real de backup cifrado e sua retenção permanecem pré-requisitos de implantação e terão ensaio completo na etapa 6.

### 3. Documentos de caso e jobs — concluída tecnicamente na API

- [x] Aceitar PDF/DOCX/TXT com limites explícitos; manter versões imutáveis e arquivos protegidos.
- [x] Processar extração/OCR em worker separado, com estados `queued/processing/ready/partial/failed/cancelled`, retentativa e qualidade por página.
- [x] Publicar o índice lexical de uma versão apenas após processamento aceito; cancelar job e remover arquivos e chunks na exclusão do caso.
- [x] Expor pela API do leitor o texto extraído, versão e falhas de extração.

**Aceite:** documento de um caso é recuperável apenas nele; PDF escaneado legível passa por OCR; arquivo sem texto útil não entra silenciosamente na busca.

**Evidência local:** o mesmo ensaio cobre TXT, DOCX, PDF sem camada de texto, arquivo vazio, limite de upload, qualidade por página, busca do caso, versão v2, restauração de v1 e retentativa. O índice vetorial ainda não existe; a exclusão de vetores será acrescentada com o pgvector na etapa 4. A interface de upload e leitor fica na etapa 5.

### 4. Recuperação híbrida e resposta fundamentada — Gemini integrado e validado com dado fictício

- [x] Implementar embeddings **locais** E5 multilíngue (384 dimensões), índices pgvector públicos e privados, busca textual + vetorial com RRF, RLS e filtro de fonte atual. O ensaio funcional passou com vetores simulados e também com E5 real. BGE-M3 não foi adotado inicialmente pelo custo observado de indexação em CPU neste ambiente.
- [x] Medir o E5 no conjunto exploratório de desenvolvimento (recall@8 **6/6**, latência mediana **557 ms**, p95 **761 ms**) e calibrar o limiar 0,60 em partição separada (classificação **6/6**). O conjunto é pequeno; p95 supera o alvo provisório de 500 ms. Ainda não existe uma partição final formal: ela precisa ser criada e congelada antes da avaliação final na etapa 6. Dados e limitações: `docs/adr/002-embeddings-mvp.md`.
- [x] Implementar gerador hospedado no modo normal por `EgressPolicy`, resposta estruturada em linguagem própria e citações para cada parte. O Gemini 3.5 Flash-Lite foi integrado para casos normais, com consentimento do responsável e egresso fechado por padrão. “Explique o caso” agora reúne fatos dos documentos e artigos constitucionais recuperados para uma análise inicial. Um teste real com dados fictícios produziu cinco partes com fontes verificáveis. A conferência automática das citações é estrutural; qualidade jurídica em casos reais ainda precisa de avaliação humana (`docs/adr/003-geracao-hospedada.md`).
- [x] Implementar estados `answered`, `evidence_only` e `insufficient_basis`, temas próximos na abstenção, dois modos de consulta, feedback nos três estados e SSE sem texto antes da validação. O teste com provedor espião confirmou zero chamadas externas no modo confidencial. O limiar calibrado ainda precisa de um conjunto maior.

**Aceite:** cada afirmação jurídica exibida tem citação verificável com `chunk_id`, `source_version_id`, hash e trecho. Sem suporte, o sistema se abstém. Um provedor espião recebe zero conteúdo de um caso confidencial.

### 5. Interface do fluxo principal — implementada; novo layout aguarda inspeção visual

- [x] Criar frontend React/Vite/TypeScript com login, lista de casos, corpus navegável, upload, chat e leitor de fonte.
- [x] Mostrar escopo consultado, progresso sem texto provisório, aviso temporal e estado do documento.
- [x] Abrir a versão exata da Constituição/ADCT ou de documento do caso ao clicar numa citação; o painel foi verificado em toque e com foco/Escape pelo teclado.
- [x] Entregar estados vazio/carregando/erro/parcial e layout responsivo de celular, tablet e desktop. Em 26/09/2026, o espaço do caso foi reorganizado conforme o mockup: documentos/leitor no centro e copiloto à direita; o build TypeScript passou. A inspeção visual das novas larguras em navegador ainda precisa ser repetida.
- [x] Incluir alternância Pergunta/Situação, feedback inclusive em abstenções, consulta de auditoria para o dono do caso e progresso SSE no estilo do mockup.

**Aceite:** a jornada inteira do primeiro parágrafo funciona pela interface, inclusive teclado e tela de 375 px, sem usar o Swagger para completar tarefas.

### 6. Fechamento do MVP — automação executada; validação humana pendente

- [x] Executar em Compose descartável testes adversariais de autorização, injeção por documento, exclusão durante job e restauração de backup cifrado com reaplicação das exclusões. O ensaio está em `scripts/smoke_stage6.py` e na CI.
- [x] Preparar 24 perguntas para revisão humana, modelo da partição final privada e ferramenta que valida e congela as três partições. **Ainda não há dataset aprovado nem teste final congelado**; essa parte aguarda a revisão do responsável.
- [x] Medir E5 real/pgvector, SSE e resposta local com 1 e 5 clientes; registrar as metas não atingidas. A revisão de alegações por pessoa, custo de provedor, acessibilidade com participantes e tarefas humanas continuam pendentes.
- [x] Atualizar README, matriz de aceite e ADRs com a evidência e os limites medidos.

**Estado:** fechamento técnico parcial. Os resultados, o roteiro da revisão e as instruções de congelamento estão em `docs/avaliacao-mvp.md`.

**Aceite:** os fluxos e portões acima passam em ambiente reproduzível, e o MVP pode ser demonstrado do login à conferência da fonte sem intervenção manual no banco.

## Próximo portão

O responsável revisará as perguntas e executará as tarefas humanas posteriormente. Depois, congelar o teste final e avaliar sem ajustá-lo após a abertura; otimizar a latência da busca. Revisar as condições de tratamento de dados e avaliar respostas geradas em casos reais não confidenciais antes de alegar qualidade jurídica. A revisão jurídica da vigência em data específica continua necessária antes de afirmar temporalidade na resposta.
