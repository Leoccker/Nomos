#!/bin/sh
set -eu

docker compose up -d --build
docker compose run --rm ingest
python3 - <<'PY'
import json
from urllib.request import urlopen

def get(path):
    with urlopen('http://127.0.0.1:8000' + path, timeout=15) as response:
        return json.load(response)

assert get('/health/ready')['status'] == 'ok'
cf = get('/api/v1/corpus/articles?norm=cf&limit=200') + get('/api/v1/corpus/articles?norm=cf&limit=200&offset=200')
adct = get('/api/v1/corpus/articles?norm=adct&limit=200')
assert len(cf) == 276, len(cf)
assert len(adct) == 148, len(adct)
assert len({item['urn'] for item in cf + adct}) == 424
assert get('/api/v1/corpus/articles/5?norm=cf')['urn'] != get('/api/v1/corpus/articles/5?norm=adct')['urn']
assert get('/api/v1/corpus/articles/117?norm=cf')['source_status'] == 'revogado'
assert get('/api/v1/corpus/articles/106?norm=adct')['source_status'] == 'revogado'
assert any(item['article_ref'] == '1' for item in get('/api/v1/corpus/search?q=dignidade%20da%20pessoa%20humana&norm=cf'))
assert any(item['article_ref'] == '5' for item in get('/api/v1/corpus/search?q=elei%C3%A7%C3%B5es%20previstas&norm=adct'))
assert get('/api/v1/corpus/articles/5?norm=cf')['source_version_id'] > 0
assert not any('lei:1990-09-11;8078' in item['urn'] for item in cf + adct)
print('CF/ADCT API smoke passed')
PY

docker compose run --rm ingest
python3 - <<'PY'
import json
from urllib.request import urlopen

def get(path):
    with urlopen('http://127.0.0.1:8000' + path, timeout=15) as response:
        return json.load(response)

assert len(get('/api/v1/corpus/articles?norm=adct&limit=200')) == 148
assert len(get('/api/v1/corpus/articles?norm=cf&limit=200')) == 200
print('Repeat import did not duplicate articles')
PY
