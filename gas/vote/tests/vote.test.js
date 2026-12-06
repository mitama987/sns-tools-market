/*
 * Tests for gas/vote (Code.js + logic.js) with node:vm and in-memory stubs.
 * Run: node gas/vote/tests/vote.test.js   (exit code 1 on any failure)
 */
'use strict';
process.env.TZ = 'Asia/Tokyo';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const ROOT = path.join(__dirname, '..');
const read = (f) => fs.readFileSync(path.join(ROOT, f), 'utf8');

const NOW = '2026-12-06T12:00:00+09:00';
const V1 = '3f2b8c1e-9a4d-4e7f-8b21-0c5d6e7f8a90';
const V2 = 'a1b2c3d4-e5f6-4a7b-9c8d-112233445566';

function load() {
  const ctx = { console };
  vm.createContext(ctx);
  vm.runInContext(read('tests/stubs.js'), ctx, { filename: 'stubs.js' });
  vm.runInContext(read('logic.js'), ctx, { filename: 'logic.js' });
  vm.runInContext(read('Code.js'), ctx, { filename: 'Code.js' });
  const api = {
    ctx,
    run(code) {
      const r = vm.runInContext('JSON.stringify((function(){ return ' + code + '; })())', ctx);
      return r === undefined ? undefined : JSON.parse(r);
    },
    exec(code) { vm.runInContext(code, ctx); },
    setNow(iso) { api.exec('now_ = function () { return new Date(' + JSON.stringify(iso) + '); };'); },
    get(params) {
      ctx.__in = JSON.stringify(params);
      const out = vm.runInContext('(function(){ var o = doGet({ parameter: JSON.parse(__in) }); __mime = o.getMimeType(); return o.getContent(); })()', ctx);
      return JSON.parse(out);
    },
    post(body) {
      ctx.__in = typeof body === 'string' ? body : JSON.stringify(body);
      const out = vm.runInContext('(function(){ var o = doPost({ postData: { contents: __in, type: "text/plain" } }); __mime = o.getMimeType(); return o.getContent(); })()', ctx);
      return JSON.parse(out);
    },
    sheet(name) { return api.run('__ss.getSheetByName(' + JSON.stringify(name) + ')._dump()'); },
    sheetNames() { return api.run('__ss.getSheets().map(function (s) { return s.getName(); })'); },
    vote(product, voter, option, on) { return api.post({ action: 'vote', product, voter, option, on }); },
    idea(product, voter, text) { return api.post({ action: 'idea', product, voter, text }); },
  };
  api.setNow(NOW);
  return api;
}

const results = [];
function test(name, fn) {
  try { fn(); results.push([true, name]); }
  catch (e) { results.push([false, name, e]); }
}

// ---------------------------------------------------------------- pure logic
test('isValidVoter_: accepts UUID v4 (any case), rejects others', () => {
  const t = load();
  assert.strictEqual(t.run('isValidVoter_(' + JSON.stringify(V1) + ')'), true);
  assert.strictEqual(t.run('isValidVoter_(' + JSON.stringify(V1.toUpperCase()) + ')'), true);
  for (const bad of ['', 'abc', V1 + 'x', ' ' + V1, '3f2b8c1e-9a4d-1e7f-8b21-0c5d6e7f8a90' /* v1 */,
    '3f2b8c1e-9a4d-4e7f-7b21-0c5d6e7f8a90' /* bad variant */]) {
    assert.strictEqual(t.run('isValidVoter_(' + JSON.stringify(bad) + ')'), false, bad);
  }
  assert.strictEqual(t.run('isValidVoter_(null)'), false);
  assert.strictEqual(t.run('isValidVoter_(12345)'), false);
});

test('escapeFormula_: = + - @ (also after whitespace/tab/newline) and leading quote get a leading apostrophe', () => {
  const t = load();
  const cases = [
    ['=1+1', "'=1+1"], ['+81', "'+81"], ['-1', "'-1"], ['@SUM(A1)', "'@SUM(A1)"],
    [' =x', "' =x"], ['\t=x', "'\t=x"], ['\n@x', "'\n@x"], ['  -x', "'  -x"],
    ["'quoted", "''quoted"],
    ['abc', 'abc'], ['a=b', 'a=b'], ['', ''], ['テスト', 'テスト'],
  ];
  for (const [inp, want] of cases) assert.strictEqual(t.run('escapeFormula_(' + JSON.stringify(inp) + ')'), want, JSON.stringify(inp));
  assert.strictEqual(t.run('escapeFormula_(3)'), 3);
});

test('toSheetRow_: escapes strings, forces text columns, keeps numbers/dates', () => {
  const t = load();
  const r = t.run('toSheetRow_(["=x", "ok", 3, "12/3"], [3])');
  assert.deepStrictEqual(r, ["'=x", 'ok', 3, "'12/3"]);
});

test('isClosed_: after deadline closed, before open, invalid deadline closed', () => {
  const t = load();
  assert.strictEqual(t.run('isClosed_("2026-12-13T23:59:59+09:00", new Date("2026-12-13T23:59:58+09:00"))'), false);
  assert.strictEqual(t.run('isClosed_("2026-12-13T23:59:59+09:00", new Date("2026-12-13T23:59:59+09:00"))'), false);
  assert.strictEqual(t.run('isClosed_("2026-12-13T23:59:59+09:00", new Date("2026-12-14T00:00:00+09:00"))'), true);
  assert.strictEqual(t.run('isClosed_("not a date", new Date("2026-01-01T00:00:00+09:00"))'), true);
  assert.strictEqual(t.run('isClosed_("", new Date("2026-01-01T00:00:00+09:00"))'), true);
});

test('jstDayKey_ and toJstIso_ use JST regardless of host time zone', () => {
  const t = load();
  assert.strictEqual(t.run('jstDayKey_(new Date("2026-12-05T15:00:00Z"))'), '2026-12-06');
  assert.strictEqual(t.run('jstDayKey_(new Date("2026-12-05T14:59:59Z"))'), '2026-12-05');
  assert.strictEqual(t.run('toJstIso_(new Date("2026-12-13T14:59:59Z"))'), '2026-12-13T23:59:59+09:00');
});

// ---------------------------------------------------------------- sheets setup
test('ensureSheets_: first request creates 4 tabs with headers and SEED, removes empty default sheet, sets JST', () => {
  const t = load();
  const s = t.get({ action: 'state', product: 'ttp2' });
  assert.strictEqual(s.ok, true);
  assert.deepStrictEqual(t.sheetNames(), ['設定', '候補', '票', '追加の案']);
  assert.deepStrictEqual(t.sheet('設定')[0], ['製品', '題名', '締切', '1人の票数']);
  assert.deepStrictEqual(t.sheet('設定').slice(1), [
    ['ttp2', 'ThreadsToolsPro2 に欲しい機能', '2026-12-13T23:59:59+09:00', 3],
    ['test', 'テスト用', '2027-12-31T23:59:59+09:00', 3],
    ['test-closed', 'テスト用（締切済み）', '2026-01-01T00:00:00+09:00', 3],
  ]);
  assert.deepStrictEqual(t.sheet('候補')[0], ['製品', 'ID', '機能名', '補足', '並び順', '表示']);
  const cand = t.sheet('候補').slice(1);
  assert.strictEqual(cand.filter((r) => r[0] === 'ttp2').length, 15);
  assert.strictEqual(cand.filter((r) => r[0] === 'test').length, 5);
  assert.strictEqual(cand.filter((r) => r[0] === 'test-closed').length, 3);
  assert.deepStrictEqual(t.sheet('票'), [['製品', '投票者ID', '候補ID', '日時']]);
  assert.deepStrictEqual(t.sheet('追加の案'), [['日時', '製品', '投票者ID', '本文']]);
  assert.strictEqual(t.run('__ss.getSpreadsheetTimeZone()'), 'Asia/Tokyo');
  // second request: no duplicate seed
  t.get({ action: 'state', product: 'ttp2' });
  assert.strictEqual(t.sheet('候補').length, 1 + 15 + 5 + 3);
  assert.strictEqual(t.sheet('設定').length, 4);
});

test('ensureSheets_: re-creates a deleted tab and seeds only an empty tab', () => {
  const t = load();
  t.get({ action: 'state', product: 'test' });
  t.exec('__ss.deleteSheet(__ss.getSheetByName("票"));');
  t.exec('__ss.getSheetByName("候補")._data.length = 1;'); // header only -> not "empty", no reseed
  const s = t.get({ action: 'state', product: 'test' });
  assert.strictEqual(s.ok, true);
  assert.deepStrictEqual(s.options, []);
  assert.deepStrictEqual(t.sheet('票'), [['製品', '投票者ID', '候補ID', '日時']]);
  assert.strictEqual(t.sheet('候補').length, 1);
});

// ---------------------------------------------------------------- state
test('state: ttp2 shape, 15 options in order, counts 0, mine empty, JSON mime', () => {
  const t = load();
  const s = t.get({ action: 'state', product: 'ttp2', voter: V1 });
  assert.strictEqual(t.ctx.__mime, 'application/json');
  assert.deepStrictEqual(Object.keys(s).sort(), ['closed', 'deadline', 'maxVotes', 'mine', 'ok', 'options', 'product', 'title'].sort());
  assert.strictEqual(s.product, 'ttp2');
  assert.strictEqual(s.title, 'ThreadsToolsPro2 に欲しい機能');
  assert.strictEqual(s.deadline, '2026-12-13T23:59:59+09:00');
  assert.strictEqual(s.closed, false);
  assert.strictEqual(s.maxVotes, 3);
  assert.deepStrictEqual(s.options.map((o) => o.id), Array.from({ length: 15 }, (_, i) => 'f' + String(i + 1).padStart(2, '0')));
  assert.strictEqual(s.options[0].title, '投稿の分析（閲覧数・いいね）');
  assert.strictEqual(s.options[14].title, 'インスタのストーリーズにシェア');
  assert.deepStrictEqual(s.options[0], { id: 'f01', title: '投稿の分析（閲覧数・いいね）', note: '', count: 0 });
  assert.deepStrictEqual(s.mine, []);
});

test('state: voter optional or invalid -> ok with mine []', () => {
  const t = load();
  t.vote('test', V1, 't01', true);
  for (const p of [{ action: 'state', product: 'test' }, { action: 'state', product: 'test', voter: 'nope' }]) {
    const s = t.get(p);
    assert.strictEqual(s.ok, true);
    assert.deepStrictEqual(s.mine, []);
    assert.strictEqual(s.options[0].count, 1);
  }
});

test('state: hidden options excluded and options sorted by 並び順', () => {
  const t = load();
  t.get({ action: 'state', product: 'test' });
  // t05 hidden (FALSE string as typed by hand), t03 moved to the top
  t.exec('var d = __ss.getSheetByName("候補")._data; d.forEach(function (r) { if (r[1] === "t05") r[5] = "FALSE"; if (r[1] === "t03") r[4] = 0; });');
  const s = t.get({ action: 'state', product: 'test' });
  assert.deepStrictEqual(s.options.map((o) => o.id), ['t03', 't01', 't02', 't04']);
});

test('state: deadline stored as a Date cell is returned as ISO +09:00', () => {
  const t = load();
  t.get({ action: 'state', product: 'test' });
  t.exec('__ss.getSheetByName("設定")._data[2][2] = new Date("2027-12-31T23:59:59+09:00");');
  const s = t.get({ action: 'state', product: 'test' });
  assert.strictEqual(s.deadline, '2027-12-31T23:59:59+09:00');
  assert.strictEqual(s.closed, false);
});

test('state: closed product reports closed:true', () => {
  const t = load();
  const s = t.get({ action: 'state', product: 'test-closed' });
  assert.strictEqual(s.ok, true);
  assert.strictEqual(s.closed, true);
});

// ---------------------------------------------------------------- vote
test('vote: add then remove (row written / deleted, count and mine follow)', () => {
  const t = load();
  const a = t.vote('test', V1, 't01', true);
  assert.strictEqual(a.ok, true);
  assert.strictEqual(a.options.find((o) => o.id === 't01').count, 1);
  assert.deepStrictEqual(a.mine, ['t01']);
  const rows = t.sheet('票').slice(1);
  assert.strictEqual(rows.length, 1);
  assert.deepStrictEqual(rows[0].slice(0, 3), ['test', V1, 't01']);
  assert.strictEqual(rows[0][3], new Date(NOW).toISOString()); // a Date cell
  const r = t.vote('test', V1, 't01', false);
  assert.strictEqual(r.ok, true);
  assert.strictEqual(r.options.find((o) => o.id === 't01').count, 0);
  assert.deepStrictEqual(r.mine, []);
  assert.strictEqual(t.sheet('票').length, 1);
});

test('vote: idempotent add and remove', () => {
  const t = load();
  t.vote('test', V1, 't01', true);
  const again = t.vote('test', V1, 't01', true);
  assert.strictEqual(again.ok, true);
  assert.strictEqual(t.sheet('票').length, 2);
  assert.strictEqual(again.options[0].count, 1);
  t.vote('test', V1, 't01', false);
  const missing = t.vote('test', V1, 't01', false);
  assert.strictEqual(missing.ok, true);
  assert.strictEqual(t.sheet('票').length, 1);
  const never = t.vote('test', V1, 't02', false);
  assert.strictEqual(never.ok, true);
});

test('vote: voter id is case-insensitive (stored lowercase)', () => {
  const t = load();
  t.vote('test', V1.toUpperCase(), 't01', true);
  assert.strictEqual(t.sheet('票')[1][1], V1);
  const s = t.get({ action: 'state', product: 'test', voter: V1 });
  assert.deepStrictEqual(s.mine, ['t01']);
  const off = t.vote('test', V1.toUpperCase(), 't01', false);
  assert.deepStrictEqual(off.mine, []);
  assert.strictEqual(t.sheet('票').length, 1);
});

test('vote: 4th vote refused with limit; after removing one it can be added', () => {
  const t = load();
  for (const o of ['t01', 't02', 't03']) assert.strictEqual(t.vote('test', V1, o, true).ok, true);
  assert.deepStrictEqual(t.vote('test', V1, 't04', true), { ok: false, error: 'limit' });
  assert.strictEqual(t.sheet('票').length, 4);
  // re-adding an existing vote at the limit is still ok (idempotent)
  assert.strictEqual(t.vote('test', V1, 't03', true).ok, true);
  t.vote('test', V1, 't01', false);
  const ok = t.vote('test', V1, 't04', true);
  assert.strictEqual(ok.ok, true);
  assert.deepStrictEqual(ok.mine, ['t02', 't03', 't04']);
  // another voter is independent
  assert.strictEqual(t.vote('test', V2, 't04', true).options.find((o) => o.id === 't04').count, 2);
});

test('vote: votes on a later-hidden option do not count toward the limit', () => {
  const t = load();
  for (const o of ['t01', 't02', 't03']) t.vote('test', V1, o, true);
  t.exec('__ss.getSheetByName("候補")._data.forEach(function (r) { if (r[1] === "t03") r[5] = false; });');
  const s = t.vote('test', V1, 't04', true);
  assert.strictEqual(s.ok, true);
  assert.deepStrictEqual(s.mine, ['t01', 't02', 't04']);
});

test('vote: closed product refused (add and remove)', () => {
  const t = load();
  assert.deepStrictEqual(t.vote('test-closed', V1, 'c01', true), { ok: false, error: 'closed' });
  assert.deepStrictEqual(t.vote('test-closed', V1, 'c01', false), { ok: false, error: 'closed' });
  assert.strictEqual(t.sheet('票').length, 1);
});

test('vote: product closes when the deadline passes', () => {
  const t = load();
  t.setNow('2027-12-31T23:59:59+09:00');
  assert.strictEqual(t.vote('test', V1, 't01', true).ok, true);
  t.setNow('2028-01-01T00:00:00+09:00');
  assert.deepStrictEqual(t.vote('test', V1, 't02', true), { ok: false, error: 'closed' });
});

test('vote: unknown / hidden / other-product option refused with bad_option', () => {
  const t = load();
  assert.deepStrictEqual(t.vote('test', V1, 'x99', true), { ok: false, error: 'bad_option' });
  assert.deepStrictEqual(t.vote('test', V1, 'f01', true), { ok: false, error: 'bad_option' });
  assert.deepStrictEqual(t.vote('test', V1, '', true), { ok: false, error: 'bad_option' });
  assert.deepStrictEqual(t.vote('test', V1, null, true), { ok: false, error: 'bad_option' });
  t.exec('__ss.getSheetByName("候補")._data.forEach(function (r) { if (r[1] === "t05") r[5] = false; });');
  assert.deepStrictEqual(t.vote('test', V1, 't05', true), { ok: false, error: 'bad_option' });
  assert.strictEqual(t.sheet('票').length, 1);
});

test('vote: bad voter refused', () => {
  const t = load();
  for (const v of ['', 'abc', null, 123, '3f2b8c1e-9a4d-1e7f-8b21-0c5d6e7f8a90']) {
    assert.deepStrictEqual(t.vote('test', v, 't01', true), { ok: false, error: 'bad_voter' }, String(v));
  }
  assert.strictEqual(t.sheet('票').length, 1);
});

test('vote: bad product refused (POST and GET)', () => {
  const t = load();
  assert.deepStrictEqual(t.vote('nope', V1, 't01', true), { ok: false, error: 'bad_product' });
  assert.deepStrictEqual(t.vote(undefined, V1, 't01', true), { ok: false, error: 'bad_product' });
  assert.deepStrictEqual(t.get({ action: 'state', product: 'nope' }), { ok: false, error: 'bad_product' });
  assert.deepStrictEqual(t.get({ action: 'state' }), { ok: false, error: 'bad_product' });
});

test('vote: "on" must be a boolean', () => {
  const t = load();
  assert.deepStrictEqual(t.vote('test', V1, 't01', 'true'), { ok: false, error: 'bad_request' });
  assert.deepStrictEqual(t.post({ action: 'vote', product: 'test', voter: V1, option: 't01' }), { ok: false, error: 'bad_request' });
});

test('vote: writes happen under the script lock and the lock is always released', () => {
  const t = load();
  t.get({ action: 'state', product: 'test' }); // setup lock (1)
  const before = t.run('__lock.waits');
  t.vote('test', V1, 't01', true);
  t.vote('test', V1, 'x99', true); // error path
  t.idea('test', V1, 'a');
  assert.strictEqual(t.run('__lock.waits') - before, 3);
  assert.strictEqual(t.run('__lock.held'), false);
  assert.strictEqual(t.run('__lock.waits'), t.run('__lock.releases'));
  t.exec('__lock.failNext = true;');
  assert.deepStrictEqual(t.vote('test', V1, 't02', true), { ok: false, error: 'busy' });
});

// ---------------------------------------------------------------- idea
test('idea: stored trimmed as text with date/product/voter', () => {
  const t = load();
  assert.deepStrictEqual(t.idea('test', V1, '  テスト  '), { ok: true });
  const rows = t.sheet('追加の案').slice(1);
  assert.strictEqual(rows.length, 1);
  assert.deepStrictEqual(rows[0], [new Date(NOW).toISOString(), 'test', V1, 'テスト']);
});

test('idea: length 1-200 (code points), non-string refused', () => {
  const t = load();
  for (const bad of ['', '   ', '\n\t', 'あ'.repeat(201), null, 5, ['a']]) {
    assert.deepStrictEqual(t.idea('test', V1, bad), { ok: false, error: 'bad_text' }, JSON.stringify(bad));
  }
  assert.deepStrictEqual(t.idea('test', V1, 'あ'.repeat(200)), { ok: true });
  assert.deepStrictEqual(t.idea('test', V2, '😀'.repeat(200)), { ok: true }); // 400 UTF-16 units, 200 chars
  assert.strictEqual(t.sheet('追加の案').length, 3);
});

test('idea: max 5 per voter per JST day, resets at JST midnight', () => {
  const t = load();
  t.setNow('2026-12-06T23:58:00+09:00');
  for (let i = 1; i <= 5; i++) assert.deepStrictEqual(t.idea('test', V1, 'idea ' + i), { ok: true });
  assert.deepStrictEqual(t.idea('test', V1, 'idea 6'), { ok: false, error: 'too_many_ideas' });
  assert.deepStrictEqual(t.idea('ttp2', V1, 'other product'), { ok: false, error: 'too_many_ideas' });
  assert.deepStrictEqual(t.idea('test', V2, 'other voter'), { ok: true });
  t.setNow('2026-12-07T00:00:00+09:00');
  assert.deepStrictEqual(t.idea('test', V1, 'next day'), { ok: true });
  assert.strictEqual(t.sheet('追加の案').length, 1 + 5 + 1 + 1);
});

test('idea: closed / bad product / bad voter refused', () => {
  const t = load();
  assert.deepStrictEqual(t.idea('test-closed', V1, 'x'), { ok: false, error: 'closed' });
  assert.deepStrictEqual(t.idea('nope', V1, 'x'), { ok: false, error: 'bad_product' });
  assert.deepStrictEqual(t.idea('test', 'nope', 'x'), { ok: false, error: 'bad_voter' });
  assert.strictEqual(t.sheet('追加の案').length, 1);
});

test('idea: formula-like text is stored as plain text, never as a formula', () => {
  const t = load();
  const texts = ['=1+1', '+81 90', '-cmd', '@SUM(A1)', ' =HYPERLINK("x")', '\t=1', "'quoted", '12/3'];
  texts.forEach((x, i) => assert.deepStrictEqual(t.idea('test', i < 5 ? V1 : V2, x), { ok: true }, x));
  const stored = t.sheet('追加の案').slice(1).map((r) => r[3]);
  assert.deepStrictEqual(stored, texts.map((x) => x.trim()));
  const all = JSON.stringify(t.sheet('追加の案')) + JSON.stringify(t.sheet('票'));
  assert.ok(!all.includes('__formula'), 'a formula cell was written');
});

// ---------------------------------------------------------------- request handling
test('bad JSON / unknown action / missing body', () => {
  const t = load();
  assert.deepStrictEqual(t.post('not json'), { ok: false, error: 'bad_request' });
  assert.deepStrictEqual(t.post('null'), { ok: false, error: 'bad_request' });
  assert.deepStrictEqual(t.post({ action: 'drop' }), { ok: false, error: 'bad_action' });
  assert.deepStrictEqual(t.get({ action: 'drop', product: 'test' }), { ok: false, error: 'bad_action' });
  assert.deepStrictEqual(t.get({}), { ok: false, error: 'bad_action' });
  assert.deepStrictEqual(JSON.parse(t.run('doPost({}).getContent()')), { ok: false, error: 'bad_request' });
  assert.deepStrictEqual(JSON.parse(t.run('doGet(undefined).getContent()')), { ok: false, error: 'bad_action' });
});

test('unexpected exception -> server_error JSON', () => {
  const t = load();
  t.exec('SpreadsheetApp = { getActiveSpreadsheet: function () { throw new Error("boom"); } };');
  t.exec('console = { error: function () {}, log: function () {} };');
  assert.deepStrictEqual(t.get({ action: 'state', product: 'test' }), { ok: false, error: 'server_error' });
});

// ---------------------------------------------------------------- report
let failed = 0;
for (const [ok, name, e] of results) {
  if (ok) console.log('ok   - ' + name);
  else { failed++; console.log('FAIL - ' + name + '\n       ' + (e && e.message ? e.message.split('\n').join('\n       ') : e)); }
}
console.log(`\n${results.length - failed}/${results.length} passed`);
process.exit(failed ? 1 : 0);

/*
 * Version History
 * ver1.0 2026-12-06 新規: 票の追加・削除・冪等・4 票目の拒否・締切・候補/投票者/製品の検査・数式エスケープ・追加の案の長さと 1 日 5 件
 */
