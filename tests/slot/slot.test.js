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

// roll（0〜9999）の代表値は設定の bp から作る（dev_server.js の ROLL_OF と同じ）。
// 今の設定では 1位 [0,3333)・2位 [3333,4133)・3位 [4133,7133)・はずれ [7133,10000)
const BP = BASE.prizes.map((p) => p.bp);
const ROLL = { 1: 0, 2: BP[0], 3: BP[0] + BP[1], 0: S.ROLL_MAX - 1 };
const D1 = T('2026-12-12T12:00:00+09:00'); // 延長後の 1 日目（再開の日）
const D2 = T('2026-12-13T12:00:00+09:00');
const D3 = T('2026-12-14T12:00:00+09:00');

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
// 在庫の数だけ替えた設定（確率・クーポン・guarantee は今の設定のまま）
const withStock = (...stocks) => withConfig({
  prizes: BASE.raw.prizes.map((p, i) => Object.assign({}, p, { stock: stocks[i] === undefined ? null : stocks[i] })),
});
const OLD3 = withStock(3, 10); // 在庫 1 位 3・2 位 10（数の決まったテスト用）
const seedBest = (redis, player, rank, expiresAt, promo) => redis.data.set('slot:nenmatsu:best:' + player, new Map([
  ['rank', String(rank)], ['code', 'NENMATSU-' + rank + '-ZZZZZZ'], ['promo', promo || 'promo_old'],
  ['expiresAt', String(expiresAt)], ['at', '1']]));
const CODE_RE = (rank) => new RegExp('^NENMATSU-' + rank + '-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{6}$');

/* ---------- 設定 ---------- */
test('nenmatsu の設定: 期間（12/14 まで延長）・1 日 3 回・IP 9 回・在庫・確率・クーポン ID・在庫の版・6 回目', () => {
  assert.equal(BASE.campaign, 'nenmatsu');
  assert.equal(BASE.start, '2026-12-07T00:00:00+09:00');
  assert.equal(BASE.end, '2026-12-14T23:59:59+09:00');
  assert.equal(BASE.dailySpins, 3);
  assert.equal(BASE.ipDailySpins, 9);
  assert.equal(BASE.codeHours, 72);
  assert.deepEqual(BASE.prizes.map((p) => [p.rank, p.bp, p.stock, p.amountOff, p.coupon]), [
    [1, 3333, 10, 20000, 'slot_nenmatsu_1'], [2, 800, 9, 10000, 'slot_nenmatsu_2'], [3, 3000, null, 5000, 'slot_nenmatsu_3']]);
  assert.equal(BASE.stockEpoch, 2);
  assert.deepEqual(BASE.guarantee, { spin: 6, rank: 1 });
});

test('設定: stockEpoch（無ければ 1・正の整数だけ）と guarantee（無ければ無し・spin は正の整数・rank は実在する等）', () => {
  const raw = () => JSON.parse(JSON.stringify(BASE.raw));
  const bare = raw();
  delete bare.stockEpoch;
  delete bare.guarantee;
  const n = S.normalizeConfig(bare);
  assert.equal(n.stockEpoch, 1);
  assert.equal(n.guarantee, null);
  assert.equal(withConfig({ stockEpoch: null, guarantee: null }).stockEpoch, 1);
  assert.equal(withConfig({ guarantee: null }).guarantee, null);
  assert.equal(withConfig({ stockEpoch: 3 }).stockEpoch, 3);
  assert.deepEqual(withConfig({ guarantee: { spin: 2, rank: 3 } }).guarantee, { spin: 2, rank: 3 });
  for (const bad of [0, -1, 1.5, '2', true]) assert.equal(withConfig({ stockEpoch: bad }), null, 'stockEpoch ' + bad);
  for (const bad of [{ spin: 0, rank: 1 }, { spin: 6, rank: 0 }, { spin: 6, rank: 4 }, { spin: '6', rank: 1 }, { spin: 6 },
    { spin: 6.5, rank: 1 }, 'x', [], 6]) {
    assert.equal(withConfig({ guarantee: bad }), null, 'guarantee ' + JSON.stringify(bad));
  }
});

test('無い・おかしなキャンペーン名は null（パスをたどらせない）', () => {
  assert.equal(S.loadConfig(CONFIG_DIR, 'nope'), null);
  assert.equal(S.loadConfig(CONFIG_DIR, '../vercel'), null);
  assert.equal(S.loadConfig(CONFIG_DIR, undefined), null);
});

test('roll → 等: 境目どおり（1 位 3333・2 位 800・3 位 3000・はずれ 2867）', () => {
  const at = (n) => S.rankFromRoll(BASE, n);
  assert.deepEqual([0, 3332, 3333, 4132, 4133, 7132, 7133, 9999].map(at), [1, 1, 2, 2, 3, 3, 0, 0]);
  assert.deepEqual([ROLL[1], ROLL[2], ROLL[3], ROLL[0]].map(at), [1, 2, 3, 0]);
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
    stock: { 1: 10, 2: 9 }, best: null });
  const s = JSON.stringify(r.body);
  assert.ok(!/prob|coupon|slot_nenmatsu|promo_|bp|total|guarantee|epoch/.test(s), s);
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
    assert.deepEqual(r.body, { ok: true, rank: 0, left: 2 - i, stock: { 1: 10, 2: 9 }, best: null, replaced: null, kept: false });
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
  assert.deepEqual(r.body.stock, { 1: 10, 2: 9 });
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
  const { svc, next } = setup({ config: OLD3 });
  next(1);
  const r = await spin(svc, A);
  assert.equal(r.body.rank, 1);
  assert.match(r.body.best.code, CODE_RE(1));
  assert.deepEqual(r.body.stock, { 1: 2, 2: 10 });
  assert.deepEqual((await state(svc, P[1])).body.stock, { 1: 2, 2: 10 });
});

/* ---------- 在庫切れは下の等へ ---------- */
test('在庫切れ: 1 位 → 2 位 → 3 位、3 位も切れていれば はずれ', async () => {
  const { svc, next } = setup({ config: withStock(1, 1, 1) });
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
  const { svc, next, redis, stripeApi } = setup({ config: OLD3 });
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
  const { svc, next, stripeApi } = setup({ config: OLD3 });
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
  const { svc, next, stripeApi } = setup({ config: OLD3 });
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
  const { svc, next } = setup({ config: OLD3 });
  next(1, 1);
  await spin(svc, A);
  const r = await spin(svc, A);
  assert.equal(r.body.kept, true);
  assert.equal(r.body.rank, 1);
  assert.deepEqual(r.body.stock, { 1: 2, 2: 10 });
});

/* ---------- 失敗 ---------- */
test('Stripe が失敗 → try_again・回数も在庫も戻す・続けて回せる', async () => {
  const { svc, next, stripeApi, redis } = setup({ config: OLD3 });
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
  const { svc, next, stripeApi, redis } = setup({ config: OLD3 });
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

test('延長後の期間: 12/14 23:59:59 は回せる・12/15 00:00:00 は closed', async () => {
  const open = setup({ now: T('2026-12-14T23:59:59+09:00') });
  assert.equal((await spin(open.svc, A)).status, 200);
  assert.equal((await state(open.svc, A)).body.closed, false);
  const shut = setup({ now: T('2026-12-15T00:00:00+09:00') });
  assert.deepEqual((await spin(shut.svc, A)).body, { ok: false, error: 'closed' });
  assert.equal((await state(shut.svc, A)).body.closed, true);
});

/* ---------- 延長（12/12〜）: 通算 6 回目は 1 位・期限切れのコード・在庫の鍵の版 ---------- */
test('通算 5 回目までは roll どおり・6 回目（2 日目の 3 回目）は はずれの roll でも 1 位・7 回目以降は kept', async () => {
  const { svc, next, setNow, redis } = setup({ now: D1 });
  next(0, 3, 0, 2, 0, 0, 0);
  const got = [];
  for (let i = 0; i < 3; i++) got.push((await spin(svc, A)).body);
  setNow(D2);
  for (let i = 0; i < 3; i++) got.push((await spin(svc, A)).body);
  assert.deepEqual(got.map((b) => [b.rank, b.kept]), [[0, false], [3, false], [0, false], [2, false], [0, false], [1, false]]);
  assert.deepEqual(got[5].replaced, { rank: 2, code: got[3].best.code });
  assert.match(got[5].best.code, CODE_RE(1));
  assert.deepEqual(got[5].stock, { 1: 9, 2: 8 });
  assert.equal(got[5].left, 0);
  // 返りの形は前と同じ（通算の回数・guarantee は出さない）
  assert.deepEqual(Object.keys(got[5]).sort(), ['best', 'kept', 'left', 'ok', 'rank', 'replaced', 'stock']);
  assert.ok(!/total|guarantee|epoch/.test(JSON.stringify(got)));
  setNow(D3);
  const r7 = (await spin(svc, A)).body;
  assert.deepEqual([r7.rank, r7.kept, r7.replaced], [1, true, null]);
  assert.deepEqual(r7.best, got[5].best);
  assert.deepEqual(r7.stock, { 1: 9, 2: 8 });
  assert.equal(redis.data.get('slot:nenmatsu:total:' + A), '7');
  const g = (await state(svc, A)).body;
  assert.deepEqual(Object.keys(g).sort(), ['best', 'closed', 'daily', 'end', 'left', 'ok', 'start', 'stock']);
});

test('6 回目の判定は「通算 6 以上」: 2 位・3 位の roll でも 1 位・guarantee が無い設定では roll どおり', async () => {
  const { svc, next, setNow } = setup({ now: D1 });
  next(0, 0, 0, 0, 0, 2);
  for (let i = 0; i < 3; i++) await spin(svc, A);
  setNow(D2);
  await spin(svc, A); await spin(svc, A);
  assert.equal((await spin(svc, A)).body.rank, 1, '6 回目に 2 位の roll → 1 位');
  const off = setup({ config: withConfig({ guarantee: null }), now: D1 });
  for (let i = 0; i < 3; i++) await spin(off.svc, A);
  off.setNow(D2);
  const rs = [];
  for (let i = 0; i < 3; i++) rs.push((await spin(off.svc, A)).body.rank);
  assert.deepEqual(rs, [0, 0, 0]);
});

test('通算の回数: 鍵は slot:<c>:total:<player>・寿命は終わり＋7 日・limit／ip_limit／busy では数えない', async () => {
  const { svc, redis } = setup({ now: D1 });
  for (let i = 0; i < 3; i++) await spin(svc, A);
  assert.equal((await spin(svc, A)).body.error, 'limit');
  assert.equal(redis.data.get('slot:nenmatsu:total:' + A), '3');
  assert.equal(redis.ttl.get('slot:nenmatsu:total:' + A), Math.ceil((T(BASE.end) + 7 * 86400000 - D1) / 1000));
  redis.data.set('slot:nenmatsu:ipspins:2026-12-12:203.0.113.50', '9');
  assert.equal((await spin(svc, P[1], '203.0.113.50')).body.error, 'ip_limit');
  assert.equal(redis.data.has('slot:nenmatsu:total:' + P[1]), false);
  redis.data.set('slot:nenmatsu:lock:' + P[2], '1');
  assert.equal((await spin(svc, P[2])).body.error, 'try_again');
  assert.equal(redis.data.has('slot:nenmatsu:total:' + P[2]), false);
});

test('6 回目で Stripe が失敗 → 回数・通算・在庫を戻す → 次の 1 回も 1 位', async () => {
  const { svc, setNow, stripeApi, redis } = setup({ now: D1 });
  for (let i = 0; i < 3; i++) await spin(svc, A);
  setNow(D2);
  await spin(svc, A); await spin(svc, A);
  stripeApi.fail = 'create';
  const orig = console.error;
  console.error = () => {};
  let r;
  try { r = await spin(svc, A); } finally { console.error = orig; }
  assert.deepEqual(r.body, { ok: false, error: 'try_again' });
  assert.equal(redis.data.get('slot:nenmatsu:total:' + A), '5');
  const g = (await state(svc, A)).body;
  assert.equal(g.left, 1);
  assert.deepEqual(g.stock, { 1: 10, 2: 9 });
  stripeApi.fail = null;
  const ok = (await spin(svc, A)).body;
  assert.equal(ok.rank, 1);
  assert.equal(ok.left, 0);
  assert.deepEqual(ok.stock, { 1: 9, 2: 9 });
  assert.equal(redis.data.get('slot:nenmatsu:total:' + A), '6');
});

test('1 位の在庫が 0 のとき、6 回目は 2 位に落ちる', async () => {
  const { svc, setNow } = setup({ config: withStock(0, 9), now: D1 });
  for (let i = 0; i < 3; i++) await spin(svc, A);
  setNow(D2);
  await spin(svc, A); await spin(svc, A);
  const r = (await spin(svc, A)).body;
  assert.equal(r.rank, 2);
  assert.match(r.best.code, CODE_RE(2));
  assert.deepEqual(r.stock, { 1: 0, 2: 8 });
});

test('期限切れのコードを持つ人が同じ等・下の等を引く → 新しいコード（kept にしない・古いコードは無効にしない）', async () => {
  const { svc, next, redis, stripeApi } = setup({ now: D1 });
  const OLD_END = T('2026-12-10T23:59:59+09:00'); // 延長前に当てたコードの期限
  seedBest(redis, P[0], 2, OLD_END, 'promo_old_a');
  seedBest(redis, P[1], 2, OLD_END, 'promo_old_b');
  stripeApi.fail = 'update'; // 無効化を呼べば失敗して orphans に積まれる → 積まれないことを見る
  next(2, 3);
  const r1 = (await spin(svc, P[0])).body;
  assert.deepEqual([r1.rank, r1.kept, r1.replaced], [2, false, null]);
  assert.match(r1.best.code, CODE_RE(2));
  assert.deepEqual(r1.stock, { 1: 10, 2: 8 });
  const r2 = (await spin(svc, P[1])).body;
  assert.deepEqual([r2.rank, r2.kept, r2.replaced], [3, false, null]);
  assert.match(r2.best.code, CODE_RE(3));
  assert.deepEqual(stripeApi.requests.map((q) => q.path), ['/v1/promotion_codes', '/v1/promotion_codes']);
  assert.equal(redis.data.has('slot:nenmatsu:orphans'), false);
  assert.deepEqual((await state(svc, P[0])).body.best, r1.best);
  assert.equal(redis.data.get('slot:nenmatsu:best:' + P[1]).get('promo'), 'promo_fake2');
});

test('期限の境目: expiresAt が今ちょうど → 切れている扱い（新しいコード）・1 ms でも先 → kept', async () => {
  const { svc, next, redis } = setup({ now: D1 });
  seedBest(redis, P[0], 3, D1);
  seedBest(redis, P[1], 3, D1 + 1);
  next(3, 3);
  const r1 = (await spin(svc, P[0])).body;
  assert.deepEqual([r1.rank, r1.kept, r1.replaced], [3, false, null]);
  assert.match(r1.best.code, CODE_RE(3));
  const r2 = (await spin(svc, P[1])).body;
  assert.deepEqual([r2.rank, r2.kept, r2.replaced], [3, true, null]);
  assert.equal(r2.best.code, 'NENMATSU-3-ZZZZZZ');
});

test('期限内のコードを持つ人が良い等 → 今までどおり replaced・古いコードを無効に', async () => {
  const { svc, next, redis, stripeApi } = setup({ now: D1 });
  seedBest(redis, A, 3, D1 + 3600000, 'promo_live');
  next(2);
  const r = (await spin(svc, A)).body;
  assert.deepEqual(r.replaced, { rank: 3, code: 'NENMATSU-3-ZZZZZZ' });
  assert.ok(stripeApi.requests.some((q) => q.path === '/v1/promotion_codes/promo_live' && q.form.active === 'false'));
});

test('在庫の鍵は stock:2（古い stock に 1 位 2 本が残っていても 10 本から始まる・古い鍵は読まない・触らない）', async () => {
  const { svc, next, redis } = setup({ now: D1 });
  redis.data.set('slot:nenmatsu:stock', new Map([['1', '2'], ['2', '9']]));
  assert.deepEqual((await state(svc, A)).body.stock, { 1: 10, 2: 9 });
  next(1);
  const r = (await spin(svc, A)).body;
  assert.equal(r.rank, 1);
  assert.deepEqual(r.stock, { 1: 9, 2: 9 });
  assert.deepEqual([...redis.data.get('slot:nenmatsu:stock:2')], [['1', '9'], ['2', '9']]);
  assert.deepEqual([...redis.data.get('slot:nenmatsu:stock')], [['1', '2'], ['2', '9']]);
  // epoch 1（書いていない設定）は今の名前のまま
  const bare = JSON.parse(JSON.stringify(BASE.raw));
  delete bare.stockEpoch;
  const one = setup({ config: S.normalizeConfig(bare), now: D1 });
  one.next(1);
  await spin(one.svc, A);
  assert.equal(one.redis.data.get('slot:nenmatsu:stock').get('1'), '9');
  assert.equal(one.redis.data.has('slot:nenmatsu:stock:1'), false);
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

/* ==================== スロット B（キャンペーン market・かならず ¥2,000） ==================== */
const MARKET = S.loadConfig(CONFIG_DIR, 'market');
const SWITCH_FILE = path.join(__dirname, '..', '..', 'assets', 'market-campaign.json');
const M1 = T('2027-01-04T12:00:00+09:00'); // 始まる日
const M2 = T('2027-01-05T00:00:00+09:00');
const DAY = 86400000;
const WATCH = 30000;                        // 動画を見終わるまで
const SLOT_RE = /^SLOT-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{8}$/;
const SW = (patch, top) => Object.assign({
  on: true, slot: Object.assign({ on: true, start: '2027-01-04T00:00:00+09:00', end: null, skus: ['xtp3_base', 'spike_base'] }, patch),
}, top);

function market(opts) {
  const o = opts || {};
  const redis = o.redis || new FakeRedis();
  const stripeApi = o.stripeApi || new FakeStripe();
  let now = o.now == null ? M1 : o.now;
  let sw = S.normalizeSwitch(o.sw === undefined ? SW() : o.sw, 'slot');
  const make = () => S.makeService({ config: o.config || MARKET, redis, stripe: S.stripeRest(KEY, stripeApi.fetch), now: () => now, switch: sw });
  let svc = make();
  const call = (action, player, ip) => S.handle(svc, { method: 'POST', body: { campaign: 'market', action, player }, ip: ip || '203.0.113.1' });
  return {
    redis, stripeApi,
    setNow: (t) => { now = t; },
    now: () => now,
    setSwitch: (raw) => { sw = S.normalizeSwitch(raw, 'slot'); svc = make(); },
    state: (p) => S.handle(svc, { method: 'GET', query: { campaign: 'market', player: p || A } }),
    start: (p, ip) => call('start', p || A, ip),
    spin: (p, ip) => call('spin', p || A, ip),
    // 動画を見て回す（見ている 30 秒だけ時計が進む）
    async watchAndSpin(p, ip) {
      const s = await call('start', p || A, ip);
      assert.equal(s.status, 200, JSON.stringify(s.body));
      now += WATCH;
      return call('spin', p || A, ip);
    },
  };
}
async function quiet(fn) {
  const orig = console.error;
  console.error = () => {};
  try { return await fn(); } finally { console.error = orig; }
}

test('market の設定: 1 日 1 回・IP 5 回・¥2,000 の 1 つだけ（100%・在庫なし）・SLOT- 8 文字・3 日後・¥10,000 以上・30 秒', () => {
  assert.equal(MARKET.campaign, 'market');
  assert.equal(MARKET.dailySpins, 1);
  assert.equal(MARKET.ipDailySpins, 5);
  assert.deepEqual(MARKET.prizes.map((p) => [p.rank, p.bp, p.stock, p.amountOff, p.coupon, p.name]),
    [[1, S.ROLL_MAX, null, 2000, 'MARKET_SLOT_2000', 'クーポンスロット ¥2,000引き']]);
  assert.deepEqual([MARKET.codePrefix, MARKET.codeLength, MARKET.codeDays, MARKET.minAmount, MARKET.videoSec, MARKET.switchKey],
    ['SLOT', 8, 3, 10000, 30, 'slot']);
  assert.equal(MARKET.stripeProductLookupKey, '');
  assert.equal(BASE.switchKey, '', '年末はスイッチを見ない');
});

test('market の設定: 全員が同じ額でない形（2 つの賞・100% 未満・在庫つき）や、足りない・おかしい項目は設定ごと null', () => {
  const raw = () => JSON.parse(JSON.stringify(MARKET.raw));
  const w = (patch) => S.normalizeConfig(Object.assign(raw(), patch));
  assert.ok(w({}));
  const p = raw().prizes[0];
  assert.equal(w({ prizes: [Object.assign({}, p, { prob: 0.99 })] }), null);
  assert.equal(w({ prizes: [Object.assign({}, p, { stock: 100 })] }), null);
  assert.equal(w({ prizes: [Object.assign({}, p, { prob: 0.5 }), Object.assign({}, p, { rank: 2, prob: 0.5, amountOff: 500 })] }), null);
  for (const k of ['codeLength', 'codeDays', 'minAmount', 'videoSec']) {
    for (const bad of [undefined, 0, -1, 1.5, '3']) assert.equal(w({ [k]: bad }), null, k + ' ' + bad);
  }
  assert.equal(w({ switch: 'Bad Key' }), null);
});

test('assets/market-campaign.json: 形（on は真偽・bulk と slot）・日本時間・スロットの対象', () => {
  const raw = JSON.parse(require('node:fs').readFileSync(SWITCH_FILE, 'utf8'));
  assert.deepEqual(Object.keys(raw), ['on', 'bulk', 'slot']);
  assert.equal(typeof raw.on, 'boolean');
  for (const k of ['bulk', 'slot']) {
    assert.equal(typeof raw[k].on, 'boolean');
    assert.match(raw[k].start, /\+09:00$/);
    if (raw[k].end !== null) { assert.match(raw[k].end, /\+09:00$/); assert.ok(T(raw[k].end) > T(raw[k].start)); }
  }
  assert.deepEqual(raw.slot.skus, ['xtp3_base', 'spike_base']);
  const sw = S.loadSwitch(SWITCH_FILE, 'slot');
  assert.equal(sw.on, raw.on && raw.slot.on);
  assert.equal(sw.start, raw.slot.start);
});

test('スイッチの読み方: 読めない・形が違う → null／どちらかの on が true でない・日時がおかしい → off', () => {
  assert.equal(S.loadSwitch(path.join(__dirname, 'nope.json'), 'slot'), null);
  assert.equal(S.loadSwitch(__filename, 'slot'), null);
  for (const bad of [null, 'x', [], {}, { on: true }, { on: true, slot: 'x' }]) assert.equal(S.normalizeSwitch(bad, 'slot'), null, JSON.stringify(bad));
  assert.equal(S.normalizeSwitch(SW(), 'slot').on, true);
  for (const raw of [SW({}, { on: false }), SW({}, { on: 'true' }), SW({}, { on: undefined }), SW({ on: false }), SW({ on: 1 }),
    SW({ start: 'x' }), SW({ start: null }), SW({ end: 'x' }), SW({ end: undefined })]) {
    assert.equal(S.normalizeSwitch(raw, 'slot').on, false, JSON.stringify(raw));
  }
});

test('market GET: はじめの形（ページが使う項目）・Stripe は呼ばない・中の ID は出さない', async () => {
  const m = market();
  const r = await m.state();
  assert.equal(r.status, 200);
  assert.deepEqual(r.body, { ok: true, closed: false, start: '2027-01-04T00:00:00+09:00', end: null, daily: 1, left: 1, stock: {},
    best: null, gone: null, nextAt: M2, amountOff: 2000, minAmount: 10000, videoSec: 30 });
  assert.equal(m.stripeApi.requests.length, 0);
});

test('market: 動画を見て回すと、かならず ¥2,000・Stripe に 1 回限り／最低 ¥10,000／3 日後 23:59:59 のコードを作る', async () => {
  const m = market();
  const s = await m.start();
  assert.deepEqual(s, { status: 200, body: { ok: true, videoSec: 30, waitMs: 27000 } });
  m.setNow(M1 + WATCH);
  const r = await m.spin();
  assert.equal(r.status, 200);
  const exp = T('2027-01-07T23:59:59+09:00');
  assert.match(r.body.best.code, SLOT_RE);
  assert.deepEqual(r.body, { ok: true, rank: 1, left: 0, stock: {}, best: { rank: 1, code: r.body.best.code, expiresAt: exp },
    replaced: null, kept: false, nextAt: M2, amountOff: 2000, minAmount: 10000 });
  assert.equal(m.stripeApi.requests.length, 1);
  const q = m.stripeApi.requests[0];
  assert.equal(q.method + ' ' + q.path, 'POST /v1/promotion_codes');
  assert.deepEqual(q.form, {
    'promotion[type]': 'coupon', 'promotion[coupon]': 'MARKET_SLOT_2000', code: r.body.best.code, max_redemptions: '1',
    expires_at: String(exp / 1000), 'restrictions[minimum_amount]': '10000', 'restrictions[minimum_amount_currency]': 'jpy',
    'metadata[campaign]': 'market', 'metadata[rank]': '1', 'metadata[player]': A,
  });
  // 保存: 鍵は slot:market:… だけ・ロックと開始時刻は外れている・best は期限＋7 日・その日の発行数を数える
  assert.ok([...m.redis.data.keys()].every((k) => k.startsWith('slot:market:')), [...m.redis.data.keys()].join());
  assert.equal(m.redis.data.has('slot:market:lock:' + A), false);
  assert.equal(m.redis.data.has('slot:market:start:' + A), false);
  assert.equal(m.redis.ttl.get('slot:market:best:' + A), Math.ceil((exp + 7 * DAY - (M1 + WATCH)) / 1000));
  assert.deepEqual([...m.redis.data.get('slot:market:days')], [['2027-01-04', '1']]);
  const g = await m.state();
  assert.deepEqual(g.body.best, r.body.best);
  assert.deepEqual([g.body.left, g.body.gone], [0, null]);
  assert.ok(!/promo_|MARKET_SLOT|coupon|prob|bp|used/.test(JSON.stringify([s.body, r.body, g.body])));
});

test('market: だれが回しても同じ額（抽選しない）', async () => {
  const m = market();
  for (let i = 0; i < P.length; i++) {
    const r = await m.watchAndSpin(P[i], '198.51.100.' + i);
    assert.deepEqual([r.body.rank, r.body.amountOff, r.body.kept], [1, 2000, false]);
  }
  assert.equal(new Set(m.stripeApi.activeCodes().map((c) => c.code)).size, P.length);
  assert.ok(m.stripeApi.activeCodes().every((c) => c.promotion.coupon === 'MARKET_SLOT_2000'));
});

test('market: 期限は回した日（日本時間）の 3 日後 23:59:59（0 時ちょうど・23:59:59・月またぎ・UTC の日付に引かれない）', () => {
  const at = (s) => new Date(S.codeExpiryMs(MARKET, T(s)) + 9 * 3600000).toISOString().slice(0, 19);
  assert.equal(at('2027-01-04T00:00:00+09:00'), '2027-01-07T23:59:59');
  assert.equal(at('2027-01-04T08:59:59+09:00'), '2027-01-07T23:59:59');
  assert.equal(at('2027-01-04T23:59:59+09:00'), '2027-01-07T23:59:59');
  assert.equal(at('2027-01-05T00:00:00+09:00'), '2027-01-08T23:59:59');
  assert.equal(at('2027-01-30T12:00:00+09:00'), '2027-02-02T23:59:59');
  assert.equal(at('2027-12-30T12:00:00+09:00'), '2028-01-02T23:59:59');
});

/* ---------- 動画（start） ---------- */
test('market: start なし・早すぎる → too_early（回数は使わない・Stripe は呼ばない）・動画の秒 − 3 秒から回せる', async () => {
  const m = market();
  const none = await m.spin();
  assert.deepEqual(none, { status: 409, body: { ok: false, error: 'too_early', waitMs: null } });
  await m.start();
  assert.equal(m.redis.ttl.get('slot:market:start:' + A), 3600);
  m.setNow(M1 + 26999);
  const early = await m.spin();
  assert.deepEqual(early, { status: 409, body: { ok: false, error: 'too_early', waitMs: 1 } });
  assert.equal((await m.state()).body.left, 1);
  assert.equal(m.redis.data.has('slot:market:ipspins:2027-01-04:203.0.113.1'), false);
  assert.equal(m.stripeApi.requests.length, 0);
  m.setNow(M1 + 27000);
  assert.equal((await m.spin()).status, 200);
});

test('market: 見直すと数え直し・ほかの人の start では回せない', async () => {
  const m = market();
  await m.start();
  m.setNow(M1 + 20000);
  await m.start();
  m.setNow(M1 + 30000);
  assert.equal((await m.spin()).body.waitMs, 17000);
  assert.equal((await m.spin(P[1], '203.0.113.2')).body.error, 'too_early');
});

/* ---------- 1 日 1 回・持っている間・使った ---------- */
test('market: 持っている間は回せない（start も spin も holding・札の中身つき・翌日も・スイッチの確かめより後）', async () => {
  const m = market();
  const won = (await m.watchAndSpin()).body.best;
  for (const t of [m.now() + 1000, M2, T('2027-01-07T23:59:58+09:00')]) {
    m.setNow(t);
    assert.deepEqual(await m.spin(), { status: 409, body: { ok: false, error: 'holding', best: won } });
    assert.deepEqual(await m.start(), { status: 409, body: { ok: false, error: 'holding', best: won } });
  }
  assert.equal(m.stripeApi.codes.size, 1);
  assert.equal((await m.state()).body.left, 1, '翌日の回数は使っていない');
});

test('market: 期限が切れたら gone=expired・また回せる（23:59:59 ちょうどで切れる）', async () => {
  const m = market();
  const won = (await m.watchAndSpin()).body.best;
  m.setNow(won.expiresAt);
  const before = m.stripeApi.requests.length;
  const g = (await m.state()).body;
  assert.deepEqual([g.best, g.gone, g.left], [null, { reason: 'expired', expiresAt: won.expiresAt }, 1]);
  assert.equal(m.stripeApi.requests.length, before, '期限の切れたコードは Stripe に聞かない');
  const again = await m.watchAndSpin();
  assert.equal(again.status, 200);
  assert.notEqual(again.body.best.code, won.code);
  assert.equal(again.body.replaced, null);
  assert.equal((await m.state()).body.gone, null);
  assert.ok(!m.stripeApi.requests.some((q) => q.form.active === 'false'), '切れたコードは無効化を呼ばない');
});

test('market: 使ったら「持っていない」に直す（gone=used・2 回目からは Stripe に聞かない）・その日は limit・翌日 0 時から回せる', async () => {
  const m = market();
  const won = (await m.watchAndSpin()).body.best;
  m.stripeApi.redeem(won.code);
  const g = (await m.state()).body;
  assert.deepEqual([g.best, g.gone, g.left, g.nextAt], [null, { reason: 'used', expiresAt: won.expiresAt }, 0, M2]);
  const q = m.stripeApi.requests[1];
  assert.deepEqual([q.method, q.path], ['GET', '/v1/promotion_codes/promo_fake1']);
  await m.state();
  assert.equal(m.stripeApi.requests.length, 2);
  assert.deepEqual(await m.start(), { status: 409, body: { ok: false, error: 'limit' } });
  assert.deepEqual(await m.spin(), { status: 409, body: { ok: false, error: 'limit' } });
  m.setNow(M2 - 1);
  assert.equal((await m.start()).body.error, 'limit');
  m.setNow(M2);
  const r = await m.watchAndSpin();
  assert.equal(r.status, 200);
  assert.notEqual(r.body.best.code, won.code);
  const g2 = (await m.state()).body;
  assert.deepEqual([g2.best, g2.gone], [r.body.best, null], '新しいコードは「使った」の印に引かれない');
});

test('market: ページを開いたまま使った人が start → その場で確かめる（翌日なら回せる）', async () => {
  const m = market();
  const won = (await m.watchAndSpin()).body.best;
  m.stripeApi.redeem(won.code);
  m.setNow(M2);
  assert.equal((await m.watchAndSpin()).status, 200);
});

test('market: active が true でも使われた回数が上限なら「使った」・読めない（失敗）ときは生きている扱い', async () => {
  const m = market();
  const won = (await m.watchAndSpin()).body.best;
  m.stripeApi.fail = 'read';
  const g = await quiet(() => m.state());
  assert.deepEqual([g.status, g.body.best, g.body.gone], [200, won, null]);
  assert.equal((await quiet(() => m.start())).body.error, 'holding');
  m.stripeApi.fail = null;
  assert.deepEqual((await m.state()).body.best, won);
  [...m.stripeApi.codes.values()][0].times_redeemed = 1;
  assert.equal((await m.state()).body.gone.reason, 'used');
});

test('market: 同じ人が同時に 10 回押してもコードは 1 つ・IP は 1 日 5 回（start でも先に知らせる）', async () => {
  const m = market();
  await m.start();
  m.setNow(M1 + WATCH);
  m.stripeApi.delay = 5;
  const rs = await Promise.all(Array.from({ length: 10 }, () => m.spin()));
  assert.equal(rs.filter((r) => r.body.ok).length, 1);
  assert.ok(rs.filter((r) => !r.body.ok).every((r) => r.body.error === 'try_again'), JSON.stringify(rs.map((r) => r.body)));
  assert.equal(m.stripeApi.codes.size, 1);
  for (let i = 1; i <= 5; i++) await m.start(P[i]);
  m.setNow(m.now() + WATCH);
  for (let i = 1; i <= 4; i++) assert.equal((await m.spin(P[i])).status, 200);
  assert.deepEqual(await m.spin(P[5]), { status: 429, body: { ok: false, error: 'ip_limit' } });
  assert.deepEqual(await m.start(P[6]), { status: 429, body: { ok: false, error: 'ip_limit' } });
  assert.equal((await m.state(P[5])).body.left, 1);
  assert.equal((await m.spin(P[5], '203.0.113.77')).status, 200);
});

/* ---------- 失敗 ---------- */
test('market: 発行に失敗 → try_again・回数を戻す・動画を見直さずにもう一度回せる', async () => {
  const m = market();
  m.stripeApi.fail = 'create';
  const r = await quiet(() => m.watchAndSpin());
  assert.deepEqual(r, { status: 503, body: { ok: false, error: 'try_again' } });
  const g = (await m.state()).body;
  assert.deepEqual([g.left, g.best, g.gone], [1, null, null]);
  assert.equal(m.redis.data.get('slot:market:ipspins:2027-01-04:203.0.113.1'), '0');
  assert.equal(m.redis.data.has('slot:market:lock:' + A), false);
  assert.equal(m.redis.data.has('slot:market:days'), false);
  m.stripeApi.fail = null;
  assert.equal((await m.spin()).status, 200);
});

test('market: 作った後の保存に失敗 → 新しいコードを無効にして回数を戻す', async () => {
  const m = market();
  const pipe = m.redis.pipeline.bind(m.redis);
  let failed = false;
  m.redis.pipeline = async (cmds) => {
    if (!failed && cmds[0][0] === 'HSET') { failed = true; throw new Error('redis down'); }
    return pipe(cmds);
  };
  const r = await quiet(() => m.watchAndSpin());
  assert.equal(r.body.error, 'try_again');
  assert.equal(m.stripeApi.activeCodes().length, 0);
  assert.equal((await m.state()).body.left, 1);
});

/* ---------- スイッチ ---------- */
test('market: スイッチ off・期間の外 → start も spin も closed（Redis も Stripe も呼ばない）', async () => {
  const cases = [
    [SW({}, { on: false }), M1], [SW({ on: false }), M1], [SW(), T('2027-01-03T23:59:59+09:00')],
    [SW({ end: '2027-01-31T23:59:59+09:00' }), T('2027-02-01T00:00:00+09:00')], [SW({ start: 'x' }), M1],
  ];
  for (const [sw, now] of cases) {
    const m = market({ sw, now });
    assert.deepEqual(await m.start(), { status: 403, body: { ok: false, error: 'closed' } });
    assert.deepEqual(await m.spin(), { status: 403, body: { ok: false, error: 'closed' } });
    assert.equal(m.redis.calls.length, 0);
    assert.equal(m.stripeApi.requests.length, 0);
    assert.equal((await m.state()).body.closed, true);
  }
  for (const [sw, now] of [[SW(), T('2027-01-04T00:00:00+09:00')], [SW(), T('2027-06-01T00:00:00+09:00')],
    [SW({ end: '2027-01-31T23:59:59+09:00' }), T('2027-01-31T23:59:59+09:00') - WATCH]]) {
    assert.equal((await market({ sw, now }).watchAndSpin()).status, 200);
  }
  // スイッチを渡し忘れたら閉じる
  const svc = S.makeService({ config: MARKET, redis: new FakeRedis(), stripe: S.stripeRest(KEY, new FakeStripe().fetch), now: () => M1 });
  assert.equal((await S.handle(svc, { method: 'POST', body: { action: 'start', player: A } })).body.error, 'closed');
});

test('market: 途中で off にしても、持っているコードは GET で見える（約束は残る）', async () => {
  const m = market();
  const won = (await m.watchAndSpin()).body.best;
  m.setSwitch(SW({ on: false }));
  const g = (await m.state()).body;
  assert.deepEqual([g.closed, g.best], [true, won]);
  assert.equal((await m.spin()).body.error, 'closed');
});

/* ---------- 年末と混ざらない ---------- */
test('年末と market は同じ Redis でも混ざらない・年末のコードに最低金額は付かない・年末に start は無い', async () => {
  const s = setup();
  s.next(3);
  const n = (await spin(s.svc, A)).body;
  assert.ok(!Object.keys(s.stripeApi.requests[0].form).some((k) => k.startsWith('restrictions')));
  const m = market({ redis: s.redis, stripeApi: s.stripeApi });
  assert.equal((await m.watchAndSpin()).status, 200);
  assert.deepEqual((await state(s.svc, A)).body.best, n.best);
  assert.equal((await S.handle(s.svc, { method: 'POST', body: { action: 'start', player: A } })).body.error, 'bad_request');
});

/* ---------- 入口: キャンペーンを選ぶ ---------- */
test('入口: campaign は許可リストだけ（無ければ年末）・market はスイッチのファイルを読む・閉じている間は通信しない', async () => {
  const handler = require('../../api/slot.js');
  assert.deepEqual(handler.CAMPAIGNS, ['nenmatsu', 'market']);
  assert.equal(handler.CAMPAIGN, 'nenmatsu');
  const keep = { ...process.env };
  const realFetch = global.fetch;
  const RealNow = Date.now;
  let sent = 0;
  const call = async (req) => {
    const res = fakeRes();
    await handler(Object.assign({ headers: {}, query: {} }, req), res);
    return { status: res.statusCode, body: JSON.parse(res.body) };
  };
  try {
    process.env.KV_REST_API_URL = 'https://example.invalid';
    process.env.KV_REST_API_TOKEN = 'x';
    process.env.STRIPE_SECRET_KEY = KEY;
    global.fetch = async () => { sent += 1; throw new Error('no network in tests'); };
    for (const c of ['nope', '', '../vercel', ['market', 'nenmatsu'], 'Market', 'constructor']) {
      assert.deepEqual(await call({ method: 'GET', query: { campaign: c, player: A } }), { status: 400, body: { ok: false, error: 'bad_request' } });
      assert.equal((await call({ method: 'POST', body: { campaign: c, action: 'spin', player: A } })).status, 400);
    }
    // 年末は 12/14 で終わっている・市場は始まる前（on:false か 1/4 より前）→ どちらも通信せずに closed
    Date.now = () => T('2026-12-24T12:00:00+09:00');
    assert.equal((await call({ method: 'POST', body: { action: 'spin', player: A } })).body.error, 'closed');
    for (const body of [{ campaign: 'market', action: 'start', player: A }, JSON.stringify({ campaign: 'market', action: 'spin', player: A })]) {
      assert.deepEqual(await call({ method: 'POST', body }), { status: 403, body: { ok: false, error: 'closed' } });
    }
    assert.equal(sent, 0);
    assert.equal((await call({ method: 'POST', body: '{oops' })).body.error, 'bad_request');
  } finally {
    process.env = keep;
    global.fetch = realFetch;
    Date.now = RealNow;
  }
});

test('vercel.json: スロットの関数に設定とスイッチのファイルを同梱する・設定は配らない', () => {
  const v = JSON.parse(require('node:fs').readFileSync(path.join(__dirname, '..', '..', 'vercel.json'), 'utf8'));
  assert.equal(v.functions['api/slot.js'].includeFiles, '{slot/config/**,assets/market-campaign.json}');
  assert.equal(v.functions['api/vote.js'].includeFiles, 'vote/config/**');
  assert.ok(v.redirects.some((r) => r.source === '/slot/config/:path*'));
});

/* ---------- scripts/slot/stripe-setup.js（market） ---------- */
function setupRun(argv, key, opts) {
  const { run } = require('../../scripts/slot/stripe-setup.js');
  const o = opts || {};
  const seen = [];
  const lines = [];
  const coupons = new Map(o.coupons || []);
  const st = new FakeStripe();
  const fetchImpl = async (url, init) => {
    const u = new URL(url);
    const form = Object.fromEntries(new URLSearchParams(init.body || ''));
    seen.push({ method: init.method, path: u.pathname, form });
    if (u.pathname.startsWith('/v1/promotion_codes')) return st.fetch(url, init);
    const reply = (status, obj) => ({ ok: status < 300, status, json: async () => obj });
    if (init.method === 'POST' && u.pathname === '/v1/coupons') {
      const c = { id: form.id, name: form.name, amount_off: Number(form.amount_off), currency: form.currency, duration: form.duration, valid: true,
        times_redeemed: 0, applies_to: form['applies_to[products][0]'] ? { products: [form['applies_to[products][0]']] } : undefined };
      coupons.set(form.id, c);
      return reply(200, c);
    }
    const id = decodeURIComponent(u.pathname.replace('/v1/coupons/', ''));
    return coupons.has(id) ? reply(200, coupons.get(id)) : reply(404, { error: { code: 'resource_missing' } });
  };
  return run({ argv, env: key ? { STRIPE_SECRET_KEY: key } : {}, fetchImpl, log: (s) => lines.push(s), now: () => M1 })
    .then((code) => ({ code, seen, out: lines.join('\n') }));
}
const COUPON = { id: 'MARKET_SLOT_2000', amount_off: 2000, currency: 'jpy', duration: 'once', valid: true, times_redeemed: 0 };

test('setup market: 商品の限定なしの ¥2,000 引きを 1 つ作る・2 回目は作らない・Price は探さない', async () => {
  const r = await setupRun(['--campaign', 'market'], 'sk_test_x');
  assert.equal(r.code, 0, r.out);
  const posts = r.seen.filter((q) => q.method === 'POST');
  assert.deepEqual(posts.map((q) => [q.path, q.form]), [['/v1/coupons', { id: 'MARKET_SLOT_2000', name: 'クーポンスロット ¥2,000引き',
    amount_off: '2000', currency: 'jpy', duration: 'once', 'metadata[campaign]': 'market', 'metadata[rank]': '1' }]]);
  assert.ok(!r.seen.some((q) => q.path === '/v1/prices'));
  const again = await setupRun(['--campaign', 'market'], 'sk_test_x', { coupons: [['MARKET_SLOT_2000', COUPON]] });
  assert.equal(again.code, 0, again.out);
  assert.ok(again.seen.every((q) => q.method === 'GET'));
  const bad = await setupRun(['--campaign', 'market'], 'sk_test_x', { coupons: [['MARKET_SLOT_2000', Object.assign({}, COUPON, { applies_to: { products: ['prod_x'] } })]] });
  assert.equal(bad.code, 1);
});

test('setup: --dry-run は読むだけ・本番キーは --live が無いと拒否・鍵は出さない', async () => {
  const dry = await setupRun(['--campaign', 'market', '--dry-run'], 'sk_test_SECRETVALUE');
  assert.equal(dry.code, 0);
  assert.ok(dry.seen.length > 0 && dry.seen.every((q) => q.method === 'GET'));
  assert.match(dry.out, /作る予定: MARKET_SLOT_2000/);
  assert.ok(!dry.out.includes('SECRETVALUE'));
  const live = await setupRun(['--campaign', 'market'], 'rk_live_x');
  assert.deepEqual([live.code, live.seen.length], [2, 0]);
  assert.equal((await setupRun(['--campaign', 'market'], '')).code, 2);
});

test('setup --e2e-code: テストモードにだけ SLOT- のコードを 1 つ（API と同じ条件）・本番キーは --live でも拒否', async () => {
  const has = { coupons: [['MARKET_SLOT_2000', COUPON]] };
  const r = await setupRun(['--e2e-code'], 'sk_test_x', has);
  assert.equal(r.code, 0, r.out);
  const p = r.seen.filter((q) => q.method === 'POST');
  assert.equal(p.length, 1);
  assert.match(p[0].form.code, SLOT_RE);
  assert.ok(r.out.includes(p[0].form.code));
  assert.deepEqual([p[0].path, p[0].form['promotion[coupon]'], p[0].form.max_redemptions, p[0].form['restrictions[minimum_amount]'],
    p[0].form['restrictions[minimum_amount_currency]'], p[0].form.expires_at],
  ['/v1/promotion_codes', 'MARKET_SLOT_2000', '1', '10000', 'jpy', String(T('2027-01-07T23:59:59+09:00') / 1000)]);
  const dry = await setupRun(['--e2e-code', '--dry-run'], 'sk_test_x', has);
  assert.ok(dry.code === 0 && dry.seen.every((q) => q.method === 'GET'));
  const live = await setupRun(['--e2e-code', '--live'], 'sk_live_x', has);
  assert.deepEqual([live.code, live.seen.length], [2, 0]);
  assert.equal((await setupRun(['--e2e-code', '--campaign', 'nenmatsu'], 'sk_test_x', has)).code, 2);
  assert.equal((await setupRun(['--e2e-code'], 'sk_test_x')).code, 1, 'クーポンが無ければ作らずに知らせる');
});

/*
Version History
- ver1.2 (2026-12-24): スロット B（market）: 設定・スイッチ・start／spin／使ったかの確かめ・失敗・年末と混ざらないこと・入口の campaign・
  stripe-setup.js の market と --e2e-code のテストを追加（年末の 45 件は変えていない）
- ver1.1 (2026-12-12): 12/14 までの延長・1 位 33.33%・在庫 10／9（stock:2）・通算 6 回目は 1 位・期限切れのコードは持っていない扱いのテストを追加。
  ROLL の代表値を設定の bp から作る形に・在庫 3 前提のテストは withStock(3, 10) に
- ver1.0 (2026-12-07): 新規
*/
