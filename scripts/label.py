"""Run both AI tasks under one request budget."""
from collections import Counter
import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path

if __package__:
    from .collect import DATA, read_array, save, utc
    from .gemini import Gemini, Failure, valid_text
    from .merge_events import merge
else:
    from collect import DATA, read_array, save, utc
    from gemini import Gemini, Failure, valid_text
    from merge_events import merge

PROMPT = Path(__file__).resolve().parents[1] / 'prompts' / 'label_v1.md'
TYPES = ['新模型与产品发布', '论文与技术观点', '融资与人事变动', '政策与行业争议', '其他']
SOURCES = ['官方发布', '本人发布', '媒体转述', '传闻待核实']
FIELDS = {'n': {'type': 'INTEGER'}, 'summary_zh': {'type': 'STRING'},
          'summary_en': {'type': 'STRING'}, 'info_type': {'type': 'STRING', 'enum': TYPES},
          'relevance': {'type': 'INTEGER'}, 'credibility': {'type': 'STRING', 'enum': SOURCES}}


def validate(response, rows):
    results = {}
    for obj in response:
        n, score = obj['n'], obj['relevance']
        zh, en = obj['summary_zh'], obj['summary_en']
        if (type(n) is not int or not 1 <= n <= len(rows) or n in results
                or type(score) is not int or not 1 <= score <= 5
                or not valid_text(zh) or not valid_text(en)
                or len(zh) > 60 or len(en.split()) > 30
                or obj['info_type'] not in TYPES or obj['credibility'] not in SOURCES):
            raise ValueError
        results[n] = {k: v for k, v in obj.items() if k != 'n'}
        results[n]['credibility'] = rows[n-1]['source_type']
    if len(results) != len(rows):
        raise ValueError
    return [results[n] for n in range(1, len(rows)+1)]


def label(batch, sources, client):
    rows = []
    for n, x in enumerate(batch, 1):
        row = dict(n=n, title=x['title'], summary_basis=x['summary_basis'],
                   source_type=sources.get(x['source_id'], '传闻待核实'))
        if x['summary_basis'] == 'description':
            row['description'] = x['pending_excerpt'][:300]
        rows.append(row)
    return client.generate('label', PROMPT.read_text(encoding='utf8'), rows, FIELDS,
                           lambda r: validate(r, rows))


def run(directory=DATA, client=None, now=None):
    now = now or datetime.now(UTC)
    client = client or Gemini()
    with (directory / 'sources.csv').open(encoding='utf-8-sig', newline='') as f:
        sources = {s['id']: s['source_type'] for s in csv.DictReader(f)}
    path = directory / 'items.json'
    items = read_array(path)
    logs = read_array(directory / 'run_log.json')

    def record(job, count, error=''):
        logs.append(dict(date=now.date().isoformat(), source_id=job,
                         status='failed' if error else 'success', new_count=count, error=error))
        save(directory / 'run_log.json', logs)

    pending = []
    expired = 0
    for x in items:
        if x['status'] != 'pending':
            continue
        date = datetime.fromisoformat(x['published_at'])
        if date < now - timedelta(days=14):
            x.update(status='failed', last_error='过期', pending_excerpt='')
            expired += 1
        elif date <= now:
            pending.append(x)
    if expired:
        save(path, items)
        record('label', 0, f'过期 {expired}')
    pending.sort(key=lambda x: datetime.fromisoformat(x['published_at']), reverse=True)
    scores = Counter()
    failed = 0
    for start in range(0, min(len(pending), 40), 20):
        if not client.available('label'):
            break
        batch = pending[start:start+20]
        try:
            results = label(batch, sources, client)
        except Failure as exc:
            for x in batch:
                x['retry_count'] += 1
                x['last_error'] = str(exc)
                if x['retry_count'] >= 5:
                    x.update(status='failed', pending_excerpt='')
            failed += len(batch)
            save(path, items)
            record('label', 0, str(exc))
            print(f'label failed={len(batch)} error={exc}')
        else:
            stamp = utc(datetime.now(UTC))
            for x, result in zip(batch, results, strict=True):
                x.update(result, status='labeled', labeled_at=stamp, pending_excerpt='',
                         prompt_version=PROMPT.stem, last_error='')
                scores[x['relevance']] += 1
            save(path, items)
            record('label', len(batch))
            print(f'label success={len(batch)}')

    if not client.stopped:
        try:
            total, added = merge(directory, items, now, client)
        except Failure as exc:
            record('merge', 0, str(exc))
            print(f'merge failed: {exc}')
        else:
            record('merge', added)
            print(f'merge events={total} new={added}')
    else:
        print('merge skipped')
    print(f'requests={sum(client.calls.values())} label={client.calls["label"]} merge={client.calls["merge"]}')
    print(f'success={scores.total()} failed={failed} expired={expired} pending={sum(x["status"] == "pending" for x in items)}')
    print('relevance', {i: scores[i] for i in range(1, 6)})
    for x in items:
        if x['status'] == 'failed':
            print('待人工处理', x['id'], x['last_error'])


if __name__ == '__main__':
    run()
