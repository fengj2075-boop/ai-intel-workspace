"""Build a bilingual draft without generating or translating any article text."""
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import urlsplit

if __package__:
    from .collect import DATA, read_array
else:
    from collect import DATA, read_array


def escape(text):
    return re.sub(r'([\\*_`<>\[\]#])', r'\\\1', ' '.join(text.splitlines()))


def draft(items, events, now):
    recent = {x['id']: x for x in items if x['status'] == 'labeled'
              and now - timedelta(days=7) <= datetime.fromisoformat(x['published_at']) <= now}
    groups = []
    used = set()
    for event in events:
        rows = [recent[i] for i in event['item_ids'] if i in recent and i not in used]
        if len({x['source_id'] for x in rows}) >= 2:
            groups.append(rows)
            used.update(x['id'] for x in rows)
    groups.extend([x] for i, x in recent.items() if i not in used and x['relevance'] >= 4)
    lines = ['# AI 周简报草稿 / Weekly AI digest', '']
    for rows in sorted(groups, key=lambda g: max(x['published_at'] for x in g), reverse=True):
        rows.sort(key=lambda x: x['published_at'])
        first = rows[0]
        lines.extend(['## ' + escape(first['headline_zh']) + ' / ' + escape(first['headline_en']), ''])
        for row in rows:
            url = row['url']
            if urlsplit(url).scheme != 'https' or any(c in url for c in '<>\n\r'):
                raise ValueError('invalid source link')
            lines.extend([escape(row['summary_zh']), '', escape(row['summary_en']), '',
                          f'[原文 / Source](<{url}>)', ''])
    return '\n'.join(lines)


def generate(directory=DATA, folder=DATA.parent / 'docs', now=None):
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(timezone(timedelta(hours=8))).date()
    text = draft(read_array(directory / 'items.json'), read_array(directory / 'events.json'), now)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'digest_{day}.md'
    with target.open('x', encoding='utf8', newline='\n') as stream:
        stream.write(text)
    print(f"{target.name} groups={text.count('## ')} links={text.count('[原文 / Source]')}")


if __name__ == '__main__':
    try:
        generate()
    except FileExistsError:
        raise SystemExit('同日草稿已存在，请先保留你的修改并移走原稿。')
