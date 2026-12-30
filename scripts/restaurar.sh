#!/usr/bin/env bash
# Restaura um backup do Nomos. Uso: scripts/restaurar.sh <pasta-do-backup> --substituir-dados
# Precisa da chave privada no gpg. O banco atual continua no servidor como nomos_anterior.
set -Eeuo pipefail

(($# == 2)) && [[ "$2" == --substituir-dados ]] || { sed -n 2,3p "$0" >&2; exit 2; }
backup=$(realpath "$1")
cd "$(dirname "${BASH_SOURCE[0]}")/.."

# Onde o gpg pede a senha da chave privada numa sessão SSH.
if tty -s; then export GPG_TTY; GPG_TTY=$(tty); fi
open() { gpg --batch --quiet --decrypt "$1"; }
sql() { docker compose exec -T db psql -v ON_ERROR_STOP=1 -U nomos_admin -d postgres -At "$@"; }

# As exclusões vêm do backup mais novo da pasta: um caso apagado depois deste backup não pode voltar.
newest=$(find "$(dirname "$backup")" -mindepth 1 -maxdepth 1 -type d -name 'nomos-*' | sort | tail -n 1)
for file in "$backup/banco.dump.gpg" "$backup/arquivos.tar.gpg" "$newest/exclusoes.log.gpg"; do
  open "$file" >/dev/null || { echo "Não foi possível abrir $file; nada foi alterado." >&2; exit 1; }
done

docker compose up -d --wait db
if [[ -n $(sql -c "SELECT 1 FROM pg_database WHERE datname='nomos_anterior'") ]]; then
  echo 'O banco nomos_anterior, de outra restauração, ainda existe. Confira e apague-o antes.' >&2
  exit 1
fi
sql -c 'DROP DATABASE IF EXISTS nomos_novo' -c 'CREATE DATABASE nomos_novo'
open "$backup/banco.dump.gpg" | docker compose exec -T db pg_restore --exit-on-error -U nomos_admin -d nomos_novo

docker compose stop proxy api worker atualizador
in_api() { docker compose run -T --no-deps --rm --entrypoint sh api -c "$1"; }
open "$newest/exclusoes.log.gpg" | in_api 'cat >> /app/deletion_ledger/deletions.log'
open "$backup/arquivos.tar.gpg" | in_api 'tar -C /app -xf -'
sql -1 -c 'ALTER DATABASE nomos RENAME TO nomos_anterior' -c 'ALTER DATABASE nomos_novo RENAME TO nomos'

# migrate e reconcile rodam antes da API e reaplicam as exclusões.
docker compose up -d proxy worker atualizador
echo 'Backup restaurado. Depois de conferir os dados, apague o banco antigo:'
echo "  docker compose exec db dropdb -U nomos_admin nomos_anterior"
