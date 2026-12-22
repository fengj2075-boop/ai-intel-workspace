"""Offline tests: rebuild minimal XML from captured metadata, using invented prose."""
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from scripts import collect as c

FIX = Path(__file__).parent / 'fixtures'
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
    <updated>2026-12-18T19:30:00+08:00</updated><content>not a summary</content>
    </entry></feed>"""
    (row,), _ = c.parse_feed(xml, SOURCES['blog-openai'])
    assert row['summary_basis'] == 'title' and row['pending_excerpt'] == ''
    assert row['published_at'] == '2026-12-18T11:30:00Z'
    assert row['url'] == saved('blog-openai-feed')['link']


def test_dedup_and_filter(tmp_path):
    blog = SOURCES['blog-openai']
    sources(tmp_path, blog, dict(blog, id='duplicate'), dict(blog, enabled='false'),
            dict(SOURCES['repo-openai'], enabled='true'))
    assert c.collect(tmp_path, lambda url: rss()) == 0
    file = tmp_path / 'items.json'
    before = file.read_bytes()
    assert c.collect(tmp_path, lambda url: rss().replace(b'?utm_source=test#news', b'')) == 0
    assert file.read_bytes() == before
    assert len(c.read_array(file)) == 1
    assert [r['new_count'] for r in c.read_array(tmp_path / 'run_log.json')] == [1, 0, 0, 0]


def test_broken_feed(tmp_path):
    sources(tmp_path, dict(SOURCES['yt-openai'], feed_url='broken'), SOURCES['blog-openai'])
    assert c.collect(tmp_path, lambda url: rss()) == 1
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

    assert c.collect(tmp_path, get) == 1
    assert delays == [1, 2]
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
    c.collect(tmp_path, lambda url: rss())
    path = tmp_path / 'items.json'
    rows = c.read_array(path)
    rows[0].update(status='labeled', summary_zh='测试')
    c.save(path, rows)
    c.collect(tmp_path, lambda url: rss())
    rows[0]['pending_excerpt'] = ''
    assert c.read_array(path) == rows
