"""Integrated replay. Only temporary directories receive writes."""
import io
import json
from pathlib import Path
import shutil
import socket
import subprocess

import pytest

from scripts import collect, daily, github_hot, label, weekly_digest, check_secrets
from test_collect import NOW, FIX, SOURCES, rss, youtube, sources
from test_github_hot import config


def test_offline_pipeline(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail('unexpected network request')

    monkeypatch.setattr(socket.socket, 'connect', no_network)
    data = tmp_path / 'data'
    data.mkdir()
    site = tmp_path / 'site'
    monkeypatch.setattr(daily, 'DATA', data)
    monkeypatch.setattr(daily, 'SITE', site)
    shutil.copytree(FIX.parents[1] / 'web', tmp_path / 'web')
    sources(data, SOURCES['yt-openai'], SOURCES['blog-openai'])
    config(data)
    feeds = {SOURCES[key]['feed_url']: response.replace(b'Example', b'ExampleLab introduces Aurora')
             for key, response in [('yt-openai', youtube()), ('blog-openai', rss())]}
    assert collect.collect(data, feeds.__getitem__, now=NOW) == 0
    assert len(daily.read(data / 'items.json')) == 2
    gh = daily.read(FIX / 'github_hot.json')

    def fetch(path):
        key = 'search' if path.startswith('search/') else 'release' if path.endswith('/latest') else 'repo'
        return 200, gh['quota'], gh[key]

    assert github_hot.run(data, fetch, NOW) == 'success'
    responses = daily.read(FIX / 'gemini_batches.json')
    monkeypatch.setenv('GEMINI_API_KEY', 'fixture-only')
    client = label.Gemini()

    def post(request, timeout):
        body = json.loads(request.data)
        rows = json.loads(body['contents'][0]['parts'][0]['text'].splitlines()[-1])
        if 'source_type' in rows[0]:
            assert len(rows) == 3 and rows[0]['kind'] == 'github'
            response = responses['label']
            part = response['candidates'][0]['content']['parts'][0]
            template = json.loads(part['text'])[0]
            part['text'] = json.dumps([dict(template, n=x['n'], relevance=4, credibility=x['source_type']) for x in rows])
        else:
            assert len(rows) == 2 and rows[0]['matches'] == [2]
            response = responses['merge']
        return io.BytesIO(json.dumps(response).encode())

    monkeypatch.setattr(client.opener, 'open', post)
    assert label.run(data, client, NOW) == 'success'
    assert len(daily.read(data / 'events.json')) == 1
    assert daily.check(data, {name: [] for name in daily.FILES}, 'success', 'success')
    assert daily.check_hot(data, [])
    weekly_digest.generate(data, tmp_path, NOW)
    for key, value in dict(COLLECT='success', LABEL='success', HOT_RESULT='success',
                           GITHUB_RUN_ID='101', GITHUB_RUN_ATTEMPT='1').items():
        monkeypatch.setenv(key, value)
    daily.stage()
    public = site / 'data'
    assert daily.snapshot(public)['label'] == 'success'
    assert all(not check_secrets.unsafe(p.name, p.read_bytes()) for p in site.rglob('*') if p.is_file())
    print('predeploy integrity, secrets and public files PASS; real API calls=0', flush=True)
    if shutil.which('node'):
        subprocess.run(['node', str(Path(__file__).with_name('dashboard_offline.cjs')), str(site)], check=True)
    else:
        print('Node unavailable: skipped dashboard JS check')
    expected = daily.read(public / 'status.json')
    assert daily.verify('https://example.org/', expected,
                        lambda *a, **kw: io.BytesIO((public / 'status.json').read_bytes()))
    print('fixture verification only; no deployment')
