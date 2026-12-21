"""Phase 0 only. No ingestion. Save allowlisted response fields only."""
import csv
import datetime as dt
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / 'tests' / 'fixtures'
MODEL = 'gemini-3.1-flash-lite'
GITHUB = 'https://api.github.com/repos/openai/openai-python'
GOOGLE = 'https://generativelanguage.googleapis.com/v1beta/models/' + MODEL + ':generateContent'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def select(data, names):
    return {k: data[k] for k in names.split() if k in data}


def feed(body):
    root = ET.fromstring(body)
    atom = '{http://www.w3.org/2005/Atom}'
    if root.tag == atom + 'feed':
        entries = root.findall(atom + 'entry')
        info = {'format': 'Atom', 'channel': root.findtext(atom + 'title'),
                'channelId': root.findtext('{http://www.youtube.com/xml/schemas/2015}channelId')}
        sample = 'videoId channelId published updated'.split()
    elif root.tag == 'rss' and root.find('channel') is not None:
        entries = root.findall('channel/item')
        info = {'format': 'RSS'}
        sample = ['pubDate']
    else:
        raise ValueError('unexpected feed')
    info['entries'] = len(entries)
    info['fields'] = sorted({child.tag.split('}')[-1] for entry in entries for child in entry})
    if entries:
        info['sample'] = {}
        for child in entries[0]:
            field = child.tag.split('}')[-1]
            if field in sample:
                info['sample'][field] = child.text
            if field == 'link':
                link = child.get('href') or child.text or ''
                if re.fullmatch(r'https://(?:(?:openai\.com|deepmind\.google)/[\w./%-]+|www\.youtube\.com/watch\?v=[\w-]+)', link):
                    info['sample']['link'] = link.split('#')[0]
    return info


def decode(kind, body):
    if kind == 'page':
        return {'html': b'<html' in body.lower()}
    if kind == 'feed':
        return feed(body)
    doc = json.loads(body)
    if kind == 'repo':
        return select(doc, 'full_name stargazers_count forks_count updated_at')
    if kind == 'release':
        return select(doc, 'tag_name published_at html_url')
    if kind == 'gemini':
        result = select(doc, 'modelVersion')
        result['usageMetadata'] = select(doc.get('usageMetadata', {}),
                                         'promptTokenCount candidatesTokenCount totalTokenCount thoughtsTokenCount')
        candidate = (doc.get('candidates') or [{}])[0]
        result['finishReason'] = candidate.get('finishReason')
        result['ok_text'] = any(p.get('text', '').strip() == 'OK'
                                for p in candidate.get('content', {}).get('parts', []))
        return result
    raise ValueError('unknown kind')


def check(url, kind):
    out = {'url': url, 'utc': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
    headers = {'User-Agent': 'ai-intel-workspace/0.1'}
    payload = None
    if kind == 'gemini':
        out['model'] = MODEL
        key = os.environ.get('GEMINI_API_KEY', '').strip()
        if not key:
            return dict(out, error='missing GEMINI_API_KEY', result='SKIP')
        if url != GOOGLE:
            raise ValueError('unexpected destination')
        headers['x-goog-api-key'] = key
        payload = json.dumps({'contents': [{'parts': [{'text': 'Reply only OK'}]}],
                              'generationConfig': {'maxOutputTokens': 16}}).encode()
    opener = build_opener(NoRedirect) if payload else build_opener()
    out['result'] = 'FAIL'
    try:
        try:
            response = opener.open(Request(url, data=payload, headers=headers), timeout=25)
        except HTTPError as error:
            response = error
        with response as r:
            out['http'] = r.code
            out['type'] = r.headers.get_content_type()
            if kind in ('repo', 'release', 'gemini'):
                out['quota'] = {k.lower(): v for k, v in r.headers.items()
                                if k.lower() in ('x-ratelimit-remaining', 'x-ratelimit-limit',
                                                 'x-ratelimit-reset', 'retry-after') and v.isdigit()}
            if r.code != 200:
                if kind == 'gemini':
                    err = json.loads(r.read(65536)).get('error', {})
                    out['error'] = err.get('status', 'HTTP error')
                    out['reasons'] = [x['reason'] for x in err.get('details', []) if 'reason' in x]
                    if 'location' in err.get('message','').lower():
                        out['location_restriction'] = True
                elif out.get('quota', {}).get('x-ratelimit-remaining') == '0':
                    out['error'] = 'rate limit exhausted'
                else:
                    out['error'] = 'HTTP error'
                return out
            body = r.read(262144 if kind == 'page' else 32*1024*1024)
            if kind == 'feed':
                out['bytes'] = len(body)
                out['encoding'] = r.headers.get('Content-Encoding', 'identity')
                out['complete_rss'] = body.rstrip().endswith(b'</rss>')
                out['item_tags'] = body.count(b'<item>')
            out.update(decode(kind, body))
            if valid(kind, out):
                out['result'] = 'PASS'
            else:
                out['error'] = 'missing expected response fields'
    except ET.ParseError as exc:
        out['error'] = str(exc)
    except Exception as exc:
        cause = exc.reason if isinstance(exc, URLError) else exc
        out['error'] = type(cause).__name__
        reason = getattr(cause, 'reason', None)
        if isinstance(reason, str) and re.fullmatch('[A-Z_]+', reason):
            out['reason'] = reason
    return out


def valid(kind, out):
    if kind == 'page':
        return out.get('html')
    if kind == 'feed':
        return out.get('entries') and {'title', 'link'} <= set(out['fields'])
    if kind == 'gemini':
        return out.get('ok_text')
    required = {'repo': ['full_name', 'stargazers_count', 'forks_count', 'updated_at'],
                'release': ['tag_name', 'html_url', 'published_at']}
    return all(out.get(k) is not None for k in required[kind]) and 'x-ratelimit-remaining' in out['quota']


def jobs():
    with (ROOT / 'data' / 'sources.csv').open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            yield row['id'], row['url'], 'page'
            if row['feed_url']:
                yield row['id'] + '-feed', row['feed_url'], 'feed'
    yield 'deepmind', 'https://deepmind.google/blog/rss.xml', 'feed'
    yield 'github', GITHUB, 'repo'
    yield 'release', GITHUB + '/releases/latest', 'release'
    yield 'gemini', GOOGLE, 'gemini'


def main(args):
    tasks = list(jobs())
    if not args or set(args) - {task[0] for task in tasks}:
        raise SystemExit('Specify probe names: ' + ' '.join(t[0] for t in tasks))
    failed = False
    for name, url, kind in tasks:
        if name not in args:
            continue
        result = check(url, kind)
        failed |= result['result'] != 'PASS'
        line = json.dumps(result, ensure_ascii=True)
        if os.environ.get('GEMINI_API_KEY') and os.environ['GEMINI_API_KEY'] in line:
            raise SystemExit('blocked sensitive response')
        print(name, line, flush=True)
        if result['result'] != 'SKIP':
            (FIX / (name + '.json')).write_text(line + '\n', encoding='utf-8')
    return int(failed)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
