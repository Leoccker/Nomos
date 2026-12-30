#!/usr/bin/env bash
# Publica no servidor um commit da main que já passou na CI. Uso: scripts/deploy.sh <sha>
# Pelo Actions, o sha chega em SSH_ORIGINAL_COMMAND, porque a chave só pode executar este arquivo.
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# Trava, log e cópia do banco ficam em .git: fora da árvore de trabalho e com o dono do projeto.
state=$PWD/.git

sha=${1:-${SSH_ORIGINAL_COMMAND:-}}
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo 'Informe o sha completo do commit.' >&2; exit 2; }

exec 9>"$state/deploy.lock"
flock -n 9 || { echo 'Já existe um deploy em andamento.' >&2; exit 1; }

# Os logs do Actions são públicos: lá aparecem só as etapas, e o detalhe fica no servidor.
install -m 600 /dev/null "$state/deploy.log"
exec 3>&1 >"$state/deploy.log" 2>&1 </dev/null
# Se a conexão cair no meio, o deploy termina mesmo assim.
trap '' HUP PIPE
say() { echo "== $*"; echo "$*" >&3 || true; }
trap 'say "Falhou em: $step. Detalhes no servidor, em $state/deploy.log"' ERR

step='atualizar o código'; say "$step"
git fetch origin main
git merge-base --is-ancestor "$sha" origin/main
if [[ "$(git rev-parse HEAD)" != "$sha" ]] && git merge-base --is-ancestor "$sha" HEAD; then
  say 'O servidor já está numa versão mais nova; nada a fazer.'
  exit 0
fi
git merge --ff-only "$sha"

# Tudo é compilado antes de mexer no que está no ar.
step='compilar os serviços'; say "$step"
# Todos os serviços do Compose, menos o frontend: no servidor, o Caddy entrega os arquivos compilados.
services=$(docker compose config --services | grep -vx frontend)
mapfile -t services <<<"$services"
docker compose build "${services[@]}"
step='compilar o frontend'; say "$step"
(cd frontend; npm ci; npm run build -- --outDir dist.new)

step='copiar o banco'; say "$step"
(umask 077; docker compose exec -T db pg_dump -U nomos_admin -Fc nomos >"$state/antes-do-deploy.dump.tmp")
mv "$state/antes-do-deploy.dump.tmp" "$state/antes-do-deploy.dump"

step='recriar os serviços'; say "$step"
docker compose up -d --no-build "${services[@]}"
step='conferir a API'; say "$step"
curl -fsS --max-time 5 --retry 30 --retry-delay 2 --retry-all-errors http://127.0.0.1:8000/health/ready

step='trocar o frontend'; say "$step"
rm -rf frontend/dist.old
[[ ! -e frontend/dist ]] || mv frontend/dist frontend/dist.old
mv frontend/dist.new frontend/dist || { mv frontend/dist.old frontend/dist; false; }
rm -rf frontend/dist.old

# A versão nova já está no ar, então uma falha na limpeza não derruba o deploy.
# Só as imagens sem uso deste projeto; o servidor hospeda outros serviços.
{
  project=$(docker compose config --format json | python3 -c 'import json, sys; print(json.load(sys.stdin)["name"])') &&
    docker image prune -f --filter "label=com.docker.compose.project=$project"
} || say 'Aviso: não consegui limpar as imagens antigas.'

say "Publicado: $sha"
