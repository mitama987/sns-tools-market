/* テストと手元の確認用の小さな Redis（Upstash の REST の代わり）。コマンドは 1 つずつ順に実行し、
   EVAL は api/_lib/vote.js の VOTE_LUA / IDEA_LUA と 1 行ずつ対応する JS 版で動かす（途中に割り込まれない＝本物の EVAL と同じ）。
   本物の Lua は tests/vote/lua_check.py で確かめる */
'use strict';
const V = require('../../api/_lib/vote.js');

class FakeRedis {
  constructor() { this.data = new Map(); this.calls = []; this.delay = 0; }
  _set(k) { if (!this.data.has(k)) this.data.set(k, new Set()); return this.data.get(k); }
  _hash(k) { if (!this.data.has(k)) this.data.set(k, new Map()); return this.data.get(k); }
  _list(k) { if (!this.data.has(k)) this.data.set(k, []); return this.data.get(k); }
  call(cmd, ...a) {
    const c = cmd.toUpperCase();
    switch (c) {
      case 'SISMEMBER': return this.data.has(a[0]) && this.data.get(a[0]).has(a[1]) ? 1 : 0;
      case 'SADD': { const s = this._set(a[0]); const had = s.has(a[1]); s.add(a[1]); return had ? 0 : 1; }
      case 'SREM': { const s = this.data.get(a[0]); if (!s || !s.has(a[1])) return 0; s.delete(a[1]); if (!s.size) this.data.delete(a[0]); return 1; }
      case 'SMEMBERS': return this.data.has(a[0]) ? [...this.data.get(a[0])] : [];
      case 'HINCRBY': { const h = this._hash(a[0]); const v = Number(h.get(a[1]) || 0) + Number(a[2]); h.set(a[1], String(v)); return v; }
      case 'HSET': { this._hash(a[0]).set(a[1], String(a[2])); return 1; }
      case 'HGETALL': { const h = this.data.get(a[0]); if (!h) return []; const out = []; h.forEach((v, k) => out.push(k, v)); return out; }
      case 'INCR': { const v = Number(this.data.get(a[0]) || 0) + 1; this.data.set(a[0], String(v)); return v; }
      case 'DECR': { const v = Number(this.data.get(a[0]) || 0) - 1; this.data.set(a[0], String(v)); return v; }
      case 'EXPIRE': return 1;
      case 'RPUSH': return this._list(a[0]).push(a[1]);
      case 'LRANGE': return (this.data.get(a[0]) || []).slice();
      default: throw new Error('fake: unknown ' + c);
    }
  }
  // VOTE_LUA の JS 版（行の対応を崩さない）
  _voteScript(keys, argv) {
    const r = (...x) => this.call(...x);
    const opt = argv[0];
    let status = 'ok';
    if (argv[1] === '1') {
      if (r('SISMEMBER', keys[0], opt) === 0) {
        let n = 0;
        for (let i = 3; i < argv.length; i++) if (r('SISMEMBER', keys[0], argv[i]) === 1) n++;
        if (n >= Number(argv[2])) status = 'limit';
        else { r('SADD', keys[0], opt); r('HINCRBY', keys[1], opt, 1); }
      }
    } else if (r('SREM', keys[0], opt) === 1) {
      if (r('HINCRBY', keys[1], opt, -1) < 0) r('HSET', keys[1], opt, 0);
    }
    return [status, r('HGETALL', keys[1]), r('SMEMBERS', keys[0])];
  }
  // IDEA_LUA の JS 版
  _ideaScript(keys, argv) {
    const n = this.call('INCR', keys[0]);
    if (n === 1) this.call('EXPIRE', keys[0], Number(argv[1]));
    if (n > Number(argv[0])) { this.call('DECR', keys[0]); return 'too_many_ideas'; }
    this.call('RPUSH', keys[1], argv[2]);
    return 'ok';
  }
  async _tick() { if (this.delay) await new Promise((res) => setTimeout(res, this.delay)); }
  async eval(script, keys, argv) {
    this.calls.push(['EVAL', keys]);
    await this._tick();
    // 台本は 1 回で最後まで走る（ここで await しない＝割り込みなし）
    if (script === V.VOTE_LUA) return this._voteScript(keys, argv.map(String));
    if (script === V.IDEA_LUA) return this._ideaScript(keys, argv.map(String));
    throw new Error('fake: unknown script');
  }
  async pipeline(cmds) {
    this.calls.push(['PIPELINE', cmds.map((c) => c[0])]);
    await this._tick();
    return cmds.map((c) => this.call(...c));
  }
}

module.exports = FakeRedis;

/*
Version History
- ver2.0 (2026-12-07): 新規（vote.test.js から切り出し・dev_server.js でも使う）
*/
