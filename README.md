# Nomos

Assistente jurídico com RAG para advogados. Ele responde perguntas sobre a Constituição, os principais códigos, a CLT e outras leis de uso frequente e sobre os documentos de cada caso. Cada afirmação da resposta cita um trecho conferido literalmente na fonte. Quando não há base, o sistema se abstém.

O Nomos nasceu como TCC, já concluído, e agora é desenvolvido como produto para escritórios. O MVP funciona, mas falta a validação jurídica e ele ainda não deve receber dados reais de clientes. O que falta para isso está no [caminho para produto](docs/caminho-para-produto.md). O detalhe técnico do que já funciona está no [roteiro do MVP](docs/mvp.md) e no [plano de implementação](plano-implementacao.md).

## Executar

Requer Docker Engine com o plugin Compose. Na raiz do repositório:

```sh
./iniciar-mvp.sh                              # sobe tudo e cria a primeira conta
./iniciar-mvp.sh --email pessoa@example.org   # cria outra conta, se não existir
./iniciar-mvp.sh --stop                       # para sem apagar os dados
```

Na primeira execução, o script:
- gera o `.env` com senhas e chave aleatórias;
- sobe banco, API, worker de OCR e frontend;
- importa as leis e cria o índice de busca;
- pede e-mail e senha da primeira conta.

Antes, coloque no `.env` a `GEMINI_API_KEY` e `NOMOS_HOSTED_EGRESS_APPROVED=true`. Sem isso, a busca não funciona. Depois de mudar o `.env`, recrie a API com `docker compose up -d --no-deps api`.

- Interface: <http://localhost:5173>
- API e documentação das rotas: <http://localhost:8000/docs>

`docker compose down -v` apaga todos os dados locais. Use só se for essa a intenção.

Sem o script, configure o `.env` e rode:

```sh
docker compose up -d --build
docker compose run --build -T --rm atualizador --once   # importa as leis e gera o índice; repita após mudar o modelo
docker compose run --rm admin create-user --email pessoa@example.org
```

## Como funciona

- **Casos:** cada caso pertence a quem o criou e fica isolado dos outros, inclusive dos casos do mesmo usuário. Isso vale no banco, com RLS por usuário e caso.
- **Documentos:** PDF, DOCX ou TXT de até 20 MiB; PDFs com até 50 páginas. O worker extrai o texto, faz OCR local de páginas digitalizadas e marca cada versão como pronta, parcial ou com falha. Versão sem texto útil não entra na busca.
- **Perguntas:** em caso normal, o `gemini-4-helium` recebe o caso (documentos, leis salvas, notas e as 10 últimas trocas do chat aberto; num caso acima de 100 mil tokens, só as páginas mais relevantes) e pode pedir uma busca na legislação. O servidor confere cada trecho citado antes de mostrar a resposta. Detalhes em [fluxo do chat](docs/fluxo-chat.md).
- **Chats:** cada caso guarda vários chats, que podem ser reabertos ou excluídos de vez. O modelo só recebe o histórico do chat aberto.
- **Modo confidencial:** nenhum modelo gera resposta; o copiloto mostra só os trechos encontrados. Perguntas e trechos ainda vão ao Google para gerar os embeddings ([ADR-002](docs/adr/002-embeddings-mvp.md)).
- **Corpus:** CF, ADCT, CC, CDC, CLT, CP, CPC, CPP, CTN, ECA, EC 141/2026, LEP, LGPD, LOAS, DL 911/1969 e Leis 5.478/1968, 6.830/1980, 7.716/1989, 8.213/1991, 8.245/1991, 9.099/1995, 9.514/1997, 10.741/2003, 11.101/2005, 11.340/2006 e 11.343/2006 (8.071 artigos), a partir de snapshots do [Planalto](https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm) fixados por SHA-256. A data da coleta, a lista de artigos e os apelidos de cada lei ficam em [`backend/data/manifests/`](backend/data/manifests/). Artigos revogados aparecem na navegação, mas ficam fora da busca. A vigência em data específica ainda não é validada.
- **Jurisprudência:** as súmulas vinculantes do STF de 1 a 63, menos a 30, que nunca foi publicada. A 9, cancelada, aparece na navegação e fica fora da busca; se a pergunta a cita pelo número, o copiloto avisa que ela foi cancelada. Também as súmulas do STJ de 1 a 676: 30 estão canceladas ou revogadas e seguem a mesma regra; as alteradas trazem só a redação atual. Súmulas comuns do STF, as do TST e as decisões ainda não entraram.

## Dados e segurança

- Originais, texto extraído, mensagens e notas são cifrados com AES-GCM; a chave `NOMOS_DATA_KEY` fica fora da imagem e dos backups.
- O texto da busca lexical fica em claro no PostgreSQL. Com dados reais, use volumes cifrados para banco, arquivos e backups.
- Excluir um documento apaga na hora o arquivo, todas as versões, o texto da busca e os vetores. Trechos já citados em respostas continuam no chat até ele ser excluído.
- O login vale 12 horas e só na aba. Com "Lembrar meu login", o token de sessão fica no navegador por 30 dias; a senha nunca é guardada. Sair, redefinir a senha e excluir a conta encerram a sessão.
- Excluir a conta pede a senha e apaga na hora todos os casos do usuário, as sessões, o uso do plano, o e-mail e a senha. Fica só um id sem dados pessoais. Os dois ainda existem, cifrados, nos backups até eles vencerem.
- O volume `deletion_ledger` fica fora do backup do banco. O serviço `reconcile` reaplica as exclusões antes de a API subir, inclusive depois de uma restauração.
- A Gemini API usada é de plano pago. Uma chave de plano gratuito não deve receber dados reais ([ADR-003](docs/adr/003-geracao-hospedada.md)).
- Backup cifrado, restauração, rotação de chaves e limite de taxa: [operação segura](docs/operacao-segura.md).

## Atualização das leis

É automática. O serviço `atualizador` sobe com o Nomos, confere o Planalto ao iniciar e depois a cada 24 horas. Se alguma lei mudou, ele publica o texto e o índice juntos; até terminar, a busca usa a versão anterior.

```sh
docker compose logs atualizador   # o que mudou, artigo por artigo, e o que foi recusado
```

O serviço mantém a versão publicada quando a página vem quebrada ou quando um artigo, parágrafo ou inciso some sem aviso de revogação, o que costuma ser erro de edição do Planalto. O log mostra `ATENÇÃO` e o motivo; as outras leis seguem atualizando. O mesmo aviso aparece, sem bloquear nada, quando o Senado lista uma alteração recente que o Planalto ainda não mostra (a CF não tem essa conferência). Se a mudança estiver certa, aceite-a no repositório e recrie o serviço:

```sh
PYTHONPATH=backend/src python3 -m nomos.ingestion.planalto --aceitar-sumidos
docker compose up -d --build atualizador
```

As súmulas vinculantes ficam fora dessa rotina, porque o [site do STF](https://portal.stf.jus.br/jurisprudencia/sumariosumulas.asp?base=26) recusa acesso automático. Para incluir, revisar ou cancelar uma, copie `backend/data/raw/sv-*.htm` para `/tmp/sv.htm`, edite a cópia (título em `<h4>`, com “(cancelada)” quando for o caso, e texto em `<p>`), confira com a página do STF e fixe a versão nova:

```bash
PYTHONPATH=backend/src python3 -c "from pathlib import Path; from nomos.ingestion.planalto import update; print(update(Path('backend/data/manifests/sv.json'), Path('/tmp/sv.htm').read_bytes(), None))"
```

As do STJ saem do [PDF oficial](https://scon.stj.jus.br/docs_internet/jurisprudencia/tematica/download/SU/Verbetes/VerbetesSTJ.pdf), que pode demorar a trazer súmulas novas. Baixe o arquivo em `/tmp/stj.pdf` e fixe a versão nova:

```bash
pdftotext -layout /tmp/stj.pdf - | PYTHONPATH=backend/src python3 -m nomos.ingestion.stj > /tmp/stj.htm
PYTHONPATH=backend/src python3 -c "from pathlib import Path; from nomos.ingestion.planalto import update; print(update(Path('backend/data/manifests/stj.json'), Path('/tmp/stj.htm').read_bytes(), None))"
```

O comando `planalto` também serve, sem a opção, para trazer ao repositório a versão que o serviço já publicou. Os testes e a avaliação usam a versão do repositório; para medir com ela, pare o `atualizador` e rode `ingest` e `index-public`.

**Emenda constitucional nova.** As datas de vigência das redações antigas vêm de `backend/data/amendments/constitution.json`, conferido à mão. Quando o Planalto publica uma emenda que não está lá, o texto novo entra normalmente, mas os artigos que ela mudou ficam sem redações antigas, e o log mostra `ATENÇÃO`. Para recuperá-las, leia a cláusula de vigência da emenda, acrescente-a ao arquivo e publique. `scripts/conferir_vigencia.py` compara o resultado com o normas.leg.br.

## Administração

```sh
docker compose run --rm admin issue-reset --email pessoa@example.org   # token de recuperação
```

Entregue o token de recuperação por um canal seguro. A pessoa usa o token em `POST /api/v1/auth/reset-password` em até 30 minutos. Ele vale uma vez e encerra as sessões anteriores.

O plano define quantas perguntas cada pessoa pode fazer no chat, por dia e por mês. Contas novas começam no `essencial`:

| Plano | Por dia | Por mês |
|---|---|---|
| `essencial` | 25 | 300 |
| `profissional` | 70 | 1.000 |
| `escritorio` | 180 | 3.000 |
| `administrador` | sem limite | sem limite |

O `administrador` só tira o limite de perguntas: não dá acesso a casos ou documentos de outras pessoas. O plano só muda por este comando, no servidor:

```sh
docker compose run --build --rm admin set-plan --email pessoa@example.org --plan profissional
```

Os limites ficam na tabela `plan` e podem ser alterados no banco sem novo deploy.

Para inspecionar o banco, use DBeaver ou pgAdmin em `127.0.0.1:5432`, banco `nomos`, usuário `nomos_admin`, com a senha `NOMOS_DB_PASSWORD` do `.env`. Esse usuário pode alterar dados, então prefira o modo somente leitura.

## Deploy

Com a variável `DEPLOY_ENABLED=true` no repositório, todo push na `main` que passa na CI é publicado: o job `deploy` de `.github/workflows/mvp.yml` entra no servidor por SSH e executa `scripts/deploy.sh` com o commit testado. Sem a variável, o job é pulado.

O script compila tudo antes de mexer no que está no ar, copia o banco, recria os serviços do Compose (menos o `frontend`), espera `/health/ready` e só então troca `frontend/dist`. A API fica fora do ar por alguns segundos. O detalhe de cada deploy fica no servidor, dentro de `.git`: `deploy.log` e `antes-do-deploy.dump`, a cópia do banco, trocada a cada deploy.

Não há volta automática. Se a API não ficar pronta, o job falha e o frontend anterior continua no ar; corrija ou reverta na `main`, e o push seguinte publica. Uma migração já aplicada não é desfeita pela reversão do código.

Para configurar, uma vez:

1. No servidor, atualize o projeto para um commit que tenha `scripts/deploy.sh`. O servidor precisa de Git, Node, Python 3 e Docker com Compose.
2. Crie uma chave SSH só para isso e instale a parte pública em `authorized_keys` presa ao script: `restrict,command="/opt/nomos/scripts/deploy.sh" ssh-ed25519 ...`.
3. No GitHub, crie o ambiente `production`, limitado à branch `main`, com os secrets `DEPLOY_SSH_KEY` (chave privada), `DEPLOY_KNOWN_HOSTS` (linha do `known_hosts` do servidor, conferida) e `DEPLOY_TARGET` (`usuario@servidor`).
4. Crie a variável `DEPLOY_ENABLED=true` no repositório. Para pausar o deploy, apague-a.

A chave só executa o script, mas quem consegue enviar para a `main` decide o que roda no servidor. Proteja a branch.

## Verificação

```sh
# testes unitários
PYTHONPATH=backend/src python3 -m unittest discover -s backend/tests -v

# ensaios integrados (os .py exigem um projeto Compose descartável)
./scripts/smoke.sh                                       # subida, importação, API e idempotência
python3 scripts/smoke_stage23.py --project <projeto>     # contas, isolamento, documentos, OCR, exclusão
python3 scripts/smoke_stage45.py --project <projeto>     # busca, citações, chat e modo confidencial
python3 scripts/smoke_stage6.py --project nomos-stage6 --disposable   # injeção, backup, restauração, rotação de chave e limite de taxa
```

O `smoke_stage6` precisa do `age` e do `zstd`. `smoke_stage45` e `smoke_stage6` usam o adaptador determinístico de `docker-compose.test-embeddings.yml`, que não chama o Google. A CI (`.github/workflows/mvp.yml`) roda tudo isso.

A avaliação está em [avaliação do MVP](docs/avaliacao-mvp.md) e os experimentos em [`docs/experiments/`](docs/experiments/README.md). Ainda não há teste final nem validação jurídica humana. A política de recuperação com reranker local está desligada por padrão; ver [ajuste da recuperação](docs/ajuste-recuperacao.md).
