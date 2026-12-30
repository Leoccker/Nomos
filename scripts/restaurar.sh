#!/usr/bin/env bash
# Uso: scripts/restaurar.sh <backup> <backup-mais-recente> <chave-age> --substituir-dados
# Os dois backups são pastas com nomos-db.dump.age e nomos-volumes.tar.zst.age; podem ser a mesma.
# O banco e os documentos atuais continuam no servidor, como nomos_anterior e private_blobs/.anterior.
set -Eeuo pipefail

(($# == 4)) && [[ "$4" == --substituir-dados ]] || { sed -n 2,4p "$0" >&2; exit 2; }
backup=$(realpath "$1")
newest=$(realpath "$2")
key=$(realpath "$3")
cd "$(dirname "${BASH_SOURCE[0]}")/.."

dump() { age -d -i "$key" "$backup/nomos-db.dump.age"; }
volumes() { age -d -i "$key" "$1/nomos-volumes.tar.zst.age" | zstd -dcq; }
in_api() { docker compose run -T --no-deps --rm --entrypoint sh api -c "$1"; }
sql() { docker compose exec -T db psql -v ON_ERROR_STOP=1 -U nomos_admin -d postgres -At "$@"; }

if ! { dump >/dev/null && volumes "$backup" >/dev/null && newest_files=$(volumes "$newest" | tar -tf -); }; then
  echo 'Um dos arquivos do backup não abriu; nada foi alterado.' >&2
  exit 1
fi
# Sem a lista de exclusões, casos apagados voltariam em silêncio.
grep -qx 'deletion_ledger/' <<< "$newest_files" || { echo 'O backup mais recente não traz a lista de exclusões; nada foi alterado.' >&2; exit 1; }

docker compose up -d --wait db
if [[ -n $(sql -c "SELECT 1 FROM pg_database WHERE datname='nomos_anterior'") ]] || ! in_api '[ ! -e /app/private_blobs/.anterior ]'; then
  echo 'Ainda há dados de outra restauração (nomos_anterior ou private_blobs/.anterior). Confira e apague-os antes.' >&2
  exit 1
fi
sql -c 'DROP DATABASE IF EXISTS nomos_novo' -c 'CREATE DATABASE nomos_novo'
dump | docker compose exec -T db pg_restore --exit-on-error -U nomos_admin -d nomos_novo

docker compose stop proxy api worker atualizador
# A troca vem antes dos volumes: se falhar, nada mudou. Um cliente SQL aberto impediria o RENAME.
sql -1 -c "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE datname='nomos'" \
  -c 'ALTER DATABASE nomos RENAME TO nomos_anterior' -c 'ALTER DATABASE nomos_novo RENAME TO nomos'
# As exclusões vêm do backup mais recente: um caso apagado depois do backup escolhido não pode voltar.
if grep -qx 'deletion_ledger/deletions.log' <<< "$newest_files"; then
  { echo; volumes "$newest" | tar -xOf - deletion_ledger/deletions.log; } | in_api 'cat >> /app/deletion_ledger/deletions.log'
fi
in_api 'cd /app/private_blobs && mkdir -m 700 .anterior && find . -mindepth 1 -maxdepth 1 ! -name .anterior -exec mv -t .anterior {} +'
volumes "$backup" | in_api 'tar -C /app -xf - private_blobs'

# migrate e reconcile rodam antes da API e reaplicam as exclusões.
docker compose up -d proxy worker atualizador
echo 'Backup restaurado. Depois de conferir os dados, apague os antigos:'
echo '  docker compose exec db dropdb -U nomos_admin nomos_anterior'
echo '  docker compose exec api rm -r /app/private_blobs/.anterior'
