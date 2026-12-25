"""Create private, editable audit sheets, or score completed answers offline."""
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
from itertools import combinations
import json
import random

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
PAIR_FIELDS = [f'{field}_{side}' for side in 'AB' for field in FIELDS[:5]]
COLUMNS = [FIELDS + [JUDGE, INVENT, '备注'], FIELDS + [TRANSLATE, '备注'],
           PAIR_FIELDS + ['候选记录', '核实的共享实体', MISSED, '备注']]


def files(folder, day):
    return [folder / f'{key}_{day}.csv' for key in ('audit', 'translation', 'merge_audit')]


def rejected(items, events, fixture):
    """Replay recorded proposals by stable IDs, never by current list position."""
    index = {x['id']: x for x in items}
    singles = {e['item_ids'][0] for e in events if len(e['item_ids']) == 1}
    pairs = {}
    for n, group in enumerate(fixture['groups'], 1):
        ids = [fixture['item_ids'][str(i)] for i in group['ids']]
        if not all(i in index for i in ids) or group['confidence'] != 'high':
            continue
        members = [index[i] for i in ids]
        times = [datetime.fromisoformat(x['published_at']) for x in members]
        claimed = group['shared_entities']
        if max(times) - min(times) > timedelta(hours=72) or len(evidence(members, claimed)) >= 2:
            continue
        for a, b in combinations(members, 2):
            key = tuple(sorted((a['id'], b['id'])))
            if not singles.issuperset(key):
                continue
            shared = evidence([a, b], claimed)
            if len(shared) < 2:
                pairs[key] = (a, b, f"{fixture['snapshot']} 组{n}", ', '.join(shared))
    return list(pairs.values())


def cells(x):
    return [x['id'], x['url'], x['title']] + [x[k] for k in FIELDS[3:]]


def safe(value):
    # Headlines come from public feeds. Prevent spreadsheet formula execution.
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def generate(day, directory=DATA, folder=DOCS, rng=None):
    rng = rng or random.SystemRandom()
    paths = files(folder, day)
    if any(p.exists() for p in paths):
        raise FileExistsError('同日抽查表已存在，请保留已填写的文件。')
    items = [x for x in read_array(directory / 'items.json') if x['status'] == 'labeled']
    rng.shuffle(items)
    fixture = json.loads((ROOT / 'tests/fixtures/merge-candidates-74.json').read_text('utf8'))
    pairs = rejected(items, read_array(directory / 'events.json'), fixture)
    rng.shuffle(pairs)
    print(f'rejected pairs available={len(pairs)}')
    groups = [[cells(x) for x in items[:30]], [cells(x) for x in items[30:50]],
              [cells(a)[:5] + cells(b)[:5] + [source, shared]
               for a, b, source, shared in pairs[:10]]]
    folder.mkdir(parents=True, exist_ok=True)
    for path, columns, rows, target in zip(paths, COLUMNS, groups, [30, 20, 10], strict=True):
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
    for index, field, choice, name in [
            (0, JUDGE, '正确', '正确率'), (0, JUDGE, '基本正确', '基本正确率'),
            (0, INVENT, '是', '编造率'), (1, TRANSLATE, '是', '翻译一致率'),
            (2, MISSED, '是', '漏合并率')]:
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
    args = parser.parse_args()
    try:
        if args.score:
            score(args.score)
        else:
            generate(datetime.now(BEIJING).date())
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
