"""Run both AI tasks under one request budget."""
from collections import Counter
import csv
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

if __package__:
    from .probe import MODEL
    from .collect import DATA, read_array, save, utc
    from .gemini import Gemini, Failure, FieldError, valid_text
    from .merge_events import merge
else:
    from probe import MODEL
    from collect import DATA, read_array, save, utc
    from gemini import Gemini, Failure, FieldError, valid_text
    from merge_events import merge

PROMPT = Path(__file__).resolve().parents[1] / 'prompts' / 'label_v3.md'
TYPES = ['新模型与产品发布', '论文与技术观点', '融资与人事变动', '政策与行业争议', '其他']
SOURCES = ['官方发布', '本人发布', '媒体转述', '传闻待核实']
FIELDS = {'n': {'type': 'INTEGER'}, 'headline_zh': {'type': 'STRING', 'description': '短主语加动作，6至9个汉字，禁止长英文型号'},
          'headline_en': {'type': 'STRING', 'description': '最多8词'},
          'summary_zh': {'type': 'STRING', 'description': '只用一句口语短句，目标18字，最多一行'},
          'summary_en': {'type': 'STRING'}, 'info_type': {'type': 'STRING', 'enum': TYPES},
          'relevance': {'type': 'INTEGER', 'minimum': 1, 'maximum': 5},
          'credibility': {'type': 'STRING', 'enum': SOURCES}}


def validate(response, rows, *, isolate=False, errors=None):
    results = {}
    for pos, obj in enumerate(response, 1):
        n, score = obj['n'], obj['relevance']
        zh, en = obj['summary_zh'], obj['summary_en']
        if type(n) is not int or not 1 <= n <= len(rows) or n in results:
            raise FieldError(f'第 {pos} 项 n 越界或重复')
        source = rows[n-1]
        github = source.get('kind') == 'github'
        limits = {'headline_zh': 16, 'headline_en': 8, 'summary_zh': 40 if github else 50,
                  'summary_en': 25}
        error = ''
        for name, limit in limits.items():
            value = obj.get(name)
            if not valid_text(value):
                error = f'{name} 为空、类型错误或含链接'
                break
            chinese = name.endswith('_zh')
            size = len(value) if chinese else len(value.split())
            if size > limit:
                unit = '字' if chinese else '词'
                error = f'{name} {size} {unit}超过 {limit}'
                break
            if chinese and re.search(r'[（(][^（）()]{7,}[）)]', value):
                error = f'{name} 括号解释超过 6 字'
                break
            if chinese and re.search(r'多位|进行了|旨在|用于.*的架构|相关|赋能', value):
                error = f'{name} 含套话'
                break
        if not error and github and any(
                source.get('description','').strip(' .。').casefold() == text.strip(' .。').casefold()
                for text in (zh, en)):
            error = '重复项目描述'
        if type(score) is not int or not 1 <= score <= 5:
            error = 'relevance'
        if obj['info_type'] not in TYPES or obj['credibility'] not in SOURCES:
            error = 'info_type 或 credibility'
        if obj['credibility'] != source['source_type']:
            error = 'credibility 与来源不符'
        if error:
            if errors is not None:
                errors[n] = error
            if not isolate:
                raise FieldError(f'n={n} {error}')
            results[n] = None
            continue
        results[n] = {k: v for k, v in obj.items() if k != 'n'}
    if len(results) != len(rows):
        raise FieldError(f'应返回 {len(rows)} 条，实收 {len(results)} 条')
    return [results[n] for n in range(1, len(rows)+1)]


def check_scores(results, errors):
    """Reject overflow scores, never adjust a model value."""
    limit = 2 if len(results) == 20 else 1
    top = [i for i, r in enumerate(results) if r and r['relevance'] == 5]
    for i in top[limit:]:
        results[i] = None
        errors[i+1] = '5 分条数超过批次限制'
    return results


def label(batch, sources, client):
    rows = []
    for n, x in enumerate(batch, 1):
        row = dict(n=n, title=x['title'], summary_basis=x['summary_basis'],
                   source_type=sources.get(x['source_id'], '传闻待核实'))
        if x['summary_basis'] == 'description':
            row['description'] = x['pending_excerpt'][:300]
        if 'repo' in x:
            row['kind'] = 'github'
        rows.append(row)
    prompt = PROMPT.read_text(encoding='utf8')
    errors = {}
    results = client.generate('label', prompt, rows, FIELDS,
                              lambda r: validate(r, rows, isolate=True, errors=errors))
    check_scores(results, errors)
    bad = [i for i, result in enumerate(results) if result is None]
    error = '标注字段校验失败'
    if bad:
        client.on_invalid('label', f'{error} {errors} | {client.sample}'[:500])
    if bad and client.available('retry'):
        retry_errors = {}
        retry_rows = [dict(rows[i], n=n) for n, i in enumerate(bad, 1)]
        try:
            fixed = client.generate('label', prompt + '\n仅重写下列条目的标题和摘要，缩短且不得照抄。',
                                    retry_rows, FIELDS,
                                    lambda r: validate(r, retry_rows, isolate=True, errors=retry_errors), retry=True)
            for i, value in zip(bad, fixed, strict=True):
                results[i] = value
            for n, reason in retry_errors.items():
                errors[bad[n-1]+1] = reason
            check_scores(results, errors)
            if None in results:
                client.on_invalid('label', f'重试后仍不合格 | {client.sample}'[:500])
        except Failure as exc:
            errors.update({i+1: str(exc) for i in bad})
            error = str(exc)
            if not exc.recorded:
                client.on_invalid('label', error)
    return results, errors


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

    client.on_invalid = lambda job, error: record(job, 0, error)
    pending = []
    expired = 0
    for x in items:
        if x['status'] != 'pending':
            continue
        date = datetime.fromisoformat(x['published_at'])
        if date < now - timedelta(days=14) and not x.get('retry_count'):
            x.update(status='failed', last_error='过期', pending_excerpt='')
            expired += 1
        elif date <= now:
            pending.append(x)
    if expired:
        save(path, items)
        record('label', 0, f'过期 {expired}')
    pending.sort(key=lambda x: datetime.fromisoformat(x['published_at']), reverse=True)
    hot_path = directory / 'github_hot.json'
    try:
        hot = read_array(hot_path)
        if any(not isinstance(r, dict) or not r.get('full_name')
               or not isinstance(r.get('description'), str) for r in hot):
            raise ValueError
    except (ValueError, OSError):
        hot = []
        print('::warning::Invalid GitHub panel; continuing news labels')
    sources['github'] = '官方发布'
    projects = [dict(repo=r, title=r['full_name'], source_id='github', retry_count=0,
                     summary_basis='description' if r['description'] else 'title',
                     pending_excerpt=r['description']) for r in hot[:5]
                if not (r.get('summary_zh') and r.get('summary_en') and r.get('labeled_by'))]
    pending = projects + pending
    scores = Counter()
    succeeded = failed = 0
    merged = False
    for start in range(0, min(len(pending), 80), 20):
        if not client.available('label'):
            break
        batch = pending[start:start+20]
        try:
            results, errors = label(batch, sources, client)
        except Failure as exc:
            results = [None] * len(batch)
            errors = dict.fromkeys(range(1, len(batch)+1), str(exc))
            if not exc.recorded:
                record('label', 0, str(exc))
        stamp = utc(datetime.now(UTC))
        for n, (x, result) in enumerate(zip(batch, results, strict=True), 1):
            if result is None:
                x['retry_count'] += 1
                target = x.get('repo', x)
                target.update(status='pending', last_error=errors[n], labeled_by='', prompt_version='',
                              summary_zh='', summary_en='')
                if 'repo' not in x:
                    x.update(headline_zh='', headline_en='', info_type='', relevance=None,
                             credibility=None, labeled_at=None)
            else:
                if 'repo' in x:
                    x['repo'].update(summary_zh=result['summary_zh'], summary_en=result['summary_en'],
                                     status='labeled', prompt_version=PROMPT.stem, labeled_by=MODEL, last_error='')
                    continue
                x.update(result, status='labeled', labeled_at=stamp, pending_excerpt='',
                         prompt_version=PROMPT.stem, labeled_by=MODEL, last_error='')
                scores[x['relevance']] += 1
        save(path, items)
        if projects:
            save(hot_path, hot)
        lost = results.count(None)
        failed += lost
        succeeded += len(batch) - lost
        if lost:
            print(f'label failed={lost} errors={errors}')
        if len(batch) > lost:
            record('label', len(batch)-lost)
            print(f'label success={len(batch)-lost}')

    if projects:
        print(f"github summaries={sum(bool(r.get('summary_zh')) for r in hot[:5])}/{len(hot[:5])}")
    if not client.stopped:
        try:
            total, added = merge(directory, items, now, client)
        except Failure as exc:
            if not exc.recorded:
                record('merge', 0, str(exc))
            print(f'merge failed: {exc}')
        else:
            record('merge', added)
            merged = True
            print(f'merge events={total} new={added}')
    else:
        print('merge skipped')
    print(f'requests={sum(client.calls.values())} label={client.calls["label"]} merge={client.calls["merge"]} retry={client.calls["retry"]}')
    print(f'success={scores.total()} failed={failed} expired={expired} pending={sum(x["status"] == "pending" for x in items)}')
    print('relevance', {i: scores[i] for i in range(1, 6)})
    for x in items:
        if x['status'] == 'failed':
            print('待人工处理', x['id'], x['last_error'])
    if not merged or (not succeeded and (failed or expired)):
        return 'failed'
    if failed or expired:
        print(f'::warning::Label partial: {succeeded} succeeded, {failed} failed, {expired} expired')
        return 'partial'
    return 'success'


if __name__ == '__main__':
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as out:
            print('requests=0', file=out)
    state = run()
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as out:
            print('result=' + state, file=out)
    raise SystemExit(int(state == 'failed'))
