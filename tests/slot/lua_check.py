"""Run the real Lua scripts of api/_lib/slot.js (SPIN_LUA / DRAW_LUA / REFUND_LUA) in a Lua VM against a tiny in-memory Redis.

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
    ['node', '-e', "const S=require('./api/_lib/slot.js');process.stdout.write(JSON.stringify({s:S.SPIN_LUA,d:S.DRAW_LUA,r:S.REFUND_LUA}))"],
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

# ---- slot B (campaign market): DRAW_LUA ----
b = 'slot:market:'
LOT = b + 'lot:2027-01-01'


def DK(player, ip='1.2.3.4', day='2027-01-05'):
    """DRAW_LUA KEYS: spins, ipspins, best, lock, start, lottery left HASH, "not refunded yet" mark"""
    return [b + 'spins:%s:%s' % (day, player), b + 'ipspins:%s:%s' % (day, ip), b + 'best:' + player, b + 'lock:' + player, b + 'start:' + player,
            LOT, b + 'undo:' + player]


PRIZES = ['1', '3', '20000', '2', '5', '10000', '3', '30', '5000']  # (tier, stock, amount) x 3
FULL = {'1': '3', '2': '5', '3': '30'}


def draw(s, keys, drawn=0, now=NOW, daily=1, ipdaily=3, prizes=PRIZES):
    # ARGV: daily, ip daily, count TTL, lock ms, now ms, ms from start until a spin is allowed, usual amount, drawn tier (0 = none), then (tier, stock, amount)...
    return run(s, SCRIPTS['d'], keys, [daily, ipdaily, 172800, 20000, now, 27000, 2000, drawn] + list(prizes))


def refund(s, k, tier):
    return run(s, SCRIPTS['r'], [k[0], k[1], k[5], k[3], b + 'total:x', k[6]], [tier])


def held(expires, used=None, off=None):
    h = {'rank': '1', 'code': 'SLOT-AAAAAAAA', 'promo': 'promo_m', 'expiresAt': str(expires)}
    if used:
        h['used'] = used
    if off:
        h['off'] = str(off)
    return h


def pairs(flat):
    return dict(zip(flat[::2], flat[1::2]))


def go(s, i, drawn, ip=None, **kw):
    """Player i has watched the video and spins (own ip unless given)."""
    k = DK('p%d' % i, ip=ip or '10.0.0.%d' % i)
    s.d.setdefault(k[4], str(NOW - 60000))
    return k, draw(s, k, drawn, **kw)


# 15) the video: no start -> -1, 1 ms early -> 1, exactly 27 s -> win; nothing written before the win
s = Store()
k = DK('a')
r = draw(s, k, 1)
check('draw: no start -> too_early -1', r == ['too_early', -1], r)
s.d[k[4]] = str(NOW)
r = draw(s, k, 1, now=NOW + 26999)
check('draw: 26.999 s -> too_early, 1 ms left', r == ['too_early', 1], r)
check('draw: too_early writes nothing (no stock either)', list(s.d) == [k[4]], s.d)
r = draw(s, k, 1, now=NOW + 27000)
check('draw: 27 s, drawn 1 -> win, used 1, tier 1, left 2/5/30', r[:3] == ['win', 1, 1] and pairs(r[3]) == {'1': '2', '2': '5', '3': '30'}, r)
check('draw: counts with TTL 2 days, lock and mark PX 20000, left HASH without TTL', s.d[k[0]] == '1' and s.d[k[1]] == '1' and s.ttl[k[0]] == 172800
      and s.ttl[k[1]] == 172800 and s.d[k[3]] == '1' and s.ttl[k[3]] == 20 and s.d[k[6]] == '1' and s.ttl[k[6]] == 20 and LOT not in s.ttl, (s.d, s.ttl))
r = draw(s, k, 1, now=NOW + 27001)
check('draw: locked -> busy, count stays 1', r == ['busy'] and s.d[k[0]] == '1', r)

# 16) refund: counts, stock, lock, mark; a second refund changes nothing; the same video counts again
s.d[k[1]] = '2'  # somebody else on the same ip
r = refund(s, k, 1)
check('refund: count 0, ip 2 -> 1, stock back to 3, lock and mark gone, no total key made', r[0] == 0 and pairs(r[1]) == FULL and s.d[k[1]] == '1'
      and k[3] not in s.d and k[6] not in s.d and b + 'total:x' not in s.d, (r, s.d))
r = refund(s, k, 1)
check('refund twice: stock stays 3, ip stays 1', r[0] == 0 and pairs(r[1]) == FULL and s.d[k[1]] == '1', (r, s.d))
r = draw(s, k, 2, now=NOW + 28000)
check('after a refund the same video still counts -> a new draw', r[:3] == ['win', 1, 2], r)
s = Store()
k, r = go(s, 1, 0)
r = refund(s, k, 0)
check('refund of 2,000: counts back, stock untouched', r[0] == 0 and pairs(r[1]) == FULL and s.d[k[1]] == '0', (r, s.d))

# 17) limit, ip limit: nothing written
s = Store()
k = DK('c')
s.d.update({k[0]: '1', k[4]: str(NOW - 60000)})
check('draw: 1 a day -> limit, nothing written', draw(s, k, 1) == ['limit'] and LOT not in s.d and k[1] not in s.d, s.d)
check('draw: the next day -> win', draw(s, DK('c', day='2027-01-06'), 1)[0] == 'win')
s = Store()
k = DK('c')
s.d.update({k[1]: '3', k[4]: str(NOW - 60000)})
check('draw: ip 3 -> ip_limit, own count untouched', draw(s, k, 1) == ['ip_limit'] and k[0] not in s.d and LOT not in s.d, s.d)

# 18) not a lottery day (no prizes given): 2,000 yen and no stock key
s = Store()
k, r = go(s, 1, 0, prizes=[])
check('no lottery -> win tier 0, empty left, no stock key', r == ['win', 1, 0, []] and LOT not in s.d, (r, s.d))

# 19) stock: 40 people all draw tier 1 -> 3 / 5 / 30 / 2; nothing below 0; only downwards
s = Store()
got = [go(s, i, 1)[1][2] for i in range(40)]
check('40 x tier 1 -> 3 / 5 / 30 / 2', got == [1] * 3 + [2] * 5 + [3] * 30 + [0] * 2, got)
check('left ends at 0 / 0 / 0', s.d[LOT] == {'1': '0', '2': '0', '3': '0'}, s.d[LOT])
for seed, drawn, tier in (({'1': '0'}, 1, 2), ({'2': '0'}, 2, 3), ({'1': '0', '2': '0'}, 1, 3), ({'3': '0'}, 3, 0), ({'2': '0', '3': '0'}, 2, 0), ({}, 0, 0), ({}, 3, 3)):
    s = Store()
    s.d[LOT] = dict(seed)
    before = dict(FULL, **seed)
    r = go(s, 1, drawn)[1]
    want = dict(before, **({str(tier): str(int(before[str(tier)]) - 1)} if tier else {}))
    check('left %s, drawn %d -> tier %d' % (seed, drawn, tier), r[:3] == ['win', 1, tier] and pairs(r[3]) == want, r)

# 20) the code already held: bigger or the same tier -> kept (count only); smaller -> win; 2,000 and 2,000 -> win
for off, drawn, status in ((20000, 0, 'kept'), (20000, 1, 'kept'), (20000, 3, 'kept'), (10000, 2, 'kept'), (5000, 0, 'kept'), (5000, 3, 'kept'),
                           (5000, 1, 'win'), (5000, 2, 'win'), (10000, 1, 'win'), (2000, 3, 'win'), (2000, 0, 'win'), (None, 0, 'win')):
    s = Store()
    s.d[DK('p1')[2]] = held(NOW + 1, off=off)
    k, r = go(s, 1, drawn)
    name = 'holds %s, drawn %d -> %s' % (off, drawn, status)
    if status == 'kept':
        check(name + ' (count 1, stock full, no lock / mark, the video is used up, returns the code)', r[:3] == ['kept', 1, drawn] and pairs(r[3]) == FULL
              and pairs(r[4])['code'] == 'SLOT-AAAAAAAA' and s.d[k[1]] == '1' and not any(x in s.d for x in (k[3], k[4], k[6])), (r, s.d))
    else:
        check(name, r[:3] == ['win', 1, drawn] and k[3] in s.d, r)
s = Store()
s.d[LOT] = {'1': '0', '2': '5', '3': '30'}
s.d[DK('p1')[2]] = held(NOW + 1, off=10000)
r = go(s, 1, 1)[1]
check('holds tier 2, draws a sold-out tier 1 -> falls to 2 -> kept, stock 2 untouched', r[:3] == ['kept', 1, 2] and pairs(r[3])['2'] == '5', r)
s = Store()
s.d[DK('p1')[2]] = held(NOW + 1, off=20000)
r = go(s, 1, 0, prizes=[])[1]
check('not a lottery day, holds 20000 -> kept', r[:4] == ['kept', 1, 0, []], r)

# 21) expired or used -> not held
for name, h, status in (('expiresAt == now', held(NOW, off=20000), 'win'), ('used', held(NOW + 1, used='promo_m', off=20000), 'win'),
                        ('the used mark of an older code', held(NOW + 1, used='promo_older', off=20000), 'kept')):
    s = Store()
    s.d[DK('p1')[2]] = h
    r = go(s, 1, 0)[1]
    check('%s -> %s' % (name, status), r[0] == status, r)

print('\n%d failed' % len(fails) if fails else '\nall ok')
sys.exit(1 if fails else 0)

# Version History
# ver1.4 (2026-12-26): SURE_LUA → DRAW_LUA（抽選: 在庫が無ければ下の等・持っている札の kept・何も書かない失敗）と、戻しの印（2 回呼んでも戻しすぎない）
# ver1.3 (2026-12-25): SURE_LUA の新しい並び（先着の残り・回線の印・expect・持っている額との比べ）と、REFUND_LUA の回線の印（2 回呼んでも戻しすぎない）を足した
# ver1.2 (2026-12-24): スロット B の SURE_LUA（動画の時間・持っている間・使った印・期限・1 日 1 回・IP 5 回）と、REFUND_LUA を在庫なしで使う場合を足した
# ver1.1 (2026-12-12): KEYS に通算（total）・ARGV に今の時刻・通算の寿命・guarantee を足した並びに追従。6 回目の 1 位・在庫切れで 2 位・
#                     limit／ip_limit／busy は数えない・期限切れの best は持っていない扱い・通算の戻し・在庫の新しい鍵（stock:2）を足した
# ver1.0 (2026-12-07): 新規。SPIN_LUA / REFUND_LUA の本物の Lua を lupa で動かして確かめる
