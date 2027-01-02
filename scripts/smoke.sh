#!/bin/sh
set -eu

# The smoke checks the pinned snapshot, so the service that follows Planalto stays out.
docker compose up -d --build --scale atualizador=0
docker compose run --build --rm ingest  # `up` does not rebuild the tools image, and an old one carries old laws
python3 - <<'PY'
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

expected = {}
for path in Path('backend/data/manifests').glob('*.json'):
    expected |= {key: spec['expected_article_count']
                 for key, spec in json.loads(path.read_text(encoding='utf-8'))['norms'].items()}

def get(path):
    with urlopen('http://127.0.0.1:8000' + path, timeout=15) as response:
        return json.load(response)

assert get('/health/ready')['status'] == 'ok'
laws = {key: [item for offset in range(0, count, 1000)
              for item in get(f'/api/v1/corpus/articles?norm={key}&limit=1000&offset={offset}')]
        for key, count in expected.items()}
assert {key: len(items) for key, items in laws.items()} == expected
assert len({item['urn'] for items in laws.values() for item in items}) == sum(expected.values())
assert {item['key'] for item in get('/api/v1/corpus/norms')} == set(expected)
assert get('/api/v1/corpus/articles/57?norm=cdc')['norm_label'] == 'CDC'
assert any(item['article_ref'] == '49' for item in get('/api/v1/corpus/search?q=desistir%20do%20contrato&norm=cdc'))
assert get('/api/v1/corpus/articles/5?norm=cf')['urn'] != get('/api/v1/corpus/articles/5?norm=adct')['urn']
assert get('/api/v1/corpus/articles/117?norm=cf')['source_status'] == 'revogado'
assert get('/api/v1/corpus/articles/106?norm=adct')['source_status'] == 'revogado'
assert any(item['article_ref'] == '1' for item in get('/api/v1/corpus/search?q=dignidade%20da%20pessoa%20humana&norm=cf'))
assert any(item['article_ref'] == '5' for item in get('/api/v1/corpus/search?q=elei%C3%A7%C3%B5es%20previstas&norm=adct'))
assert get('/api/v1/corpus/articles/5?norm=cf')['source_version_id'] > 0
assert not any('lei:1990-09-11;8078' in item['urn'] for item in laws['cf'] + laws['adct'])
assert get('/api/v1/corpus/articles/1240-A?norm=cc')['norm_label'] == 'CC'
old, now = (get('/api/v1/corpus/articles/6?norm=cf' + day) for day in ('&as_of=1999-06-01', ''))
assert 'moradia' not in old['text'] and 'moradia' in now['text']
assert (old['source_status'], now['source_status']) == ('historico', 'texto_consolidado')
assert len(now['versions']) > 3 and now['versions'] == old['versions']
assert get('/api/v1/corpus/articles/57?norm=cdc&as_of=1999-06-01')['valid_from'] is None
for path in ('articles/6?norm=cf&as_of=1988-10-04', 'search?q=moradia&as_of=1988-10-04'):
    try:
        get('/api/v1/corpus/' + path)
    except HTTPError as error:
        assert error.code == 422, error
    else:
        raise AssertionError(path)
assert not any(item['article_ref'] == '6' for item in get('/api/v1/corpus/search?q=moradia&norm=cf&as_of=1999-06-01'))
assert any(item['article_ref'] == '6' for item in get('/api/v1/corpus/search?q=moradia&norm=cf'))
assert get('/api/v1/corpus/articles/6?norm=ec141')['norm_label'] == 'EC 141/2026'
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
