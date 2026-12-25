"""Run the real Lua scripts of api/_lib/slot.js (SPIN_LUA / SURE_LUA / REFUND_LUA) in a Lua VM against a tiny in-memory Redis.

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
    ['node', '-e', "const S=require('./api/_lib/slot.js');process.stdout.write(JSON.stringify({s:S.SPIN_LUA,u:S.SURE_LUA,r:S.REFUND_LUA}))"],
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
            if 'EX' in a[2:]:
                self.ttl[a[0]] = int(a[a.index('EX') + 1])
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


def K(player, ip='1.2.3.4', day='2026-12-08', stock='stock'):
    """SPIN_LUA KEYS: spins, ipspins, stock, best, lock, total"""
    b = 'slot:test:'
    return [b + 'spins:%s:%s' % (day, player), b + 'ipspins:%s:%s' % (day, ip), b + stock, b + 'best:' + player,
            b + 'lock:' + player, b + 'total:' + player]


def RK(keys):
    """REFUND_LUA KEYS: spins, ipspins, stock, lock, total"""
    return [keys[0], keys[1], keys[2], keys[4], keys[5]]


STOCK = ['1', '3', '2', '10']  # rank1 3, rank2 10, rank3 unlimited
NOW = 1797000000000             # ms (passed as ARGV[7])
TOTAL_TTL = 777777


def spin(s, keys, drawn, daily=3, ipdaily=9, stock=STOCK, now=NOW, guarantee=(6, 1)):
    # ARGV: daily, ip daily, count TTL, drawn rank, lock ms, lowest rank, now ms, total TTL, guarantee spin (0=off), guarantee rank, stock pairs
    return run(s, SCRIPTS['s'], keys, [daily, ipdaily, 172800, drawn, 20000, 3, now, TOTAL_TTL, guarantee[0], guarantee[1]] + stock)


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

# 6) refund: count, ip count, total, stock, lock
check('total counted (1) with TTL', s.d[K('a')[5]] == '1' and s.ttl[K('a')[5]] == TOTAL_TTL, (s.d.get(K('a')[5]), s.ttl))
r = run(s, SCRIPTS['r'], RK(K('a')), [1])
check('refund -> count 0, total 0, stock back to 3, lock gone', r[0] == 0 and dict(zip(r[1][::2], r[1][1::2]))['1'] == '3'
      and K('a')[4] not in s.d and s.d[K('a')[1]] == '0' and s.d[K('a')[5]] == '0', r)
r = run(s, SCRIPTS['r'], RK(K('a')), [3])
check('refund again never goes below 0 / unlimited rank untouched', r[0] == 0 and s.d[K('a')[1]] == '0'
      and s.d[K('a')[5]] == '0' and '3' not in s.d[K('a')[2]], r)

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
s.d[K('a')[3]] = {'rank': '2', 'code': 'NENMATSU-2-AAAAAA', 'promo': 'promo_x', 'expiresAt': str(NOW + 3600000)}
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


def five_misses(s, player, stock=STOCK, guarantee=(6, 1)):
    """3 spins on day 1 and 2 on day 2 (daily keys differ, the total key is the same)"""
    out = [spin(s, K(player, day='2026-12-12'), 0, stock=stock, guarantee=guarantee)[0] for _ in range(3)]
    out += [spin(s, K(player, day='2026-12-13'), 0, stock=stock, guarantee=guarantee)[0] for _ in range(2)]
    return out


# 10) total spin 6 -> rank 1 whatever was drawn; 7th -> kept (holding a live rank 1)
s = Store()
first = five_misses(s, 'g')
r6 = spin(s, K('g', day='2026-12-13'), 0)
check('spins 1-5 follow the roll (miss)', first == ['miss'] * 5, first)
check('6th spin (drawn miss) -> win rank 1, stock 1: 3 -> 2', r6[:2] == ['win', 1] and stock_of(r6)['1'] == '2', r6)
s.d[K('g')[3]] = {'rank': '1', 'code': 'NENMATSU-1-AAAAAA', 'promo': 'promo_g', 'expiresAt': str(NOW + 3600000)}
del s.d[K('g')[4]]
r7 = spin(s, K('g', day='2026-12-14'), 3)
check('7th spin (drawn 3) -> kept rank 1, stock untouched', r7[:2] == ['kept', 1] and stock_of(r7)['1'] == '2', r7)
check('total is 7', s.d[K('g')[5]] == '7', s.d.get(K('g')[5]))
s2 = Store()
five_misses(s2, 'h')
r = spin(s2, K('h', day='2026-12-13'), 2)
check('6th spin (drawn 2) -> rank 1', r[:2] == ['win', 1], r)
s3 = Store()
five_misses(s3, 'i', guarantee=(0, 1))
r = spin(s3, K('i', day='2026-12-13'), 0, guarantee=(0, 1))
check('guarantee off (spin 0) -> 6th stays a miss', r[:2] == ['miss', 0], r)

# 11) 6th spin when rank 1 is out of stock -> rank 2
s = Store()
st0 = ['1', '0', '2', '9']
five_misses(s, 'j', stock=st0)
r = spin(s, K('j', day='2026-12-13'), 0, stock=st0)
check('6th spin, rank 1 stock 0 -> win rank 2', r[:2] == ['win', 2] and stock_of(r) == {'1': '0', '2': '8'}, r)

# 12) limit / ip_limit / busy do not count the total
s = Store()
for _ in range(3):
    spin(s, K('k'), 0)
r = spin(s, K('k'), 0)
check('limit -> total stays 3', r == ['limit'] and s.d[K('k')[5]] == '3', (r, s.d.get(K('k')[5])))
s.d[K('m', ip='5.5.5.5')[1]] = '9'
r = spin(s, K('m', ip='5.5.5.5'), 0)
check('ip_limit -> no total', r == ['ip_limit'] and K('m')[5] not in s.d, r)
s.d[K('n')[4]] = '1'
r = spin(s, K('n'), 0)
check('busy -> no total', r == ['busy'] and K('n')[5] not in s.d, r)

# 13) an expired best counts as "not held": same / lower rank is a new win (not kept)
s = Store()
s.d[K('x')[3]] = {'rank': '2', 'code': 'NENMATSU-2-XXXXXX', 'promo': 'promo_x', 'expiresAt': str(NOW)}
s.d[K('y')[3]] = {'rank': '2', 'code': 'NENMATSU-2-YYYYYY', 'promo': 'promo_y', 'expiresAt': str(NOW + 1)}
s.d[K('z')[3]] = {'rank': '1', 'code': 'NENMATSU-1-ZZZZZZ', 'promo': 'promo_z', 'expiresAt': str(NOW - 1)}
rx = spin(s, K('x'), 2)
ry = spin(s, K('y'), 2)
rz = spin(s, K('z'), 3)
check('expiresAt == now -> expired -> draw 2 is a win (stock 2 used)', rx[:2] == ['win', 2] and stock_of(rx)['2'] == '9', rx)
check('expiresAt == now + 1 -> still held -> kept', ry[:2] == ['kept', 2] and stock_of(ry)['2'] == '9', ry)
check('expired rank 1, draw 3 -> win rank 3 (returns old best for the caller)', rz[:2] == ['win', 3]
      and dict(zip(rz[4][::2], rz[4][1::2]))['promo'] == 'promo_z', rz)

# 14) stock key with an epoch: starts from ARGV even if the old key is nearly empty; old key untouched
s = Store()
s.d['slot:test:stock'] = {'1': '2', '2': '9'}
r = spin(s, K('e', stock='stock:2'), 1, stock=['1', '10', '2', '9'])
check('new stock key starts at 10 -> 9', r[:2] == ['win', 1] and stock_of(r) == {'1': '9', '2': '9'}, r)
check('old stock key untouched', s.d['slot:test:stock'] == {'1': '2', '2': '9'}, s.d['slot:test:stock'])

# ---- slot B (campaign market): SURE_LUA ----
def SK(player, ip='1.2.3.4', day='2027-01-04'):
    """SURE_LUA KEYS: spins, ipspins, best, lock, start, first-come left HASH, ip mark"""
    b = 'slot:market:'
    return [b + 'spins:%s:%s' % (day, player), b + 'ipspins:%s:%s' % (day, ip), b + 'best:' + player, b + 'lock:' + player, b + 'start:' + player,
            b + 'fc:' + day, b + 'fcip:%s:%s' % (day, ip)]


def sure(s, keys, now=NOW, daily=1, ipdaily=5, expect='', fc=()):
    # ARGV: daily, ip daily, count TTL, lock ms, now ms, ms from start until a spin is allowed, usual amount, expect, then (tier, stock, amount)...
    return run(s, SCRIPTS['u'], keys, [daily, ipdaily, 172800, 20000, now, 27000, 2000, expect] + list(fc))


def held(expires, used=None, off=None):
    h = {'rank': '1', 'code': 'SLOT-AAAAAAAA', 'promo': 'promo_m', 'expiresAt': str(expires)}
    if used:
        h['used'] = used
    if off:
        h['off'] = str(off)
    return h


WIN = ['win', 1, 0, 2000, []]  # an ordinary day: used 1, tier 0, 2,000 yen, no first-come HASH


# 15) the video: no start -> -1, 1 ms early -> 1, exactly 27 s -> win; nothing counted before the win
s = Store()
r = sure(s, SK('a'))
check('sure: no start -> too_early -1', r == ['too_early', -1], r)
s.d[SK('a')[4]] = str(NOW)
r = sure(s, SK('a'), now=NOW + 26999)
check('sure: 26.999 s -> too_early, 1 ms left', r == ['too_early', 1], r)
check('sure: too_early counts nothing, no lock', list(s.d) == [SK('a')[4]], s.d)
r = sure(s, SK('a'), now=NOW + 27000)
check('sure: 27 s -> win, used 1', r == WIN, r)
check('sure: counts with TTL 2 days, lock PX 20000', s.d[SK('a')[0]] == '1' and s.d[SK('a')[1]] == '1' and s.ttl[SK('a')[0]] == 172800
      and s.ttl[SK('a')[1]] == 172800 and s.d[SK('a')[3]] == '1' and s.ttl[SK('a')[3]] == 20, (s.d, s.ttl))
r = sure(s, SK('a'), now=NOW + 27001)
check('sure: locked -> busy, count stays 1', r == ['busy'] and s.d[SK('a')[0]] == '1', r)

# 16) refund with the shared REFUND_LUA (the stock / total keys do not exist)
b = 'slot:market:'
r = run(s, SCRIPTS['r'], [SK('a')[0], SK('a')[1], b + 'stock', SK('a')[3], b + 'total:a'], [1])
check('sure: refund -> counts 0, lock gone, no stock / total keys made', r == [0, []] and s.d[SK('a')[1]] == '0' and SK('a')[3] not in s.d
      and b + 'stock' not in s.d and b + 'total:a' not in s.d, (r, s.d))
r = sure(s, SK('a'), now=NOW + 28000)
check('sure: after a refund the same video still counts -> win', r == WIN, r)

# 17) holding / used / expired, daily limit, ip limit
s = Store()
s.d[SK('a')[4]] = str(NOW - 60000)
s.d[SK('a')[2]] = held(NOW + 1, off=5000)
s.d[SK('a')[0]] = '1'
r = sure(s, SK('a'))
check('sure: a live bigger code -> holding (before limit), returns the code', r[0] == 'holding' and dict(zip(r[1][::2], r[1][1::2]))['code'] == 'SLOT-AAAAAAAA', r)
s.d[SK('a')[2]] = held(NOW + 1, used='promo_m', off=5000)
r = sure(s, SK('a'))
check('sure: used code, same day -> limit', r == ['limit'], r)
r = sure(s, SK('a', day='2027-01-05'))
check('sure: used code, next day -> win', r == WIN, r)
s = Store()
s.d[SK('b')[4]] = str(NOW - 60000)
s.d[SK('b')[2]] = held(NOW + 1, used='promo_older', off=5000)
check('sure: the used mark of an older code does not count', sure(s, SK('b'))[0] == 'holding')
s.d[SK('b')[2]] = held(NOW, off=5000)
r = sure(s, SK('b'))
check('sure: expiresAt == now -> not held -> win', r == WIN, r)
s = Store()
s.d[SK('c')[1]] = '5'
s.d[SK('c')[4]] = str(NOW - 60000)
r = sure(s, SK('c'))
check('sure: ip 5 -> ip_limit, own count untouched', r == ['ip_limit'] and SK('c')[0] not in s.d, r)

# 18) every day: a live code of the same amount (or an old record without off) does not stop the spin; no first-come key is made
for name, h in (('off 2000', held(NOW + 1, off=2000)), ('no off (old record = usual amount)', held(NOW + 1)), ('off 1000', held(NOW + 1, off=1000))):
    s = Store()
    s.d[SK('a')[4]] = str(NOW - 60000)
    s.d[SK('a')[2]] = h
    r = sure(s, SK('a'))
    check('sure: live code, %s -> win' % name, r == WIN and SK('a')[5] not in s.d and SK('a')[6] not in s.d, (r, s.d))

# 19) the first-come day: 3 / 5 / 22 in order, then the usual amount; the ip mark; nothing below 0
FC = ['1', '3', '20000', '2', '5', '10000', '3', '22', '5000']


def day1(s, i, ip=None, **kw):
    k = SK('p%d' % i, ip=ip or '10.0.0.%d' % i, day='2027-01-01')
    s.d.setdefault(k[4], str(NOW - 60000))
    return k, sure(s, k, fc=FC, **kw)


def left_of(flat):
    return dict(zip(flat[::2], flat[1::2]))


s = Store()
got = []
for i in range(34):
    k, r = day1(s, i)
    got.append((r[0], r[2], r[3]))
    if i == 0:
        check('first-come: win returns used 1, tier 1, 20000 and the left after it', r[:4] == ['win', 1, 1, 20000] and left_of(r[4]) == {'1': '2', '2': '5', '3': '22'}, r)
        check('first-come: ip mark with TTL 2 days, left HASH without TTL', s.d[k[6]] == '1' and s.ttl[k[6]] == 172800 and k[5] not in s.ttl, s.ttl)
check('first-come: 3 x 20000, 5 x 10000, 22 x 5000, then 2000', got == [('win', 1, 20000)] * 3 + [('win', 2, 10000)] * 5 + [('win', 3, 5000)] * 22
      + [('win', 0, 2000)] * 4, got)
check('first-come: left ends at 0 / 0 / 0', s.d[k[5]] == {'1': '0', '2': '0', '3': '0'}, s.d[k[5]])
check('first-come: no ip mark for the usual amount', k[6] not in s.d, s.d.get(k[6]))

# 20) one per line: the 2nd person on the same ip gets the usual amount, left does not move
s = Store()
day1(s, 1, ip='9.9.9.9')
k, r = day1(s, 2, ip='9.9.9.9')
check('first-come: same ip -> tier 0, left unchanged', r[:4] == ['win', 1, 0, 2000] and left_of(r[4]) == {'1': '2', '2': '5', '3': '22'}, r)

# 21) refunds: tier 1 gives back left + mark + counts, once only; tier 0 on the same ip touches neither
b = 'slot:market:'


def refund(s, k, tier):
    return run(s, SCRIPTS['r'], [k[0], k[1], k[5], k[3], b + 'total:x'] + ([k[6]] if tier else []), [tier])


r = refund(s, k, 0)
check('refund tier 0: left and the ip mark stay', left_of(r[1]) == {'1': '2', '2': '5', '3': '22'} and s.d[k[6]] == '1' and r[0] == 0 and s.d[k[1]] == '1' and k[3] not in s.d, (r, s.d))
k1 = SK('p1', ip='9.9.9.9', day='2027-01-01')
r = refund(s, k1, 1)
check('refund tier 1: left 3 again, mark gone, count 0, lock gone', left_of(r[1]) == {'1': '3', '2': '5', '3': '22'} and k1[6] not in s.d and r[0] == 0 and k1[3] not in s.d, (r, s.d))
r = refund(s, k1, 1)
check('refund tier 1 twice: left stays 3', left_of(r[1]) == {'1': '3', '2': '5', '3': '22'} and r[0] == 0, r)
r = day1(s, 3)[1]
check('after the refund the next person gets tier 1', r[2:4] == [1, 20000], r)

# 22) expect: another amount -> changed (nothing counted), the same amount -> win
s = Store()
s.d[b + 'fc:2027-01-01'] = {'1': '0', '2': '5', '3': '22'}
k, r = day1(s, 1, expect=20000)
check('expect 20000 but tier 2 is next -> changed with tier 2, 10000 and the left', r[:3] == ['changed', 2, 10000] and left_of(r[3]) == {'1': '0', '2': '5', '3': '22'}, r)
check('changed counts nothing', not any(x in s.d for x in (k[0], k[1], k[3], k[6])) and s.d[k[5]]['2'] == '5', s.d)
r = day1(s, 1, expect=10000)[1]
check('expect 10000 -> win tier 2', r[:4] == ['win', 1, 2, 10000], r)
s = Store()
s.d[SK('a')[4]] = str(NOW - 60000)
r = sure(s, SK('a'), expect=5000)
check('an ordinary day, expect 5000 -> changed, empty left', r == ['changed', 0, 2000, []], r)
check('an ordinary day, expect 2000 -> win', sure(s, SK('a'), expect=2000) == WIN)
s = Store()
r = sure(s, SK('a'), expect=5000)
check('too_early comes before changed', r == ['too_early', -1], r)

# 23) holding compares with what this spin would give
s = Store()
s.d[SK('p1', day='2027-01-01')[2]] = held(NOW + 1, off=5000)
r = day1(s, 1)[1]
check('holds 5000, tier 1 is next -> win', r[:4] == ['win', 1, 1, 20000], r)
s = Store()
s.d[SK('p1')[2]] = held(NOW + 1, off=20000)
s.d[b + 'fc:2027-01-01'] = {'1': '0', '2': '5', '3': '22'}
k, r = day1(s, 1)
check('holds 20000, tier 2 is next -> holding, nothing counted', r[0] == 'holding' and k[0] not in s.d and s.d[k[5]]['2'] == '5', (r, s.d))

print('\n%d failed' % len(fails) if fails else '\nall ok')
sys.exit(1 if fails else 0)

# Version History
# ver1.3 (2026-12-25): SURE_LUA の新しい並び（先着の残り・回線の印・expect・持っている額との比べ）と、REFUND_LUA の回線の印（2 回呼んでも戻しすぎない）を足した
# ver1.2 (2026-12-24): スロット B の SURE_LUA（動画の時間・持っている間・使った印・期限・1 日 1 回・IP 5 回）と、REFUND_LUA を在庫なしで使う場合を足した
# ver1.1 (2026-12-12): KEYS に通算（total）・ARGV に今の時刻・通算の寿命・guarantee を足した並びに追従。6 回目の 1 位・在庫切れで 2 位・
#                     limit／ip_limit／busy は数えない・期限切れの best は持っていない扱い・通算の戻し・在庫の新しい鍵（stock:2）を足した
# ver1.0 (2026-12-07): 新規。SPIN_LUA / REFUND_LUA の本物の Lua を lupa で動かして確かめる
