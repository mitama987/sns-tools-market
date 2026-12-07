"""Run the real Lua scripts of api/_lib/slot.js (SPIN_LUA / REFUND_LUA) in a Lua VM against a tiny in-memory Redis.

Run (from the repo root):  uv run --no-project --with lupa python tests/slot/lua_check.py
node --test covers the rules with a JS copy of the scripts (tests/slot/fakes.js); this file checks that the Lua text itself
behaves the same (Redis nil -> false, numbers, the out-of-stock fall-through, kept, refund).
"""
import json
import subprocess
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parents[2]
src = subprocess.run(
    ['node', '-e', "const S=require('./api/_lib/slot.js');process.stdout.write(JSON.stringify({s:S.SPIN_LUA,r:S.REFUND_LUA}))"],
    cwd=ROOT, capture_output=True, text=True, check=True).stdout
SCRIPTS = json.loads(src)


class Store:
    """Just enough Redis. Missing values come back as False (what Redis gives Lua for nil)."""

    def __init__(self):
        self.d = {}
        self.ttl = {}

    def call(self, cmd, *a):
        c = cmd.upper()
        a = [x if isinstance(x, str) else (str(int(x)) if float(x).is_integer() else str(x)) for x in a]
        d = self.d
        if c == 'GET':
            v = d.get(a[0])
            return v if v is not None else False
        if c == 'SET':
            d[a[0]] = a[1]
            if 'PX' in a[2:]:
                self.ttl[a[0]] = int(a[a.index('PX') + 1]) / 1000
            return 'OK'
        if c == 'EXISTS':
            return 1 if a[0] in d else 0
        if c == 'DEL':
            n = 0
            for k in a:
                if k in d:
                    del d[k]
                    n += 1
            return n
        if c == 'INCR':
            d[a[0]] = str(int(d.get(a[0], '0')) + 1)
            return int(d[a[0]])
        if c == 'DECR':
            d[a[0]] = str(int(d.get(a[0], '0')) - 1)
            return int(d[a[0]])
        if c == 'EXPIRE':
            self.ttl[a[0]] = int(a[1])
            return 1
        if c == 'HSETNX':
            h = d.setdefault(a[0], {})
            if a[1] in h:
                return 0
            h[a[1]] = a[2]
            return 1
        if c == 'HGET':
            v = d.get(a[0], {}).get(a[1])
            return v if v is not None else False
        if c == 'HEXISTS':
            return 1 if a[1] in d.get(a[0], {}) else 0
        if c == 'HINCRBY':
            h = d.setdefault(a[0], {})
            h[a[1]] = str(int(h.get(a[1], '0')) + int(a[2]))
            return int(h[a[1]])
        if c == 'HSET':
            h = d.setdefault(a[0], {})
            for i in range(1, len(a) - 1, 2):
                h[a[i]] = a[i + 1]
            return 1
        if c == 'HGETALL':
            out = []
            for k, v in d.get(a[0], {}).items():
                out += [k, v]
            return out
        raise ValueError('unknown ' + c)


lua = LuaRuntime(unpack_returned_tuples=True)
lua_type = lua.eval('type')


def to_lua(v):
    if isinstance(v, list):
        return lua.table_from([to_lua(x) for x in v])
    return v


def to_py(v):
    if lua_type(v) == 'table':
        return [to_py(v[i]) for i in range(1, len(v) + 1)]
    if isinstance(v, float) and v.is_integer():
        return int(v)  # Redis turns Lua numbers into integers
    return v


def run(store, script, keys, argv):
    redis = lua.table_from({'call': lambda cmd, *a: to_lua(store.call(cmd, *a))})
    fn = lua.eval('function(redis, KEYS, ARGV, body) return assert(load(body, "s", "t", '
                  '{redis=redis, KEYS=KEYS, ARGV=ARGV, tonumber=tonumber, tostring=tostring})) end')
    chunk = fn(redis, lua.table_from(keys), lua.table_from([str(x) for x in argv]), script)
    return to_py(chunk())


fails = []


def check(name, cond, got=None):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else '  got=%r' % (got,)))
    if not cond:
        fails.append(name)


def K(player, ip='1.2.3.4', day='2026-12-08'):
    b = 'slot:test:'
    return [b + 'spins:%s:%s' % (day, player), b + 'ipspins:%s:%s' % (day, ip), b + 'stock', b + 'best:' + player, b + 'lock:' + player]


STOCK = ['1', '3', '2', '10']  # rank1 3, rank2 10, rank3 unlimited


def spin(s, keys, drawn, daily=3, ipdaily=9, stock=STOCK):
    return run(s, SCRIPTS['s'], keys, [daily, ipdaily, 172800, drawn, 20000, 3] + stock)


def stock_of(res):
    return dict(zip(res[3][::2], res[3][1::2]))


# 1) miss, counts, TTL, stock initialised from ARGV
s = Store()
r = spin(s, K('a'), 0)
check('miss -> status miss, rank 0, used 1', r[:3] == ['miss', 0, 1], r)
check('stock initialised (1:3, 2:10, no 3)', stock_of(r) == {'1': '3', '2': '10'}, r)
check('count TTL 2 days', s.ttl[K('a')[0]] == 172800 and s.ttl[K('a')[1]] == 172800, s.ttl)
check('no lock after a miss', K('a')[4] not in s.d)

# 2) daily limit
spin(s, K('a'), 0)
spin(s, K('a'), 0)
r = spin(s, K('a'), 0)
check('4th spin -> limit, count stays 3', r == ['limit'] and s.d[K('a')[0]] == '3', r)

# 3) ip limit (9 per IP, different players)
s = Store()
res = [spin(s, K('p%d' % (i // 3)), 0)[0] for i in range(9)]
r = spin(s, K('p9'), 0)
check('ip: 9 ok then ip_limit, player count untouched', res == ['miss'] * 9 and r == ['ip_limit'] and K('p9')[0] not in s.d, r)

# 4) win rank 1 -> stock 3 -> 2, lock set
s = Store()
r = spin(s, K('a'), 1)
check('win rank1, stock 1 -> 2', r[0] == 'win' and r[1] == 1 and stock_of(r)['1'] == '2', r)
check('lock set with PX 20000', s.d.get(K('a')[4]) == '1' and s.ttl[K('a')[4]] == 20, s.ttl)
check('previous best empty', r[4] == [], r)

# 5) busy while locked
r = spin(s, K('a'), 0)
check('locked -> busy, count not used', r == ['busy'] and s.d[K('a')[0]] == '1', r)

# 6) refund: count, ip count, stock, lock
r = run(s, SCRIPTS['r'], [K('a')[0], K('a')[1], K('a')[2], K('a')[4]], [1])
check('refund -> count 0, stock back to 3, lock gone', r[0] == 0 and dict(zip(r[1][::2], r[1][1::2]))['1'] == '3'
      and K('a')[4] not in s.d and s.d[K('a')[1]] == '0', r)
r = run(s, SCRIPTS['r'], [K('a')[0], K('a')[1], K('a')[2], K('a')[4]], [3])
check('refund again never goes below 0 / unlimited rank untouched', r[0] == 0 and s.d[K('a')[1]] == '0'
      and '3' not in s.d[K('a')[2]], r)

# 7) out of stock falls to the next lower rank; rank 3 limited & empty -> miss
s = Store()
st = ['1', '1', '2', '1', '3', '1']
r1 = spin(s, K('a'), 1, stock=st)
r2 = spin(s, K('b'), 1, stock=st)
r3 = spin(s, K('c'), 1, stock=st)
r4 = spin(s, K('d'), 1, stock=st)
r5 = spin(s, K('e'), 2, stock=st)
check('fall: 1 -> 2 -> 3 -> miss', [r1[:2], r2[:2], r3[:2], r4[:2], r5[:2]] ==
      [['win', 1], ['win', 2], ['win', 3], ['miss', 0], ['miss', 0]], [r1, r2, r3, r4, r5])
check('stock never below 0', all(int(v) >= 0 for v in s.d['slot:test:stock'].values()), s.d['slot:test:stock'])

# 8) kept: holding rank 2 -> rank 2 / rank 3 are kept, no stock used, no lock; rank 1 is a win
s = Store()
s.d[K('a')[3]] = {'rank': '2', 'code': 'NENMATSU-2-AAAAAA', 'promo': 'promo_x', 'expiresAt': '1'}
r = spin(s, K('a'), 2)
check('hold 2, draw 2 -> kept, stock 2 untouched', r[0] == 'kept' and r[1] == 2 and stock_of(r)['2'] == '10'
      and K('a')[4] not in s.d, r)
r = spin(s, K('a'), 3)
check('hold 2, draw 3 -> kept', r[0] == 'kept' and r[1] == 3, r)
r = spin(s, K('a'), 1)
check('hold 2, draw 1 -> win, returns previous best', r[0] == 'win' and r[1] == 1
      and dict(zip(r[4][::2], r[4][1::2]))['promo'] == 'promo_x', r)

# 9) 10 players race for rank 1 (scripts run one after another, as in Redis)
s = Store()
ranks = [spin(s, K('r%d' % i, ip='9.9.9.%d' % i), 1)[1] for i in range(10)]
check('10 x rank1 -> 3 x 1, 7 x 2', sorted(ranks) == [1, 1, 1, 2, 2, 2, 2, 2, 2, 2], ranks)

print('\n%d failed' % len(fails) if fails else '\nall ok')
sys.exit(1 if fails else 0)

# Version History
# ver1.0 (2026-12-07): 新規。SPIN_LUA / REFUND_LUA の本物の Lua を lupa で動かして確かめる
