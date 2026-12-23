import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from scripts import github_hot as gh

FIX = json.loads((Path(__file__).parent/'fixtures/github_hot.json').read_text())
NOW = datetime(2026,12,22,tzinfo=UTC)


def config(path):
    (path/'repos.csv').write_text('repo,tag\nexample/demo,SDK\n')
    (path/'github_queries.csv').write_text('query\ntopic:llm\ntopic:mcp\n')


def test_snapshots_dedup_exact_week_and_negative(tmp_path):
    path = tmp_path/'stars_history.csv'
    rows = [FIX['repo'] | {'stars':125}]
    gh.snapshot(path, rows, NOW.date())
    assert rows[0]['growth_7d'] is None
    gh.snapshot(path, rows, NOW.date())
    assert len(gh.csv_rows(path)) == 1
    rows[0]['stars'] = 120
    gh.snapshot(path, rows, NOW.date()+timedelta(days=7))
    assert rows[0]['growth_7d'] == -5
    gh.snapshot(path, rows, NOW.date()+timedelta(days=8))
    assert rows[0]['growth_7d'] == -5


@pytest.mark.parametrize('ages,expected', [
    ([6], 6), ([8], 8), ([8, 6], 6), ([6, 7, 8], 7), ([5, 9], None)])
def test_growth_uses_real_snapshot_nearest_week(tmp_path, ages, expected):
    path = tmp_path / 'stars_history.csv'
    path.write_text('date,repo,stars\n' + ''.join(
        f'{NOW.date()-timedelta(days=n)},example/demo,{125-n}\n' for n in ages))
    rows = [FIX['repo'] | {'stars':125}]
    gh.snapshot(path, rows, NOW.date())
    assert rows[0]['growth_7d'] == expected


def test_rank_by_growth_then_stars_and_update():
    rows = [dict(growth_7d=g, stars=s, updated_at=d) for g,s,d in
            [(None,50,'1'),(3,3,'3'),(None,50,'2'),(5,1,'4'),(None,100,'0')]]
    gh.rank(rows)
    assert [r['updated_at'] for r in rows] == ['4','3','0','2','1']


def test_public_search_dedup_release_and_quota(tmp_path):
    config(tmp_path)
    def fetch(path):
        if path.startswith('search/'):
            q = parse_qs(urlsplit(path).query)
            assert q['sort']==['stars'] and 'pushed:>=2026-11-22' in q['q'][0]
            return 200, FIX['quota'], FIX['search']
        return 200, FIX['quota'], FIX['release' if path.endswith('/latest') else 'repo']
    assert gh.run(tmp_path, fetch, NOW) == 'success'
    row, = gh.read_array(tmp_path/'github_hot.json')
    assert row['tags'] == ['SDK','topic:llm','topic:mcp']
    assert row['latest_release']=='v1.2.3' and row['rank']==1 and row['growth_7d'] is None
    assert 'search_remaining=7' in gh.read_array(tmp_path/'run_log.json')[1]['error']


@pytest.mark.parametrize('code',[403,429])
def test_limited_search_skips_without_blocking_core(tmp_path,code):
    config(tmp_path)
    calls = []
    def fetch(path):
        calls.append(path)
        if path.startswith('search/'):
            return code,FIX['limited'],{}
        if path.endswith('/latest'):
            return 404, FIX['quota'], {}
        return 200,FIX['quota'],FIX['repo']
    assert gh.run(tmp_path,fetch,NOW)=='partial'
    assert len(calls)==3 and calls[-1].endswith('/latest')
    logs=gh.read_array(tmp_path/'run_log.json')
    assert f'HTTP {code} search_remaining=0' in logs[1]['error']
    assert 'retry_after=60' in logs[1]['error'] and 'skipped' in logs[2]['error']
    assert gh.read_array(tmp_path/'github_hot.json')[0]['latest_release'] is None


def test_failed_keeps_last_good_panel(tmp_path):
    config(tmp_path)
    gh.save(tmp_path/'github_hot.json',[{'rank':1}])
    assert gh.run(tmp_path,lambda p:(403,FIX['limited'],{}),NOW)=='failed'
    assert gh.read_array(tmp_path/'github_hot.json')==[{'rank':1}]
