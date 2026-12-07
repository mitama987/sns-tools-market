"""Run the real Lua scripts of api/_lib/vote.js (VOTE_LUA / IDEA_LUA) in a Lua VM against a tiny in-memory Redis.

Run (from the repo root):  uv run --no-project --with lupa python tests/vote/lua_check.py
node --test covers the rules with a JS copy of the scripts; this file checks that the Lua text itself behaves the same.
"""
import json
import subprocess
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parents[2]
src = subprocess.run(
    ['node', '-e', "const V=require('./api/_lib/vote.js');process.stdout.write(JSON.stringify({v:V.VOTE_LUA,i:V.IDEA_LUA}))"],
    cwd=ROOT, capture_output=True, text=True, check=True).stdout
SCRIPTS = json.loads(src)


class Store:
    def __init__(self):
        self.d = {}

    def call(self, cmd, *a):
        c = cmd.upper()
        a = [x if isinstance(x, str) else (str(int(x)) if float(x).is_integer() else str(x)) for x in a]
        d = self.d
        if c == 'SISMEMBER':
            return 1 if a[1] in d.get(a[0], set()) else 0
        if c == 'SADD':
            s = d.setdefault(a[0], set())
            had = a[1] in s
            s.add(a[1])
            return 0 if had else 1
        if c == 'SREM':
            s = d.get(a[0], set())
            if a[1] not in s:
                return 0
            s.discard(a[1])
            return 1
        if c == 'SMEMBERS':
            return sorted(d.get(a[0], set()))
        if c == 'HINCRBY':
            h = d.setdefault(a[0], {})
            h[a[1]] = int(h.get(a[1], 0)) + int(a[2])
            return h[a[1]]
        if c == 'HSET':
            d.setdefault(a[0], {})[a[1]] = int(a[2])
            return 1
        if c == 'HGETALL':
            out = []
            for k, v in d.get(a[0], {}).items():
                out += [k, str(v)]
            return out
        if c == 'INCR':
            d[a[0]] = int(d.get(a[0], 0)) + 1
            return d[a[0]]
        if c == 'DECR':
            d[a[0]] = int(d.get(a[0], 0)) - 1
            return d[a[0]]
        if c == 'EXPIRE':
            return 1
        if c == 'RPUSH':
            d.setdefault(a[0], []).append(a[1])
            return len(d[a[0]])
        raise ValueError('unknown ' + c)


lua = LuaRuntime(unpack_returned_tuples=True)


def to_lua(v):
    if isinstance(v, list):
        return lua.table_from([to_lua(x) for x in v])
    return v


def to_py(v):
    if lua_type(v) == 'table':
        return [to_py(v[i]) for i in range(1, len(v) + 1)]
    return v


lua_type = lua.eval('type')


def run(store, script, keys, argv):
    redis = lua.table_from({'call': lambda cmd, *a: to_lua(store.call(cmd, *a))})
    fn = lua.eval('function(redis, KEYS, ARGV, body) return assert(load(body, "s", "t", '
                  '{redis=redis, KEYS=KEYS, ARGV=ARGV, tonumber=tonumber})) end')
    chunk = fn(redis, lua.table_from(keys), lua.table_from([str(x) for x in argv]), script)
    return to_py(chunk())


IDS = ['t01', 't02', 't03', 't04', 't05']
fails = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        fails.append(name)


s = Store()
K = ['vote:test:mine:a', 'vote:test:counts']


def vote(opt, on):
    return run(s, SCRIPTS['v'], K, [opt, '1' if on else '0', '3'] + IDS)


r = vote('t01', True)
check('add -> ok, count 1, mine [t01]', r[0] == 'ok' and r[1] == ['t01', '1'] and r[2] == ['t01'])
r = vote('t01', True)
check('add again -> ok, still 1 (idempotent)', r[0] == 'ok' and r[1] == ['t01', '1'])
vote('t02', True)
vote('t03', True)
r = vote('t04', True)
check('4th -> limit, nothing written', r[0] == 'limit' and 't04' not in r[1] and len(r[2]) == 3)
r = vote('t02', True)
check('re-add a chosen one at 3 votes -> ok (not limit)', r[0] == 'ok')
r = vote('t02', False)
check('remove -> ok, count 0', r[0] == 'ok' and dict(zip(r[1][::2], r[1][1::2]))['t02'] == '0' and 't02' not in r[2])
r = vote('t02', False)
check('remove again -> ok, stays 0 (idempotent)', r[0] == 'ok' and dict(zip(r[1][::2], r[1][1::2]))['t02'] == '0')
r = vote('t04', True)
check('after removing one, 3rd again -> ok', r[0] == 'ok' and sorted(r[2]) == ['t01', 't03', 't04'])
s.d['vote:test:mine:a'].add('gone')  # an option that is no longer in the config does not use up a vote
vote('t03', False)
r = vote('t05', True)
check('stale option in the set does not count toward the limit', r[0] == 'ok')

s2 = Store()
KI = ['vote:test:ideas:day:2026-12-07:a', 'vote:test:ideas']
res = [run(s2, SCRIPTS['i'], KI, ['5', '172800', json.dumps({'n': i})]) for i in range(7)]
check('ideas: 5 ok then too_many_ideas', res == ['ok'] * 5 + ['too_many_ideas'] * 2)
check('ideas: list has 5, counter stays 5', len(s2.d['vote:test:ideas']) == 5 and s2.d[KI[0]] == 5)

print('\n%d failed' % len(fails) if fails else '\nall ok')
sys.exit(1 if fails else 0)

# Version History
# ver2.0 (2026-12-07): 新規。VOTE_LUA / IDEA_LUA の本物の Lua を lupa で動かして確かめる
