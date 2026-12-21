#!/bin/sh
set -eu

# The smoke checks the pinned snapshot, so the service that follows Planalto stays out.
docker compose up -d --build --scale atualizador=0
docker compose run --rm ingest
python3 - <<'PY'
import json
from pathlib import Path
from urllib.request import urlopen

expected = {}
for path in Path('backend/data/manifests').glob('*.json'):
    expected |= {key: spec['expected_article_count']
                 for key, spec in json.loads(path.read_text(encoding='utf-8'))['norms'].items()}

def get(path):
    with urlopen('http://127.0.0.1:8000' + path, timeout=15) as response:
        return json.load(response)

assert get('/health/ready')['status'] == 'ok'
cf = get('/api/v1/corpus/articles?norm=cf&limit=200') + get('/api/v1/corpus/articles?norm=cf&limit=200&offset=200')
adct = get('/api/v1/corpus/articles?norm=adct&limit=200')
assert len(cf) == expected['cf'], len(cf)
assert len(adct) == expected['adct'], len(adct)
cdc = get('/api/v1/corpus/articles?norm=cdc&limit=200')
assert len(cdc) == expected['cdc'], len(cdc)
assert len({item['urn'] for item in cf + adct + cdc}) == sum(expected.values())
assert {item['key'] for item in get('/api/v1/corpus/norms')} == set(expected)
assert get('/api/v1/corpus/articles/57?norm=cdc')['norm_label'] == 'CDC'
assert any(item['article_ref'] == '49' for item in get('/api/v1/corpus/search?q=desistir%20do%20contrato&norm=cdc'))
assert get('/api/v1/corpus/articles/5?norm=cf')['urn'] != get('/api/v1/corpus/articles/5?norm=adct')['urn']
assert get('/api/v1/corpus/articles/117?norm=cf')['source_status'] == 'revogado'
assert get('/api/v1/corpus/articles/106?norm=adct')['source_status'] == 'revogado'
assert any(item['article_ref'] == '1' for item in get('/api/v1/corpus/search?q=dignidade%20da%20pessoa%20humana&norm=cf'))
assert any(item['article_ref'] == '5' for item in get('/api/v1/corpus/search?q=elei%C3%A7%C3%B5es%20previstas&norm=adct'))
assert get('/api/v1/corpus/articles/5?norm=cf')['source_version_id'] > 0
assert not any('lei:1990-09-11;8078' in item['urn'] for item in cf + adct)
print('Corpus API smoke passed')
PY

docker compose run --rm ingest
python3 - <<'PY'
import json
from urllib.request import urlopen

def get(path):
    with urlopen('http://127.0.0.1:8000' + path, timeout=15) as response:
        return json.load(response)

with open('backend/data/manifests/constitution.json', encoding='utf-8') as manifest:
    expected = json.load(manifest)['norms']['adct']['expected_article_count']
assert len(get('/api/v1/corpus/articles?norm=adct&limit=200')) == expected
assert len(get('/api/v1/corpus/articles?norm=cf&limit=200')) == 200
print('Repeat import did not duplicate articles')
PY
