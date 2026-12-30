#!/usr/bin/env bash
# Uso: scripts/restaurar.sh <backup> <backup-mais-recente> <chave-age> --substituir-dados
# Os dois backups são pastas com nomos-db.dump.age e nomos-volumes.tar.zst.age; podem ser a mesma.
# O banco atual continua no servidor como nomos_anterior.
set -Eeuo pipefail

(($# == 4)) && [[ "$4" == --substituir-dados ]] || { sed -n 2,4p "$0" >&2; exit 2; }
backup=$(realpath "$1")
newest=$(realpath "$2")
key=$(realpath "$3")
cd "$(dirname "${BASH_SOURCE[0]}")/.."

dump() { age -d -i "$key" "$backup/nomos-db.dump.age"; }
volumes() { age -d -i "$key" "$1/nomos-volumes.tar.zst.age" | zstd -dcq; }
sql() { docker compose exec -T db psql -v ON_ERROR_STOP=1 -U nomos_admin -d postgres -At "$@"; }

if ! { dump >/dev/null && volumes "$backup" >/dev/null && newest_files=$(volumes "$newest" | tar -tf -); }; then
  echo 'Um dos arquivos do backup não abriu; nada foi alterado.' >&2
  exit 1
fi

docker compose up -d --wait db
if [[ -n $(sql -c "SELECT 1 FROM pg_database WHERE datname='nomos_anterior'") ]]; then
  echo 'O banco nomos_anterior, de outra restauração, ainda existe. Confira e apague-o antes.' >&2
  exit 1
fi
sql -c 'DROP DATABASE IF EXISTS nomos_novo' -c 'CREATE DATABASE nomos_novo'
dump | docker compose exec -T db pg_restore --exit-on-error -U nomos_admin -d nomos_novo

docker compose stop proxy api worker atualizador
in_api() { docker compose run -T --no-deps --rm --entrypoint sh api -c "$1"; }
# As exclusões vêm do backup mais recente: um caso apagado depois do backup escolhido não pode voltar.
if grep -qx 'deletion_ledger/deletions.log' <<< "$newest_files"; then
  volumes "$newest" | tar -xOf - deletion_ledger/deletions.log | in_api 'cat >> /app/deletion_ledger/deletions.log'
fi
volumes "$backup" | in_api 'tar -C /app -xf - private_blobs'
sql -1 -c 'ALTER DATABASE nomos RENAME TO nomos_anterior' -c 'ALTER DATABASE nomos_novo RENAME TO nomos'

# migrate e reconcile rodam antes da API e reaplicam as exclusões.
docker compose up -d proxy worker atualizador
echo 'Backup restaurado. Depois de conferir os dados, apague o banco antigo:'
echo "  docker compose exec db dropdb -U nomos_admin nomos_anterior"
