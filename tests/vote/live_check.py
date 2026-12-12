"""Check /api/vote on a real deployment (preview or production) and clean up after itself.

  uv run --no-project python tests/vote/live_check.py <base URL> [--env FILE] [--bypass SECRET]           # products test / test-closed only
  uv run --no-project python tests/vote/live_check.py <base URL> --ttp2-once [--env FILE]                # production: 1 vote on ttp2 with a fresh voter, then remove it
  uv run --no-project python tests/vote/live_check.py <base URL> --once xtp6 [--env FILE]                # the same for any product (first option of vote/config/<product>.json)
  uv run --no-project python tests/vote/live_check.py <base URL> --latency-only [--product ttp2]

The env file (vercel env pull, OUTSIDE the repo) is used only to read/delete the test keys in Redis.
--bypass: value of x-vercel-protection-bypass when the preview is protected (or env VERCEL_BYPASS).
"""
import argparse
import concurrent.futures as cf
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(__file__))
from redis_env import Redis, load_env  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('base')
ap.add_argument('--env')
ap.add_argument('--bypass', default=os.environ.get('VERCEL_BYPASS'))
ap.add_argument('--ttp2-once', action='store_true')
ap.add_argument('--once', metavar='PRODUCT', help='same as --ttp2-once for any product (1 vote on its first option, then remove it)')
ap.add_argument('--latency-only', action='store_true')
ap.add_argument('--product', default='test')
a = ap.parse_args()
BASE = a.base.rstrip('/')
API = BASE + '/api/vote'
fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (('  ' + extra) if extra else ''))
    if not cond:
        fails.append(name)


def call(method, query=None, body=None):
    url = API + ('?' + '&'.join('%s=%s' % kv for kv in query.items()) if query else '')
    headers = {'Content-Type': 'application/json'}
    if a.bypass:
        headers['x-vercel-protection-bypass'] = a.bypass
    data = json.dumps(body).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            status, raw, hdrs = r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        status, raw, hdrs = e.code, e.read(), e.headers
    ms = (time.perf_counter() - t) * 1000
    try:
        j = json.loads(raw.decode('utf-8'))
    except ValueError:
        j = {'_raw': raw[:200].decode('utf-8', 'replace')}
    return status, j, ms, hdrs


def vote(product, voter, option, on):
    return call('POST', body={'action': 'vote', 'product': product, 'voter': voter, 'option': option, 'on': on})


def latency(product, n=10):
    voter = str(uuid.uuid4())
    call('GET', {'product': product, 'voter': voter})  # warm up (not counted)
    ms = [call('GET', {'product': product, 'voter': voter})[2] for _ in range(n)]
    print('latency GET %s x%d: min %.0f / median %.0f / max %.0f ms' % (product, n, min(ms), statistics.median(ms), max(ms)))
    return ms


if a.latency_only:
    latency(a.product)
    sys.exit(0)

redis = Redis(load_env(a.env))

def once(product):
    """1 vote on the product's first option with a fresh voter, then remove it (counts must come back)."""
    cfg_path = os.path.join(os.path.dirname(__file__), '..', '..', 'vote', 'config', product + '.json')
    with open(cfg_path, encoding='utf-8') as f:
        first = json.load(f)['options'][0]['id']
    st, before, _, _ = call('GET', {'product': product})
    check('%s GET 200' % product, st == 200 and before.get('ok'), json.dumps(before.get('counts'), ensure_ascii=False))
    voter = str(uuid.uuid4())
    st, j, _, _ = vote(product, voter, first, True)
    check('%s vote %s on -> +1' % (product, first), st == 200 and j['counts'][first] == before['counts'][first] + 1 and j['mine'] == [first])
    st, j, _, _ = vote(product, voter, first, False)
    check('%s vote %s off -> back' % (product, first), st == 200 and j['counts'] == before['counts'] and j['mine'] == [])
    st, after, _, _ = call('GET', {'product': product})
    check('%s counts after == before' % product, after['counts'] == before['counts'], json.dumps(after['counts']))
    left = redis.scan_all('vote:%s:mine:%s' % (product, voter))
    check('no mine key left for the test voter', left == [])
    if all(v == 0 for v in after['counts'].values()):
        h = redis.cmd('HGETALL', 'vote:%s:counts' % product)
        if all(str(x) == '0' for x in h[1::2]):
            redis.cmd('DEL', 'vote:%s:counts' % product)  # back to the pristine "nothing yet" state
    print('%s keys now:' % product, redis.scan_all('vote:%s:*' % product))
    latency(product)
    print('\n%d failed' % len(fails) if fails else '\nall ok')
    sys.exit(1 if fails else 0)


if a.ttp2_once:
    once('ttp2')
if a.once:
    if not a.once.replace('-', '').isalnum() or a.once != a.once.lower():
        sys.exit('bad product name: ' + a.once)
    once(a.once)

# ---- test / test-closed ----
redis.delete_pattern('vote:test:*')
redis.delete_pattern('vote:test-closed:*')
A, B, C = (str(uuid.uuid4()) for _ in range(3))

st, j, _, h = call('GET', {'product': 'test', 'voter': A})
check('GET test 200, all 0, mine []', st == 200 and j['ok'] and set(j['counts'].values()) == {0} and j['mine'] == [] and j['closed'] is False)
check('Cache-Control: no-store', 'no-store' in (h.get('Cache-Control') or ''), h.get('Cache-Control') or '')
st, j, _, _ = vote('test', A, 't01', True)
check('vote t01 on -> 1', st == 200 and j['counts']['t01'] == 1 and j['mine'] == ['t01'])
st, j, _, _ = vote('test', A, 't01', True)
check('vote t01 on again -> still 1', st == 200 and j['counts']['t01'] == 1)
vote('test', A, 't02', True)
vote('test', A, 't03', True)
st, j, _, _ = vote('test', A, 't04', True)
check('4th vote -> 409 limit', st == 409 and j == {'ok': False, 'error': 'limit'}, json.dumps(j))
st, j, _, _ = vote('test', A, 't02', False)
check('remove t02 -> 0', st == 200 and j['counts']['t02'] == 0 and j['mine'] == ['t01', 't03'])

with cf.ThreadPoolExecutor(5) as ex:
    rs = list(ex.map(lambda o: vote('test', B, o, True), ['t01', 't02', 't03', 't04', 't05']))
oks = sum(1 for r in rs if r[0] == 200)
lim = sum(1 for r in rs if r[1].get('error') == 'limit')
st, j, _, _ = call('GET', {'product': 'test', 'voter': B})
check('5 taps at once -> 3 ok / 2 limit / mine 3', oks == 3 and lim == 2 and len(j['mine']) == 3, 'ok=%d limit=%d' % (oks, lim))
mine_a = ['t01', 't03']
expect_total = len(mine_a) + 3
check('total votes = A(2) + B(3)', sum(j['counts'].values()) == expect_total, json.dumps(j['counts']))

st, j, _, _ = call('POST', body={'action': 'idea', 'product': 'test', 'voter': C, 'text': '  live_check の案 ✅  '})
check('idea -> ok', st == 200 and j == {'ok': True})
ideas = redis.cmd('LRANGE', 'vote:test:ideas', 0, -1)
e = json.loads(ideas[-1]) if ideas else {}
check('idea stored in Redis (trimmed, voter, JST time)', e.get('text') == 'live_check の案 ✅' and e.get('voter') == C and e.get('at', '').endswith('+09:00'))
st, j, _, _ = call('POST', body={'action': 'idea', 'product': 'test', 'voter': C, 'text': 'あ' * 201})
check('idea 201 chars -> bad_text', st == 400 and j.get('error') == 'bad_text')

st, j, _, _ = call('GET', {'product': 'test-closed', 'voter': A})
check('test-closed GET -> closed true', st == 200 and j['closed'] is True)
st, j, _, _ = vote('test-closed', A, 't01', True)
check('test-closed vote -> 403 closed', st == 403 and j.get('error') == 'closed')
st, j, _, _ = call('POST', body={'action': 'idea', 'product': 'test-closed', 'voter': A, 'text': 'x'})
check('test-closed idea -> closed', j.get('error') == 'closed')

for name, (method, q, b), code in [
    ('bad_product', ('GET', {'product': 'nope'}, None), 'bad_product'),
    ('bad_voter', ('POST', None, {'action': 'vote', 'product': 'test', 'voter': 'x', 'option': 't01', 'on': True}), 'bad_voter'),
    ('bad_option', ('POST', None, {'action': 'vote', 'product': 'test', 'voter': A, 'option': 'zz', 'on': True}), 'bad_option'),
    ('bad_request', ('POST', None, {'action': 'dance', 'product': 'test'}), 'bad_request'),
]:
    st, j, _, _ = call(method, q, b)
    check(name, j.get('error') == code, '%d %s' % (st, json.dumps(j)))

latency('test')

gone = redis.delete_pattern('vote:test:*') + redis.delete_pattern('vote:test-closed:*')
check('test keys deleted (%d)' % len(gone), redis.scan_all('vote:test:*') == [] and redis.scan_all('vote:test-closed:*') == [])
print('\n%d failed' % len(fails) if fails else '\nall ok')
sys.exit(1 if fails else 0)

# Version History
# ver2.0 (2026-12-07): 新規。GAS の live_check.py の代わり（Vercel＋Upstash・同時押し・案・締切・後片付け・速さ）
# ver2.1 (2026-12-13): --once <製品>（--ttp2-once と同じ動きを製品の名前で・1 件目は設定から読む）。--ttp2-once は残し、中身は共通の once()
