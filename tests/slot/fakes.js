/* スロット API のテストと手元の確認用の偽物 2 つ（依存なし）
   FakeRedis : Upstash の REST の代わり。コマンドは 1 つずつ順に実行し、EVAL は api/_lib/slot.js の SPIN_LUA / DRAW_LUA / REFUND_LUA と
               1 行ずつ対応する JS 版で動かす（途中で await しない＝本物の EVAL と同じく割り込まれない）。本物の Lua は lua_check.py
   FakeStripe: Stripe の REST の代わり（fetch の形）。/v1/promotion_codes の作成・読み取り・active=false の更新だけ。fail で失敗させる・redeem で使ったことにする */
'use strict';
const S = require('../../api/_lib/slot.js');

class FakeRedis {
  constructor() { this.data = new Map(); this.ttl = new Map(); this.calls = []; this.delay = 0; this.failNext = 0; }
  _hash(k) { if (!this.data.has(k)) this.data.set(k, new Map()); return this.data.get(k); }
  call(cmd, ...a) {
    const c = String(cmd).toUpperCase();
    a = a.map(String);
    const d = this.data;
    switch (c) {
      case 'GET': return d.has(a[0]) ? d.get(a[0]) : null;
      case 'SET': {
        const nx = a.indexOf('NX') > 1;
        if (nx && d.has(a[0])) return null;
        d.set(a[0], a[1]);
        const px = a.indexOf('PX');
        if (px > 1) this.ttl.set(a[0], Number(a[px + 1]) / 1000);
        const ex = a.indexOf('EX');
        if (ex > 1) this.ttl.set(a[0], Number(a[ex + 1]));
        return 'OK';
      }
      case 'EXISTS': return d.has(a[0]) ? 1 : 0;
      case 'DEL': { let n = 0; a.forEach((k) => { if (d.delete(k)) n++; this.ttl.delete(k); }); return n; }
      case 'INCR': { const v = Number(d.get(a[0]) || 0) + 1; d.set(a[0], String(v)); return v; }
      case 'DECR': { const v = Number(d.get(a[0]) || 0) - 1; d.set(a[0], String(v)); return v; }
      case 'EXPIRE': this.ttl.set(a[0], Number(a[1])); return d.has(a[0]) ? 1 : 0;
      case 'HSETNX': { const h = this._hash(a[0]); if (h.has(a[1])) return 0; h.set(a[1], a[2]); return 1; }
      case 'HGET': { const h = d.get(a[0]); return h && h.has(a[1]) ? h.get(a[1]) : null; }
      case 'HEXISTS': { const h = d.get(a[0]); return h && h.has(a[1]) ? 1 : 0; }
      case 'HINCRBY': { const h = this._hash(a[0]); const v = Number(h.get(a[1]) || 0) + Number(a[2]); h.set(a[1], String(v)); return v; }
      case 'HSET': { const h = this._hash(a[0]); let n = 0; for (let i = 1; i + 1 < a.length; i += 2) { if (!h.has(a[i])) n++; h.set(a[i], a[i + 1]); } return n; }
      case 'HGETALL': { const h = d.get(a[0]); if (!h) return []; const out = []; h.forEach((v, k) => out.push(k, v)); return out; }
      case 'RPUSH': { if (!d.has(a[0])) d.set(a[0], []); return d.get(a[0]).push(a[1]); }
      case 'LRANGE': return (d.get(a[0]) || []).slice();
      default: throw new Error('fake: unknown ' + c);
    }
  }
  // SPIN_LUA の JS 版（行の対応を崩さない）
  _spin(K, A) {
    const r = (...x) => this.call(...x);
    const num = (v) => Number(v == null ? 0 : v) || 0;
    if (r('EXISTS', K[4]) === 1) return ['busy'];
    let used = num(r('GET', K[0]));
    if (used >= Number(A[0])) return ['limit'];
    if (num(r('GET', K[1])) >= Number(A[1])) return ['ip_limit'];
    for (let i = 10; i + 1 < A.length; i += 2) r('HSETNX', K[2], A[i], A[i + 1]);
    used = r('INCR', K[0]);
    r('EXPIRE', K[0], A[2]);
    r('INCR', K[1]);
    r('EXPIRE', K[1], A[2]);
    const total = r('INCR', K[5]);
    r('EXPIRE', K[5], A[7]);
    let rank = Number(A[3]);
    const maxRank = Number(A[5]);
    const gSpin = Number(A[8]);
    const gRank = Number(A[9]);
    if (gSpin > 0 && total >= gSpin && (rank === 0 || rank > gRank)) rank = gRank;
    while (rank > 0) {
      const s = r('HGET', K[2], String(rank));
      if (s == null || Number(s) > 0) break;
      rank = rank >= maxRank ? 0 : rank + 1;
    }
    let held = num(r('HGET', K[3], 'rank'));
    if (held > 0 && num(r('HGET', K[3], 'expiresAt')) <= Number(A[6])) held = 0;
    let status = 'miss';
    if (rank > 0) {
      if (held > 0 && held <= rank) status = 'kept';
      else {
        if (r('HEXISTS', K[2], String(rank)) === 1) r('HINCRBY', K[2], String(rank), -1);
        r('SET', K[4], '1', 'PX', A[4]);
        status = 'win';
      }
    }
    return [status, rank, used, r('HGETALL', K[2]), r('HGETALL', K[3])];
  }
  // DRAW_LUA（スロット B）の JS 版
  _draw(K, A) {
    const r = (...x) => this.call(...x);
    const num = (v) => Number(v == null ? 0 : v) || 0;
    const now = Number(A[4]);
    if (r('EXISTS', K[3]) === 1) return ['busy'];
    if (num(r('GET', K[0])) >= Number(A[0])) return ['limit'];
    if (num(r('GET', K[1])) >= Number(A[1])) return ['ip_limit'];
    const started = num(r('GET', K[4]));
    if (started === 0) return ['too_early', -1];
    const wait = started + Number(A[5]) - now;
    if (wait > 0) return ['too_early', wait];
    let tier = 0;
    let off = Number(A[6]);
    const drawn = Number(A[7]);
    for (let i = 8; i + 2 < A.length; i += 3) {
      r('HSETNX', K[5], A[i], A[i + 1]);
      if (drawn > 0 && tier === 0 && Number(A[i]) >= drawn && num(r('HGET', K[5], A[i])) > 0) { tier = Number(A[i]); off = Number(A[i + 2]); }
    }
    const used = r('INCR', K[0]);
    r('EXPIRE', K[0], A[2]);
    r('INCR', K[1]);
    r('EXPIRE', K[1], A[2]);
    const promo = r('HGET', K[2], 'promo');
    if (promo != null && num(r('HGET', K[2], 'expiresAt')) > now && r('HGET', K[2], 'used') !== promo) {
      const h = r('HGET', K[2], 'off');
      const held = num(h == null ? A[6] : h);
      if (held > off || (tier > 0 && held === off)) {
        r('DEL', K[4]);
        return ['kept', used, tier, r('HGETALL', K[5]), r('HGETALL', K[2])];
      }
    }
    if (tier > 0) r('HINCRBY', K[5], String(tier), -1);
    r('SET', K[3], '1', 'PX', A[3]);
    r('SET', K[6], '1', 'PX', A[3]);
    return ['win', used, tier, r('HGETALL', K[5])];
  }
  // REFUND_LUA の JS 版
  _refund(K, A) {
    const r = (...x) => this.call(...x);
    const num = (v) => Number(v == null ? 0 : v) || 0;
    if (K[5] && r('DEL', K[5]) === 0) return [num(r('GET', K[0])), r('HGETALL', K[2])];
    if (num(r('GET', K[0])) > 0) r('DECR', K[0]);
    if (num(r('GET', K[1])) > 0) r('DECR', K[1]);
    if (num(r('GET', K[4])) > 0) r('DECR', K[4]);
    const rank = Number(A[0]);
    if (rank > 0 && r('HEXISTS', K[2], String(rank)) === 1) r('HINCRBY', K[2], String(rank), 1);
    r('DEL', K[3]);
    return [num(r('GET', K[0])), r('HGETALL', K[2])];
  }
  async _tick() {
    if (this.delay) await new Promise((res) => setTimeout(res, this.delay));
    if (this.failNext > 0) { this.failNext--; throw new Error('fake redis down'); }
  }
  async eval(script, keys, argv) {
    this.calls.push(['EVAL', script === S.SPIN_LUA ? 'spin' : script === S.DRAW_LUA ? 'draw' : script === S.REFUND_LUA ? 'refund' : '?']);
    await this._tick();
    if (script === S.SPIN_LUA) return this._spin(keys, argv.map(String));
    if (script === S.DRAW_LUA) return this._draw(keys, argv.map(String));
    if (script === S.REFUND_LUA) return this._refund(keys, argv.map(String));
    throw new Error('fake: unknown script');
  }
  async pipeline(cmds) {
    this.calls.push(['PIPELINE', cmds.map((c) => c[0])]);
    await this._tick();
    return cmds.map((c) => this.call(...c));
  }
}

/** Stripe の REST の代わり。stripe.fetch を S.stripeRest(鍵, stripe.fetch) に渡す */
class FakeStripe {
  constructor() {
    this.codes = new Map(); // id → {id, code, coupon, active, max_redemptions, times_redeemed, expires_at, restrictions, metadata}
    this.requests = [];     // {method, path, form, auth, version}
    this.fail = null;       // null | 'create' | 'read' | 'update' | 'all'
    this.delay = 0;
    this.seq = 0;
    this.fetch = this.fetch.bind(this);
  }
  async fetch(url, init) {
    const u = new URL(url);
    const form = Object.fromEntries(new URLSearchParams(init.body || ''));
    const h = init.headers || {};
    this.requests.push({ method: init.method, path: u.pathname, form, auth: h.Authorization, version: h['Stripe-Version'] });
    if (this.delay) await new Promise((res) => setTimeout(res, this.delay));
    const reply = (status, obj) => ({ ok: status < 300, status, json: async () => obj });
    const err = () => reply(500, { error: { type: 'api_error', message: 'fake stripe down' } });
    if (init.method === 'POST' && u.pathname === '/v1/promotion_codes') {
      if (this.fail === 'create' || this.fail === 'all') return err();
      const id = 'promo_fake' + (++this.seq);
      const pc = {
        id, object: 'promotion_code', code: form.code, active: true,
        promotion: { type: form['promotion[type]'], coupon: form['promotion[coupon]'] },
        max_redemptions: Number(form.max_redemptions), times_redeemed: 0, expires_at: Number(form.expires_at),
        restrictions: { minimum_amount: Number(form['restrictions[minimum_amount]']) || null,
          minimum_amount_currency: form['restrictions[minimum_amount_currency]'] || null },
        metadata: { campaign: form['metadata[campaign]'], rank: form['metadata[rank]'], player: form['metadata[player]'] },
      };
      this.codes.set(id, pc);
      return reply(200, pc);
    }
    const m = /^\/v1\/promotion_codes\/([^/]+)$/.exec(u.pathname);
    if (init.method === 'GET' && m) {
      if (this.fail === 'read' || this.fail === 'all') return err();
      const pc = this.codes.get(m[1]);
      return pc ? reply(200, pc) : reply(404, { error: { type: 'invalid_request_error', code: 'resource_missing' } });
    }
    if (init.method === 'POST' && m) {
      if (this.fail === 'update' || this.fail === 'all') return err();
      const pc = this.codes.get(m[1]);
      if (!pc) return reply(404, { error: { type: 'invalid_request_error', code: 'resource_missing' } });
      if (form.active === 'false') pc.active = false;
      return reply(200, pc);
    }
    return reply(404, { error: { type: 'invalid_request_error', message: 'fake: not handled' } });
  }
  /** 決済で使われた: 回数が上限に届いたら active=false。無いコードは false */
  redeem(code) {
    const pc = [...this.codes.values()].find((c) => c.code === code);
    if (!pc) return false;
    pc.times_redeemed += 1;
    if (pc.times_redeemed >= pc.max_redemptions) pc.active = false;
    return true;
  }
  activeCodes() { return [...this.codes.values()].filter((c) => c.active); }
}

module.exports = { FakeRedis, FakeStripe };

/*
Version History
- ver1.4 (2026-12-26): SURE_LUA → DRAW_LUA（抽選・在庫が無ければ下の等・kept）。REFUND_LUA の KEYS[6] は「まだ戻していない印」に
- ver1.3 (2026-12-25): SURE_LUA／REFUND_LUA の新しい並び（先着の残り・回線の印・expect・持っている額との比べ）に追従
- ver1.2 (2026-12-24): スロット B: SURE_LUA の JS 版・SET の EX・Stripe のプロモーションコードの読み取りと最低金額・redeem（使ったことにする）
- ver1.1 (2026-12-12): SPIN_LUA／REFUND_LUA ver1.1 に追従（通算の回数 KEYS[6]・今の時刻・guarantee・在庫の組は ARGV[11..]・期限切れの best は持っていない扱い・戻しで通算も 1 戻す）
- ver1.0 (2026-12-07): 新規（slot.test.js と dev_server.js で使う）
*/
