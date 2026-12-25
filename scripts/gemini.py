"""One shared, non-redirecting Gemini client per run."""
import json
import os
import re
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request, build_opener

if __package__:
    from .probe import GOOGLE, NoRedirect, google_error
    from .check_secrets import unsafe
else:
    from probe import GOOGLE, NoRedirect, google_error
    from check_secrets import unsafe


class Failure(Exception):
    """Only fixed, public diagnostics may be recorded."""
    recorded = False


class InvalidResponse(Failure):
    recorded = True


class TemporaryFailure(Failure):
    """HTTP 503 may spend the shared retry if still available."""


class FieldError(ValueError):
    """Construct only from local field names and validated integer counts."""


def schema(fields):
    return {'type': 'ARRAY', 'items': {
        'type': 'OBJECT', 'properties': fields, 'required': list(fields)}}


def valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and '://' not in value


def preview(text, fields):
    """Preserve JSON structure, known keys and small scores, never free text."""
    def mask(match):
        fragment = match.group()
        if fragment.startswith('"') and fragment[1:-1] in fields:
            return fragment
        if fragment.isascii() and fragment.isdigit() and len(fragment) <= 2:
            return fragment
        return '"…"'

    pattern = r'"(?:[^"\\]|\\.)*"|[^{}\[\],:\s"]+|"'
    return re.sub(pattern, mask, text)[:500]


class Gemini:
    def __init__(self):
        self.opener = build_opener(NoRedirect())
        self.calls = {'label': 0, 'merge': 0, 'retry': 0}
        self.on_invalid = lambda job, error: None
        self.stopped = False
        self.limit = int(os.getenv('GEMINI_LIMIT', '6'))
        if not 2 <= self.limit <= 6:
            raise ValueError('GEMINI_LIMIT must be between 2 and 6')

    def available(self, job):
        # Never spend the merge slot on labels or a label retry.
        reserve = int(job != 'merge' and self.calls['merge'] == 0)
        return (not self.stopped and sum(self.calls.values()) + reserve < self.limit
                and self.calls[job] < {'label': 4, 'merge': 1, 'retry': 1}[job])

    def once(self, job, prompt, rows, fields, slot):
        key = os.environ.get('GEMINI_API_KEY', '').strip()
        if not key:
            self.stopped = True
            raise Failure('缺少 GEMINI_API_KEY')
        output = schema(fields)
        if job == 'label':
            # Keep the label schema small. validate() checks exact count and unique indices.
            if not 1 <= len(rows) <= 20:
                raise Failure('标注批次须为 1 到 20 条')
            output['items']['properties'] = dict(fields, n={'type': 'INTEGER', 'minimum': 1,
                                                           'maximum': len(rows)})
        body = {
            'contents': [{'parts': [{'text': prompt + '\n' + json.dumps(rows, ensure_ascii=False)}]}],
            'generationConfig': {'responseMimeType': 'application/json',
                                 'responseSchema': output},
        }
        request = Request(GOOGLE, data=json.dumps(body, ensure_ascii=False).encode(),
                          headers={'Content-Type': 'application/json', 'x-goog-api-key': key},
                          method='POST')
        self.calls[slot] += 1
        if os.getenv('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as out:
                print(f"requests={sum(self.calls.values())}", file=out)
        try:
            with self.opener.open(request, timeout=120) as response:
                content = response.read()
        except HTTPError as exc:
            self.stopped = exc.code in (401, 403, 429)
            if exc.code == 400:
                try:
                    info = google_error(json.load(exc)['error'], key)
                    # Keep only allowlisted schema diagnostics, never echo payloads.
                    if 'too many states' in (info.get('message') or ''):
                        raise Failure('HTTP 400 INVALID_ARGUMENT: schema constraint has too many states') from None
                except (ValueError, KeyError, AttributeError, OSError, TypeError):
                    pass
            if exc.code == 503:
                raise TemporaryFailure('HTTP 503') from None
            raise Failure(f'HTTP {exc.code}') from None
        except (OSError, HTTPException, ValueError):
            raise Failure('网络或连接错误') from None

        self.sample = preview(content.decode('utf8', errors='replace'), fields)
        candidate = json.loads(content)['candidates'][0]
        text = ''.join(p['text'] for p in candidate['content']['parts'] if not p.get('thought'))
        self.sample = preview(text, fields)
        if candidate.get('finishReason', 'STOP') != 'STOP':
            raise ValueError
        result = json.loads(text)
        decoded = json.dumps(result, ensure_ascii=False)
        if key in decoded or unsafe('response', decoded.encode()) or not isinstance(result, list):
            raise ValueError
        for pos, row in enumerate(result, 1):
            if not isinstance(row, dict):
                raise FieldError(f'第 {pos} 项非对象')
            missing = fields.keys() - row.keys()
            if missing:
                raise FieldError(f'第 {pos} 项缺少 {",".join(sorted(missing))}')
            if row.keys() != fields.keys():
                raise FieldError(f'第 {pos} 项多余字段')
        return result

    def generate(self, job, prompt, rows, fields, validate, *, retry=False):
        slot = 'retry' if retry else job
        while self.available(slot):
            self.sample = ''
            try:
                result = self.once(job, prompt, rows, fields, slot)
                return validate(result)
            except TemporaryFailure as exc:
                if not self.available('retry'):
                    raise
                self.on_invalid(job, str(exc))
                slot = 'retry'
                print(f'{job}: HTTP 503, retrying')
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError) as exc:
                reason = '模型字段或响应结构无效'
                if isinstance(exc, json.JSONDecodeError):
                    reason = f'JSON 无效，位置 {exc.pos}'
                elif isinstance(exc, FieldError):
                    reason = f'模型字段无效，{exc}'
                self.on_invalid(job, f'{reason} | {self.sample}'[:500])
                if not self.available('retry'):
                    raise InvalidResponse(reason) from None
                slot = 'retry'
                prompt += f'\n上次输出未通过校验（{reason}）。请纠正后重新输出完整数组。'
                print(f'{job}: invalid response, retrying')
        raise Failure('请求预算已用完')
