"""One shared, non-redirecting Gemini client per run."""
import json
import os
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request, build_opener

if __package__:
    from .probe import GOOGLE, NoRedirect
    from .check_secrets import unsafe
else:
    from probe import GOOGLE, NoRedirect
    from check_secrets import unsafe


class Failure(Exception):
    """Only fixed, public diagnostics may be recorded."""


def schema(fields):
    return {'type': 'ARRAY', 'items': {
        'type': 'OBJECT', 'properties': fields, 'required': list(fields)}}


def valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and '://' not in value


class Gemini:
    def __init__(self):
        self.opener = build_opener(NoRedirect())
        self.calls = {'label': 0, 'merge': 0}
        self.stopped = False

    def available(self, job):
        return not self.stopped and self.calls[job] < {'label': 2, 'merge': 1}[job]

    def once(self, job, prompt, rows, fields):
        key = os.environ.get('GEMINI_API_KEY', '').strip()
        if not key:
            self.stopped = True
            raise Failure('缺少 GEMINI_API_KEY')
        body = {
            'contents': [{'parts': [{'text': prompt + '\n' + json.dumps(rows, ensure_ascii=False)}]}],
            'generationConfig': {'responseMimeType': 'application/json',
                                 'responseSchema': schema(fields)},
        }
        request = Request(GOOGLE, data=json.dumps(body, ensure_ascii=False).encode(),
                          headers={'Content-Type': 'application/json', 'x-goog-api-key': key},
                          method='POST')
        self.calls[job] += 1
        try:
            with self.opener.open(request, timeout=120) as response:
                content = response.read()
        except HTTPError as exc:
            self.stopped = exc.code in (401, 403, 429)
            raise Failure(f'HTTP {exc.code}') from None
        except (OSError, HTTPException, ValueError):
            raise Failure('网络或连接错误') from None

        candidate = json.loads(content)['candidates'][0]
        if candidate.get('finishReason', 'STOP') != 'STOP':
            raise ValueError
        result = json.loads(''.join(p['text'] for p in candidate['content']['parts']
                                    if not p.get('thought')))
        decoded = json.dumps(result, ensure_ascii=False)
        if key in decoded or unsafe('response', decoded.encode()) or not isinstance(result, list):
            raise ValueError
        if any(not isinstance(r, dict) or r.keys() != fields.keys() for r in result):
            raise ValueError
        return result

    def generate(self, job, prompt, rows, fields, validate):
        while self.available(job):
            try:
                return validate(self.once(job, prompt, rows, fields))
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
                if not self.available(job):
                    raise Failure('模型 JSON 或字段无效') from None
                print(f'{job}: invalid response, retrying')
        raise Failure('请求预算已用完')
