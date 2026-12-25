import csv
from datetime import datetime, UTC, timedelta
import random

import pytest

from scripts import project_stats, sample_audit as audit, weekly_digest
from scripts.collect import save

NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)


def item(n, **kwargs):
    return dict(id=str(n), source_id='s', title='=unsafe', headline_zh='示例标题',
                headline_en='Example', summary_zh='示例。', summary_en='Sample.',
                info_type='其他', summary_basis='title', relevance=3, status='labeled',
                published_at=NOW.isoformat(), url=f'https://example.org/{n}') | kwargs


def test_sampling_score_and_no_overwrite(tmp_path, capsys):
    save(tmp_path / 'items.json', [item(n) for n in range(50)] + [item(51, status='pending')])
    save(tmp_path / 'events.json', [])
    day = NOW.date()
    audit.generate(day, tmp_path, tmp_path, random.Random(1))
    paths = audit.files(tmp_path, day)
    groups = []
    for path in paths:
        with path.open(encoding='utf-8-sig', newline='') as f:
            groups.append(list(csv.DictReader(f)))
    assert list(map(len, groups)) == [30, 20, 0]
    assert {r['item_id'] for group in groups for r in group} == {str(i) for i in range(50)}
    assert groups[0][0]['原标题'] == "'=unsafe"
    with pytest.raises(FileExistsError):
        audit.generate(day, tmp_path, tmp_path)
    groups[0][0].update({audit.JUDGE:'正确', audit.INVENT:'否'})
    groups[0][1][audit.JUDGE] = '基本正确'
    groups[1][0][audit.TRANSLATE] = '是'
    groups[2].extend([{'类别':audit.GROUP, audit.MISSED:'是'}, {'类别':audit.GROUP, audit.MISSED:'否'},
                      {'类别':audit.CONTROL, audit.MISSED:'否'}])
    for path, group, columns in zip(paths, groups, audit.COLUMNS):
        with path.open('w', encoding='utf-8-sig', newline='') as f:
            out = csv.DictWriter(f, fieldnames=columns)
            out.writeheader()
            out.writerows(group)
    audit.score(day, tmp_path)
    output = capsys.readouterr().out
    for text in ['正确率 1/2', '基本正确率 1/2', '编造率 0/1', '翻译一致率 1/1', '漏合并率 1/2', '对照漏合并率 0/1']:
        assert text in output
    paths[0].write_text(paths[0].read_text('utf-8-sig').replace('基本正确,', '不确定,'), 'utf8')
    with pytest.raises(ValueError):
        audit.score(day, tmp_path)


def test_evidence_rejection_only_for_still_independent_pairs():
    items = [item(i, title='ExampleLab Aurora') for i in range(3)]
    events = [dict(item_ids=[x['id']]) for x in items]
    group = dict(confidence='high', ids=[1, 2, 3], shared_entities=['ExampleLab'])
    fixture = dict(item_ids={'1':'0', '2':'1', '3':'2'}, groups=[group, group], snapshot='test')
    assert len(audit.rejected(items, events, fixture)) == 1
    assert not audit.rejected(items, [dict(item_ids=['0','1']), events[2]], fixture)
    group['shared_entities'].append('Aurora')
    assert not audit.rejected(items, events, fixture)


def test_digest_window_unique_sources_and_no_invention(tmp_path):
    rows = [item(1, relevance=4, published_at=(NOW-timedelta(days=7)).isoformat()),
            item(2, relevance=5, published_at=(NOW-timedelta(days=7, seconds=1)).isoformat()),
            item(3), item(4, source_id='other'), item(5), item(6),
            item(7, status='pending', relevance=5),
            item(8, relevance=4, published_at=(NOW+timedelta(seconds=1)).isoformat())]
    events = [dict(item_ids=['3','4']), dict(item_ids=['5','6'])]
    draft = weekly_digest.draft(rows, events, NOW)
    assert draft.count('## ') == 2
    for row in rows:
        assert draft.count(row['url']) == int(row['id'] in {'1','3','4'})
    assert '示例标题 / Example' in draft and '示例。' in draft and 'Sample.' in draft
    assert 'unsafe' not in draft


def test_stats_no_guessing(tmp_path, capsys):
    (tmp_path / 'sources.csv').write_text('id,kind,enabled\ns,blog,true\nt,youtube,false\n')
    save(tmp_path / 'run_log.json', [dict(date='2026-12-23')] * 10)
    save(tmp_path / 'status.json', {})
    save(tmp_path / 'items.json', [item(1), item(2)])
    save(tmp_path / 'events.json', [dict(item_ids=['1','2'])])
    project_stats.report(tmp_path)
    output = capsys.readouterr().out
    assert '含本机及手动） 1' in output and '多来源事件 0' in output
    assert '启用订阅源 1' in output and output.count('无法统计') == 2


def test_controls_require_company_day_and_separate_events():
    rows = [item(1, title='NVIDIA tests'), item(2, headline_zh='英伟达展示'),
            item(3, title='NVIDIA update', published_at='2026-12-24T23:59:59Z'),
            item(4, title='Google'), item(5, title='NVIDIAfoo')]
    events = [dict(event_id=x['id'], item_ids=[x['id']]) for x in rows]
    pair, = audit.controls(rows, events)
    assert pair[2] == 'nvidia'
    events[1]['event_id'] = '1'
    assert not audit.controls(rows, events)


def test_stats_separate_triggers_and_retries(tmp_path, capsys):
    test_stats_no_guessing(tmp_path, capsys)
    row = dict(run_id='100', attempt=1, trigger='schedule', success=True, gemini_requests=2)
    save(tmp_path/'run_history.json', [row, row, dict(row, attempt=2, success=False),
                                      dict(row, run_id='101', trigger='workflow_dispatch')])
    project_stats.report(tmp_path)
    output = capsys.readouterr().out
    assert '1/2 = 50.00%' in output and '不含本地） 6' in output


def test_prior_singleton_only_for_control(tmp_path):
    rows = [item(1, title='OpenAI update'), item(2, title='OpenAI test', status='pending')]
    save(tmp_path / 'items.json', rows)
    save(tmp_path / 'events.json', [dict(event_id='a', item_ids=['1'])])
    day = NOW.date()
    audit.generate(day, tmp_path, tmp_path, prior_events=[dict(event_id='b', item_ids=['2'])])
    with audit.files(tmp_path, day)[2].open(encoding='utf-8-sig') as stream:
        row, = csv.DictReader(stream)
    assert row['类别'] == audit.CONTROL and '历史独立' in row['候选记录']
    assert row['中文标题'].count('示例标题') == 1
