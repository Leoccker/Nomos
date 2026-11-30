# Nomos — MVP em desenvolvimento

O corpus público do MVP é **somente a Constituição Federal de 1988 com o ADCT**. A API oferece contas, casos isolados, ingestão de documentos, busca híbrida com pgvector, histórico e citações. A interface inclui login, casos, upload, perguntas e leitura da fonte. O CDC permanece no código como protótipo, mas não é importado nem aparece nas rotas padrão. A jurisprudência fica para o projeto completo. Veja o [roteiro do MVP](docs/mvp.md) para os portões ainda abertos e as [modificações futuras](docs/modificacoes-futuras.md) para a expansão do corpus e do chunking.

## Executar

Requer Docker Engine com o plugin Compose em execução. Na pasta `Projeto/`, execute:

```sh
./iniciar-mvp.sh
```

O script gera `.env` com senhas e chave aleatórias se ele não existir, inicia os serviços, importa CF/ADCT, cria o índice `gemini-embedding-2` e pede e-mail/senha da primeira conta. Se o `.env` já existir, valida e preserva seus valores; execuções seguintes reutilizam volumes e conta. Ele usa o daemon Docker. Se não estiver acessível, inicie-o com `sudo systemctl start docker`. `./iniciar-mvp.sh --email pessoa@example.org` cria uma conta específica se ela ainda não existir. Com `NOMOS_RERANKER_ENABLED=true` no `.env`, o script também inicia o reranker local e carrega o modelo antes da primeira pergunta. Para parar sem apagar os dados, use `./iniciar-mvp.sh --stop`, que encerra também o reranker. Não use `docker compose down -v` a menos que queira excluir os volumes. Se preferir os comandos separados, configure o `.env` antes:

```sh
docker compose up -d --build
docker compose run --build -T --rm ingest
docker compose run --build -T --rm index-public
docker compose run --rm admin create-user --email pessoa@example.org
```

Abra a interface em `http://localhost:5173`. A API fica em `http://localhost:8000`. Os embeddings usam o `gemini-embedding-2` do Google (768 dimensões), então `GEMINI_API_KEY` e `NOMOS_HOSTED_EGRESS_APPROVED=true` são obrigatórios no `.env`. Até 15/10/2026 o índice usava o modelo local [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small); a troca está no [ADR-002](docs/adr/002-embeddings-mvp.md). A interface segue o mockup revisado `RAG Juridico.dc.html`: casos na barra lateral, documentos e leitor no centro, copiloto à direita no desktop, com painéis claros e acentos dourados. Em telas menores, a navegação abre como gaveta e o copiloto vira painel ou tela própria.

Para conferir:

```sh
curl http://localhost:8000/health/ready
curl 'http://localhost:8000/api/v1/corpus/articles/5?norm=cf'
curl 'http://localhost:8000/api/v1/corpus/articles/5?norm=adct'
curl 'http://localhost:8000/api/v1/corpus/search?q=dignidade%20da%20pessoa%20humana&norm=cf'
```

O Compose cria o banco, aplica as migrações e inicia API, worker OCR e frontend. `ingest` valida o arquivo oficial fixado em `backend/data/raw/`, o SHA-256 e o manifesto antes de publicar CF e ADCT em uma transação. `index-public` gera trechos e vetores em um índice sombra e só o ativa quando termina. Após reimportar o corpus ou mudar o modelo de embedding, rode `index-public` de novo. Todos os casos, inclusive os confidenciais, enviam perguntas e trechos de documentos ao Google para gerar os vetores; o modo confidencial continua sem geração de respostas por IA. Se o Google falhar, a busca falha: não há modelo local de reserva ([ADR-002](docs/adr/002-embeddings-mvp.md)). Migrações e importação usam `nomos_admin`; a API, o login e o worker usam papéis limitados e separados (`nomos_app`, `nomos_auth`, `nomos_worker`).

## Visualizar o banco

Use DBeaver ou pgAdmin com tipo PostgreSQL, host `127.0.0.1`, porta `5432`, banco `nomos`, usuário `nomos_admin` e a senha `NOMOS_DB_PASSWORD` do arquivo `.env`. A porta é publicada somente no próprio computador. No DBeaver, crie uma conexão PostgreSQL; no pgAdmin, registre um servidor e preencha esses dados na aba **Connection**. O usuário administrador pode alterar dados: para explorar, prefira consultas `SELECT` e o modo somente leitura do cliente.

Para conferir o índice vetorial: `SELECT count(*), min(vector_dims(embedding)) FROM public_chunk;`.

## Contas, casos, documentos e perguntas

Crie a primeira conta pelo comando administrativo; ele solicita a senha sem colocá-la na linha de comando:

```sh
docker compose run --rm admin create-user --email pessoa@example.org
```

Entre pela interface com essa conta. O login também está em `POST /api/v1/auth/login` com `email` e `password` em JSON; use o `access_token` retornado como `Authorization: Bearer ...` nas chamadas diretas. A recuperação é operada pelo administrador com `docker compose run --rm admin issue-reset --email pessoa@example.org`; entregue o token à pessoa por um canal seguro. Ela envia `token` e `new_password` a `POST /api/v1/auth/reset-password` em até 30 minutos. O token é de uso único e todas as sessões anteriores são revogadas.

`/api/v1/cases` cria e lista casos; cada caso pertence só a quem o criou. As rotas `/{id}` e `/{id}/auditoria` permitem alterar o caso e consultar eventos sem conteúdo privado. Cada transação usa usuário e caso em contexto local do PostgreSQL, com RLS forçada; só o dono acessa e exclui o caso. A exclusão bloqueia acesso, cancela jobs, remove os arquivos cifrados e os registros privados. A lista externa de exclusões é reaplicada pelo serviço `reconcile` antes de a API iniciar, inclusive após restaurar o banco.

Faça upload com corpo binário para `POST /api/v1/cases/{id}/documents`, incluindo `X-Filename` e o `Content-Type` correspondente à extensão `.pdf`, `.docx` ou `.txt`. O limite é 20 MiB; PDFs têm no máximo 50 páginas. O retorno `202` contém `document_id`, `version_id` e `processing_status=queued`. O worker extrai texto e usa OCR local para páginas digitalizadas. Consulte `GET /api/v1/cases/{id}/documents/{document_id}` para acompanhar `ready`, `partial` ou `failed`, qualidade por página em `.../versions/{version_id}/text`, e `GET .../documents/search?q=...` para busca do caso. Uma versão sem texto útil fica `failed` e não entra no índice. Envie nova versão em `POST .../{document_id}/versions`, restaure uma versão publicada em `POST .../versions/{version_id}/restore` e repita falhas em `POST .../versions/{version_id}/retry` (até três tentativas).

Na interface, crie um caso, envie documentos, espere o estado `Pronto` ou `Parcial` e escolha **Pergunta** ou **Descrever situação**. O chat consulta Constituição, ADCT e documentos do caso conforme o escopo escolhido; na interface, a pergunta aparece no chat com o indicador “Pensando…” enquanto o servidor responde por SSE, e só o resultado validado é exibido. `POST /api/v1/cases/{id}/chat` também retorna `answered`, `evidence_only` ou `insufficient_basis`; `GET` no mesmo caminho mostra o histórico. Cada citação contém trecho, hash, ID do chunk e da versão. Ao clicar, a interface abre a versão legal exata ou a versão do documento privado. Todos os estados permitem avaliar utilidade. O dono do caso pode abrir a auditoria sem conteúdo das perguntas. O texto consolidado não garante vigência em data específica.

Casos confidenciais mostram somente evidências locais; a política de saída impede chamada ao gerador hospedado. Para casos normais, o adaptador Gemini usa `gemini-4-hydrogen` com raciocínio `low` (escolhido numa [comparação exploratória](docs/experiments/2026-11-30-comparar-modelos/README.md) entre quatro modelos). A cada pergunta, o servidor envia o texto completo dos documentos atuais do caso, as leis aplicáveis salvas, as notas do advogado (marcadas como não citáveis) e o histórico do chat com os trechos já citados; o resto da CF/ADCT só entra se o modelo pedir uma busca, que roda uma única vez com até três consultas. Assim, “resuma”, “explique melhor” ou “e a pena?” são respondidas com o caso e a conversa à vista. Cada parágrafo aponta para trechos literais; o servidor confere cada trecho na fonte indicada e localiza o chunk e a página, mas essa conferência estrutural não garante que toda interpretação esteja juridicamente correta. Cada pergunta faz no máximo duas chamadas, com até 4.096 tokens de saída; só um 503 (“alta demanda”, que não gasta cota) é repetido, até duas vezes. Se o modelo não responder, a interface avisa e mostra só a busca local. Ainda não há teto de tamanho para esse contexto; ele fica para uma próxima mudança. O fluxo está em [`docs/fluxo-chat.md`](docs/fluxo-chat.md). Um teste real com dados fictícios retornou cinco partes fundamentadas; a revisão jurídica humana ainda é necessária. `NOMOS_HOSTED_EGRESS_APPROVED=true` ativa o Gemini para casos normais; após trocar a chave, rode `docker compose up -d --no-deps api` para recriar a API com o novo valor. O [ADR-003](docs/adr/003-geracao-hospedada.md) registra o tratamento de dados e o limite da validação. A implantação usa plano pago da Gemini API. Uma chave de plano gratuito não deve receber dados reais, porque nesse plano o [Google pode usar entradas e saídas para melhorar seus produtos](https://ai.google.dev/gemini-api/docs/pricing).

Os originais e o texto extraído são cifrados com AES-GCM. O índice lexical guarda texto dentro do PostgreSQL para permitir FTS: antes de usar dados reais, coloque os volumes de banco, blobs e backups em armazenamento cifrado e mantenha `NOMOS_DATA_KEY` fora de imagens e backups. Conserve o volume `deletion_ledger` fora do backup do banco e inclua sua reaplicação no procedimento de restauração. A rotação de chaves e a política de backup/retenção da implantação ainda precisam ser definidas antes de produção.

Os 276 artigos da CF e 148 do ADCT incluem artigos que o Planalto marca como revogados. Esses aparecem na navegação com `source_status=revogado` e ficam fora da busca padrão. `source_status=texto_consolidado` apenas descreve o estado no HTML coletado; ainda não confirma a vigência jurídica de cada dispositivo em uma data. O arquivo original conserva redações riscadas para a futura extração histórica.

## Política de recuperação experimental

Por padrão, o portão de suficiência é lexical/semântico. Uma política alternativa, avaliada em [`docs/experiments/`](docs/experiments/README.md), usa o reranker local para aprovar trechos literais e entrega ao gerador somente os trechos aprovados. Ela combina um portão temático, que se abstém quando a pergunta foge do corpus e deixa o gerador decidir nas demais, a regra de expressões entre aspas e um glossário doutrinário em rascunho (`backend/data/glossary/cf.json`, 47 termos ainda sem fonte revisada). Tudo fica desligado por padrão e vale somente para os escopos de `NOMOS_RERANKER_SCOPES`; o perfil atual foi calibrado apenas para “Constituição e ADCT”. Para ativar, siga [`docs/ajuste-recuperacao.md`](docs/ajuste-recuperacao.md): `NOMOS_RERANKER_THRESHOLDS` precisa ser o `runtime_profile` que o comparador emitiu para a mesma configuração, caso contrário o escopo se abstém. Esse portão vale para o caminho local (casos confidenciais ou sem gerador); no caminho com contexto do caso, quem decide se há base é o modelo, e a validação literal decide o que sobrevive.

## Verificação

Na raiz do repositório, os testes do parser usam apenas Python:

```sh
PYTHONPATH=Projeto/backend/src python3 -m unittest discover -s Projeto/backend/tests -v
```

Para conferir também Compose, importação, API e idempotência:

```sh
cd Projeto
./scripts/smoke.sh
```

Para conferir as etapas 2 e 3 em um projeto Compose **descartável** já iniciado, construa `admin` e execute:

```sh
docker compose build admin
python3 scripts/smoke_stage23.py --project nome-do-projeto-compose
```

Esse ensaio cria contas e documentos de teste, cobre dois usuários, dois casos do mesmo usuário, reutilização do pool, permissões, TXT/DOCX/PDF escaneado com OCR, falha/retentativa, recuperação de senha, exclusão e reaplicação da lista de exclusões após simular uma restauração. Ele também roda na CI.

Para testar as etapas 4 e 5 em um Compose descartável, use o override `docker-compose.test-embeddings.yml`. Ele substitui o modelo por vetores determinísticos **apenas para validar a integração**, sem medir qualidade de ranking. Após importar e indexar o corpus, rode `python3 scripts/smoke_stage45.py --project nome-do-projeto-compose`. O ensaio cobre busca por caso, citações, histórico, feedback, dois modos, auditoria, isolamento entre casos e zero chamadas ao gerador no modo confidencial. `npm run build` em `frontend/` confere o TypeScript. Para medir o modelo de embeddings real, use `python -m nomos.retrieval.evaluate --user-id UUID --case-id UUID` no contêiner da API, após gerar o índice; o script usa somente desenvolvimento e calibração, não o teste final. A primeira medição e suas limitações estão em [`docs/adr/002-embeddings-mvp.md`](docs/adr/002-embeddings-mvp.md).

Para a etapa 6, `python3 scripts/smoke_stage6.py --project nomos-stage6 --disposable` executa testes destrutivos **somente em um Compose de teste isolado** com o override de embeddings determinísticos e corpus já importado/indexado. Ele verifica injeção por documento, autorização, exclusão durante extração, backup cifrado, restauração real do banco/blobs e reaplicação do ledger. A CI também executa esse ensaio no projeto `nomos-ci`. `scripts/benchmark_mvp.py` mede o primeiro evento SSE e a resposta local com o modelo de embeddings real (medido com o E5 antes de 15/10/2026); resultados e limites estão em [`docs/avaliacao-mvp.md`](docs/avaliacao-mvp.md). A fila de 150 perguntas em rascunho (75 de desenvolvimento e 75 de calibração, 30 delas com vocabulário doutrinário) está em `backend/data/eval/review_queue.json` e aguarda revisão humana. Para comparar políticas de recuperação e medir as respostas do gerador, veja [`docs/experiments/README.md`](docs/experiments/README.md). Somente depois crie o teste final privado e use `scripts/freeze_eval.py` para congelar as partições. **Ainda não existe resultado de teste final nem validação jurídica humana.**

A verificação integrada também roda em `.github/workflows/mvp.yml`. Para encerrar os serviços e apagar o banco local do teste, use `docker compose down -v` **somente se quiser remover seus dados locais**.

## Fonte

Snapshot oficial do [Planalto](https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm), coletado em 23/09/2026 e registrado em `backend/data/manifests/constitution.json`. O texto congelado permite reproduzir a importação mesmo que a página oficial mude.
