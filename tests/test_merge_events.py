"""Regression cases from the 74-item replay, with no network dependencies."""
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

import json
from scripts.merge_events import assemble, evidence, model_rows


CANDIDATES = json.loads((Path(__file__).parent / 'fixtures/merge-candidates-74.json').read_text(encoding='utf8'))['groups']
FINANCE = [
    'The new ChatGPT for Financial Services gets smarter with GPT-6.3 Astra',
    "What's new in ChatGPT for Financial Services",
]


def item(n, title, seconds=0):
    date = datetime(2026, 12, 22, 19, tzinfo=UTC) + timedelta(seconds=seconds)
    return dict(id=str(n), source_id=f'source-{n}', title=title, published_at=date.isoformat(),
                summary_en='OpenAI ChatGPT GPT-6.3', summary_zh='相同摘要不能作为实体证据')


def finance(**changes):
    return CANDIDATES[-1] | {'ids': [1,2]} | changes


def test_financial_services_originals_and_first_source():
    rows = [item(1, FINANCE[0]), item(2, FINANCE[1], 2834)]
    assert model_rows(rows)[0]['matches'] == [2]
    assert evidence(rows, finance()['shared_entities']) == ['chatgpt','financial services']
    result, = assemble([finance(ids=[2,1])], rows)
    assert result['first_source_id'] == 'source-1'
    assert result['first_seen_at'] == rows[0]['published_at']
    assert result['item_ids'] == ['1', '2']


@pytest.mark.parametrize('confidence', ['low','medium'])
def test_reject_uncertain_even_with_shared_entities(confidence):
    rows = [item(1, FINANCE[0]), item(2, FINANCE[1])]
    assert len(assemble([finance(confidence=confidence)], rows)) == 2


@pytest.mark.parametrize('entities', [
    ['ChatGPT','chatgpt'], ['ChatGPT','GPT-6.3'], ['Financial Services','OpenAI'],
    ['ChatGPT','new'], ['ChatGPT','Financial'], [],
])
def test_no_duplicate_guessed_or_summary_only_evidence(entities):
    rows = [item(1, FINANCE[0]), item(2, FINANCE[1])]
    assert len(assemble([finance(shared_entities=entities)], rows)) == 2


@pytest.mark.parametrize('seconds,count', [(72*3600,1),(72*3600+1,2)])
def test_time_window_inclusive(seconds, count):
    rows = [item(1, FINANCE[0]), item(2, FINANCE[1], seconds)]
    assert len(assemble([finance()], rows)) == count
    assert bool(model_rows(rows)[0]['matches']) == (count==1)


def test_reject_chain_or_topic_group():
    rows = [item(i, FINANCE[0], i*48*3600) for i in range(3)]
    assert len(assemble([finance(ids=[1,2,3])], rows)) == 3
    rows[2] = item(3,'GPT-6.3 Astra for Developers')
    assert len(assemble([finance(ids=[1,2,3])], rows)) == 3
    assert len(assemble([finance(shared_entities=['GPT-6.3','Astra'])], rows[1:])) == 2


def test_replay_five_model_proposals():
    titles = {
        5:'Making a track with Mathame and Lyria 4', 7:'Lyria 4: Evolving music generation into co-production',
        12:'Build a track with audio & edit lyrics | How to with Lyria 4 (Ep. 1)',
        19:'Edit stems & extend tracks | How to with Lyria 4 (Ep. 2)',
        25:'Swap genres & restyle tracks | How to with Lyria 4 (Ep.3)',
        53:'Hebbia gets the right answer in 40% fewer steps with GPT-6.3',
        55:'GPT-Ada helps physicists make progress on decades-old problems',
        56:'Introducing OpenAI Voyager', 57:'Introducing OpenAI Voyager',
        58:'How physicists are using GPT-Ada',
        69:FINANCE[0], 71:FINANCE[1],
        72:'Hebbia gets the same answer in 40% fewer steps with GPT‑6.3 Astra',
    }
    # Only the referenced positions matter. The full, dated replay uses the Git snapshot.
    rows = [item(i, titles.get(i, ''), i*60) for i in range(1,75)]
    events = assemble(CANDIDATES, rows)
    assert [e['item_ids'] for e in events if len(e['item_ids'])>1] == [
        ['53','72'], ['56','57'], ['69','71']]
    assert len(events) == 71
    assert sorted(int(i) for e in events for i in e['item_ids']) == list(range(1,75))


def test_late_label_outside_window_gets_one_event_without_request(tmp_path):
    from scripts.merge_events import merge, read_array, save
    now = datetime(2026, 12, 31, tzinfo=UTC)
    row = dict(item(1, FINANCE[0]), status='labeled', headline_zh='标题', headline_en='Headline')
    path = tmp_path / 'events.json'
    save(path, [])
    rows = [row, dict(row, id='2', status='pending')]
    assert merge(tmp_path, rows, now, None) == (1, 1)
    assert merge(tmp_path, rows, now, None) == (0, 0)
    only, = read_array(path)
    assert only['item_ids'] == ['1']
    assert only['title_zh'] == row['headline_zh']
