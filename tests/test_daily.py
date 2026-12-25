import io
import json
import pytest

from scripts import daily


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(daily, 'DATA', tmp_path)
    monkeypatch.setattr(daily, 'SITE', tmp_path / 'site')
    for k, v in dict(GITHUB_RUN_ID='101', GITHUB_RUN_ATTEMPT='1', COLLECT='failure',
                     LABEL='success', COMMIT='success', VERIFY='failure', INTEGRITY='success').items():
        monkeypatch.setenv(k, v)
    baseline = {'items.json': [{'id': 'a'}], 'events.json': [], 'run_log.json': []}
    for name, rows in baseline.items():
        daily.save(tmp_path / name, rows)
    return baseline


@pytest.mark.parametrize('name,raw', [('items.json', '[]'), ('items.json', '{'),
                                      ('events.json', 'null'), ('run_log.json', '[NaN]')])
def test_rollback_retains_valid_log(data, tmp_path, name, raw):
    daily.save(tmp_path / 'run_log.json', [{'source_id': 'blog', 'status': 'success'}])
    daily.save(tmp_path / 'events.json', [{'event_id': 'new'}])
    (tmp_path / name).write_text(raw)
    assert not daily.check(tmp_path, data, 'success', 'success')
    assert daily.read(tmp_path / 'items.json') == data['items.json']
    assert daily.read(tmp_path / 'events.json') == []
    logs = daily.read(tmp_path / 'run_log.json')
    assert logs[-1]['source_id'] == 'integrity'
    if name != 'run_log.json':
        assert logs[0]['source_id'] == 'blog'


def test_soft_failures_keep_new_items(data, tmp_path):
    daily.save(tmp_path / 'items.json', [{'id':'a'}, {'id':'b'}])
    assert daily.check(tmp_path, data, 'failure', 'failure')
    assert len(daily.read(tmp_path / 'items.json')) == 2
    assert [x['source_id'] for x in daily.read(tmp_path / 'run_log.json')] == ['collect','label']


def test_failed_deploy_keeps_timestamp(data, tmp_path):
    daily.save(tmp_path / 'status.json', {'last_success_at':'previous'})
    daily.finish()
    row = daily.read(tmp_path / 'status.json')
    assert row['last_success_at'] == 'previous'
    assert row['deploy'] == row['collect'] == 'failed'
    assert row['label'] == row['commit'] == 'success'


def test_independent_github_failure_and_partial_feeds(data, tmp_path, monkeypatch):
    monkeypatch.setenv('HOT_RESULT','failed')
    row = daily.status('partial','success','success','success','now')
    assert row['collect']=='partial' and row['github']=='failed'
    previous=[{'full_name':'example/project'}]
    (tmp_path/'github_hot.json').write_text('{')
    assert not daily.check_hot(tmp_path, previous)
    assert daily.read(tmp_path/'github_hot.json')==previous


def test_verified_status_saved(data, tmp_path, monkeypatch):
    monkeypatch.setenv('VERIFY', 'success')
    expected = daily.status('failure','success','success','success','2026-01-01T00:00:00Z')
    (daily.SITE / 'data').mkdir(parents=True)
    daily.save(daily.SITE / 'data/status.json', expected)
    daily.finish()
    assert daily.read(tmp_path / 'status.json') == expected


def test_dashboard_payload_and_status(data, tmp_path, monkeypatch):
    folder = tmp_path / 'data'
    folder.mkdir()
    monkeypatch.setattr(daily, 'DATA', folder)
    monkeypatch.setenv('COLLECT','partial')
    monkeypatch.setenv('LABEL','partial')
    web = tmp_path / 'web'
    web.mkdir()
    for name in ('index.html','dashboard.css','dashboard.js','status.html'):
        (web / name).write_text(name)
    (web / 'private.txt').write_text('omit')
    for name in ['events.json','run_log.json','github_hot.json']:
        daily.save(folder / name, [])
    daily.save(folder/'items.json',[{'pending_excerpt':'excerpts stay out of Pages'}])
    daily.stage()
    public = daily.SITE / 'data'
    assert (daily.SITE / 'index.html').read_text() == 'index.html'
    assert not (daily.SITE / 'private.txt').exists()
    assert {x.stem for x in public.iterdir()} == {'items','events','status','run_log','github_hot'}
    assert daily.read(public/'items.json')[0]['pending_excerpt'] == ''
    assert daily.read(public/'status.json')['collect']=='partial'
    assert daily.read(public/'status.json')['label']=='partial'


@pytest.mark.parametrize('key', ['last_success_at','run_id','attempt'])
def test_reject_stale_pages(data, key):
    current = daily.status('success','success','success','success','now')
    stale = dict(current, **{key:'old'})
    def fetch(url, timeout):
        assert '/data/status.json?run=101-1-' in url
        return io.BytesIO(json.dumps(stale).encode())
    assert not daily.verify('https://example.org/', current, fetch, lambda _: None)
    stale.update(current)
    assert daily.verify('https://example.org/', current, fetch, lambda _: None)


def test_snapshot_checks_coverage_and_headlines(tmp_path):
    item = dict(id='abc', title='Example', status='labeled', prompt_version='label_v3', labeled_by='fixture', pending_excerpt='',
                headline_zh='甲发布乙', headline_en='A launches B', summary_zh='甲推出了乙。',
                summary_en='A launched B.', relevance=3, credibility='官方发布', info_type='其他')
    event = dict(item_ids=['abc'], title_zh='甲发布乙', title_en='A launches B')
    state = dict(collect='partial', github='success', label='success')
    for name, rows in [('items', [item]), ('events', [event]), ('run_log', []),
                       ('github_hot', [item]), ('status', state)]:
        daily.save(tmp_path / (name + '.json'), rows)
    assert daily.snapshot(tmp_path) == state
    daily.save(tmp_path / 'items.json', [dict(item, prompt_version='label_v4')])
    assert daily.snapshot(tmp_path) == state
    for rows in [[event, event], [dict(event, title_zh='旧摘要')], []]:
        daily.save(tmp_path / 'events.json', rows)
        with pytest.raises(ValueError):
            daily.snapshot(tmp_path)


def test_history_one_per_attempt(tmp_path):
    env = dict(GITHUB_RUN_ID='810', GITHUB_RUN_ATTEMPT='1', GITHUB_EVENT_NAME='schedule',
               STARTED_AT='2026-12-24T00:40:00Z', REQUESTS='3', COLLECT='success',
               HOT='partial', LABEL='partial', INTEGRITY='success', COMMIT='success',
               DEPLOY='success', VERIFY='success', FINALIZE='success')
    daily.history(tmp_path, env)
    daily.history(tmp_path, env)
    daily.history(tmp_path, env | dict(GITHUB_RUN_ATTEMPT='2', LABEL='failed'))
    rows = daily.read(tmp_path / 'run_history.json')
    assert len(rows) == 2 and rows[0]['success'] and not rows[1]['success']
    assert rows[0]['steps']['label'] == 'partial' and rows[0]['gemini_requests'] == 3
