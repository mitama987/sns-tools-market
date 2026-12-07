"""Small helper shared by live_check.py / browser_check.py: talk to Upstash Redis over REST with the pulled env file.

The env file is made by `vercel env pull <file>` OUTSIDE the repo (default: ~/.secrets/market-vote.env). Never commit it.
Uses urllib only (no deps). Values are never printed.
"""
import json
import os
import urllib.request
from pathlib import Path

DEFAULT_ENV = Path.home() / '.secrets' / 'market-vote.env'


def load_env(path=None):
    p = Path(path or os.environ.get('MARKET_VOTE_ENV') or DEFAULT_ENV)
    env = {}
    for line in p.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
            v = v[1:-1]
        env[k.strip()] = v
    return env


class Redis:
    def __init__(self, env, read_only=False):
        self.url = (env.get('KV_REST_API_URL') or env.get('UPSTASH_REDIS_REST_URL') or '').rstrip('/')
        tok = None
        if read_only:
            tok = env.get('KV_REST_API_READ_ONLY_TOKEN')
        self.token = tok or env.get('KV_REST_API_TOKEN') or env.get('UPSTASH_REDIS_REST_TOKEN')
        if not self.url or not self.token:
            raise SystemExit('Redis の URL／鍵が env ファイルにありません（KV_REST_API_URL / KV_REST_API_TOKEN）')

    def cmd(self, *args):
        req = urllib.request.Request(self.url, data=json.dumps([str(a) for a in args]).encode('utf-8'),
                                     headers={'Authorization': 'Bearer ' + self.token,
                                              'Content-Type': 'application/json'}, method='POST')
        with urllib.request.urlopen(req, timeout=15) as r:
            j = json.loads(r.read().decode('utf-8'))
        if 'error' in j:
            raise RuntimeError(j['error'])
        return j['result']

    def scan_all(self, pattern):
        cur, out = '0', []
        while True:
            cur, keys = self.cmd('SCAN', cur, 'MATCH', pattern, 'COUNT', 500)
            out += keys
            if str(cur) == '0':
                return sorted(set(out))

    def delete_pattern(self, pattern):
        keys = self.scan_all(pattern)
        for k in keys:
            self.cmd('DEL', k)
        return keys

# Version History
# ver2.0 (2026-12-07): 新規
