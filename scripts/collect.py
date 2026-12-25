"""Stage 1: fetch public RSS / Atom, deduplicate and append pending items."""
import csv
import datetime as dt
from email.utils import parsedate_to_datetime
import gzip
import hashlib
from html.parser import HTMLParser
from http.client import HTTPException
import io
import json
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

if __package__:
    from .check_secrets import unsafe
else:
    from check_secrets import unsafe

DATA = Path(__file__).resolve().parents[1] / 'data'
ATOM = '{http://www.w3.org/2005/Atom}'
MEDIA = '{http://search.yahoo.com/mrss/}'
YT = '{http://www.youtube.com/xml/schemas/2015}'
BLOGS = {'openai.com', 'deepmind.google', 'huggingface.co', 'research.google',
         'developer.nvidia.com'}
YOUTUBE = 'www.youtube.com'
MAX_BYTES = 32 * 1024 * 1024
WINDOW = dt.timedelta(days=7)
PER_SOURCE = 10
TRACKING = {'fbclid', 'gclid', 'dclid', 'msclkid', 'mc_cid', 'mc_eid', 'si'}
SENSITIVE = {'token', 'key', 'signature', 'access_token', 'api_key', 'password', 'auth'}


class InvalidFeed(ValueError):
    """Only use fixed, non-sensitive error messages."""


def channel_id(value):
    value = value.strip()
    if re.fullmatch(r'[A-Za-z0-9_-]{22}', value):
        return 'UC' + value
    if re.fullmatch(r'UC[A-Za-z0-9_-]{22}', value):
        return value
    raise InvalidFeed('invalid YouTube channel ID')


def verify_channel(node, source):
    value = node.findtext(YT + 'channelId')
    if value is not None and channel_id(value) != source['feed_url'].split('=')[-1]:
        raise InvalidFeed('unexpected channel')


def utc(value):
    if value.tzinfo is None:
        raise ValueError('missing timezone')
    return value.astimezone(dt.UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')


def published(value):
    try:
        stamp = dt.datetime.fromisoformat(value.strip())
    except ValueError:
        stamp = parsedate_to_datetime(value.strip())
    return utc(stamp)


def normalize(link):
    url = urlsplit(link.strip())
    if url.scheme not in ('http', 'https') or not url.hostname or url.username is not None:
        raise ValueError('invalid URL')
    if url.port not in (None, 443 if url.scheme == 'https' else 80):
        raise ValueError('nonstandard port')
    pairs = []
    for name, value in parse_qsl(url.query, keep_blank_values=True):
        lower = name.lower()
        if lower in SENSITIVE or lower.startswith('x-amz-'):
            raise ValueError('nonpublic URL')
        if not lower.startswith('utm_') and lower not in TRACKING:
            pairs.append((name, value))
    return urlunsplit((url.scheme, url.hostname, url.path or '/', urlencode(sorted(pairs)), ''))


def validate_feed(source):
    url = urlsplit(source['feed_url'])
    if url.scheme != 'https' or url.fragment or unsafe('url', source['feed_url'].encode()):
        raise InvalidFeed('invalid feed URL')
    if source['kind'] == 'youtube':
        if (url.netloc != YOUTUBE or url.path != '/feeds/videos.xml'
                or not re.fullmatch(r'channel_id=UC[A-Za-z0-9_-]{22}', url.query)):
            raise InvalidFeed('invalid YouTube feed')
    elif url.netloc not in BLOGS or url.query:
        raise InvalidFeed('unapproved blog feed')
    return url.netloc


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    request = Request(url, headers={'User-Agent': 'ai-intel-workspace/1.0',
                                    'Accept-Encoding': 'gzip, identity'})
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise InvalidFeed('oversized feed')
        if body.startswith(b'\x1f\x8b'):
            with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
                body = stream.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES or b'<!DOCTYPE' in body.upper():
            raise InvalidFeed('unsafe or oversized XML')
        return body


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden = True

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def excerpt(text):
    parser = PlainText()
    parser.feed(text)
    parser.close()
    clean = ' '.join(parser.parts)
    clean = re.sub(r'(?i)(?:https?[:;]//|www\.)\S+|[\w.+-]+@[\w.-]+', ' ', clean)
    if unsafe('excerpt', clean.encode()):
        return ''
    return ' '.join(clean.split())[:300]


def read_entry(node, atom, source, host):
    if atom:
        link = next((el.get('href', '') for el in node.findall(ATOM + 'link')
                     if el.get('rel', 'alternate') == 'alternate'), '')
        title = node.findtext(ATOM + 'title') or ''
        stamp = node.findtext(ATOM + 'published') or ''
        desc = node.findtext(MEDIA + 'group/' + MEDIA + 'description') or node.findtext(ATOM + 'summary')
    else:
        link = node.findtext('link') or ''
        title = node.findtext('title') or ''
        stamp = node.findtext('pubDate') or ''
        desc = node.findtext('description')
    url = normalize(link)
    title = ' '.join(title.split())
    if (urlsplit(url).hostname != host or not title or unsafe('item', (url + '\n' + title).encode())):
        raise ValueError('invalid public item')
    if source['kind'] == 'youtube':
        verify_channel(node, source)
    snippet = excerpt(desc or '')
    return dict(id=hashlib.sha256(url.encode()).hexdigest(), source_id=source['id'],
                url=url, title=title, published_at=published(stamp), fetched_at=utc(dt.datetime.now(dt.UTC)),
                headline_zh='', headline_en='', summary_zh='', summary_en='', info_type='', relevance=None, credibility=None,
                collect_method='auto', status='pending', prompt_version='', labeled_by='',
                summary_basis='description' if snippet else 'title', pending_excerpt=snippet,
                retry_count=0, last_error='', labeled_at=None)


def parse_feed(body, source):
    host = validate_feed(source)
    root = ET.fromstring(body)
    if source['kind'] == 'youtube':
        verify_channel(root, source)
    atom = root.tag == ATOM + 'feed'
    if atom:
        nodes = root.findall(ATOM + 'entry')
    elif root.tag == 'rss' and root.find('channel') is not None:
        nodes = root.findall('channel/item')
    else:
        raise InvalidFeed('unexpected feed format')
    items = []
    for node in nodes:
        try:
            items.append(read_entry(node, atom, source, host))
        except InvalidFeed:
            raise
        except (ValueError, OverflowError, TypeError):
            continue
    if nodes and not items:
        raise InvalidFeed('no valid entries')
    return items, len(nodes) - len(items)


def load_source(source, download):
    validate_feed(source)
    for attempt in range(3):
        try:
            return parse_feed(download(source['feed_url']), source)
        except HTTPError as exc:
            exc.close()
            if exc.code not in (408, 500, 502, 503, 504) or exc.headers.get('Retry-After') or attempt == 2:
                raise
        except (OSError, HTTPException, ET.ParseError, EOFError):
            if attempt == 2:
                raise
        time.sleep((5, 20)[attempt])


def reason(exc):
    if isinstance(exc, HTTPError):
        return f'HTTP {exc.code}'
    if isinstance(exc, InvalidFeed):
        return str(exc)
    return type(exc).__name__


def read_array(path):
    if not path.exists():
        return []
    rows = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(rows, list):
        raise ValueError('expected JSON array')
    return rows


def save(path, rows):
    temp = path.with_suffix('.json.tmp')
    temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n',
                    encoding='utf-8', newline='\n')
    temp.replace(path)


def recent(batch, now):
    # Select a stable window BEFORE checking stored URLs. Otherwise each rerun
    # would backfill the next ten entries of an unchanged feed.
    cutoff = now - WINDOW
    picked = {}
    for row in sorted(batch, key=lambda r: r['published_at'], reverse=True):
        if cutoff <= dt.datetime.fromisoformat(row['published_at']) <= now:
            picked.setdefault(row['url'], row)
            if len(picked) == PER_SOURCE:
                break
    return picked.values()


def collection_status(total, failures):
    if not total or failures == total:
        return 'failed'
    return 'partial' if failures else 'success'


def collect(directory=DATA, download=fetch, *, now=None, report=False):
    now = (now or dt.datetime.now(dt.UTC)).astimezone(dt.UTC).replace(microsecond=0)
    day = now.date().isoformat()
    items = read_array(directory / 'items.json')
    # A successful label must never retain source text on a subsequent save.
    for item in items:
        if item['status'] == 'labeled':
            item['pending_excerpt'] = ''
    logs = read_array(directory / 'run_log.json')
    seen = {normalize(row['url']) for row in items}
    with (directory / 'sources.csv').open(encoding='utf-8-sig', newline='') as stream:
        sources = [r for r in csv.DictReader(stream)
                   if r['enabled'].strip().lower() == 'true' and r['kind'] in ('youtube', 'blog')]
    initial = len(items)
    failures = 0
    seen_youtube = False
    for src in sources:
        if src['kind'] == 'youtube':
            if seen_youtube:
                time.sleep(2.5)
            seen_youtube = True
        sid = src['id']
        record = dict(date=day, source_id=sid, status='success', new_count=0, error='')
        skipped = 0
        try:
            batch, skipped = load_source(src, download)
            for item in recent(batch, now):
                if item['url'] not in seen:
                    seen.add(item['url'])
                    items.append(item)
                    record['new_count'] += 1
        except Exception as exc:
            failures += 1
            record.update(status='failed', error=reason(exc))
        logs.append(record)
        print(f"{sid} {record['status']} new={record['new_count']} skipped={skipped}"
              + (f" error={record['error']}" if record['error'] else ''), flush=True)
    save(directory / 'items.json', items)
    save(directory / 'run_log.json', logs)
    print(f'sources={len(sources)} failed={failures} new={len(items)-initial} total={len(items)}')
    if report:
        state = collection_status(len(sources), failures)
        if state == 'partial':
            print(f'::warning::{failures}/{len(sources)} feeds failed, keeping collected items')
        if os.getenv('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as out:
                print('result=' + state, file=out)
        return int(state == 'failed')
    return failures


if __name__ == '__main__':
    raise SystemExit(collect(report=True))
