# Caminho até o MVP do Nomos

> Registro do MVP. A direção atual do projeto está em [caminho para produto](caminho-para-produto.md).

**Estado em 30/11/2026:** etapas 0 a 5 implementadas; etapa 6 com automação concluída e validação humana pendente. Este documento define um recorte entregável do produto; o [plano de implementação](../plano-implementacao.md) e a [matriz de aceite](../matriz-aceite.md) são as referências para o projeto completo. Não há datas de calendário nesta sequência.

## O que significa “MVP completo”

Uma pessoa autorizada consegue entrar, criar um caso, consultar a Constituição e o ADCT, enviar ao menos um documento PDF/DOCX/TXT, fazer uma pergunta e conferir uma resposta com cada afirmação jurídica ligada à versão e ao trecho da fonte. Se faltar base, o sistema se abstém. Em caso confidencial, mostra apenas evidências locais, sem chamar um gerador externo. Um segundo caso do mesmo usuário não contamina busca, conversa ou documentos do primeiro.

O corpus público do MVP completo contém **somente a Constituição Federal de 1988 e o ADCT**. O CDC permanece no repositório como protótipo inicial, mas não entra na importação padrão nem nas buscas do MVP. As demais leis entraram depois do MVP (ver o [plano do corpus](superpowers/plans/2026-12-21-corpus-outras-legislacoes.md)); a jurisprudência curada continua no planejamento do projeto completo.

Ficam para depois do MVP: geração de contestação cível, exportações PDF/DOCX e ABNT, anotações e grifos, linha do tempo, tags, consulta histórica por data e envio de nova versão de documento pela interface (a API já o oferece). Permanecem nos requisitos do projeto; a ausência deles no MVP não os cancela. RF16 e RF19 seguem fora do escopo.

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
- [x] Aplicar RLS por usuário **e caso**, com contexto `SET LOCAL` a cada transação. Os papéis `owner/editor/viewer` existem no banco, mas desde 17/10/2026 cada caso tem um único dono: o convite de membros foi retirado porque não tinha tela.
- [x] Registrar auditoria sem conteúdo de documentos ou perguntas; definir exclusão idempotente e reaplicação de exclusões antes da API após restauração.
- [x] Testar dois usuários e dois casos do **mesmo** usuário, inclusive conexão reutilizada do pool.

**Aceite:** nenhuma rota privada aceita acesso sem autorização; buscas, histórico e dados de um caso não aparecem no outro. Só depois desse portão serão admitidos documentos privados.

**Evidência local:** `scripts/smoke_stage23.py` cobre:
- login e recuperação de acesso;
- dono único e negação entre usuários e casos;
- pool de conexões reutilizado;
- auditoria e exclusão repetida;
- simulação de restauração de linha e blob removidos pelo `reconcile`.

O isolamento do histórico de conversa é coberto por `smoke_stage45.py`, e o backup cifrado por `smoke_stage6.py`. A rotina de backup, a retenção e a rotação de chaves estão em [operação segura](operacao-segura.md); ativá-las no servidor continua pré-requisito de implantação.

### 3. Documentos de caso e jobs — concluída tecnicamente na API

- [x] Aceitar PDF/DOCX/TXT com limites explícitos; manter versões imutáveis e arquivos protegidos.
- [x] Processar extração/OCR em worker separado, com estados `queued/processing/ready/partial/failed/cancelled`, retentativa e qualidade por página.
- [x] Publicar o índice lexical de uma versão apenas após processamento aceito; cancelar job e remover arquivos e chunks na exclusão do caso.
- [x] Expor pela API do leitor o texto extraído, versão e falhas de extração.

**Aceite:** documento de um caso é recuperável apenas nele; PDF escaneado legível passa por OCR; arquivo sem texto útil não entra silenciosamente na busca.

**Evidência local:** o mesmo ensaio cobre:
- TXT, DOCX, PDF sem camada de texto e arquivo vazio;
- limite de upload e qualidade por página;
- busca do caso;
- versão v2, restauração de v1 e retentativa.

A exclusão de vetores privados é verificada por `smoke_stage6.py`. A interface envia documentos e abre o leitor; envio de nova versão, restauração e retentativa existem só na API.

### 4. Recuperação híbrida e resposta fundamentada — Gemini integrado e validado com dado fictício

- [x] Implementar índices pgvector públicos e privados, busca textual + vetorial com RRF, RLS e filtro de fonte atual. Até 15/10/2026 os embeddings eram locais (E5 multilíngue, 384 dimensões). Desde então, todos os casos, inclusive os confidenciais, usam o `gemini-embedding-2` (768 dimensões), sem modelo local de reserva. A CI usa um adaptador determinístico. Detalhes em `docs/adr/002-embeddings-mvp.md`.
- [x] Medir no conjunto exploratório. Com o E5: recall@8 **6/6**, mediana **557 ms**, p95 **761 ms**; limiar de cobertura 0,60 calibrado em partição separada (**6/6**). Em 18 perguntas comparativas, o `gemini-embedding-2` pôs o dispositivo esperado em 1º lugar em **15/18**, contra 9/18 do E5. Os conjuntos são pequenos. **Pendentes:** recalibrar o limiar e medir a latência com o Gemini, e criar e congelar a partição final antes da avaliação da etapa 6.
- [x] Implementar gerador hospedado no modo normal por `EgressPolicy`, resposta estruturada em linguagem própria e citações para cada parte. O Gemini foi integrado para casos normais (padrão `gemini-4-helium` desde 18/12/2026, escolhido na [comparação com o hydrogen](experiments/2026-12-18-helium-vs-hydrogen/README.md); antes, `gemini-4-hydrogen`, escolhido na [comparação de 30/11](experiments/2026-11-30-comparar-modelos/README.md) entre quatro modelos), com consentimento do responsável e egresso fechado por padrão. Desde 13/10/2026, cada pergunta envia ao modelo o caso inteiro: documentos atuais, leis aplicáveis, notas e histórico. O modelo pode pedir uma busca na CF/ADCT. Um teste real com dados fictícios produziu cinco partes com fontes verificáveis. A conferência automática das citações é estrutural (trecho literal na fonte indicada); a qualidade jurídica em casos reais ainda precisa de avaliação humana. Também falta um teto de tamanho para o contexto (`docs/adr/003-geracao-hospedada.md`).
- [x] Implementar estados `answered`, `evidence_only` e `insufficient_basis`, temas próximos na abstenção, dois modos de consulta, feedback nos três estados e SSE sem texto antes da validação. O teste com provedor espião confirmou zero chamadas ao gerador no modo confidencial. O SSE ainda emite uma única fase de progresso (`retrieving`) antes do resultado; as fases de geração e validação estão em `docs/fluxo-chat.md` como pendência.

**Aceite:** cada afirmação jurídica exibida tem citação verificável com `chunk_id`, `source_version_id`, hash e trecho. Sem suporte, o sistema se abstém. Um gerador espião recebe zero conteúdo de um caso confidencial; os embeddings desse caso continuam indo ao Google (ADR-002).

### 5. Interface do fluxo principal — implementada; inspeção em todas as larguras pendente

- [x] Criar frontend React/Vite/TypeScript com login, lista de casos, corpus navegável, upload, chat e leitor de fonte.
- [x] Mostrar escopo consultado, progresso sem texto provisório, aviso temporal e estado do documento.
- [x] Abrir a versão exata da Constituição/ADCT ou de documento do caso ao clicar numa citação; o painel foi verificado em toque e com foco/Escape pelo teclado.
- [x] Entregar estados vazio/carregando/erro/parcial e layout responsivo de celular, tablet e desktop. Em 26/09/2026, o espaço do caso foi reorganizado conforme o mockup: documentos/leitor no centro e copiloto à direita; o build TypeScript passou. A inspeção visual das novas larguras em navegador ainda precisa ser repetida.
- [x] Incluir alternância Pergunta/Situação, feedback inclusive em abstenções, consulta de auditoria para o dono do caso e indicador de progresso.
- [x] Acrescentar funções do fluxo de caso que não estavam no recorte original:
  - leis aplicáveis por caso, com nota e trecho, adicionadas pelo chat ou pelo “+” do corpus;
  - perfil do caso (cliente, parte contrária, área, processo e observações);
  - número sequencial curto por caso;
  - aviso, na criação do caso, sobre o que vai ao Google em cada modo.

**Aceite:** a jornada inteira do primeiro parágrafo funciona pela interface, inclusive teclado e tela de 375 px, sem usar o Swagger para completar tarefas.

### 6. Fechamento do MVP — automação executada; validação humana pendente

- [x] Executar em Compose descartável testes adversariais de autorização, injeção por documento, exclusão durante job e restauração de backup cifrado com reaplicação das exclusões. O ensaio está em `scripts/smoke_stage6.py` e na CI.
- [x] Preparar perguntas para revisão humana (hoje 150 em rascunho: 75 de desenvolvimento e 75 de calibração), o modelo da partição final privada e a ferramenta que valida e congela as três partições. **Ainda não há dataset aprovado nem teste final congelado**; essa parte aguarda a revisão do responsável.
- [x] Medir E5 real/pgvector, SSE e resposta local com 1 e 5 clientes; registrar as metas não atingidas. A medição precisa ser repetida com o `gemini-embedding-2`. A revisão de alegações por pessoa, custo de provedor, acessibilidade com participantes e tarefas humanas continuam pendentes.
- [x] Atualizar README, matriz de aceite e ADRs com a evidência e os limites medidos.

**Estado:** fechamento técnico parcial. Os resultados, o roteiro da revisão e as instruções de congelamento estão em `docs/avaliacao-mvp.md`.

**Aceite:** os fluxos e portões acima passam em ambiente reproduzível, e o MVP pode ser demonstrado do login à conferência da fonte sem intervenção manual no banco.

## Próximo portão

Em ordem:
1. O responsável revisa as perguntas.
2. Recalibrar o limiar de cobertura e medir busca, resposta e custo por pergunta com os modelos hospedados.
3. ~~Definir um teto para o contexto enviado ao gerador.~~ Feito em 30/11/2026 (`NOMOS_CONTEXT_TOKENS`).
4. Congelar o teste final e avaliar sem ajustá-lo depois de aberto.
5. Executar as tarefas humanas e ligar o `axe-core` na CI.

A Gemini API usada é de plano pago; antes de usar dados reais, falta revisar o tratamento de dados. A revisão jurídica da vigência em data específica continua necessária antes de afirmar temporalidade na resposta.
