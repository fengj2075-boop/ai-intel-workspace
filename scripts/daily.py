"""Guard daily data, stage a public site and check the deployed run identity."""
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.request import urlopen

if __package__:
    from .collect import DATA, save, utc
else:
    from collect import DATA, save, utc

FILES = ('items.json', 'events.json', 'run_log.json')
CACHE = DATA.parent / '.cache'
SITE = CACHE / 'site'


def read(path):
    return json.loads(path.read_text(encoding='utf8'), parse_constant=reject)


def reject(value):
    raise ValueError('non-finite value')


def check(data, baseline, collect, label):
    """Roll back the content as a unit while preserving readable run records."""
    invalid = []
    values = {}
    for name in FILES:
        try:
            rows = read(data / name)
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise ValueError
            if name == 'items.json' and not rows and baseline[name]:
                raise ValueError
            if name == 'run_log.json' and rows[:len(baseline[name])] != baseline[name]:
                raise ValueError
            values[name] = rows
        except (OSError, ValueError):
            invalid.append(name)
            values[name] = baseline[name]
    logs = values['run_log.json']
    recent = logs[len(baseline['run_log.json']):]
    for job, result in [('collect', collect), ('label', label)]:
        if result not in ('success','partial') and not any(
                r.get('status') == 'failed' and
                not r.get('source_id', '').startswith('github:') and
                ((r.get('source_id') in ('label', 'merge')) == (job == 'label')) for r in recent):
            log_failure(logs, job, 'step failed')
    if invalid:
        for name in FILES[:2]:
            save(data / name, baseline[name])
        log_failure(logs, 'integrity', 'invalid: ' + ', '.join(invalid))
    save(data / 'run_log.json', logs)
    print('integrity=' + ('failed ' + ', '.join(invalid) if invalid else 'success'))
    return not invalid


def log_failure(logs, job, error):
    logs.append(dict(date=datetime.now(UTC).date().isoformat(), source_id=job,
                     status='failed', new_count=0, error=error))


def check_hot(data, previous):
    path = data / 'github_hot.json'
    try:
        rows = read(path)
        if (not isinstance(rows, list) or (previous and not rows)
                or any(not isinstance(x, dict) or not x.get('full_name') for x in rows)):
            raise ValueError
        return True
    except (ValueError, OSError):
        save(path, previous)
        print('::warning::Invalid GitHub data, keeping previous panel')
        return False


def status(collect, label, commit, deploy, stamp):
    def outcome(value):
        return 'failed' if value == 'failure' else value

    return dict(run_id=os.environ['GITHUB_RUN_ID'], attempt=os.environ['GITHUB_RUN_ATTEMPT'],
                last_success_at=stamp, collect=outcome(collect), label=outcome(label),
                github=os.getenv('HOT_RESULT', 'skipped'), commit=commit, deploy=deploy)


def snapshot(data):
    """Check previously committed v3 data before a publish-only run."""
    if __package__:
        from .label import validate
    else:
        from label import validate
    items = read(data / 'items.json')
    events = read(data / 'events.json')
    hot = read(data / 'github_hot.json')
    state = read(data / 'status.json')
    if not items or not events or not hot or not isinstance(read(data / 'run_log.json'), list):
        raise ValueError('missing snapshot data')
    labeled = {i['id']: i for i in items if i['status'] == 'labeled'}
    for item in labeled.values():
        if item['pending_excerpt'] or item['prompt_version'] not in ('label_v3', 'label_v4') or not item.get('labeled_by'):
            raise ValueError('invalid labeled item')
        validate([dict(item, n=1)], [dict(source_type=item['credibility'], title=item['title'],
                                              stored=True)], version=item['prompt_version'])
    ids = []
    for event in events:
        ids.extend(event['item_ids'])
        first = labeled[event['item_ids'][0]]
        if any(event['title_' + lang] != first['headline_' + lang] for lang in ('zh', 'en')):
            raise ValueError('event headline mismatch')
    if sorted(ids) != sorted(labeled):
        raise ValueError('duplicate or missing event members')
    for row in hot[:5]:
        if not row.get('labeled_by') or not row['summary_zh'] or len(row['summary_zh']) > 40 or not 1 <= len(row['summary_en'].split()) <= 25:
            raise ValueError('invalid GitHub summary')
    result = {key: state[key] for key in ('collect', 'label', 'github')}
    if any(v not in ('success', 'partial', 'failed', 'skipped') for v in result.values()):
        raise ValueError('invalid previous status')
    print(f'snapshot items={len(items)} events={len(events)} github={len(hot)} Gemini requests=0')
    return result


def stage(*, preview=False):
    site = CACHE / 'preview' if preview else SITE
    public = site / 'data'
    public.mkdir(parents=True, exist_ok=True)
    for name in ('index.html', 'dashboard.css', 'dashboard.js', 'status.html'):
        shutil.copyfile(DATA.parent / 'web' / name, site / name)
    for name in (*FILES[1:], 'github_hot.json'):
        shutil.copyfile(DATA / name, public / name)
    items = read(DATA / 'items.json')
    for item in items:
        item['pending_excerpt'] = ''
    save(public / 'items.json', items)
    if preview:
        shutil.copyfile(DATA / 'status.json', public / 'status.json')
        return
    save(public / 'status.json', status(os.environ['COLLECT'], os.environ['LABEL'],
                                       'success', 'success', utc(datetime.now(UTC))))


def verify(base, expected, fetch=urlopen, pause=time.sleep):
    if not base.startswith('https://') or not expected.get('last_success_at'):
        raise ValueError('missing Pages URL or timestamp')
    for n in range(12):
        url = (base.rstrip('/') + '/data/status.json?run=' + expected['run_id']
               + '-' + expected['attempt'] + '-' + str(n))
        try:
            with fetch(url, timeout=10) as response:
                current = json.load(response)
            if current == expected:
                print('Pages verified run_id=' + current['run_id']
                      + ' last_success_at=' + current['last_success_at'])
                return True
        except (OSError, ValueError):
            pass
        if n < 11:
            pause(10)
    print('Pages verification failed: missing or stale status.json')
    return False


def finish():
    path = DATA / 'status.json'
    previous = read(path).get('last_success_at') if path.exists() else None
    committed = os.environ['COMMIT'] == 'success'
    verified = os.environ['VERIFY'] == 'success'
    deploy = 'success' if verified else 'failed' if os.environ['INTEGRITY'] == 'success' and committed else 'skipped'
    result = status(os.environ['COLLECT'], os.environ['LABEL'],
                    'success' if committed else 'failed', deploy, previous)
    if verified:
        result = read(SITE / 'data/status.json')
    else:
        logs = read(DATA / 'run_log.json')
        if not committed:
            log_failure(logs, 'commit', 'data commit failed')
        if deploy == 'failed':
            log_failure(logs, 'deploy', 'Pages deployment or verification failed')
        save(DATA / 'run_log.json', logs)
    save(path, result)
    print(json.dumps(result))


def history(directory=DATA, env=None):
    env = os.environ if env is None else env
    if env['GITHUB_EVENT_NAME'] not in ('schedule', 'workflow_dispatch'):
        raise ValueError('unsupported trigger')
    path = directory / 'run_history.json'
    rows = read(path) if path.exists() else []
    run_id, attempt = env['GITHUB_RUN_ID'], int(env['GITHUB_RUN_ATTEMPT'])
    if any((r['run_id'], r['attempt']) == (run_id, attempt) for r in rows):
        return
    steps = {k.lower(): env.get(k) or 'skipped' for k in
             ('COLLECT', 'HOT', 'LABEL', 'INTEGRITY', 'COMMIT', 'DEPLOY', 'VERIFY', 'FINALIZE')}
    steps['github'] = steps.pop('hot')
    success = (steps['collect'] not in ('failed', 'failure') and steps['label'] not in ('failed', 'failure')
               and all(steps[k] == 'success' for k in ('integrity', 'commit', 'deploy', 'verify', 'finalize')))
    count = env.get('REQUESTS')
    rows.append(dict(run_id=run_id, attempt=attempt, trigger=env['GITHUB_EVENT_NAME'],
                     started_at=env['STARTED_AT'], finished_at=utc(datetime.now(UTC)), steps=steps,
                     gemini_requests=int(count) if count else (0 if steps['label'] == 'skipped' else None),
                     success=success))
    save(path, rows)


if __name__ == '__main__':
    match sys.argv[1]:
        case 'history':
            history()
        case 'snapshot':
            values = snapshot(DATA)
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as output:
                for key, value in values.items():
                    print(f'{key}={value}', file=output)
        case 'check':
            before = {name: json.loads(subprocess.check_output(
                ['git', 'show', 'HEAD:data/' + name])) for name in FILES}
            ok = check(DATA, before, os.environ['COLLECT'], os.environ['LABEL'])
            github = os.environ.get('HOT_RESULT', 'failed')
            if not check_hot(DATA, json.loads(subprocess.check_output(['git', 'show', 'HEAD:data/github_hot.json']))):
                github = 'failed'
            if github == 'failed':
                logs = read(DATA / 'run_log.json')
                log_failure(logs, 'github', 'GitHub module failed')
                save(DATA / 'run_log.json', logs)
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as output:
                print('integrity=' + ('success' if ok else 'failed'), file=output)
                print('github=' + github, file=output)
        case 'stage':
            stage()
        case 'preview':
            stage(preview=True)
        case 'verify':
            sys.exit(int(not verify(os.environ['PAGE_URL'], read(SITE / 'data/status.json'))))
        case 'finish':
            finish()
        case _:
            sys.exit('unknown command')
