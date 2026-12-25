"""Create private, editable audit sheets, or score completed answers offline."""
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
from itertools import combinations
import json
import random
import re

if __package__:
    from .collect import DATA, read_array
    from .merge_events import evidence
else:
    from collect import DATA, read_array
    from merge_events import evidence

ROOT = DATA.parent
DOCS = ROOT / 'docs'
BEIJING = timezone(timedelta(hours=8))
FIELDS = ['item_id', '原文链接', '原标题', 'headline_zh', 'summary_zh', 'headline_en',
          'summary_en', 'info_type', 'relevance', 'summary_basis']
JUDGE = '人工判断[正确/基本正确/错误]'
INVENT = '是否编造[是/否]'
TRANSLATE = '中英文是否一致[是/否]'
MISSED = '是否漏合并[是/否]'
GROUP = '拒绝组'
CONTROL = '同日同公司对照'
PAIR_FIELDS = ['类别', '成员数', '条目ID', '原标题', '中文标题', '英文标题', '原文链接', '发布时间 UTC']
COLUMNS = [FIELDS + [JUDGE, INVENT, '备注'], FIELDS + [TRANSLATE, '备注'],
           PAIR_FIELDS + ['候选记录', '共享实体或公司名', MISSED, '备注']]


def files(folder, day):
    return [folder / f'{key}_{day}.csv' for key in ('audit', 'translation', 'merge_audit')]


def rejected(items, events, fixture):
    index = {x['id']: x for x in items}
    singles = {e['item_ids'][0] for e in events if len(e['item_ids']) == 1}
    groups = {}
    for n, group in enumerate(fixture['groups'], 1):
        ids = [fixture['item_ids'][str(i)] for i in group['ids']]
        if not all(i in index and i in singles for i in ids) or group['confidence'] != 'high':
            continue
        members = [index[i] for i in ids]
        times = [datetime.fromisoformat(x['published_at']) for x in members]
        shared = evidence(members, group['shared_entities'])
        if max(times) - min(times) <= timedelta(hours=72) and len(shared) < 2:
            groups[frozenset(ids)] = (members, f"{fixture['snapshot']} 组{n}", ', '.join(shared))
    return list(groups.values())


COMPANIES = re.compile(r'(?<![A-Za-z0-9])(?:OpenAI|Google|NVIDIA|DeepMind|Anthropic|'
                       r'DeepSeek|Hebbia|Qodo|Hugging Face|Microsoft|Meta|Apple|Amazon|'
                       r'Etched|Palona)(?![A-Za-z0-9])|谷歌|英伟达', re.I)


def controls(items, events):
    membership = {i:e['event_id'] for e in events for i in e['item_ids']}
    days = {}
    for row in items:
        if row['id'] not in membership:
            continue
        text = ' '.join(row[k] for k in ('title', 'headline_zh', 'headline_en'))
        names = {{'谷歌':'google', '英伟达':'nvidia'}.get(v, v.casefold()) for v in COMPANIES.findall(text)}
        day = datetime.fromisoformat(row['published_at']).astimezone(timezone.utc).date()
        if names:
            days.setdefault(day, []).append((row, names))
    return [([x, y], str(day), ', '.join(sorted(a & b))) for day, rows in days.items()
            for (x, a), (y, b) in combinations(rows, 2)
            if a & b and membership[x['id']] != membership[y['id']]]


def merge_cells(kind, group):
    members, source, shared = group
    fields = ['id', 'title', 'headline_zh', 'headline_en', 'url', 'published_at']
    return [kind, len(members)] + [' ｜ '.join(r[key] for r in members) for key in fields] + [source, shared]


def cells(x):
    return [x['id'], x['url'], x['title']] + [x[k] for k in FIELDS[3:]]


def safe(value):
    # Headlines come from public feeds. Prevent spreadsheet formula execution.
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def generate(day, directory=DATA, folder=DOCS, rng=None, prior_events=()):
    rng = rng or random.SystemRandom()
    paths = files(folder, day)
    if any(p.exists() for p in paths):
        raise FileExistsError('同日抽查表已存在，请保留已填写的文件。')
    all_items = read_array(directory / 'items.json')
    items = [x for x in all_items if x['status'] == 'labeled']
    rng.shuffle(items)
    fixture = json.loads((ROOT / 'tests/fixtures/merge-candidates-74.json').read_text('utf8'))
    events = read_array(directory / 'events.json')
    rejected_groups = rejected(items, events, fixture)
    # A previously independent article may now be pending after a label reset.
    # Only use its original title, and require evidence of a real past singleton.
    current = {i for e in events for i in e['item_ids']}
    prior = [e for e in prior_events if len(e['item_ids']) == 1 and e['item_ids'][0] not in current]
    candidates = items + [dict(x, headline_zh='', headline_en='') for x in all_items
                          if x['status'] == 'pending' and x['id'] not in current]
    pairs = controls(candidates, events + prior)
    for n, (members, source, shared) in enumerate(pairs):
        if any(x['status'] == 'pending' for x in members):
            pairs[n] = members, source + '（含历史独立条目，仅取其原标题）', shared
    rng.shuffle(pairs)
    rng.shuffle(rejected_groups)
    print(f'rejected groups={len(rejected_groups)} control pool={len(pairs)}')
    groups = [[cells(x) for x in items[:30]], [cells(x) for x in items[30:50]],
              [merge_cells(GROUP, g) for g in rejected_groups] +
              [merge_cells(CONTROL, g) for g in pairs[:10]]]
    folder.mkdir(parents=True, exist_ok=True)
    for path, columns, rows, target in zip(paths, COLUMNS, groups, [30, 20, len(rejected_groups)+10], strict=True):
        with path.open('x', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(columns)
            for row in rows:
                writer.writerow([safe(v) for v in row] + [''] * (len(columns) - len(row)))
        print(f'{path.name} {len(rows)}/{target}')


def score(day, folder=DOCS):
    sheets = []
    for path, columns in zip(files(folder, day), COLUMNS, strict=True):
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != columns:
                raise ValueError(f'{path.name} 表头不匹配')
            rows = list(reader)
            if any(None in row or None in row.values() for row in rows):
                raise ValueError(f'{path.name} 列数不匹配')
            sheets.append(rows)
    if any(r['类别'] not in (GROUP, CONTROL) for r in sheets[2]):
        raise ValueError('核对表类别错误')
    sheets[2:] = [[r for r in sheets[2] if r['类别'] == kind] for kind in (GROUP, CONTROL)]
    for index, field, choice, name in [
            (0, JUDGE, '正确', '正确率'), (0, JUDGE, '基本正确', '基本正确率'),
            (0, INVENT, '是', '编造率'), (1, TRANSLATE, '是', '翻译一致率'),
            (2, MISSED, '是', '漏合并率'), (3, MISSED, '是', '对照漏合并率')]:
        answers = [r[field].strip() for r in sheets[index] if r[field].strip()]
        allowed = {'正确', '基本正确', '错误'} if field == JUDGE else {'是', '否'}
        if set(answers) - allowed:
            raise ValueError(f'{field} 选项有误')
        count, total = answers.count(choice), len(answers)
        result = f'{count}/{total} = {count / total:.2%}' if total else '待填写'
        print(f'{name} {result}（已填 {total}/{len(sheets[index])}）')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--score', type=date.fromisoformat, metavar='YYYY-MM-DD')
    parser.add_argument('--prior-events', help='旧事件 JSON 路径，仅核对历史独立条目')
    args = parser.parse_args()
    try:
        if args.score:
            score(args.score)
        else:
            from pathlib import Path
            prior = read_array(Path(args.prior_events)) if args.prior_events else []
            generate(datetime.now(BEIJING).date(), prior_events=prior)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
