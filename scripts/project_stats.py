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
    history = read_array(directory / 'run_history.json')
    by_attempt = {(r['run_id'], r['attempt']): r for r in history}
    history = list(by_attempt.values())
    scheduled = [r for r in history if r['trigger'] == 'schedule']
    passed = sum(r['success'] is True for r in scheduled)
    rate = f'{passed}/{len(scheduled)} = {passed/len(scheduled):.2%}' if scheduled else '无法统计'
    print('工作流记录', len(history), '定时运行次数', len(scheduled), '定时成功率', rate)
    if history:
        latest = max(history, key=lambda r: r.get('started_at', ''))
        print('最近工作流', latest['run_id'], latest.get('started_at'), '成功' if latest['success'] else '失败')
    print('本地 status.json 记录', current.get('run_id'), '最近成功时间', current.get('last_success_at'))
    print('启用订阅源', len(sources), 'YouTube', list(sources.values()).count('youtube'),
          '博客', list(sources.values()).count('blog'))
    print('条目', len(items), '已标注', sum(x['status'] == 'labeled' for x in items),
          '待处理', sum(x['status'] == 'pending' for x in items),
          '失败', sum(x['status'] == 'failed' for x in items))
    from collections import Counter
    versions = Counter(x.get('prompt_version') or '未记录' for x in items if x['status'] == 'labeled')
    print('标注版本', dict(sorted(versions.items())))
    print('事件', len(events), '多来源事件', multi)
    counts = [r.get('gemini_requests') for r in history]
    total = sum(counts) if counts and all(type(c) is int and c >= 0 for c in counts) else '无法统计'
    print('累计 Gemini 请求数（仅已记录 Actions，不含本地）', total)


if __name__ == '__main__':
    report()
