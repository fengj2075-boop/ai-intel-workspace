"""Fail closed on suspicious content. Never echo a matching line or value."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = [
    rb'AIza[\w-]{35}|AQ\.[\w.-]{30,}',
    # Avoid treating the end of words like "risk-" in article slugs as keys.
    rb'gh[pousr]_[\w-]{20,}|github_pat_[\w-]{20,}|(?<![A-Za-z0-9])sk-[\w-]{20,}',
    rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',
    rb'(?i)\b(?:authorization|proxy-authorization|cookie|set-cookie)\s*:\s*\S+',
    rb'(?i)\b(?:api[_-]?key|gemini_api_key|x-goog-api-key|password|token|secret|access_token|github_token)["\x27]?\s*[:=]\s*["\x27]?[\w./+=-]{8,}',
    rb'(?i)https?://[^/\s]+:[^/\s]+@|[?&](?:key|token|access_token|signature)=[^&\s]+',
]


def unsafe(name, data):
    if Path(name).name == '.env' or Path(name).name.startswith('.env.'):
        return True
    return any(re.search(pattern, data) for pattern in RULES)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=str(ROOT))


def scan():
    # Inspect the index even when a staged file has been changed again locally.
    count = 0
    for record in git('ls-files', '-s', '-z').split(b'\0'):
        if not record:
            continue
        meta, name = record.split(b'\t', 1)
        blob = git('cat-file', 'blob', meta.split()[1].decode('ascii'))
        count += int(unsafe(name.decode('utf8'), blob))
    names = git('ls-files', '-z', '--cached', '--others', '--exclude-standard')
    for name in names.split(b'\0'):
        if not name:
            continue
        path = ROOT / name.decode('utf8')
        if path.is_symlink():
            count += 1
        elif path.is_file():
            count += int(unsafe(path.name, path.read_bytes()))
    return count


if __name__ == '__main__':
    if scan():
        raise SystemExit('FAIL: potential secret or unsafe file detected. Do not commit.')
    print('PASS: Git index and non-ignored working files checked')
