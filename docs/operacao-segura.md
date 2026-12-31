# Operação segura: backup, chaves e limite de taxa

Os comandos rodam na pasta do Nomos no servidor. O ensaio automático de tudo isto é o `scripts/smoke_stage6.py`.

## O serviço `proxy`

O `proxy` (nginx) ocupa a porta `127.0.0.1:8000`, para onde o Caddy aponta; a API não publica mais porta. O `scripts/deploy.sh` já sobe os dois. Num deploy manual, inclua o `proxy`, senão o site fica fora do ar:

```sh
docker compose up -d --build api proxy worker atualizador
```

## Limite de taxa

As regras ficam em [`deploy/nginx.conf`](../deploy/nginx.conf) e valem por IP:

| Rotas | Limite | Folga |
|---|---|---|
| Login, troca de senha e exclusão de conta | 20 por minuto | 10 |
| Todas as outras | 20 por segundo | 60 |

Quem passa do limite recebe HTTP 429. O bloqueio por conta (5 senhas erradas em 15 minutos) e a cota de perguntas do plano continuam valendo na API. Os números são iniciais: reveja-os com o uso real, porque um escritório inteiro pode sair pelo mesmo IP.

O IP vem do `X-Forwarded-For` que o Caddy envia. Se um dia houver outro proxy na frente do Caddy, como uma CDN, configure `trusted_proxies` nele; sem isso, todos os visitantes contam como um só.

O arquivo faz parte da imagem do `proxy`, então uma mudança nele entra no próximo deploy.

## Backup

A rotina já existe na VPS, fora deste repositório: o `cron` (`/etc/cron.d/nomos-backup-prep`) roda `/usr/local/sbin/docker-backup-prep.sh`, e o pacote vai para o Google Drive com o rclone. O script gera três arquivos cifrados com `age`, para a chave pública de `/etc/nomos-backup/recipient.txt`:

| Arquivo | Conteúdo |
|---|---|
| `nomos-db.dump.age` | Banco (`pg_dump -Fc`) |
| `nomos-volumes.tar.zst.age` | Documentos (`private_blobs`) e lista de exclusões (`deletion_ledger`) |
| `nomos-env.age` | `.env`, com a `NOMOS_DATA_KEY` e as senhas daquele dia |

- **Chave privada do `age`:** abre os três arquivos, inclusive a `NOMOS_DATA_KEY`. Guarde-a fora da VPS e fora do Google Drive, em dois lugares seguros. Sem ela, nenhum backup abre.
- **Retenção:** um caso, documento ou conta excluídos ainda existem, cifrados, nos backups antigos do Drive. O prazo escolhido é de 7 dias; a limpeza dos mais antigos é feita na rotina da VPS, não neste repositório.
- **Conferência:** veja de tempos em tempos se o arquivo do dia chegou ao Drive e restaure um backup real numa máquina de teste a cada três meses.

### Restaurar

Precisa de `age`, `zstd` e da chave privada, que só deve ficar no servidor durante a restauração. Abra o pacote do Drive (`vps-backup-<data>.tar.zst.age`) do dia escolhido e o do dia mais recente, e separe os arquivos `nomos-*.age` de cada um numa pasta.

```sh
scripts/restaurar.sh <pasta-do-dia> <pasta-do-dia-mais-recente> <chave-age.txt> --substituir-dados
```

O script confere os arquivos do banco e dos documentos antes de alterar algo, restaura num banco novo e só então troca. O banco e os documentos anteriores continuam no servidor, como `nomos_anterior` e `private_blobs/.anterior`. As exclusões vêm do backup mais recente, para que um caso, documento, chat ou conta apagados depois do dia escolhido não voltem.

Numa máquina nova, recrie antes o `.env` a partir do `nomos-env.age` do dia escolhido. Numa máquina em uso cuja `NOMOS_DATA_KEY` mudou desde então, restaure e faça a rotação abaixo com a chave daquele dia em `NOMOS_DATA_KEY_PREVIOUS`.

Depois de conferir os dados, apague os dados anteriores com os comandos que o script mostra, antes de qualquer rotação de chave, e remova a chave privada do servidor.

## Rotação de chaves

Troque as chaves uma vez por ano e sempre que houver suspeita de vazamento ou saída de alguém com acesso ao servidor.

### `NOMOS_DATA_KEY` (cifra documentos, conversas e notas)

O site fica fora do ar durante a troca.

1. Rode o backup e confira que ele terminou.
2. No `.env`, passe o valor atual para `NOMOS_DATA_KEY_PREVIOUS` e ponha uma chave nova em `NOMOS_DATA_KEY`. O comando que gera a chave está no `.env.example`.
3. Cifre tudo de novo e volte a subir:

```sh
docker compose stop api worker
docker compose run --build --rm rotate-key
docker compose up -d api worker
```

4. Abra um caso com documento e conversa para conferir e apague `NOMOS_DATA_KEY_PREVIOUS` do `.env`.
5. A chave antiga continua no `nomos-env.age` dos backups daquela época, então não precisa de outra cópia.

Se o comando falhar no meio, não suba a API: corrija o problema e rode-o de novo. Ele pula o que já foi trocado.

### Senhas do banco

- `NOMOS_APP_PASSWORD`, `NOMOS_AUTH_PASSWORD` e `NOMOS_WORKER_PASSWORD`: mude no `.env` e rode `docker compose up -d api worker`. O serviço `migrate` atualiza as senhas no banco.
- `NOMOS_DB_PASSWORD`: rode `docker compose exec db psql -U nomos_admin -d nomos -c '\password'`, ponha a mesma senha no `.env` e rode `docker compose up -d api worker atualizador`.

### `GEMINI_API_KEY`

Crie a chave nova no Google, troque no `.env`, rode `docker compose up -d api atualizador`, faça uma pergunta de teste e só então revogue a antiga.

### Chave dos backups

Gere outro par com `age-keygen` fora do servidor e troque a chave pública em `/etc/nomos-backup/recipient.txt`. Guarde a chave privada antiga até apagar o último backup feito com ela.

## Fora do repositório

- **Volumes cifrados:** o texto usado na busca fica em claro no PostgreSQL. A cifragem do disco (LUKS ou a opção do provedor) depende do servidor.
- **Contrato do Gemini:** confirmar por escrito que os dados não treinam modelos e qual é a retenção ([ADR-003](adr/003-geracao-hospedada.md)).
