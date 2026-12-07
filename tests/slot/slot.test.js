/* クーポンスロット API（api/_lib/slot.js）のテスト。依存なし: node --test tests/slot/
   Redis は FakeRedis（EVAL は SPIN_LUA / REFUND_LUA の JS 版・割り込みなし）、Stripe は FakeStripe（fetch の形）を
   本物の stripeRest に渡して使う。本物の Lua そのものは tests/slot/lua_check.py（lupa）で確かめる */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const S = require('../../api/_lib/slot.js');
const { FakeRedis, FakeStripe } = require('./fakes.js');

const CONFIG_DIR = path.join(__dirname, '..', '..', 'slot', 'config');
const BASE = S.loadConfig(CONFIG_DIR, 'nenmatsu');
const T = (s) => Date.parse(s);
const NOW = T('2026-12-08T12:00:00+09:00');
const P = [
  '11111111-1111-4111-8111-111111111111', '22222222-2222-4222-9222-222222222222', '33333333-3333-4333-a333-333333333333',
  '44444444-4444-4444-b444-444444444444', '55555555-5555-4555-8555-555555555555', '66666666-6666-4666-9666-666666666666',
  '77777777-7777-4777-a777-777777777777', '88888888-8888-4888-b888-888888888888', '99999999-9999-4999-8999-999999999999',
  'aaaaaaaa-aaaa-4aaa-9aaa-aaaaaaaaaaaa', 'bbbbbbbb-bbbb-4bbb-abbb-bbbbbbbbbbbb', 'cccccccc-cccc-4ccc-bccc-cccccccccccc',
];
const A = P[0];
const KEY = 'rk_test_FAKE_SECRET_should_never_leak';

// roll（0〜9999）の代表値: 1位 [0,200)・2位 [200,1000)・3位 [1000,4000)・はずれ [4000,10000)
const ROLL = { 1: 0, 2: 500, 3: 2000, 0: 9000 };

function setup(opts) {
  const o = opts || {};
  const redis = new FakeRedis();
  const stripeApi = new FakeStripe();
  let now = o.now == null ? NOW : o.now;
  let rolls = [];
  const cfg = o.config || BASE;
  const svc = S.makeService({
    config: cfg, redis, stripe: S.stripeRest(KEY, stripeApi.fetch), now: () => now,
    roll: () => (rolls.length ? rolls.shift() : ROLL[0]),
  });
  return {
    redis, stripeApi, svc, cfg,
    setNow: (t) => { now = t; },
    next: (...ranks) => { rolls = rolls.concat(ranks.map((r) => ROLL[r])); },
  };
}
const spin = (svc, player, ip) => S.handle(svc, { method: 'POST', body: { action: 'spin', player }, ip: ip || '203.0.113.1' });
const state = (svc, player) => S.handle(svc, { method: 'GET', query: { player } });
const withConfig = (patch) => S.normalizeConfig(Object.assign(JSON.parse(JSON.stringify(BASE.raw)), patch));
const CODE_RE = (rank) => new RegExp('^NENMATSU-' + rank + '-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{6}$');

/* ---------- 設定 ---------- */
test('nenmatsu の設定: 期間・1 日 3 回・IP 9 回・在庫・確率・クーポン ID', () => {
  assert.equal(BASE.campaign, 'nenmatsu');
  assert.equal(BASE.start, '2026-12-07T00:00:00+09:00');
  assert.equal(BASE.end, '2026-12-10T23:59:59+09:00');
  assert.equal(BASE.dailySpins, 3);
  assert.equal(BASE.ipDailySpins, 9);
  assert.equal(BASE.codeHours, 72);
  assert.deepEqual(BASE.prizes.map((p) => [p.rank, p.bp, p.stock, p.amountOff, p.coupon]), [
    [1, 200, 3, 20000, 'slot_nenmatsu_1'], [2, 800, 10, 10000, 'slot_nenmatsu_2'], [3, 3000, null, 5000, 'slot_nenmatsu_3']]);
});

test('無い・おかしなキャンペーン名は null（パスをたどらせない）', () => {
  assert.equal(S.loadConfig(CONFIG_DIR, 'nope'), null);
  assert.equal(S.loadConfig(CONFIG_DIR, '../vercel'), null);
  assert.equal(S.loadConfig(CONFIG_DIR, undefined), null);
});

test('roll → 等: 境目どおり', () => {
  const at = (n) => S.rankFromRoll(BASE, n);
  assert.deepEqual([0, 199, 200, 999, 1000, 3999, 4000, 9999].map(at), [1, 1, 2, 2, 3, 3, 0, 0]);
});

test('コードの形: NENMATSU-<等>-<紛らわしい字なしの 6 文字>', () => {
  for (let i = 0; i < 200; i++) assert.match(S.makeCode('NENMATSU', 2), CODE_RE(2));
});

/* ---------- GET ---------- */
test('GET: はじめは残り 3・在庫は設定どおり・best なし・確率や Stripe の ID は出さない', async () => {
  const { svc } = setup();
  const r = await state(svc, A);
  assert.equal(r.status, 200);
  assert.deepEqual(r.body, { ok: true, closed: false, start: BASE.start, end: BASE.end, daily: 3, left: 3,
    stock: { 1: 3, 2: 10 }, best: null });
  const s = JSON.stringify(r.body);
  assert.ok(!/prob|coupon|slot_nenmatsu|promo_|bp/.test(s), s);
});

test('GET: player が無い・おかしい → bad_player', async () => {
  const { svc } = setup();
  for (const p of [undefined, '', 'abc', '11111111-1111-1111-8111-111111111111']) {
    const r = await state(svc, p);
    assert.equal(r.status, 400);
    assert.deepEqual(r.body, { ok: false, error: 'bad_player' });
  }
});

/* ---------- 1 日 3 回・日付の切り替わり・IP ---------- */
test('1 日 3 回: 4 回目は limit・回数は使わない', async () => {
  const { svc, stripeApi } = setup();
  for (let i = 0; i < 3; i++) {
    const r = await spin(svc, A);
    assert.equal(r.status, 200);
    assert.deepEqual(r.body, { ok: true, rank: 0, left: 2 - i, stock: { 1: 3, 2: 10 }, best: null, replaced: null, kept: false });
  }
  const r = await spin(svc, A);
  assert.equal(r.status, 409);
  assert.deepEqual(r.body, { ok: false, error: 'limit' });
  assert.equal((await state(svc, A)).body.left, 0);
  assert.equal(stripeApi.requests.length, 0);
});

test('日本時間の 0 時で 3 回に戻る（UTC の 0 時＝日本の 9 時では戻らない）', async () => {
  const { svc, setNow } = setup({ now: T('2026-12-08T23:59:58+09:00') });
  for (let i = 0; i < 3; i++) assert.equal((await spin(svc, A)).status, 200);
  assert.equal((await spin(svc, A)).body.error, 'limit');
  setNow(T('2026-12-09T00:00:01+09:00'));
  assert.equal((await state(svc, A)).body.left, 3);
  const r = await spin(svc, A);
  assert.equal(r.status, 200);
  assert.equal(r.body.left, 2);
  await spin(svc, A); await spin(svc, A);
  setNow(T('2026-12-09T09:00:01+09:00')); // UTC では日付が変わった
  assert.equal((await spin(svc, A)).body.error, 'limit');
});

test('回数の鍵は日本時間の日付つき・2 日で消える', async () => {
  const { svc, redis } = setup({ now: T('2026-12-08T00:30:00+09:00') });
  await spin(svc, A, '198.51.100.7');
  assert.equal(redis.data.get('slot:nenmatsu:spins:2026-12-08:' + A), '1');
  assert.equal(redis.data.get('slot:nenmatsu:ipspins:2026-12-08:198.51.100.7'), '1');
  assert.equal(redis.ttl.get('slot:nenmatsu:spins:2026-12-08:' + A), 172800);
  assert.equal(redis.ttl.get('slot:nenmatsu:ipspins:2026-12-08:198.51.100.7'), 172800);
});

test('IP ごとに 1 日 9 回: 10 回目は ip_limit・別の IP は回せる', async () => {
  const { svc } = setup();
  const ip = '203.0.113.9';
  let n = 0;
  for (let p = 0; p < 4 && n < 9; p++) {
    for (let i = 0; i < 3 && n < 9; i++, n++) assert.equal((await spin(svc, P[p], ip)).status, 200);
  }
  const r = await spin(svc, P[3], ip);
  assert.equal(r.status, 429);
  assert.deepEqual(r.body, { ok: false, error: 'ip_limit' });
  assert.equal((await state(svc, P[3])).body.left, 3, 'ip_limit では本人の回数を使わない');
  assert.equal((await spin(svc, P[3], '203.0.113.10')).status, 200);
});

/* ---------- 当たり・コード ---------- */
test('3 位: Stripe に 1 回限り・72 時間のコードを作る・在庫（無制限）は変わらない', async () => {
  const N0 = T('2026-12-07T09:00:00+09:00'); // 72 時間後が終わりより前
  const { svc, next, stripeApi, redis } = setup({ now: N0 });
  next(3);
  const r = await spin(svc, A);
  assert.equal(r.status, 200);
  assert.equal(r.body.rank, 3);
  assert.equal(r.body.kept, false);
  assert.equal(r.body.replaced, null);
  assert.equal(r.body.left, 2);
  assert.deepEqual(r.body.stock, { 1: 3, 2: 10 });
  assert.match(r.body.best.code, CODE_RE(3));
  assert.equal(r.body.best.rank, 3);
  const exp = Math.floor((N0 + 72 * 3600000) / 1000) * 1000;
  assert.ok(exp < T(BASE.end));
  assert.equal(r.body.best.expiresAt, exp);
  assert.deepEqual(Object.keys(r.body).sort(), ['best', 'kept', 'left', 'ok', 'rank', 'replaced', 'stock']);
  assert.deepEqual(Object.keys(r.body.best).sort(), ['code', 'expiresAt', 'rank']);

  assert.equal(stripeApi.requests.length, 1);
  const q = stripeApi.requests[0];
  assert.equal(q.method, 'POST');
  assert.equal(q.path, '/v1/promotion_codes');
  assert.equal(q.auth, 'Bearer ' + KEY);
  assert.equal(q.version, S.STRIPE_VERSION);
  assert.equal(q.form['promotion[type]'], 'coupon');
  assert.equal(q.form['promotion[coupon]'], 'slot_nenmatsu_3');
  assert.equal(q.form.code, r.body.best.code);
  assert.equal(q.form.max_redemptions, '1');
  assert.equal(q.form.expires_at, String(exp / 1000));
  assert.equal(q.form['metadata[campaign]'], 'nenmatsu');
  assert.equal(q.form['metadata[rank]'], '3');
  assert.equal(q.form['metadata[player]'], A);

  // 保存: best（プロモーションコードの ID も）・寿命は終わり＋7 日まで・ロックは外れている
  const best = redis.data.get('slot:nenmatsu:best:' + A);
  assert.equal(best.get('rank'), '3');
  assert.equal(best.get('promo'), 'promo_fake1');
  const ttl = redis.ttl.get('slot:nenmatsu:best:' + A);
  assert.equal(ttl, Math.ceil((T(BASE.end) + 7 * 86400000 - N0) / 1000));
  assert.equal(redis.data.has('slot:nenmatsu:lock:' + A), false);

  const g = await state(svc, A);
  assert.deepEqual(g.body.best, r.body.best);
  assert.equal(g.body.left, 2);
});

test('コードの期限は 72 時間とキャンペーンの終わりの早いほう', async () => {
  const now = T(BASE.end) - 3600000;
  const { svc, next } = setup({ now });
  next(3);
  const r = await spin(svc, A);
  assert.equal(r.body.best.expiresAt, Math.floor(T(BASE.end) / 1000) * 1000);
});

test('1 位: 在庫が 3 → 2 に減る', async () => {
  const { svc, next } = setup();
  next(1);
  const r = await spin(svc, A);
  assert.equal(r.body.rank, 1);
  assert.match(r.body.best.code, CODE_RE(1));
  assert.deepEqual(r.body.stock, { 1: 2, 2: 10 });
  assert.deepEqual((await state(svc, P[1])).body.stock, { 1: 2, 2: 10 });
});

/* ---------- 在庫切れは下の等へ ---------- */
test('在庫切れ: 1 位 → 2 位 → 3 位、3 位も切れていれば はずれ', async () => {
  const cfg = withConfig({ prizes: [
    { rank: 1, prob: 0.02, stock: 1, amountOff: 20000, coupon: 'slot_nenmatsu_1' },
    { rank: 2, prob: 0.08, stock: 1, amountOff: 10000, coupon: 'slot_nenmatsu_2' },
    { rank: 3, prob: 0.30, stock: 1, amountOff: 5000, coupon: 'slot_nenmatsu_3' },
  ] });
  const { svc, next } = setup({ config: cfg });
  next(1, 1, 1, 1, 2, 3);
  assert.equal((await spin(svc, P[0])).body.rank, 1);
  const r2 = await spin(svc, P[1]);
  assert.equal(r2.body.rank, 2);
  assert.match(r2.body.best.code, CODE_RE(2));
  const r3 = await spin(svc, P[2]);
  assert.equal(r3.body.rank, 3);
  assert.deepEqual(r3.body.stock, { 1: 0, 2: 0, 3: 0 });
  for (const p of [P[3], P[4], P[5]]) {
    const r = await spin(svc, p);
    assert.equal(r.body.rank, 0);
    assert.equal(r.body.best, null);
  }
});

test('同時に 10 人が 1 位を引いても在庫を超えない（1 位 3・2 位 7）', async () => {
  const { svc, next, redis, stripeApi } = setup();
  redis.delay = 3;
  stripeApi.delay = 5;
  next(...Array(20).fill(1));
  const first = await Promise.all(P.slice(0, 10).map((p, i) => spin(svc, p, '203.0.113.' + i)));
  const ranks = first.map((r) => r.body.rank).sort();
  assert.deepEqual(ranks, [1, 1, 1, 2, 2, 2, 2, 2, 2, 2]);
  assert.equal(stripeApi.activeCodes().length, 10);
  // もう 10 回（2 位の残り 3・あとは 3 位。1 位・2 位を持っている人は kept）
  const fresh = Array.from({ length: 10 }, (_, i) => 'dddddddd-dddd-4ddd-8ddd-' + String(i).padStart(12, '0'));
  const second = await Promise.all(fresh.map((p, i) => spin(svc, p, '198.51.100.' + i)));
  assert.deepEqual(second.map((r) => r.body.rank).sort(), [2, 2, 2, 3, 3, 3, 3, 3, 3, 3]);
  assert.deepEqual((await state(svc, A)).body.stock, { 1: 0, 2: 0 });
});

test('同じ人が同時に 10 回押しても 3 回を超えない・コードは 1 つ', async () => {
  const { svc, next, redis, stripeApi } = setup();
  redis.delay = 2;
  stripeApi.delay = 5;
  next(...Array(10).fill(3));
  const rs = await Promise.all(Array.from({ length: 10 }, () => spin(svc, A)));
  const oks = rs.filter((r) => r.body.ok);
  assert.ok(oks.length <= 3, 'ok ' + oks.length);
  rs.filter((r) => !r.body.ok).forEach((r) => assert.ok(['limit', 'try_again'].includes(r.body.error), r.body.error));
  assert.ok(Number(redis.data.get('slot:nenmatsu:spins:2026-12-08:' + A)) <= 3);
  assert.equal(stripeApi.activeCodes().length, 1);
});

test('Stripe を待っている間に同じ人が押す → try_again・回数は使わない', async () => {
  const { svc, next, stripeApi } = setup();
  stripeApi.delay = 30;
  next(3, 0);
  const p1 = spin(svc, A);
  await new Promise((res) => setTimeout(res, 5));
  const r2 = await spin(svc, A);
  assert.equal(r2.status, 503);
  assert.deepEqual(r2.body, { ok: false, error: 'try_again' });
  const r1 = await p1;
  assert.equal(r1.body.rank, 3);
  assert.equal(r1.body.left, 2);
  assert.equal((await state(svc, A)).body.left, 2);
});

/* ---------- いちばん良い 1 つだけ持つ ---------- */
test('良い等が出たら新しいコードに替え、古いコードは Stripe で無効に', async () => {
  const { svc, next, stripeApi } = setup();
  next(3, 1);
  const r1 = await spin(svc, A);
  const r2 = await spin(svc, A);
  assert.equal(r2.body.rank, 1);
  assert.equal(r2.body.kept, false);
  assert.deepEqual(r2.body.replaced, { rank: 3, code: r1.body.best.code });
  assert.match(r2.body.best.code, CODE_RE(1));
  assert.deepEqual(r2.body.stock, { 1: 2, 2: 10 });
  const codes = [...stripeApi.codes.values()];
  assert.equal(codes.find((c) => c.code === r1.body.best.code).active, false);
  assert.equal(codes.find((c) => c.code === r2.body.best.code).active, true);
  const upd = stripeApi.requests.find((q) => q.path === '/v1/promotion_codes/promo_fake1');
  assert.equal(upd.form.active, 'false');
  assert.deepEqual((await state(svc, A)).body.best, r2.body.best);
});

test('同じ等・下の等 → kept（コードも在庫も使わない）・はずれは kept ではない', async () => {
  const { svc, next, stripeApi } = setup();
  next(2, 2, 3);
  const r1 = await spin(svc, A);
  assert.equal(r1.body.rank, 2);
  const before = stripeApi.requests.length;
  const r2 = await spin(svc, A);
  assert.deepEqual(r2.body, { ok: true, rank: 2, left: 1, stock: { 1: 3, 2: 9 }, best: r1.body.best, replaced: null, kept: true });
  const r3 = await spin(svc, A);
  assert.deepEqual(r3.body, { ok: true, rank: 3, left: 0, stock: { 1: 3, 2: 9 }, best: r1.body.best, replaced: null, kept: true });
  assert.equal(stripeApi.requests.length, before);
  const { svc: svc2, next: next2 } = setup();
  next2(3, 0);
  await spin(svc2, A);
  const m = await spin(svc2, A);
  assert.equal(m.body.rank, 0);
  assert.equal(m.body.kept, false);
  assert.equal(m.body.best.rank, 3);
});

test('1 位を持っている人がまた 1 位 → kept・1 位の在庫は減らない', async () => {
  const { svc, next } = setup();
  next(1, 1);
  await spin(svc, A);
  const r = await spin(svc, A);
  assert.equal(r.body.kept, true);
  assert.equal(r.body.rank, 1);
  assert.deepEqual(r.body.stock, { 1: 2, 2: 10 });
});

/* ---------- 失敗 ---------- */
test('Stripe が失敗 → try_again・回数も在庫も戻す・続けて回せる', async () => {
  const { svc, next, stripeApi, redis } = setup();
  stripeApi.fail = 'create';
  next(1);
  const r = await spin(svc, A);
  assert.equal(r.status, 503);
  assert.deepEqual(r.body, { ok: false, error: 'try_again' });
  const g = await state(svc, A);
  assert.equal(g.body.left, 3);
  assert.deepEqual(g.body.stock, { 1: 3, 2: 10 });
  assert.equal(g.body.best, null);
  assert.equal(redis.data.get('slot:nenmatsu:ipspins:2026-12-08:203.0.113.1'), '0');
  assert.equal(redis.data.has('slot:nenmatsu:lock:' + A), false);
  stripeApi.fail = null;
  next(1);
  const ok = await spin(svc, A);
  assert.equal(ok.body.rank, 1);
  assert.equal(ok.body.left, 2);
});

test('Stripe の失敗でも鍵の値はどこにも出さない（応答・ログ）', async () => {
  const { svc, next, stripeApi } = setup();
  stripeApi.fail = 'create';
  next(1);
  const logs = [];
  const orig = console.error;
  console.error = (...a) => logs.push(a.map(String).join(' '));
  try { await spin(svc, A); } finally { console.error = orig; }
  assert.ok(logs.length >= 1);
  assert.ok(!logs.join('\n').includes(KEY));
});

test('古いコードの無効化だけ失敗 → 新しいコードは渡す・古いコードは orphans に残す', async () => {
  const { svc, next, stripeApi, redis } = setup();
  next(3, 2);
  const r1 = await spin(svc, A);
  stripeApi.fail = 'update';
  const orig = console.error;
  console.error = () => {};
  let r2;
  try { r2 = await spin(svc, A); } finally { console.error = orig; }
  assert.equal(r2.status, 200);
  assert.equal(r2.body.rank, 2);
  assert.deepEqual(r2.body.replaced, { rank: 3, code: r1.body.best.code });
  const orphans = redis.data.get('slot:nenmatsu:orphans').map((s) => JSON.parse(s));
  assert.equal(orphans.length, 1);
  assert.equal(orphans[0].promo, 'promo_fake1');
  assert.equal(orphans[0].player, A);
});

test('コードを作った後に保存で失敗 → 新しいコードを無効にして回数と在庫を戻す（try_again）', async () => {
  const { svc, next, stripeApi, redis } = setup();
  next(2);
  const pipe = redis.pipeline.bind(redis);
  let failed = false;
  redis.pipeline = async (cmds) => {
    if (!failed && cmds[0][0] === 'HSET') { failed = true; throw new Error('redis down'); }
    return pipe(cmds);
  };
  const orig = console.error;
  console.error = () => {};
  let r;
  try { r = await spin(svc, A); } finally { console.error = orig; }
  assert.equal(r.status, 503);
  assert.equal(r.body.error, 'try_again');
  assert.equal(stripeApi.activeCodes().length, 0);
  const g = await state(svc, A);
  assert.equal(g.body.left, 3);
  assert.deepEqual(g.body.stock, { 1: 3, 2: 10 });
  assert.equal(g.body.best, null);
});

test('Redis が落ちている → server_error', async () => {
  const { svc, redis } = setup();
  redis.failNext = 1;
  const orig = console.error;
  console.error = () => {};
  let r;
  try { r = await spin(svc, A); } finally { console.error = orig; }
  assert.equal(r.status, 500);
  assert.deepEqual(r.body, { ok: false, error: 'server_error' });
});

/* ---------- 期間・入力 ---------- */
test('始まる前・終わった後 → closed（GET は closed:true）', async () => {
  for (const t of [T(BASE.start) - 1000, T(BASE.end) + 1000]) {
    const { svc, redis } = setup({ now: t });
    const r = await spin(svc, A);
    assert.equal(r.status, 403);
    assert.deepEqual(r.body, { ok: false, error: 'closed' });
    const g = await state(svc, A);
    assert.equal(g.body.closed, true);
    assert.equal(redis.calls.filter((c) => c[0] === 'EVAL').length, 0);
  }
  const { svc } = setup({ now: T(BASE.start) });
  assert.equal((await spin(svc, A)).status, 200);
  const { svc: svc2 } = setup({ now: T(BASE.end) });
  assert.equal((await spin(svc2, A)).status, 200);
});

test('おかしな player → bad_player・大文字の UUID は小文字にそろえる', async () => {
  const { svc, redis } = setup();
  for (const p of [undefined, 'abc', 123, A + 'x']) {
    const r = await spin(svc, p);
    assert.equal(r.status, 400);
    assert.deepEqual(r.body, { ok: false, error: 'bad_player' });
  }
  assert.equal((await spin(svc, A.toUpperCase())).status, 200);
  assert.equal(redis.data.get('slot:nenmatsu:spins:2026-12-08:' + A), '1');
});

test('壊れたリクエスト → bad_request', async () => {
  const { svc } = setup();
  const H = (req) => S.handle(svc, req);
  assert.deepEqual((await H({ method: 'POST', body: null })).body, { ok: false, error: 'bad_request' });
  assert.deepEqual((await H({ method: 'POST', body: '{oops' })).body, { ok: false, error: 'bad_request' });
  assert.deepEqual((await H({ method: 'POST', body: { action: 'cheat', player: A } })).body, { ok: false, error: 'bad_request' });
  const j = await H({ method: 'POST', body: JSON.stringify({ action: 'spin', player: A }), ip: '203.0.113.1' });
  assert.equal(j.status, 200);
  const put = await H({ method: 'PUT', body: {} });
  assert.equal(put.status, 405);
  assert.deepEqual(put.body, { ok: false, error: 'bad_request' });
});

test('IP の取り出し: x-forwarded-for の 1 つ目 → x-real-ip → unknown', () => {
  assert.equal(S.clientIp({ 'x-forwarded-for': '203.0.113.5, 10.0.0.1' }), '203.0.113.5');
  assert.equal(S.clientIp({ 'x-forwarded-for': '2001:db8::1' }), '2001:db8::1');
  assert.equal(S.clientIp({ 'x-real-ip': '198.51.100.2' }), '198.51.100.2');
  assert.equal(S.clientIp({ 'x-forwarded-for': 'evil key:*' }), 'unknown');
  assert.equal(S.clientIp({}), 'unknown');
});

/* ---------- 入口（api/slot.js） ---------- */
function fakeRes() {
  return { statusCode: 0, headers: {}, body: '', setHeader(k, v) { this.headers[k.toLowerCase()] = v; }, end(b) { this.body = b; } };
}
test('入口: 環境変数（Redis・STRIPE_SECRET_KEY）が無い → 500 server_error', async () => {
  const handler = require('../../api/slot.js');
  const keep = { ...process.env };
  try {
    process.env.KV_REST_API_URL = 'https://example.invalid';
    process.env.KV_REST_API_TOKEN = 'x';
    delete process.env.STRIPE_SECRET_KEY;
    const res = fakeRes();
    await handler({ method: 'GET', query: { player: A }, headers: {} }, res);
    assert.equal(res.statusCode, 500);
    assert.deepEqual(JSON.parse(res.body), { ok: false, error: 'server_error' });
    assert.equal(res.headers['cache-control'], 'no-store');
  } finally {
    process.env = keep;
  }
});

test('入口: 本番の設定ファイルを読める（nenmatsu）', () => {
  assert.ok(S.loadConfig(path.join(__dirname, '..', '..', 'slot', 'config'), require('../../api/slot.js').CAMPAIGN));
});

test('stripeRest: 送る形（form・Bearer・版）と失敗の扱い', async () => {
  const st = new FakeStripe();
  const c = S.stripeRest(KEY, st.fetch);
  const pc = await c.createPromotionCode({ coupon: 'slot_nenmatsu_2', code: 'NENMATSU-2-ABCDEF', expiresAt: 1800000000,
    metadata: { campaign: 'nenmatsu', rank: 2, player: A } });
  assert.equal(pc.id, 'promo_fake1');
  await c.deactivatePromotionCode(pc.id);
  assert.equal(st.codes.get(pc.id).active, false);
  st.fail = 'all';
  await assert.rejects(() => c.createPromotionCode({ coupon: 'x', code: 'y', expiresAt: 1, metadata: {} }), (e) => !String(e.message).includes(KEY));
});

/* ---------- scripts/slot/stripe-setup.js ---------- */
test('setup: 既にあるクーポンの確かめ（金額・円・once・フル買切りだけ）', () => {
  const { couponProblems } = require('../../scripts/slot/stripe-setup.js');
  const prize = BASE.prizes[0];
  const good = { amount_off: 20000, currency: 'jpy', duration: 'once', valid: true, applies_to: { products: ['prod_full'] } };
  assert.deepEqual(couponProblems(good, prize, 'prod_full'), []);
  assert.equal(couponProblems(Object.assign({}, good, { amount_off: 10000 }), prize, 'prod_full').length, 1);
  assert.equal(couponProblems(Object.assign({}, good, { applies_to: null }), prize, 'prod_full').length, 1);
  assert.equal(couponProblems(Object.assign({}, good, { applies_to: { products: ['prod_full', 'prod_base'] } }), prize, 'prod_full').length, 1);
});

test('setup: フル買切りの商品は Price の lookup_key で探す（GET の形）', async () => {
  const { findProductId } = require('../../scripts/slot/stripe-setup.js');
  const seen = [];
  const api = S.stripeRest(KEY, async (url, init) => {
    seen.push({ url, init });
    return { ok: true, status: 200, json: async () => ({ data: [{ id: 'price_x', lookup_key: 'xtp3_full', product: 'prod_full', unit_amount: 30000 }] }) };
  });
  const r = await findProductId(api, 'xtp3_full');
  assert.deepEqual(r, { productId: 'prod_full', priceId: 'price_x', amount: 30000 });
  const u = new URL(seen[0].url);
  assert.equal(u.pathname, '/v1/prices');
  assert.equal(u.searchParams.get('lookup_keys[0]'), 'xtp3_full');
  assert.equal(u.searchParams.get('active'), 'true');
  assert.equal(seen[0].init.method, 'GET');
  assert.equal(seen[0].init.body, undefined);
});

/*
Version History
- ver1.0 (2026-12-07): 新規
*/
