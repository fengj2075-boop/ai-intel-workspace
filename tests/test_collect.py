"""Offline tests: rebuild minimal XML from captured metadata, using invented prose."""
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from scripts import collect as c

FIX = Path(__file__).parent / 'fixtures'
NOW = dt.datetime(2026, 12, 22, tzinfo=dt.UTC)
with (c.DATA / 'sources.csv').open(encoding='utf-8', newline='') as stream:
    SOURCES = {r['id']: r for r in csv.DictReader(stream)}


def saved(name):
    return json.loads((FIX / (name + '.json')).read_text(encoding='utf-8'))['sample']


def rss():
    meta = saved('blog-openai-feed')
    return f"""<rss><channel><item>
    <title>Example</title><link>{meta['link']}?utm_source=test#news</link>
    <pubDate>{meta['pubDate']}</pubDate>
    <description><![CDATA[<p>Sample &amp; test</p><script>hidden</script>]]></description>
    </item></channel></rss>""".encode()


def youtube():
    meta = saved('yt-openai-feed')
    return f"""<feed xmlns="{c.ATOM[1:-1]}" xmlns:yt="{c.YT[1:-1]}" xmlns:media="{c.MEDIA[1:-1]}">
    <entry><title>Example</title><yt:channelId>{meta['channelId']}</yt:channelId>
    <published>{meta['published']}</published><link rel="alternate" href="{meta['link']}"/>
    <media:group><media:description>{'样' * 310}</media:description></media:group>
    </entry></feed>""".encode()


def sources(tmp_path, *rows):
    with (tmp_path / 'sources.csv').open('w', encoding='utf8', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def test_rss_metadata():
    (row,), skipped = c.parse_feed(rss(), SOURCES['blog-openai'])
    assert skipped == 0
    assert row['url'] == saved('blog-openai-feed')['link']
    assert row['id'] == hashlib.sha256(row['url'].encode()).hexdigest()
    assert row['published_at'] == '2026-12-18T11:30:00Z'
    assert row['pending_excerpt'] == 'Sample & test'
    assert row['summary_basis'] == 'description'
    assert row['status'] == 'pending' and row['retry_count'] == 0
    assert row['fetched_at'].endswith('Z')


def test_youtube_atom():
    (row,), _ = c.parse_feed(youtube(), SOURCES['yt-openai'])
    assert row['pending_excerpt'] == '样' * 300
    assert row['url'] == saved('yt-openai-feed')['link']
    assert row['published_at'] == '2026-12-20T19:55:19Z'
    with pytest.raises(c.InvalidFeed):
        c.parse_feed(youtube(), SOURCES['yt-deepmind'])


def test_atom_no_description():
    xml = f"""<feed xmlns="{c.ATOM[1:-1]}"><entry>
    <title>Example</title><link rel="self" href="https://openai.com/news/"/>
    <link href="{saved('blog-openai-feed')['link']}"/>
    <published>2026-12-18T19:30:00+08:00</published><content>not a summary</content>
    </entry></feed>"""
    (row,), _ = c.parse_feed(xml, SOURCES['blog-openai'])
    assert row['summary_basis'] == 'title' and row['pending_excerpt'] == ''
    assert row['published_at'] == '2026-12-18T11:30:00Z'
    assert row['url'] == saved('blog-openai-feed')['link']


def test_dedup_and_filter(tmp_path):
    blog = SOURCES['blog-openai']
    sources(tmp_path, blog, dict(blog, id='duplicate'), dict(blog, enabled='false'),
            dict(SOURCES['repo-openai'], enabled='true'))
    assert c.collect(tmp_path, lambda url: rss(), now=NOW) == 0
    file = tmp_path / 'items.json'
    before = file.read_bytes()
    assert c.collect(tmp_path, lambda url: rss().replace(b'?utm_source=test#news', b''), now=NOW) == 0
    assert file.read_bytes() == before
    assert len(c.read_array(file)) == 1
    assert [r['new_count'] for r in c.read_array(tmp_path / 'run_log.json')] == [1, 0, 0, 0]


def test_broken_feed(tmp_path):
    sources(tmp_path, dict(SOURCES['yt-openai'], feed_url='broken'), SOURCES['blog-openai'])
    assert c.collect(tmp_path, lambda url: rss(), now=NOW) == 1
    logs = c.read_array(tmp_path / 'run_log.json')
    print(json.dumps(logs, ensure_ascii=False))
    assert logs[0]['status'] == 'failed' and logs[0]['error'] == 'invalid feed URL'
    assert logs[1]['status'] == 'success' and logs[1]['new_count'] == 1
    assert c.read_array(tmp_path / 'items.json')[0]['source_id'] == 'blog-openai'


def test_timeout_isolation(tmp_path, monkeypatch):
    sources(tmp_path, SOURCES['yt-openai'], SOURCES['blog-openai'])
    delays = []
    monkeypatch.setattr(c.time, 'sleep', delays.append)

    def get(url):
        if 'youtube' in url:
            raise TimeoutError('must not leak')
        return rss()

    assert c.collect(tmp_path, get, now=NOW) == 1
    assert delays == [5, 20]
    bad, good = c.read_array(tmp_path / 'run_log.json')
    assert bad['error'] == 'TimeoutError' and bad['new_count'] == 0
    assert good['new_count'] == 1


def test_no_retry_rate_limit(tmp_path):
    sources(tmp_path, SOURCES['blog-openai'])
    calls = []

    def reject(url):
        calls.append(url)
        raise HTTPError(url, 429, 'ignored', {}, None)

    assert c.collect(tmp_path, reject) == 1
    assert len(calls) == 1
    assert c.read_array(tmp_path / 'run_log.json')[0]['error'] == 'HTTP 429'


def test_gzip_and_http_options(monkeypatch):
    class FakeOpener:
        def open(self, req, timeout):
            assert timeout == 20 and req.get_header('User-agent')
            assert not req.has_header('Cookie') and not req.has_header('Authorization')
            return io.BytesIO(gzip.compress(rss()))

    monkeypatch.setattr(c, 'build_opener', lambda handler: FakeOpener())
    assert c.fetch(SOURCES['blog-openai']['feed_url']) == rss()


def test_link_and_privacy():
    assert c.normalize('HTTPS://OPENAI.COM:443/?z=2&UTM_medium=email&a=1#x') == 'https://openai.com/?a=1&z=2'
    assert c.excerpt('sample person@example.com https://example.com/abc') == 'sample'
    with pytest.raises(ValueError):
        c.normalize('https://openai.com/?' + 'token=example')
    with pytest.raises(c.InvalidFeed):
        c.parse_feed(rss().replace(b'openai.com', b'other.example'), SOURCES['blog-openai'])


def test_slug_boundaries():
    for word in ('task', 'risk', 'musk', 'nask'):
        assert not c.unsafe('article', ('/' + word + '-a-long-public-article-title').encode())
    for prefix in (b'', b'/', b'=', b' ', b'-'):
        assert c.unsafe('article', prefix + b'sk-' + b'A' * 32)


def test_clear_excerpt_without_relabeling(tmp_path):
    sources(tmp_path, SOURCES['blog-openai'])
    c.collect(tmp_path, lambda url: rss(), now=NOW)
    path = tmp_path / 'items.json'
    rows = c.read_array(path)
    rows[0].update(status='labeled', summary_zh='测试')
    c.save(path, rows)
    c.collect(tmp_path, lambda url: rss(), now=NOW)
    rows[0]['pending_excerpt'] = ''
    assert c.read_array(path) == rows


def synthetic_feed(hours):
    nodes = []
    for age in hours:
        stamp = NOW - dt.timedelta(hours=age)
        nodes.append(f'<item><title>Example {age}</title><link>https://openai.com/news/{age}</link>'
                     f'<pubDate>{stamp.isoformat()}</pubDate></item>')
    return ('<rss><channel>' + ''.join(nodes) + '</channel></rss>').encode()


def test_first_run_30_items_20_expired(tmp_path):
    sources(tmp_path, SOURCES['blog-openai'])
    ages = [*range(169, 189), 168, *range(8, -1, -1)]
    assert len(ages) == 30 and sum(h > 168 for h in ages) == 20
    assert c.collect(tmp_path, lambda _: synthetic_feed(ages), now=NOW) == 0
    rows = c.read_array(tmp_path / 'items.json')
    assert [r['title'] for r in rows] == [f'Example {h}' for h in [*range(9), 168]]


def test_sparse_feed_rejects_expired_future_and_unknown_dates(tmp_path):
    sources(tmp_path, SOURCES['blog-openai'])
    body = synthetic_feed([169, 168, 0, -1])
    assert c.collect(tmp_path, lambda _: body, now=NOW) == 0
    assert [r['title'] for r in c.read_array(tmp_path / 'items.json')] == ['Example 0', 'Example 168']
    with pytest.raises(c.InvalidFeed):
        c.parse_feed(youtube().replace(b'published', b'updated'), SOURCES['yt-openai'])


def test_cap_repeat_and_next_day(tmp_path):
    sources(tmp_path, SOURCES['blog-openai'])
    feed = synthetic_feed([*range(14, -1, -1), 1, -1, 169])
    for day in (0, 0, 1):
        assert c.collect(tmp_path, lambda _: feed, now=NOW + dt.timedelta(days=day)) == 0
    assert [row['new_count'] for row in c.read_array(tmp_path / 'run_log.json')] == [10, 0, 1]
    items = c.read_array(tmp_path / 'items.json')
    assert [x['title'] for x in items] == [f'Example {h}' for h in [*range(10), -1]]


@pytest.mark.parametrize('prefix,length', [(b'sk-', 32), (b'AIza', 35), (b'ghp_', 36)])
def test_fake_key_prefixes(prefix, length):
    for start in (b'', b'=', b'"', b' '):
        assert c.unsafe('fixture.txt', start + prefix + b'X' * length)


@pytest.mark.parametrize('word', ['task', 'risk', 'mask', 'musk', 'nask'])
def test_no_key_in_article_slug(word):
    assert not c.unsafe('fixture.txt', f'https://openai.com/{word}-example-long-public-article-name'.encode())


def test_channel_id_normalized_before_storage(tmp_path):
    meta = json.loads((FIX / 'yt-openai-feed.json').read_text(encoding='utf8'))
    short = meta['channelId']
    full = meta['sample']['channelId']
    assert c.channel_id(short) == c.channel_id(full) == full
    assert c.channel_id('UC' + 'x' * 20) == 'UCUC' + 'x' * 20
    feed = youtube().decode().replace(full, short)
    feed = feed.replace('<entry>', f'<yt:channelId>{short}</yt:channelId><entry>')
    sources(tmp_path, SOURCES['yt-openai'])
    assert c.collect(tmp_path, lambda _: feed.encode(), now=NOW) == 0
    assert c.read_array(tmp_path / 'items.json')[0]['source_id'] == 'yt-openai'
    with pytest.raises(c.InvalidFeed):
        c.parse_feed(feed.replace(short, 'x' * 22, 1).encode(), SOURCES['yt-openai'])


@pytest.mark.parametrize('recover', [False, True])
def test_xml_retries_and_isolation(tmp_path, monkeypatch, recover):
    sources(tmp_path, SOURCES['yt-openai'], SOURCES['blog-openai'])
    delays, calls = [], []
    monkeypatch.setattr(c.time, 'sleep', delays.append)

    def get(url):
        if 'youtube' not in url:
            return rss()
        calls.append(url)
        return youtube() if recover and len(calls) == 3 else b'<feed>'

    assert c.collect(tmp_path, get, now=NOW) == int(not recover)
    assert len(calls) == 3 and delays == [5, 20]
    first, second = c.read_array(tmp_path / 'run_log.json')
    assert first['error'] == ('' if recover else 'ParseError')
    assert first['status'] == ('success' if recover else 'failed')
    assert second['status'] == 'success' and second['new_count'] == 1


def test_youtube_spacing_backoff_and_partial(tmp_path, monkeypatch, capsys):
    sources(tmp_path, SOURCES['yt-openai'], SOURCES['yt-deepmind'])
    delays, calls = [], []
    monkeypatch.setattr(c.time, 'sleep', delays.append)
    monkeypatch.setenv('GITHUB_OUTPUT', str(tmp_path / 'out'))
    def get(url):
        calls.append(url)
        if url == SOURCES['yt-openai']['feed_url']:
            return youtube()
        raise HTTPError(url, 503, 'busy', {}, None)
    assert c.collect(tmp_path, get, now=NOW, report=True) == 0
    assert len(calls) == 4 and delays == [2.5, 5, 20]
    assert '::warning::' in capsys.readouterr().out
    assert (tmp_path / 'out').read_text().strip() == 'result=partial'
    sources(tmp_path, SOURCES['yt-deepmind'])
    assert c.collect(tmp_path, get, now=NOW, report=True) == 1
