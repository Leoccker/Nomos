# Operação segura: backup, chaves e limite de taxa

Os comandos rodam na pasta do Nomos no servidor. O ensaio automático de tudo isto é o `scripts/smoke_stage6.py`.

## Primeiro deploy desta versão

O serviço `proxy` (nginx) passou a ocupar a porta `127.0.0.1:8000`, que antes era da API. O Caddy continua apontando para o mesmo endereço, mas o deploy precisa subir também o `proxy`; sem ele, o site fica fora do ar:

```sh
docker compose up -d api proxy worker atualizador
```

## Limite de taxa

As regras ficam em [`deploy/nginx.conf`](../deploy/nginx.conf) e valem por IP:

| Rotas | Limite | Folga |
|---|---|---|
| Login e troca de senha | 20 por minuto | 10 |
| Todas as outras | 20 por segundo | 60 |

Quem passa do limite recebe HTTP 429. O bloqueio por conta (5 senhas erradas em 15 minutos) e a cota de perguntas do plano continuam valendo na API. Os números são iniciais: reveja-os com o uso real, porque um escritório inteiro pode sair pelo mesmo IP.

O IP vem do `X-Forwarded-For` que o Caddy envia. Se um dia houver outro proxy na frente do Caddy, como uma CDN, configure `trusted_proxies` nele; sem isso, todos os visitantes contam como um só.

Depois de mudar o arquivo: `docker compose restart proxy`.

## Backup

### Política

- **Frequência:** diária. No pior caso, perde-se um dia de trabalho.
- **Retenção:** 30 dias (`KEEP_DAYS` em `scripts/backup.sh`). Um caso excluído ainda existe, cifrado, nos backups até esse prazo; informe isso aos escritórios.
- **Cópia externa:** copie a pasta para fora do servidor todo dia. Um backup só no servidor se perde com ele.
- **Ensaio:** restaure um backup real numa máquina de teste a cada três meses.

### Preparar a chave (uma vez, no computador do operador, não no servidor)

```sh
gpg --quick-gen-key nomos-backup default default never
gpg --armor --export nomos-backup > nomos-backup-publica.asc
gpg --armor --export-secret-keys nomos-backup > nomos-backup-privada.asc
```

Só o arquivo público vai para o servidor. Guarde o privado e a senha dele em dois lugares seguros: sem eles, nenhum backup abre.

A `NOMOS_DATA_KEY` não entra no backup. Guarde-a também fora do servidor, separada dos backups: sem ela, documentos, conversas e notas restaurados ficam ilegíveis.

### Rodar

```sh
scripts/backup.sh /var/backups/nomos /etc/nomos/nomos-backup-publica.asc
```

Cada execução cria uma pasta `nomos-<data em UTC>` com o banco, os arquivos e a lista de exclusões, tudo cifrado. Se algo falhar, o script sai com erro e não apaga nenhum backup antigo. Agende-o no `cron` ou no `systemd` e avise-se quando falhar.

### Restaurar

Precisa da chave privada: importe-a com `gpg --import` só para a restauração.

```sh
scripts/restaurar.sh /var/backups/nomos/nomos-<data> --substituir-dados
```

O script confere todos os arquivos antes de alterar algo, restaura num banco novo e só então troca. O banco anterior continua no servidor como `nomos_anterior`. As exclusões vêm do backup mais recente da mesma pasta, para que um caso apagado depois do backup escolhido não volte; por isso, numa máquina nova, copie também a pasta do backup mais recente.

Numa máquina nova, recrie antes o `.env` com a `NOMOS_DATA_KEY` da época do backup. Se a chave mudou desde então, restaure e faça a rotação abaixo com a chave antiga em `NOMOS_DATA_KEY_PREVIOUS`.

Depois de conferir os dados, apague o `nomos_anterior` com o comando que o script mostra e remova a chave privada do servidor: `gpg --delete-secret-keys nomos-backup`.

## Rotação de chaves

Troque as chaves uma vez por ano e sempre que houver suspeita de vazamento ou saída de alguém com acesso ao servidor.

### `NOMOS_DATA_KEY` (cifra documentos, conversas e notas)

O site fica fora do ar durante a troca.

1. Faça um backup.
2. No `.env`, passe o valor atual para `NOMOS_DATA_KEY_PREVIOUS` e ponha uma chave nova em `NOMOS_DATA_KEY`. O comando que gera a chave está no `.env.example`.
3. Cifre tudo de novo e volte a subir:

```sh
docker compose stop api worker
docker compose run --build --rm rotate-key
docker compose up -d api worker
```

4. Abra um caso com documento e conversa para conferir e apague `NOMOS_DATA_KEY_PREVIOUS` do `.env`.
5. Guarde a chave antiga fora do servidor até vencer o último backup feito com ela (30 dias).

Se o comando falhar no meio, não suba a API: corrija o problema e rode-o de novo. Ele pula o que já foi trocado.

### Senhas do banco

- `NOMOS_APP_PASSWORD`, `NOMOS_AUTH_PASSWORD` e `NOMOS_WORKER_PASSWORD`: mude no `.env` e rode `docker compose up -d api worker`. O serviço `migrate` atualiza as senhas no banco.
- `NOMOS_DB_PASSWORD`: rode `docker compose exec db psql -U nomos_admin -d nomos -c '\password'`, ponha a mesma senha no `.env` e rode `docker compose up -d api worker atualizador`.

### `GEMINI_API_KEY`

Crie a chave nova no Google, troque no `.env`, rode `docker compose up -d api atualizador`, faça uma pergunta de teste e só então revogue a antiga.

### Chave dos backups

Gere outro par e troque o arquivo público no servidor. Guarde a chave privada antiga até vencer o último backup feito com ela.

## Fora do repositório

- **Volumes cifrados:** o texto usado na busca fica em claro no PostgreSQL. A cifragem do disco (LUKS ou a opção do provedor) depende do servidor.
- **Contrato do Gemini:** confirmar por escrito que os dados não treinam modelos e qual é a retenção ([ADR-003](adr/003-geracao-hospedada.md)).
