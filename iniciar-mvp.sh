#!/usr/bin/env bash
# Sobe o Nomos, importa CF/ADCT, ativa o índice E5 e cria a primeira conta.
set -Eeuo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

usage() {
  cat <<'EOF'
Uso: ./iniciar-mvp.sh [--email endereco@example.com | --stop]

Sem argumentos, prepara e inicia o MVP. Se ainda não houver contas, pede e-mail
e senha no terminal. --email cria essa conta se ela ainda não existir.
Com NOMOS_RERANKER_ENABLED=true no .env, também inicia o reranker local.
--stop encerra os serviços sem apagar os dados.
EOF
}

die() { printf 'Erro: %s\n' "$*" >&2; exit 1; }

email=''
action=start
while (($#)); do
  case "$1" in
    --email)
      (($# >= 2)) || die 'Falta o endereço após --email.'
      email=$2
      shift 2
      ;;
    --stop)
      action=stop
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *) die "Opção desconhecida: $1" ;;
  esac
done
[[ "$action" != stop || -z "$email" ]] || die 'Use --stop sem --email.'
command -v docker >/dev/null || die 'Instale Docker com o plugin Compose.'
docker compose version >/dev/null 2>&1 || die 'O plugin Docker Compose não está disponível.'

docker info >/dev/null 2>&1 || die 'O daemon Docker não está acessível. Inicie-o com: sudo systemctl start docker'

if [[ "$action" == stop ]]; then
  # Inclui o reranker mesmo que o .env o tenha desligado depois de iniciá-lo.
  docker compose --profile semantic --profile reranker down
  echo 'Nomos parado. Os volumes de dados foram preservados.'
  exit 0
fi

command -v python3 >/dev/null || die 'Python 3 é necessário para gerar e verificar o .env.'
python3 - <<'PY'
from pathlib import Path
import base64
import os
import secrets

path = Path('.env')
keys = ('NOMOS_DB_PASSWORD', 'NOMOS_APP_PASSWORD', 'NOMOS_AUTH_PASSWORD',
        'NOMOS_WORKER_PASSWORD')
if not path.exists():
    template = Path('.env.example').read_text(encoding='utf-8')
    generated = {key: secrets.token_urlsafe(24) for key in keys}
    generated['NOMOS_DATA_KEY'] = base64.b64encode(secrets.token_bytes(32)).decode()
    lines = []
    for line in template.splitlines():
        key = line.split('=', 1)[0]
        lines.append(f'{key}={generated[key]}' if key in generated else line)
    template = '\n'.join(lines) + '\n'
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as output:
        output.write(template)
    print('Arquivo .env criado com senhas e chave aleatórias.')
else:
    print('Usando o .env existente.')

values = {}
for line in path.read_text(encoding='utf-8').splitlines():
    if '=' in line and not line.lstrip().startswith('#'):
        key, value = line.split('=', 1)
        values[key.strip()] = value.strip().strip('"\'')
for key in (*keys, 'NOMOS_DATA_KEY'):
    value = values.get(key, '')
    if not value or value.startswith(('change-me-', 'replace-with-')):
        raise SystemExit(f'{key} está vazio ou com valor de exemplo no .env.')
try:
    data_key = base64.b64decode(values['NOMOS_DATA_KEY'], validate=True)
except ValueError as exc:
    raise SystemExit('NOMOS_DATA_KEY deve ser base64 válido.') from exc
if len(data_key) != 32:
    raise SystemExit('NOMOS_DATA_KEY deve codificar exatamente 32 bytes.')
if len({values[key] for key in keys}) != len(keys):
    raise SystemExit('Use uma senha diferente para cada papel do banco no .env.')
PY

profiles=(--profile semantic)
reranker=false
if grep -qiE '^[[:space:]]*NOMOS_RERANKER_ENABLED[[:space:]]*=[[:space:]]*"?true"?[[:space:]]*$' .env; then
  reranker=true
  profiles+=(--profile reranker)
fi

echo 'Iniciando banco, API, worker, modelo local e interface...'
docker compose "${profiles[@]}" up -d --build

echo 'Aguardando a API...'
api_ready=false
for _ in {1..60}; do
  if python3 - <<'PY' >/dev/null 2>&1
from urllib.request import urlopen
import json
with urlopen('http://127.0.0.1:8000/health/ready', timeout=2) as response:
    assert json.load(response)['status'] == 'ok'
PY
  then api_ready=true; break; fi
  sleep 1
done
[[ "$api_ready" == true ]] || die 'A API não ficou pronta. Confira: docker compose logs api db migrate reconcile'

echo 'Aguardando o serviço de embeddings...'
embeddings_ready=false
for _ in {1..60}; do
  if docker compose --profile semantic exec -T embeddings python -c \
    'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8001/health/live", timeout=2)' \
    >/dev/null 2>&1; then embeddings_ready=true; break; fi
  sleep 1
done
[[ "$embeddings_ready" == true ]] || die 'O serviço de embeddings não ficou pronto. Confira: docker compose logs embeddings'

if [[ "$reranker" == true ]]; then
  echo 'Aguardando o reranker local...'
  reranker_ready=false
  for _ in {1..60}; do
    if docker compose --profile reranker exec -T reranker python -c \
      'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8002/health/live", timeout=2)' \
      >/dev/null 2>&1; then reranker_ready=true; break; fi
    sleep 1
  done
  [[ "$reranker_ready" == true ]] || die 'O reranker não ficou pronto. Confira: docker compose --profile reranker logs reranker'
  # Carrega o modelo agora; sem isso, a primeira pergunta paga o carregamento.
  docker compose --profile reranker exec -T reranker python -c '
import json, urllib.request
body = json.dumps({"question": "aquecimento", "passages": ["Texto curto para carregar o modelo local."]}).encode()
request = urllib.request.Request("http://127.0.0.1:8002/rerank", data=body, headers={"Content-Type": "application/json"})
urllib.request.urlopen(request, timeout=600)' >/dev/null || die 'O reranker não carregou o modelo. Confira: docker compose --profile reranker logs reranker'
fi

echo 'Importando a Constituição e o ADCT...'
docker compose run -T --rm ingest

echo 'Indexando com E5 e pgvector; na primeira execução o modelo será baixado...'
docker compose --profile semantic run -T --rm index-public

docker compose --progress plain build admin
account_state=$(docker compose run -T --rm --entrypoint python admin -c '
import os, sys
from sqlalchemy import create_engine, text
with create_engine(os.environ["DATABASE_URL"]).connect() as connection:
    count = connection.execute(text("SELECT count(*) FROM app_user")).scalar_one()
    exists = connection.execute(text("SELECT 1 FROM app_user WHERE email=:email"),
                                {"email": sys.argv[1].strip().lower()}).scalar_one_or_none()
print(f"{count}|{int(exists is not None)}")
' "$email")
IFS='|' read -r user_count email_exists <<< "$account_state"
[[ "$user_count" =~ ^[0-9]+$ && "$email_exists" =~ ^[01]$ ]] || die 'Não foi possível verificar as contas existentes.'

if [[ -n "$email" && "$email_exists" == 1 ]]; then
  echo "A conta $email já existe."
elif [[ -n "$email" || "$user_count" == 0 ]]; then
  if [[ -z "$email" ]]; then
    [[ -r /dev/tty ]] || die 'Informe --email endereco@example.com em um terminal para criar a primeira conta.'
    read -r -p 'E-mail da primeira conta: ' email </dev/tty
  fi
  [[ "$email" == *@* ]] || die 'Informe um e-mail válido.'
  [[ -r /dev/tty ]] || die 'A criação de conta precisa de um terminal para pedir a senha.'
  read -r -s -p 'Senha da conta (mínimo 12 caracteres): ' password </dev/tty
  echo
  read -r -s -p 'Repita a senha: ' confirmation </dev/tty
  echo
  [[ ${#password} -ge 12 && ${#password} -le 1024 ]] || die 'A senha precisa ter de 12 a 1024 caracteres.'
  [[ "$password" == "$confirmation" ]] || die 'As senhas não conferem.'
  printf '%s\n' "$password" | docker compose run -T --rm admin create-user --email "$email" --password-stdin
  unset password confirmation
else
  echo 'Já existe uma conta; use suas credenciais para entrar.'
fi

printf '\nMVP pronto: http://localhost:5173\nAPI: http://localhost:8000\n'
printf 'Para parar sem apagar os dados: ./iniciar-mvp.sh --stop\n'
