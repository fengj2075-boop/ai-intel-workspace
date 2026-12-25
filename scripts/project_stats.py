"""Read only the local data snapshot. Never infer triggers from timestamps."""
import csv
from datetime import date
import json

if __package__:
    from .collect import DATA, read_array
else:
    from collect import DATA, read_array


def report(directory=DATA):
    with (directory / 'sources.csv').open(encoding='utf-8-sig', newline='') as stream:
        sources = {s['id']: s['kind'] for s in csv.DictReader(stream)
                   if s['enabled'].strip().lower() == 'true' and s['kind'] in ('youtube', 'blog')}
    items = read_array(directory / 'items.json')
    events = read_array(directory / 'events.json')
    logs = read_array(directory / 'run_log.json')
    current = json.loads((directory / 'status.json').read_text(encoding='utf8'))
    days = sorted({date.fromisoformat(row['date']) for row in logs})
    index = {i['id']: i['source_id'] for i in items}
    multi = sum(len({index[i] for i in e['item_ids']}) >= 2 for e in events)
    print('已运行天数（日志去重 UTC 日期，含本机及手动）', len(days))
    if days:
        print('记录范围', days[0], '至', days[-1])
    print('定时运行次数与成功率 无法统计（日志无触发类型和逐次运行标识，状态仅保留最近一次）')
    print('最近记录', current.get('run_id'), '最近成功时间', current.get('last_success_at'))
    print('启用订阅源', len(sources), 'YouTube', list(sources.values()).count('youtube'),
          '博客', list(sources.values()).count('blog'))
    print('条目', len(items), '已标注', sum(x['status'] == 'labeled' for x in items))
    print('事件', len(events), '多来源事件', multi)
    print('累计 Gemini 请求数 无法统计（未保存逐次请求计数，条目数和日志行数不能换算请求数）')


if __name__ == '__main__':
    report()
