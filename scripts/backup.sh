#!/usr/bin/env bash
# Backup cifrado do Nomos. Uso: scripts/backup.sh <pasta-destino> <chave-publica-gpg.asc>
# O servidor só precisa da chave pública: quem o invadir não abre os backups.
set -Eeuo pipefail
umask 077

KEEP_DAYS=30

(($# == 2)) || { sed -n 2p "$0" >&2; exit 2; }
destination=$(realpath "$1")
key=$(realpath "$2")
cd "$(dirname "${BASH_SOURCE[0]}")/.."

partial=$(mktemp -d "$destination/.parcial.XXXXXX")
gpg_home=$(mktemp -d)
trap 'gpgconf --homedir "$gpg_home" --kill all || true; rm -rf "$partial" "$gpg_home"' EXIT

seal() { gpg --homedir "$gpg_home" --batch --quiet --recipient-file "$key" --output "$partial/$1" --encrypt; }

docker compose exec -T db pg_dump -U nomos_admin -Fc nomos | seal banco.dump.gpg
# tar sai com 1 quando um caso é excluído durante a leitura; as exclusões copiadas abaixo cobrem isso.
docker compose exec -T api sh -c 'tar -C /app -cf - private_blobs || [ $? -eq 1 ]' | seal arquivos.tar.gpg
# Por último, para conter toda exclusão feita enquanto o resto era copiado.
docker compose exec -T api sh -c 'f=/app/deletion_ledger/deletions.log; [ ! -e $f ] || cat $f' | seal exclusoes.log.gpg

target="$destination/nomos-$(date -u +%Y%m%dT%H%M%SZ)"
mv -T "$partial" "$target"
find "$destination" -mindepth 1 -maxdepth 1 -type d -name 'nomos-*' -mtime "+$KEEP_DAYS" -exec rm -rf {} +
echo "$target"
