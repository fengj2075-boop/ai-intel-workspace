"""GitHub REST only. Public repositories, daily UTC star snapshots."""
import csv
from datetime import datetime, timedelta, UTC
from http.client import HTTPException
import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

if __package__:
    from .collect import DATA, excerpt, read_array, save, unsafe
    from .probe import NoRedirect
else:
    from collect import DATA, excerpt, read_array, save, unsafe
    from probe import NoRedirect

NAME = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+')


def get(path):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'ai-intel-workspace'}
    if os.getenv('GITHUB_ACTIONS') == 'true':
        headers['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    req = Request('https://api.github.com/' + path, headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=20) as response:
            return response.status, response.headers, json.load(response)
    except HTTPError as e:
        e.close()
        return e.code, e.headers, {}


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def snapshot(path, rows, day):
    history = csv_rows(path) if path.exists() else []
    seen = {(r['date'], r['repo'].lower()): int(r['stars']) for r in history}
    # Closest to one week, preferring the more recent observation on a tie.
    prior = [(day - timedelta(days=n)).isoformat() for n in (7, 6, 8)]
    for r in rows:
        name = r['full_name']
        key = (day.isoformat(), name.lower())
        if key not in seen:
            history.append(dict(date=key[0], repo=name, stars=r['stars']))
            seen[key] = r['stars']
        old = next((seen[d, key[1]] for d in prior if (d, key[1]) in seen), None)
        r['growth_7d'] = None if old is None else r['stars'] - old
    tmp = path.with_suffix('.csv.tmp')
    with tmp.open('w', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['date', 'repo', 'stars'], lineterminator='\n')
        writer.writeheader()
        writer.writerows(history)
    tmp.replace(path)


def rank(rows):
    rows.sort(key=lambda r: (r['growth_7d'] is not None, r['growth_7d'] or 0,
                             r['stars'], r['updated_at']), reverse=True)
    for i, r in enumerate(rows, 1):
        r['rank'] = i


def run(directory=DATA, fetch=get, now=None):
    day = (now or datetime.now(UTC)).date()
    logs = read_array(directory / 'run_log.json')
    blocked, repos = set(), {}
    errors = 0

    def record(sid, count, reason='', quota=''):
        nonlocal errors
        errors += bool(reason)
        detail = ' '.join(filter(None, [reason, quota]))
        logs.append(dict(date=day.isoformat(), source_id='github:' + sid,
                         status='failed' if reason else 'success', new_count=count, error=detail))
        print(f'github {sid} count={count} {detail}')

    def request(path, sid, bucket='core'):
        if bucket in blocked:
            record(sid, 0, 'skipped: rate limit')
            return None
        try:
            code, headers, body = fetch(path)
        except (OSError, HTTPException, ValueError, KeyError):
            record(sid, 0, 'GitHub request failed')
            return None
        def number(key):
            value = str(headers.get(key, ''))
            return value if value.isdecimal() else 'unknown'
        left = number('X-RateLimit-Remaining')
        note = f'{bucket}_remaining={left}'
        if code in (403, 429) or left == '0':
            blocked.add(bucket)
        if code in (403, 429):
            note += ' reset=' + number('X-RateLimit-Reset') + ' retry_after=' + number('Retry-After')
        if code == 404 and path.endswith('/releases/latest'):
            return {}
        if code != 200 or not isinstance(body, dict):
            record(sid, 0, f'HTTP {code}', note)
            return None
        if bucket == 'search':
            if not isinstance(body.get('items'), list):
                record(sid, 0, 'invalid search', note)
                return None
            record(sid, len(body['items']), 'incomplete' if body.get('incomplete_results') else '', note)
        elif not path.endswith('/releases/latest'):
            record(sid, 1, quota=note)
        return body

    def add(raw, tag):
        try:
            name = raw['full_name']
            if not NAME.fullmatch(name) or raw.get('private') is not False:
                return
            row = dict(full_name=name, description=excerpt(raw.get('description') or ''),
                       stars=int(raw['stargazers_count']), forks=int(raw['forks_count']),
                       created_at=raw['created_at'], updated_at=raw['updated_at'],
                       tags=[], latest_release=None)
            for key in ['created_at', 'updated_at']:
                datetime.fromisoformat(row[key])
            if unsafe('repo', json.dumps(row).encode()):
                raise ValueError
            tags = repos.setdefault(name.lower(), row)['tags']
            if tag and tag not in tags:
                tags.append(tag)
        except (KeyError, ValueError, TypeError):
            record('repo', 0, 'invalid public metadata')

    for entry in csv_rows(directory / 'repos.csv'):
        name = entry['repo'].strip()
        if not NAME.fullmatch(name):
            record('repo', 0, 'invalid repository name')
            continue
        raw = request('repos/' + name, name)
        if raw:
            add(raw, entry['tag'].strip())

    cutoff = (day - timedelta(days=30)).isoformat()
    for i, entry in enumerate(csv_rows(directory / 'github_queries.csv'), 1):
        term = entry['query'].strip()
        if not term:
            continue
        params = urlencode(dict(q=f'{term} is:public archived:false pushed:>={cutoff}',
                                sort='stars', order='desc', per_page=5))
        found = request('search/repositories?' + params, f'search-{i}', 'search')
        for raw in found['items'] if found else []:
            add(raw, term)

    rows = list(repos.values())
    for row in rows:
        name = row['full_name']
        release = request(f'repos/{name}/releases/latest', 'release-' + name)
        if release:
            row['latest_release'] = excerpt(str(release.get('tag_name') or '')) or None
    if rows:
        snapshot(directory / 'stars_history.csv', rows, day)
        rank(rows)
        previous = {x['full_name']: x for x in read_array(directory / 'github_hot.json')[:5]}
        for row in rows[:5]:
            old = previous.get(row['full_name'], {})
            if old.get('description') == row['description']:
                for k in ('summary_zh', 'summary_en', 'labeled_by', 'prompt_version', 'status', 'last_error'):
                    row[k] = old.get(k, '')
        save(directory / 'github_hot.json', rows)
    else:
        record('hot', 0, 'no public results; previous snapshot retained')
    save(directory / 'run_log.json', logs)
    state = 'failed' if not rows else 'partial' if errors else 'success'
    print(f'github={state} repos={len(rows)} errors={errors}')
    if errors:
        print('::warning::GitHub REST results incomplete; see run_log.json')
    return state


if __name__ == '__main__':
    state = run()
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as out:
            print('result=' + state, file=out)
