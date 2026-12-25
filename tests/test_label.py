import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError

import pytest

from scripts.collect import read_array, save, utc
from scripts import label
from scripts.gemini import Gemini, preview

NOW = datetime(2026, 12, 22, tzinfo=UTC)
FIX = Path(__file__).parent / 'fixtures' / 'gemini_batches.json'


def setup_data(root, count=1):
    (root / 'sources.csv').write_text('id,source_type\ns,本人发布\n', encoding='utf8')
    data = [dict(id=str(i), source_id='s', status='pending', title=str(i),
                 summary_basis='description', pending_excerpt='片段', retry_count=0,
                 published_at=utc(NOW - timedelta(hours=count-i))) for i in range(count)]
    save(root / 'items.json', data)
    return data


@pytest.fixture
def simulate(monkeypatch, tmp_path):
    monkeypatch.setenv('GEMINI_API_KEY', 'test-value')
    fixtures = json.loads(FIX.read_text(encoding='utf8'))

    def execute(*responses, now=NOW):
        client = Gemini()
        requests = []
        answers = iter(responses)

        def post(req, timeout):
            assert req.get_method() == 'POST' and '?' not in req.full_url
            assert req.get_header('X-goog-api-key') == 'test-value'
            assert req.get_header('Content-type') == 'application/json'
            body = json.loads(req.data)
            config = body['generationConfig']
            assert config['responseMimeType'] == 'application/json'
            schema = config['responseSchema']
            assert schema['type'] == 'ARRAY'
            assert set(schema['items']['required']) == set(schema['items']['properties'])
            text = body['contents'][0]['parts'][0]['text']
            rows = json.loads(text.splitlines()[-1])
            if 'source_type' in rows[0]:
                assert schema['items']['properties']['n']['maximum'] == len(rows) <= 20
                assert '不得推测产品类型或用途' in text
            requests.append(rows)
            response = next(answers)
            if isinstance(response, int):
                raise HTTPError(req.full_url, response, 'test-value', {}, None)
            obj = fixtures['label' if response == 'long' else response]
            if response in ('label', 'long'):
                part = obj['candidates'][0]['content']['parts'][0]
                template = json.loads(part['text'])[0]
                output = [dict(template, n=r['n'], credibility=r['source_type'],
                               relevance=5 if len(rows)>1 and r['n'] <= (2 if len(rows)==20 else 1) else 3)
                          for r in rows]
                if response == 'long':
                    output[-1]['summary_zh'] = '字' * 61
                part['text'] = json.dumps(output)
            return io.BytesIO(json.dumps(obj).encode())

        monkeypatch.setattr(client.opener, 'open', post)
        execute.state = label.run(tmp_path, client, now)
        return requests, read_array(tmp_path / 'items.json')
    return execute


@pytest.mark.parametrize('retry', ['label','long'])
def test_only_overlong_row_retried(tmp_path, simulate, retry):
    setup_data(tmp_path, 3)
    calls, rows = simulate('long', retry, 'empty')
    assert [x['title'] for x in calls[1]] == ['0']
    assert all(x['status']=='labeled' for x in rows[1:])
    assert rows[0]['status'] == ('pending' if retry=='long' else 'labeled')
    assert bool(rows[0]['pending_excerpt']) == (retry=='long')


def test_twenty_singletons_reconsidered(tmp_path, simulate):
    setup_data(tmp_path, 20)
    simulate('label','empty')
    assert len(read_array(tmp_path/'events.json')) == 20
    calls, _ = simulate('empty', now=NOW+timedelta(days=1))
    assert len(calls)==1 and len(calls[0])==20
    calls, _ = simulate(now=NOW+timedelta(days=8))
    assert calls==[] and len(read_array(tmp_path/'events.json'))==20


def test_projects_share_news_budget(tmp_path, simulate):
    setup_data(tmp_path,80)
    path=tmp_path/'github_hot.json'
    save(path,[dict(full_name=f'example/repo-{i}',description='Demo package') for i in range(7)])
    calls, rows = simulate('missing','label','label','label','label','empty')
    assert list(map(len,calls))==[20,20,20,20,20,75]
    assert sum('kind' in r for r in calls[0])==5
    assert sum(x['status']=='pending' for x in rows)==5
    assert sum(bool(x.get('summary_en')) for x in read_array(path))==5


def test_selection_budget_and_merge(tmp_path, simulate):
    data = setup_data(tmp_path, 83)
    data[3]['title'] = data[4]['title'] = 'ExampleLab introduces Aurora'
    data[-1]['summary_basis'] = 'title'
    save(tmp_path / 'items.json', data)
    calls, items = simulate('missing', 'label', 'label', 'label', 'label', 'merge')
    assert list(map(len, calls)) == [20, 20, 20, 20, 20, 80]
    assert calls[0] == calls[1]
    assert calls[0][0]['title'] == '82' and 'description' not in calls[0][0]
    assert sum(x['relevance'] == 5 for x in items[3:]) == 8
    assert '模型字段' in read_array(tmp_path / 'run_log.json')[0]['error']
    assert all(i['status'] == 'pending' for i in items[:3])
    assert all(i['status'] == 'labeled' and not i['pending_excerpt']
               and i['credibility'] == '本人发布' and i['prompt_version'] == 'label_v4'
               and i['labeled_at'].endswith('Z') for i in items[3:])
    events = read_array(tmp_path / 'events.json')
    assert len(events) == 79 and events[-1]['item_ids'] == ['3', '4']
    assert events[-1]['first_seen_at'] == items[3]['published_at']
    assert all(e['status'] == '待核实' for e in events)


def test_related_topics_are_not_one_event(tmp_path, simulate):
    rows = setup_data(tmp_path, 2)
    rows[0]['title'] = 'Model A for game development'
    rows[1]['title'] = 'Model A for particle physics'
    save(tmp_path / 'items.json', rows)
    simulate('label', 'merge')
    assert len(read_array(tmp_path / 'events.json')) == 2


def test_invalid_retry_and_cache_loss(tmp_path, simulate, monkeypatch):
    monkeypatch.chdir(tmp_path)
    setup_data(tmp_path)
    cache = tmp_path / '.cache'
    cache.mkdir()
    calls, items = simulate('broken', 'missing')
    assert len(calls) == 2 and items[0]['retry_count'] == 1
    assert items[0]['pending_excerpt'] and items[0]['status'] == 'pending'
    cache.rmdir()
    calls, items = simulate('missing', 'label', now=NOW + timedelta(days=1))
    assert calls[1][0]['description'] == '片段'
    assert items[0]['status'] == 'labeled' and not items[0]['last_error']


def test_429_stops_and_fifth_failure(tmp_path, simulate, capsys):
    data = setup_data(tmp_path, 24)
    data[-1]['retry_count'] = 4
    save(tmp_path / 'items.json', data)
    calls, items = simulate(429)
    assert len(calls) == 1 and items[-1]['status'] == 'pending'
    assert items[-2]['retry_count'] == 1 and items[-2]['pending_excerpt']
    assert items[0]['retry_count'] == 0 and items[-1]['last_error'] == 'HTTP 429'
    assert items[-1]['retry_count'] == 5 and items[-1]['pending_excerpt']
    log = read_array(tmp_path / 'run_log.json')
    assert log[-1]['error'] == 'HTTP 429' and 'test-value' not in str(log)


def test_age_limits(tmp_path, simulate):
    rows = setup_data(tmp_path, 4)
    for x, seconds in zip(rows, [0, 1, 604800, 604801]):
        x['published_at'] = utc(NOW - timedelta(days=7, seconds=seconds))
    save(tmp_path / 'items.json', rows)
    calls, items = simulate('label')
    assert len(calls[0]) == 3 and items[-1]['last_error'] == '过期'
    assert items[-1]['status'] == 'failed'
    assert read_array(tmp_path / 'events.json')[0]['item_ids'] == ['0']


def test_invalid_last_batch_and_merge_preserve_state(tmp_path, simulate):
    setup_data(tmp_path, 21)
    path = tmp_path / 'events.json'
    previous = [dict(status='已确认', item_ids=['old'], event_id='old', first_seen_at=utc(NOW))]
    save(path, previous)
    calls, items = simulate('label', 'missing', 'missing', 'broken')
    assert len(calls) == 4 and items[0]['status'] == 'pending'
    assert read_array(path) == previous
    assert read_array(tmp_path / 'run_log.json')[-1]['status'] == 'failed'


def test_merge_can_use_reserve(tmp_path, simulate):
    setup_data(tmp_path, 3)
    calls, rows = simulate('label', 'broken', 'empty')
    assert calls[1] == calls[2] and len(calls) == 3
    assert sum(x['relevance'] == 5 for x in rows) == 1
    assert len(read_array(tmp_path / 'events.json')) == 3
    assert 'JSON 无效' in read_array(tmp_path / 'run_log.json')[1]['error']


def test_503_shares_the_single_reserve(tmp_path, simulate):
    setup_data(tmp_path, 21)
    calls, rows = simulate('label', 503, 'label', 'broken')
    assert list(map(len, calls)) == [20, 1, 1, 21]
    assert all(x['status'] == 'labeled' for x in rows)
    assert read_array(tmp_path / 'run_log.json')[1]['error'] == 'HTTP 503'


def test_pending_relabel_drops_stale_unconfirmed_summary(tmp_path, simulate):
    setup_data(tmp_path)
    path = tmp_path / 'events.json'
    save(path, [dict(status='待核实', topic_candidate=False, item_ids=['0'], event_id='old')])
    simulate('broken', 'missing')
    assert read_array(path) == []
    assert '缺少' in read_array(tmp_path / 'run_log.json')[-2]['error']


def test_length_diagnostic_identifies_item_without_body():
    obj = json.loads(FIX.read_text(encoding='utf8'))['label']
    row = json.loads(obj['candidates'][0]['content']['parts'][0]['text'])[0]
    row['summary_zh'] = '文' * 61
    with pytest.raises(label.FieldError, match='n=1 summary_zh 61 字超过 50'):
        label.validate([row], [{'source_type': '官方发布'}])


def test_redacted_invalid_preview():
    raw = '{"n":1,"summary_zh":"test-value","private":"me@example.org","url":"https://example.org"}'
    output = preview(raw * 100, label.FIELDS)
    assert len(output) == 500 and 'summary_zh' in output
    assert all(s not in output for s in ['test-value', 'example', 'private', 'https'])
    assert 'test-value' not in preview('["unterminated test-value', label.FIELDS)


@pytest.mark.parametrize('field,value', [('summary_zh', '中'*51), ('summary_en', 'a '*26),
                                         ('headline_zh', '中'*17), ('headline_en', 'a '*9),
                                         ('summary_zh', '多位开发者进行了分享'),
                                         ('summary_zh', 'AI（解释不能超过六个字）'),
                                         ('relevance', True), ('relevance', 6), ('n', 2),
                                         ('info_type', '未知'), ('credibility', '')])
def test_bounds(field, value):
    obj = json.loads(FIX.read_text(encoding='utf8'))['label']
    row = json.loads(obj['candidates'][0]['content']['parts'][0]['text'])[0]
    row[field] = value
    with pytest.raises(ValueError):
        label.validate([row], [{'source_type': '官方发布'}])


def test_v3_limits_and_individual_validation():
    row = dict(n=1, headline_zh='甲'*16, headline_en='a '*8, summary_zh='甲'*50,
               summary_en='a '*25, info_type='其他', credibility='官方发布', relevance=3)
    news = dict(source_type='官方发布')
    repo = dict(news, kind='github')
    values = label.validate([row, dict(row, n=2, headline_zh='甲'*17),
                             dict(row, n=3, summary_zh='甲'*41), dict(row, n=4, summary_zh='甲'*40)],
                            [news, news, repo, repo], isolate=True)
    assert list(map(bool, values)) == [True, False, False, True]


def test_event_uses_first_headlines(tmp_path, simulate):
    setup_data(tmp_path, 2)
    _, items = simulate('label', 'empty')
    for event in read_array(tmp_path / 'events.json'):
        first = items[int(event['item_ids'][0])]
        for language in ('zh', 'en'):
            assert event['title_' + language] == first['headline_' + language]


@pytest.mark.parametrize('count,answers,expected', [
    (3, ['long', 'long', 'empty'], 'partial'),
    (3, ['long', 'label', 'empty'], 'success'),
    (1, ['long', 'long'], 'failed'),
    (3, ['label', 'broken', 'broken'], 'failed'),
    (3, [429], 'failed'),
    (0, [], 'success'),
])
def test_label_state(tmp_path, simulate, count, answers, expected):
    setup_data(tmp_path, count)
    simulate(*answers)
    assert simulate.state == expected


def test_no_automatic_label_rewriting():
    template = json.loads(json.loads(FIX.read_text(encoding='utf8'))['label']['candidates'][0]['content']['parts'][0]['text'])[0]
    raw = [dict(template, n=1), dict(template, n=2), dict(template, n=3)]
    rows = [dict(source_type=s) for s in ['官方发布', '官方发布', '本人发布']]
    errors = {}
    results = label.validate(raw, rows, isolate=True, errors=errors)
    label.check_scores(results, errors)
    assert results[0] == {k:v for k,v in raw[0].items() if k != 'n'}
    assert results[1:] == [None, None] and set(errors) == {2, 3}
    assert raw[1]['relevance'] == 5 and raw[2]['credibility'] == '官方发布'


def test_model_identity_only_on_success(tmp_path, simulate):
    setup_data(tmp_path, 2)
    _, items = simulate('long', 'long')
    assert items[0]['status'] == 'pending' and not items[0]['labeled_by']
    assert '超过' in items[0]['last_error']
    assert items[1]['labeled_by'] == label.MODEL


def test_model_failure_remains_pending_even_after_cutoff(tmp_path, simulate):
    rows = setup_data(tmp_path)
    rows[0].update(retry_count=5, published_at=utc(NOW - timedelta(days=15)))
    save(tmp_path / 'items.json', rows)
    _, items = simulate(429)
    assert items[0]['status'] == 'pending' and items[0]['last_error'] == 'HTTP 429'
    assert items[0]['pending_excerpt'] and not items[0]['labeled_by']


def test_400_is_redacted_and_actions_counts_requests(monkeypatch, tmp_path):
    from scripts.gemini import Failure
    diagnostic = json.loads((FIX.parent / 'v3-schema-diagnostic.json').read_text(encoding='utf8'))
    monkeypatch.setenv('GEMINI_API_KEY', 'fixture-value')
    monkeypatch.setenv('GITHUB_OUTPUT', str(tmp_path/'steps'))
    client = Gemini()
    def reject(req, timeout):
        schema = json.loads(req.data)['generationConfig']['responseSchema']
        assert 'minItems' not in schema and 'maxItems' not in schema
        raise HTTPError(req.full_url, 400, 'fixture-value', {}, io.BytesIO(json.dumps(diagnostic['attempts'][0]).encode()))
    monkeypatch.setattr(client.opener, 'open', reject)
    with pytest.raises(Failure, match='too many states') as exc:
        client.once('label', '', [{}]*20, label.FIELDS, 'label')
    assert 'fixture-value' not in str(exc.value)
    assert (tmp_path/'steps').read_text().strip() == 'requests=1'


@pytest.mark.parametrize('title,summary,accepted', [
    ('某公司升级模型提升能力', '新版本上线。', False),
    ('产品功能更新', '只给了标题,没说细节', True),
    ('Acme推出AI报税助手', '上传收据,AI就能帮你填税表,目前只在美国开放。', True),
    ('Bolt用新算法缩短送货时间', 'Bolt在试点城市用新的路线算法,平均送货时间缩短约12%。', True),
    ('实验室检查模型', '检查模型训练的对齐与监控。', False),
    ('实验室检查模型', '检查对齐（按要求办事）情况。', True),
    ('实验室检查模型', '检查对齐（是否真的在按要求办事）情况。', False),
    ('作者介绍画图工具', '扩散模型可以生成图片。', False),
])
def test_v4_plain_language(title, summary, accepted):
    obj = dict(headline_zh=title, summary_zh=summary)
    assert (label.v4_issue(obj, {}) == '') == accepted


def test_manual_budget_reserves_merge(tmp_path, simulate, monkeypatch):
    monkeypatch.setenv('GEMINI_LIMIT', '3')
    setup_data(tmp_path, 45)
    calls, items = simulate('long', 'label', 'empty')
    assert list(map(len, calls)) == [20, 1, 20]
    assert sum(x['status']=='pending' for x in items) == 25


def test_v3_validation_does_not_apply_v4_style():
    row = dict(n=1, headline_zh='产品功能更新', headline_en='Product update', summary_zh='试用扩散模型。',
               summary_en='Try the model.', info_type='其他', credibility='官方发布', relevance=3)
    source = [dict(source_type='官方发布')]
    assert label.validate([row], source, version='label_v3')[0]['headline_zh'] == row['headline_zh']
    assert label.validate([row], source, isolate=True) == [None]


def test_two_call_limit_covers_label_and_merge_without_retry(tmp_path, simulate, monkeypatch):
    monkeypatch.setenv('GEMINI_LIMIT', '2')
    setup_data(tmp_path, 3)
    calls, rows = simulate('long', 'empty')
    assert list(map(len, calls)) == [3, 2]
    assert simulate.state == 'partial'


@pytest.mark.parametrize('original,headline,summary', [
    ('Opening an office', '公司开办公司', '即将招聘。'),
    ('Meet your dot', '用户遇见dot', '这款插件可以陪伴用户。'),
    ('40% fewer steps', '团队简化工作', '步骤减少，效率提升40%。'),
])
def test_v4_reject_unsupported_claims(original, headline, summary):
    assert label.v4_issue(dict(headline_zh=headline, summary_zh=summary), dict(title=original))
