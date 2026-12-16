/* 機能投票 API（api/_lib/vote.js）のテスト。依存なし: node --test tests/vote/
   Redis は下の FakeRedis（コマンドを 1 つずつ順に実行＝本物と同じく EVAL の途中に割り込まれない）。
   EVAL は台本の中身ごとに、同じ手順の JS 版（VOTE_LUA / IDEA_LUA と 1 行ずつ対応）で動かす。
   本物の Lua そのものは tests/vote/lua_check.py（lupa）と、プレビューでの同時押し（live_check.py）で確かめる */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const V = require('../../api/_lib/vote.js');

const CONFIG_DIR = path.join(__dirname, '..', '..', 'vote', 'config');
const NOW_OPEN = Date.parse('2026-12-07T12:00:00+09:00');
const A = '11111111-1111-4111-8111-111111111111';
const B = '22222222-2222-4222-9222-222222222222';
const C = '33333333-3333-4333-a333-333333333333';

const FakeRedis = require('./fake_redis.js');

function setup(nowMs) {
  const redis = new FakeRedis();
  let now = nowMs == null ? NOW_OPEN : nowMs;
  const svc = V.makeService({ configDir: CONFIG_DIR, redis, now: () => now });
  return { redis, svc, setNow: (t) => { now = t; } };
}
const vote = (svc, voter, option, on, product) =>
  V.handle(svc, { method: 'POST', body: { action: 'vote', product: product || 'test', voter, option, on } });
const state = (svc, voter, product) =>
  V.handle(svc, { method: 'GET', query: { product: product || 'test', voter } });
const idea = (svc, voter, text, product) =>
  V.handle(svc, { method: 'POST', body: { action: 'idea', product: product || 'test', voter, text } });

/* ---------- 設定（vote/config/*.json） ---------- */
test('ttp2 の設定: 10 件・連番 1〜10・ID は決めた順・3 票・締切', () => {
  const cfg = V.loadConfig(CONFIG_DIR, 'ttp2');
  assert.equal(cfg.maxVotes, 3);
  assert.equal(cfg.deadline, '2026-12-13T23:59:59+09:00');
  assert.deepEqual(cfg.options.map((o) => o.no), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
  assert.deepEqual(cfg.options.map((o) => o.id), ['f01', 'f02', 'f03', 'f05', 'f08', 'f09', 'f12', 'f13', 'f14', 'f15']);
  assert.equal(cfg.options[0].title, '投稿の分析（閲覧数・いいね）');
  assert.equal(cfg.options[9].title, 'インスタのストーリーズにシェア');
});

// WebP の幅と高さ（VP8 ／ VP8L ／ VP8X の頭だけ読む）
function webpSize(buf) {
  assert.equal(buf.toString('ascii', 0, 4), 'RIFF');
  assert.equal(buf.toString('ascii', 8, 12), 'WEBP');
  const kind = buf.toString('ascii', 12, 16);
  if (kind === 'VP8 ') return { w: buf.readUInt16LE(26) & 0x3fff, h: buf.readUInt16LE(28) & 0x3fff };
  if (kind === 'VP8L') { const b = buf.readUInt32LE(21); return { w: (b & 0x3fff) + 1, h: ((b >> 14) & 0x3fff) + 1 }; }
  if (kind === 'VP8X') return { w: buf.readUIntLE(24, 3) + 1, h: buf.readUIntLE(27, 3) + 1 };
  throw new Error('unknown webp ' + kind);
}

test('ttp2 の候補の絵: 10 件とも /vote/img/ttp2/<id>.webp・1280x720（高精細の画面でも荒れない）・120KB 未満（確かめ用の設定には絵が無い）', () => {
  const raw = JSON.parse(fs.readFileSync(path.join(CONFIG_DIR, 'ttp2.json'), 'utf8'));
  const root = path.join(__dirname, '..', '..');
  raw.options.forEach((o) => {
    assert.equal(o.img, '/vote/img/ttp2/' + o.id + '.webp', o.id);
    const buf = fs.readFileSync(path.join(root, o.img));
    assert.ok(buf.length < 120000, o.id + ' ' + buf.length + ' B');
    assert.deepEqual(webpSize(buf), { w: 1280, h: 720 }, o.id);
    assert.ok(fs.existsSync(path.join(root, 'scripts', 'vote_screens', o.id + '.html')), o.id + ' の元の HTML');
  });
  ['test', 'test-closed'].forEach((p) => {
    const t = JSON.parse(fs.readFileSync(path.join(CONFIG_DIR, p + '.json'), 'utf8'));
    assert.ok(t.options.every((o) => !o.img), p);
  });
});

test('xtp6 の設定: 11 件・連番 1〜11・ID は x01〜x11 の順・3 票・締切', () => {
  const cfg = V.loadConfig(CONFIG_DIR, 'xtp6');
  assert.ok(cfg, 'vote/config/xtp6.json');
  assert.equal(cfg.product, 'xtp6');
  assert.equal(cfg.maxVotes, 3);
  assert.equal(cfg.deadline, '2026-12-20T23:59:59+09:00');
  assert.deepEqual(cfg.options.map((o) => o.no), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
  assert.deepEqual(cfg.options.map((o) => o.id), ['x01', 'x02', 'x03', 'x04', 'x05', 'x06', 'x07', 'x08', 'x09', 'x10', 'x11']);
  assert.equal(cfg.options[0].title, '自動いいね・自動フォロー');
  assert.equal(cfg.options[10].title, '投稿の失敗・ログイン切れをメールでお知らせ');
});

test('xtp6 の候補の絵: 11 件とも /vote/img/xtp6/<id>.webp・1280x720・120KB 未満・元の HTML がある', () => {
  const raw = JSON.parse(fs.readFileSync(path.join(CONFIG_DIR, 'xtp6.json'), 'utf8'));
  const root = path.join(__dirname, '..', '..');
  assert.equal(raw.options.length, 11);
  raw.options.forEach((o) => {
    assert.equal(o.img, '/vote/img/xtp6/' + o.id + '.webp', o.id);
    const buf = fs.readFileSync(path.join(root, o.img));
    assert.ok(buf.length < 120000, o.id + ' ' + buf.length + ' B');
    assert.deepEqual(webpSize(buf), { w: 1280, h: 720 }, o.id);
    assert.ok(fs.existsSync(path.join(root, 'scripts', 'vote_screens', 'xtp6', o.id + '.html')), o.id + ' の元の HTML');
  });
});

test('xtp3／xtp3paid の設定: 6 件・連番 1〜6・ID は a01〜a06・2 票・締切 12/31・2 つの候補は同じ・絵は 2 つで共用（/vote/img/xtp3/）', () => {
  const a = V.loadConfig(CONFIG_DIR, 'xtp3');
  const b = V.loadConfig(CONFIG_DIR, 'xtp3paid');
  assert.ok(a, 'vote/config/xtp3.json');
  assert.ok(b, 'vote/config/xtp3paid.json');
  [a, b].forEach((cfg) => {
    assert.equal(cfg.maxVotes, 2);
    assert.equal(cfg.deadline, '2026-12-31T23:59:59+09:00');
    assert.deepEqual(cfg.options.map((o) => o.no), [1, 2, 3, 4, 5, 6]);
    assert.deepEqual(cfg.options.map((o) => o.id), ['a01', 'a02', 'a03', 'a04', 'a05', 'a06']);
  });
  assert.deepEqual(a.options.map((o) => o.title), b.options.map((o) => o.title));
  ['xtp3', 'xtp3paid'].forEach((p) => {
    const raw = JSON.parse(fs.readFileSync(path.join(CONFIG_DIR, p + '.json'), 'utf8'));
    const root = path.join(__dirname, '..', '..');
    raw.options.forEach((o) => {
      assert.equal(o.img, '/vote/img/xtp3/' + o.id + '.webp', p + ' ' + o.id);
      const buf = fs.readFileSync(path.join(root, o.img));
      assert.ok(buf.length < 120000, o.id + ' ' + buf.length + ' B');
      assert.deepEqual(webpSize(buf), { w: 1280, h: 720 }, o.id);
      assert.ok(fs.existsSync(path.join(root, 'scripts', 'vote_screens', 'xtp3', o.id + '.html')), o.id + ' の元の HTML');
    });
    const html = fs.readFileSync(path.join(__dirname, '..', '..', 'vote', p, 'index.html'), 'utf8');
    assert.ok(html.includes('data-product="' + p + '"'), p + ' の data-product');
    assert.ok(html.includes('/vote/config/' + p + '.json'), p + ' の先読み');
    assert.ok(!/xtp6/i.test(html.replace(/vote\/xtp6\/index\.html を写し/, '')), p + ' に XTP6 が残っていない');
  });
});

test('設定のファイルはどれも形が正しい（製品名＝ファイル名・ID と番号が重ならない）', () => {
  const files = fs.readdirSync(CONFIG_DIR).filter((f) => f.endsWith('.json'));
  assert.ok(files.length >= 3);
  files.forEach((f) => {
    const p = f.replace(/\.json$/, '');
    const cfg = V.loadConfig(CONFIG_DIR, p);
    assert.ok(cfg, f);
    assert.equal(cfg.product, p);
    assert.ok(!isNaN(Date.parse(cfg.deadline)), f + ' deadline');
    assert.equal(new Set(cfg.options.map((o) => o.id)).size, cfg.options.length, f + ' ids');
    assert.equal(new Set(cfg.options.map((o) => o.no)).size, cfg.options.length, f + ' nos');
  });
});

test('無い製品・おかしな製品名は null（パスをたどらせない）', () => {
  assert.equal(V.loadConfig(CONFIG_DIR, 'nope'), null);
  assert.equal(V.loadConfig(CONFIG_DIR, '../package'), null);
  assert.equal(V.loadConfig(CONFIG_DIR, 'TTP2'), null);
  assert.equal(V.loadConfig(CONFIG_DIR, ''), null);
  assert.equal(V.loadConfig(CONFIG_DIR, undefined), null);
});

/* ---------- 状態（GET） ---------- */
test('GET: 全候補が 0 票・mine は空・受付中', async () => {
  const { svc } = setup();
  const r = await state(svc, A);
  assert.equal(r.status, 200);
  assert.deepEqual(r.body, { ok: true, product: 'test', closed: false, maxVotes: 3,
    counts: { t01: 0, t02: 0, t03: 0, t04: 0, t05: 0 }, mine: [] });
});

test('GET: voter なし・おかしな voter でも数は返す（mine は空）', async () => {
  const { svc, redis } = setup();
  await vote(svc, A, 't02', true);
  for (const v of [undefined, 'abc']) {
    const r = await state(svc, v);
    assert.equal(r.status, 200);
    assert.equal(r.body.counts.t02, 1);
    assert.deepEqual(r.body.mine, []);
  }
  assert.deepEqual(redis.calls.at(-1), ['PIPELINE', ['HGETALL']]);
});

test('GET: 無い製品は bad_product', async () => {
  const { svc } = setup();
  const r = await state(svc, A, 'nope');
  assert.equal(r.status, 400);
  assert.deepEqual(r.body, { ok: false, error: 'bad_product' });
});

test('GET: 設定から消えた候補の票は数えない・mine にも出さない', async () => {
  const { svc, redis } = setup();
  redis.call('SADD', 'vote:test:mine:' + A, 'gone');
  redis.call('HINCRBY', 'vote:test:counts', 'gone', 4);
  const r = await state(svc, A);
  assert.equal(r.body.counts.gone, undefined);
  assert.deepEqual(r.body.mine, []);
});

/* ---------- 投票 ---------- */
test('投票: 入れる → 数が 1・mine に入る。外す → 0 に戻る', async () => {
  const { svc } = setup();
  let r = await vote(svc, A, 't03', true);
  assert.equal(r.status, 200);
  assert.equal(r.body.ok, true);
  assert.equal(r.body.counts.t03, 1);
  assert.deepEqual(r.body.mine, ['t03']);
  r = await vote(svc, A, 't03', false);
  assert.equal(r.body.counts.t03, 0);
  assert.deepEqual(r.body.mine, []);
});

test('投票: 同じ票を 2 回入れても 1 票・無い票を外しても 0 のまま（冪等）', async () => {
  const { svc } = setup();
  await vote(svc, A, 't01', true);
  let r = await vote(svc, A, 't01', true);
  assert.equal(r.body.ok, true);
  assert.equal(r.body.counts.t01, 1);
  r = await vote(svc, B, 't01', false);
  assert.equal(r.body.ok, true);
  assert.equal(r.body.counts.t01, 1);
  r = await vote(svc, A, 't01', false);
  r = await vote(svc, A, 't01', false);
  assert.equal(r.body.counts.t01, 0);
});

test('投票: 4 票目は limit（数は変わらない）。1 つ外せば入れ直せる', async () => {
  const { svc } = setup();
  for (const o of ['t01', 't02', 't03']) assert.equal((await vote(svc, A, o, true)).body.ok, true);
  let r = await vote(svc, A, 't04', true);
  assert.equal(r.status, 409);
  assert.deepEqual(r.body, { ok: false, error: 'limit' });
  r = await state(svc, A);
  assert.equal(r.body.counts.t04, 0);
  assert.deepEqual(r.body.mine, ['t01', 't02', 't03']);
  await vote(svc, A, 't02', false);
  r = await vote(svc, A, 't04', true);
  assert.equal(r.body.ok, true);
  assert.deepEqual(r.body.mine, ['t01', 't03', 't04']);
});

test('投票: 3 票の人が選び済みの票をもう一度入れても limit にならない', async () => {
  const { svc } = setup();
  for (const o of ['t01', 't02', 't03']) await vote(svc, A, o, true);
  const r = await vote(svc, A, 't02', true);
  assert.equal(r.body.ok, true);
  assert.equal(r.body.counts.t02, 1);
});

test('投票: 同時に 2 つ押しても 3 票を超えない（2 票の人が t03 と t04 を同時に）', async () => {
  const { svc, redis } = setup();
  await vote(svc, A, 't01', true);
  await vote(svc, A, 't02', true);
  redis.delay = 5;
  const [r1, r2] = await Promise.all([vote(svc, A, 't03', true), vote(svc, A, 't04', true)]);
  const oks = [r1, r2].filter((r) => r.body.ok).length;
  const limits = [r1, r2].filter((r) => r.body.error === 'limit').length;
  assert.equal(oks, 1);
  assert.equal(limits, 1);
  const s = await state(svc, A);
  assert.equal(s.body.mine.length, 3);
  assert.equal(s.body.counts.t03 + s.body.counts.t04, 1);
});

test('投票: 0 票の人が 5 つ同時に押しても 3 つだけ入る', async () => {
  const { svc, redis } = setup();
  redis.delay = 3;
  const rs = await Promise.all(['t01', 't02', 't03', 't04', 't05'].map((o) => vote(svc, C, o, true)));
  assert.equal(rs.filter((r) => r.body.ok).length, 3);
  assert.equal(rs.filter((r) => r.body.error === 'limit').length, 2);
  const s = await state(svc, C);
  const total = Object.values(s.body.counts).reduce((a, b) => a + b, 0);
  assert.equal(total, 3);
  assert.equal(s.body.mine.length, 3);
});

test('投票: 1 回の投票は EVAL 1 回（判定と書き込みが分かれない）', async () => {
  const { svc, redis } = setup();
  redis.calls = [];
  await vote(svc, A, 't01', true);
  assert.deepEqual(redis.calls.map((c) => c[0]), ['EVAL']);
  assert.deepEqual(redis.calls[0][1], ['vote:test:mine:' + A, 'vote:test:counts']);
});

test('投票: 人ごとに別に数える（A と B が同じ候補 → 2 票）', async () => {
  const { svc } = setup();
  await vote(svc, A, 't05', true);
  const r = await vote(svc, B, 't05', true);
  assert.equal(r.body.counts.t05, 2);
  assert.deepEqual(r.body.mine, ['t05']);
});

test('投票: 締切後は closed（入れるのも外すのも）', async () => {
  const { svc, setNow } = setup();
  await vote(svc, A, 't01', true);
  setNow(Date.parse('2099-12-31T23:59:59+09:00') + 1000);
  let r = await vote(svc, A, 't02', true);
  assert.equal(r.status, 403);
  assert.deepEqual(r.body, { ok: false, error: 'closed' });
  r = await vote(svc, A, 't01', false);
  assert.equal(r.body.error, 'closed');
  r = await state(svc, A);
  assert.equal(r.body.closed, true);
  assert.equal(r.body.counts.t01, 1);
});

test('投票: test-closed は締切後（GET は closed:true・POST は closed）', async () => {
  const { svc } = setup();
  const s = await state(svc, A, 'test-closed');
  assert.equal(s.body.closed, true);
  const r = await vote(svc, A, 't01', true, 'test-closed');
  assert.equal(r.body.error, 'closed');
});

test('投票: 締切ちょうどはまだ受付中・1 ミリ秒後から締切', () => {
  const t = Date.parse('2026-12-13T23:59:59+09:00');
  assert.equal(V.isClosed('2026-12-13T23:59:59+09:00', t), false);
  assert.equal(V.isClosed('2026-12-13T23:59:59+09:00', t + 1), true);
  assert.equal(V.isClosed('not a date', 0), true);
});

test('投票: おかしな入力は bad_*（product → voter → on → option の順）', async () => {
  const { svc } = setup();
  const cases = [
    [{ product: 'nope', voter: A, option: 't01', on: true }, 'bad_product'],
    [{ product: 'test', voter: 'abc', option: 't01', on: true }, 'bad_voter'],
    [{ product: 'test', voter: '11111111-1111-1111-8111-111111111111', option: 't01', on: true }, 'bad_voter'],
    [{ product: 'test', voter: 42, option: 't01', on: true }, 'bad_voter'],
    [{ product: 'test', voter: A, option: 't01', on: 'true' }, 'bad_request'],
    [{ product: 'test', voter: A, option: 'zz', on: true }, 'bad_option'],
    [{ product: 'test', voter: A, option: 'f01', on: true }, 'bad_option'],
    [{ product: 'test', voter: A, on: true }, 'bad_option'],
  ];
  for (const [b, code] of cases) {
    const r = await V.handle(svc, { method: 'POST', body: Object.assign({ action: 'vote' }, b) });
    assert.equal(r.status, 400, code);
    assert.deepEqual(r.body, { ok: false, error: code });
  }
});

test('投票: voter は大文字でも同じ人（小文字にそろえる）', async () => {
  const { svc } = setup();
  await vote(svc, A.toUpperCase(), 't01', true);
  const r = await state(svc, A);
  assert.deepEqual(r.body.mine, ['t01']);
});

test('POST: 本文が文字列の JSON でも読む・壊れた本文と無い action は bad_request', async () => {
  const { svc } = setup();
  let r = await V.handle(svc, { method: 'POST', body: JSON.stringify({ action: 'vote', product: 'test', voter: A, option: 't01', on: true }) });
  assert.equal(r.body.ok, true);
  for (const body of ['{oops', '', null, '[]', { action: 'dance', product: 'test' }]) {
    r = await V.handle(svc, { method: 'POST', body });
    assert.equal(r.status, 400);
    assert.deepEqual(r.body, { ok: false, error: 'bad_request' });
  }
});

test('ほかのメソッドは 405 bad_request', async () => {
  const { svc } = setup();
  const r = await V.handle(svc, { method: 'DELETE' });
  assert.equal(r.status, 405);
  assert.equal(r.body.error, 'bad_request');
});

test('Redis が落ちていたら 500 server_error（中身は漏らさない）', async () => {
  const redis = { eval: async () => { throw new Error('secret detail'); }, pipeline: async () => { throw new Error('secret detail'); } };
  const svc = V.makeService({ configDir: CONFIG_DIR, redis, now: () => NOW_OPEN });
  let r = await state(svc, A);
  assert.equal(r.status, 500);
  assert.deepEqual(r.body, { ok: false, error: 'server_error' });
  r = await vote(svc, A, 't01', true);
  assert.deepEqual(r.body, { ok: false, error: 'server_error' });
});

/* ---------- 追加の案 ---------- */
test('案: 受け取る → リストに 日時・voter・本文（前後の空白は削る）', async () => {
  const { svc, redis } = setup();
  const r = await idea(svc, A, '  予約の一覧を CSV で出したい  ');
  assert.equal(r.status, 200);
  assert.deepEqual(r.body, { ok: true });
  const list = redis.call('LRANGE', 'vote:test:ideas', 0, -1);
  assert.equal(list.length, 1);
  const e = JSON.parse(list[0]);
  assert.equal(e.text, '予約の一覧を CSV で出したい');
  assert.equal(e.voter, A);
  assert.equal(e.at, '2026-12-07T12:00:00+09:00');
});

test('案: 1〜200 字（絵文字も 1 字）。0 字・201 字・文字でない物は bad_text', async () => {
  const { svc } = setup();
  assert.equal((await idea(svc, A, 'あ')).body.ok, true);
  assert.equal((await idea(svc, B, '😀'.repeat(200))).body.ok, true);
  for (const t of ['', '   ', 'あ'.repeat(201), '😀'.repeat(201), 5, null]) {
    const r = await idea(svc, C, t);
    assert.equal(r.status, 400);
    assert.deepEqual(r.body, { ok: false, error: 'bad_text' });
  }
});

test('案: 1 人 1 日 5 件まで（6 件目は too_many_ideas・別の人は送れる）', async () => {
  const { svc, redis } = setup();
  for (let i = 0; i < 5; i++) assert.equal((await idea(svc, A, '案 ' + i)).body.ok, true);
  const r = await idea(svc, A, '案 6');
  assert.equal(r.status, 429);
  assert.deepEqual(r.body, { ok: false, error: 'too_many_ideas' });
  assert.equal((await idea(svc, B, 'Bの案')).body.ok, true);
  assert.equal(redis.call('LRANGE', 'vote:test:ideas', 0, -1).length, 6);
  // 断られた分は数えない（もう一度送っても 5 のまま断られる）
  assert.equal((await idea(svc, A, '案 7')).body.error, 'too_many_ideas');
  assert.equal(redis.data.get('vote:test:ideas:day:2026-12-07:' + A), '5');
});

test('案: 日本時間の日付で数える（翌日 0:00 JST から、また 5 件）', async () => {
  const { svc, setNow } = setup(Date.parse('2026-12-07T23:59:00+09:00'));
  for (let i = 0; i < 5; i++) await idea(svc, A, '案 ' + i);
  assert.equal((await idea(svc, A, 'もう 1 件')).body.error, 'too_many_ideas');
  setNow(Date.parse('2026-12-08T00:00:30+09:00'));
  assert.equal((await idea(svc, A, '次の日')).body.ok, true);
});

test('案: 締切後・無い製品・おかしな voter は断る', async () => {
  const { svc } = setup();
  assert.equal((await idea(svc, A, 'x', 'test-closed')).body.error, 'closed');
  assert.equal((await idea(svc, A, 'x', 'nope')).body.error, 'bad_product');
  assert.equal((await idea(svc, 'abc', 'x')).body.error, 'bad_voter');
});

/* ---------- Upstash の REST とのつなぎ ---------- */
test('upstash(): EVAL は [EVAL, 台本, 鍵の数, 鍵…, 引数…] を Bearer 付きで送る', async () => {
  const seen = [];
  const fakeFetch = async (url, opts) => {
    seen.push({ url, opts });
    return { ok: true, status: 200, json: async () => ({ result: 'ok' }) };
  };
  const r = V.upstash('https://example.upstash.io/', 'TOKEN', fakeFetch);
  const out = await r.eval('return 1', ['k1', 'k2'], ['a', 1]);
  assert.equal(out, 'ok');
  assert.equal(seen[0].url, 'https://example.upstash.io');
  assert.equal(seen[0].opts.method, 'POST');
  assert.equal(seen[0].opts.headers.Authorization, 'Bearer TOKEN');
  assert.deepEqual(JSON.parse(seen[0].opts.body), ['EVAL', 'return 1', '2', 'k1', 'k2', 'a', '1']);
});

test('upstash(): pipeline は /pipeline に送り、1 つでも error なら投げる', async () => {
  const fakeFetch = async (url, opts) => ({ ok: true, status: 200,
    json: async () => (JSON.parse(opts.body).length === 2 ? [{ result: [] }, { result: ['t01'] }] : [{ error: 'WRONGTYPE' }]) });
  const r = V.upstash('https://example.upstash.io', 'T', fakeFetch);
  assert.deepEqual(await r.pipeline([['HGETALL', 'a'], ['SMEMBERS', 'b']]), [[], ['t01']]);
  await assert.rejects(() => r.pipeline([['HGETALL', 'a']]), /WRONGTYPE/);
});

test('upstash(): HTTP の失敗と { error } は投げる', async () => {
  const bad = V.upstash('https://x', 'T', async () => ({ ok: false, status: 401, json: async () => ({ error: 'unauthorized' }) }));
  await assert.rejects(() => bad.eval('return 1', [], []), /401/);
  const err = V.upstash('https://x', 'T', async () => ({ ok: true, status: 200, json: async () => ({ error: 'ERR boom' }) }));
  await assert.rejects(() => err.eval('return 1', [], []), /ERR boom/);
});

test('redisEnv(): KV_REST_API_* と UPSTASH_REDIS_REST_* のどちらでも拾う・無ければ null', () => {
  assert.deepEqual(V.redisEnv({ KV_REST_API_URL: 'u', KV_REST_API_TOKEN: 't' }), { url: 'u', token: 't' });
  assert.deepEqual(V.redisEnv({ UPSTASH_REDIS_REST_URL: 'u2', UPSTASH_REDIS_REST_TOKEN: 't2' }), { url: 'u2', token: 't2' });
  assert.equal(V.redisEnv({ KV_REST_API_URL: 'u' }), null);
  assert.equal(V.redisEnv({}), null);
});

/*
Version History
- ver2.0 (2026-12-07): 新規。GAS → Vercel Functions＋Upstash Redis に移した API のテスト（設定・状態・投票・同時押し・締切・入力・案・REST のつなぎ）
- ver2.1 (2026-12-07): ttp2 の候補の絵（10 件・640x360・60KB 未満・元の HTML がある・確かめ用には無い）
- ver2.2 (2026-12-13): xtp6 の設定（11 件・x01〜x11・3 票・締切 12/20）と xtp6 の絵（11 枚・1280x720・120KB 未満・元の HTML は vote_screens/xtp6/）のテストを 2 本足した
- ver2.3 (2026-12-14): xtp3（オプチャ用）と xtp3paid（Slack＝有料の人用）の設定とページのテストを 1 本足した（6 件・a01〜a06・2 票・締切 12/20・候補は同じ・絵なし）
- ver2.4 (2026-12-14): xtp3／xtp3paid に絵（/vote/img/xtp3/a01〜a06.webp・2 つで共用・1280x720・120KB 未満・元の HTML は vote_screens/xtp3/）のテストを足した
- ver2.5 (2026-12-16): xtp3／xtp3paid の締切を 12/31 に
*/
