import csv
import json
from pathlib import Path
import pytest
from scripts import probe, check_secrets

FIX = Path(__file__).parent / 'fixtures'


def sample(label):
    return json.loads((FIX / (label + '.json')).read_text(encoding='utf8'))


def test_examples_have_public_evidence():
    with (probe.ROOT / 'data/sources.csv').open(encoding='utf8', newline='') as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == 'id name kind url feed_url source_type enabled note'.split()
        rows = list(reader)
    assert len(rows) == 3
    assert {r['kind'] for r in rows} == {'youtube', 'blog', 'github_repo'}
    for row in rows:
        for field, suffix in [('url', ''), ('feed_url', '-feed')]:
            if row[field]:
                proof = sample(row['id'] + suffix)
                assert proof['url'] == row[field]
                assert proof['http'] == 200 and proof['result'] == 'PASS'


@pytest.mark.parametrize('label', ['yt-openai-feed', 'blog-openai-feed', 'deepmind'])
def test_safe_feed_sample(label):
    fixture = sample(label)
    assert fixture['entries'] > 0
    assert {'title', 'link'} <= set(fixture['fields'])
    assert fixture['sample']['link'].startswith('https://')
    assert not {'title', 'description', 'content'} & set(fixture['sample'])


def test_probe_discards_text():
    xml = b'<rss><channel><item><title>private</title><description>private</description></item></channel></rss>'
    assert 'private' not in json.dumps(probe.feed(xml))
    with pytest.raises(ValueError):
        probe.feed(b'<html/>')


def test_gemini_no_key_no_request(monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    assert probe.check(probe.GOOGLE, 'gemini')['result'] == 'SKIP'


def test_metadata_only():
    response = {'candidates': [{'content': {'parts': [{'text': 'OK'}]}}],
                'usageMetadata': {'totalTokenCount': 7}, 'private': 'omit'}
    info = probe.decode('gemini', json.dumps(response))
    assert info['ok_text'] and info['usageMetadata']['totalTokenCount'] == 7
    assert 'private' not in info and 'candidates' not in info
    assert probe.decode('repo', '{"stargazers_count":0,"owner":"omit"}') == {'stargazers_count': 0}


def test_repo_requires_quota_and_all_fields_even_when_counts_are_zero():
    record = dict(full_name='org/example', updated_at='2026-01-01T00:00:00Z',
                  stargazers_count=0, forks_count=0, quota={})
    assert not probe.valid('repo', record)
    record['quota']['x-ratelimit-remaining'] = '0'
    assert probe.valid('repo', record)
    del record['forks_count']
    assert not probe.valid('repo', record)


def test_probe_does_not_save_query_secrets_or_private_links():
    for url in ['https://openai.com/news/?' + 'key=private', 'https://private.example/item']:
        body = '<rss><channel><item><link>{}</link></item></channel></rss>'.format(url)
        assert 'link' not in probe.feed(body.encode())['sample']


def test_scanner():
    assert check_secrets.unsafe('.env', b'')
    for prefix in [b'AIza', b'AQ.', b'github_pat_', b'ghp_', b'GEMINI_API_KEY=', b'Authorization' + b': ']:
        assert check_secrets.unsafe('log.txt', prefix + b'a' * 36)
    assert not check_secrets.unsafe('README.md', b'Use GEMINI_API_KEY from .env')


def test_all_fixtures_are_safe():
    for path in FIX.glob('*.json'):
        raw = path.read_bytes()
        assert not check_secrets.unsafe(path.name, raw)
        assert not {'headers', 'body', 'request', 'api_key'} & set(json.loads(raw))


def test_gemini_evidence_matches_outcome():
    data = sample('gemini')
    assert data['model'] == probe.MODEL
    assert data['url'] == probe.GOOGLE
    if data['result'] == 'PASS':
        assert data['http'] == 200 and data['ok_text']
    else:
        assert data['result'] == 'FAIL' and data['error']


def test_runner_evidence():
    proof = sample('actions')
    assert proof['run']['conclusion'] == proof['job']['conclusion'] == 'success'
    assert any(line.endswith(' phase0 runner OK') for line in proof['log_excerpt'])


def test_no_secret_config_in_git():
    assert probe.ROOT.joinpath('.gitignore').is_file()
    rules = (probe.ROOT / '.gitignore').read_text().splitlines()
    assert {'.env', '.cache/'} <= set(rules)


def test_rate_limit_diagnostic():
    data = sample('github-first')
    assert data['http'] == 403
    assert data['quota']['x-ratelimit-remaining'] == '0'
    assert data['rate_limit_probe']['core']['remaining'] == 0


@pytest.mark.parametrize('label,kind', [('github', 'repo'), ('release', 'release')])
def test_public_api_evidence(label, kind):
    record = sample(label)
    assert record['url'] == dict((n, url) for n, url, _ in probe.jobs())[label]
    if record['result'] == 'PASS':
        assert record['http'] == 200 and probe.valid(kind, record)
        assert record['quota']['x-ratelimit-remaining'].isdigit()
    else:
        assert record['result'] == 'FAIL' and record['error']
