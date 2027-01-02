// トップ（components-amazon.jsx・index.html・フッター）の中身の検査
// 使い方: node --test tests/top/products.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.resolve(__dirname, '..', '..');
const read = (p) => fs.readFileSync(path.join(ROOT, p), 'utf8');
const JSX = read('components-amazon.jsx');
const HTML = read('index.html');

// データ部（JSX を含まない先頭〜「Logo」の手前）だけを動かす
function loadData() {
  const cut = JSX.indexOf('// ─── Logo');
  assert.ok(cut > 0, 'データ部の終わり（Logo の見出し）が見つからない');
  const src = JSX.slice(0, cut) +
    '\n;({ PRODUCTS, SHELVES, FOR_SALE, FREE, SOON, LISTED, alive, txt });';
  return vm.runInNewContext(src, { Date, console });
}
const D = loadData();
const by = (id) => D.PRODUCTS.find((p) => p.id === id);
const J = (x) => JSON.parse(JSON.stringify(x)); // 別コンテキストの配列を手元の配列に
const noHistory = (s, mark) => s.slice(0, s.lastIndexOf(mark)); // 履歴の欄は検査から外す

const ORDER = ['xtp6', 'xtp4', 'xtp3', 'spike', 'set', 'affilia', 'xdiag', 'ttp2', 'bsky', 'fb', 'irodori', 'ameblo', 'note', 'relist', 'shift', 'shorts'];

test('16 個が決めた順に並ぶ', () => {
  assert.deepEqual(J(D.PRODUCTS.map((p) => p.id)), ORDER);
});

test('棚ごとの中身', () => {
  const shelf = Object.fromEntries(D.SHELVES.map((s) => [s.id, J(D.PRODUCTS.filter((p) => p.shelf === s.id).map((p) => p.id))]));
  assert.deepEqual(shelf, {
    x: ['xtp6', 'xtp4', 'xtp3', 'spike', 'set', 'affilia', 'xdiag'],
    text: ['ttp2', 'bsky'],
    meta: ['fb', 'irodori'],
    blog: ['ameblo', 'note'],
    other: ['relist', 'shift', 'shorts'],
  });
});

test('件数: 販売中 9・無料 3・準備中 4（お休み中 3 を含む）・絞り込みの分母 12', () => {
  assert.equal(D.FOR_SALE.length, 9);
  assert.deepEqual(J(D.FREE.map((p) => p.id)), ['affilia', 'xdiag', 'shift']);
  assert.deepEqual(J(D.SOON.map((p) => p.id)), ['bsky', 'fb', 'irodori', 'ameblo']);
  assert.equal(D.LISTED.length, 12);
});

test('準備中以外はボタンと行き先がある', () => {
  for (const p of D.LISTED) {
    assert.ok(p.cta, p.id + ' のボタンの字');
    assert.ok(p.ctaHref || p.href, p.id + ' の行き先');
    if (p.secondary) assert.ok(p.secondary.label && p.secondary.href, p.id + ' の 2 つ目のボタン');
  }
  // Irodori は準備中のまま、先行登録だけ受け付ける（棚のカードの絵もアイコン）
  const i = by('irodori');
  assert.ok(i.comingSoon && i.cta === '先行登録する' && i.ctaType === 'waitlist');
  assert.ok(i.ctaHref.startsWith('https://irodori.youpapatools.com/'));
  assert.ok(i.shot === undefined, 'Irodori のカードの絵はアイコン');
});

test('値段と行き先', () => {
  assert.equal(by('spike').price, 10000);
  assert.equal(by('spike').secondary.href, 'spike/');
  assert.equal(by('set').price, 13000);
  assert.equal(by('set').href, 'set/');
  assert.equal(by('set').ctaHref, undefined, '発信セットのボタンは製品ページへ');
  assert.equal(by('relist').price, 3000);
  assert.equal(by('relist').secondary.href, 'relist/');
  assert.equal(by('shorts').price, 10000);
  assert.equal(by('shorts').ctaType, 'external');
});

test('シフト表: マスは棚のカードへ・見本のボタン 2 つ', () => {
  const s = by('shift');
  assert.equal(s.href, undefined);
  assert.match(s.ctaHref, /^https:\/\/shift-cafe\.pages\.dev\//);
  assert.match(s.secondary.href, /^https:\/\/shift-kumiawase\.pages\.dev\//);
  assert.equal(s.ctaType, 'sample');
  assert.equal(s.secondary.ctaType, 'sample');
});

test('抽選の札と行は 2027-02-01 00:00 JST に消える・夜勤版に「抽選」と書かない', () => {
  const s = by('shift');
  const timed = [...s.badges, ...s.bullets].filter((x) => typeof x === 'object');
  assert.equal(timed.length, 2);
  for (const x of timed) {
    assert.equal(Date.parse(x.until), Date.parse('2027-02-01T00:00:00+09:00'));
    assert.match(x.t, /カフェ版/);
    assert.match(x.t, /抽選/);
    assert.equal(D.alive(x, Date.parse('2026-12-31T23:59:59+09:00')), true);
    assert.equal(D.alive(x, Date.parse('2027-02-01T00:00:00+09:00')), false);
  }
  assert.equal(D.alive('文字だけ'), true);
  assert.equal(D.txt('文字だけ'), '文字だけ');
  for (const x of s.bullets.map(D.txt).filter((t) => t.startsWith('夜勤版'))) assert.ok(!x.includes('抽選'), x);
});

test('お休み中・終了の 4 つは、製品ページに購入ボタンが無い', () => {
  for (const [d, label] of [['fb-like', '販売をお休みしています'], ['ameblo-like', '販売をお休みしています'], ['bluesky', '販売をお休みしています'], ['yay', '販売を終了しました']]) {
    const h = noHistory(read(d + '/index.html'), 'Version History');
    assert.ok(!h.includes('/api/buy/'), d + ' に購入のリンクが残っている');
    assert.equal(h.split(label).length - 1, 2, d + ' の押せないボタン');
  }
  for (const d of ['note-bot', 'relist', 'spike', 'set']) assert.ok(read(d + '/index.html').includes('/api/buy/'), d + ' は買える');
  for (const id of ['bsky', 'fb', 'ameblo']) assert.ok(by(id).paused && !by(id).ctaHref, id);
  assert.ok(!noHistory(JSX, 'Version History').includes('Yay'));
});

test('書かない言葉', () => {
  const body = noHistory(JSX, 'Version History');
  for (const w of ['InstagramToolsPro', 'アダルト']) assert.ok(!body.includes(w), w);
  const a = JSON.stringify(by('affilia'));
  assert.ok(!a.includes('凍結しない'));
  assert.ok(a.includes('責任'));
  const i = by('irodori');
  assert.ok(!/insta|gram|ig/i.test(i.id + ' ' + i.short), '製品名に Insta・Gram・IG を入れない');
});

test('サムネが全部ある（640px の WebP・200KB 未満）', () => {
  for (const p of D.PRODUCTS) {
    const f = path.join(ROOT, 'thumbs', p.id + '.webp');
    assert.ok(fs.existsSync(f), f);
    const buf = fs.readFileSync(f);
    assert.equal(buf.toString('latin1', 8, 12), 'WEBP', f);
    assert.ok(buf.length < 200 * 1024, f + ' ' + buf.length);
  }
});

test('index.html: 数を直に書かない・JSON-LD 11 個・noscript', () => {
  const body = noHistory(HTML, 'Version History');
  assert.ok(!/9 ?種/.test(body));
  const ld = JSON.parse(HTML.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1]);
  const list = ld['@graph'].find((x) => x['@type'] === 'ItemList').itemListElement;
  assert.deepEqual(list.map((x) => x.position), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
  assert.deepEqual(list.slice(8).map((x) => [x.item.name, x.item.offers.price]), [['Spike', '10000'], ['メルカリ再出品', '3000'], ['発信セット', '13000']]);
  const ns = HTML.match(/<noscript>([\s\S]*?)<\/noscript>/)[1];
  for (const h of ['"spike/"', '"set/"', '"relist/"', 'x-operation-diagnosis', 'shift-cafe', 'shift-kumiawase', 'coconala.com']) assert.ok(ns.includes(h), h);
});

test('共通フッターに Spike・診断・メルカリ再出品・ショート動画', () => {
  const ctx = { window: { MarketFooterManual: true }, document: { getElementById: () => ({}) } };
  vm.runInNewContext(read('assets/js/market-footer.js'), ctx);
  const h = ctx.window.MarketFooter.html();
  for (const u of ['/spike/"', '/relist/"', 'x-operation-diagnosis.web.app', 'coconala.com/services/4346113']) assert.ok(h.includes(u), u);
});

test('サムネの出し方を変えるのは発信セットだけ（横長の絵。マスは右側・札は全体）', () => {
  assert.deepEqual(J(D.PRODUCTS.filter((p) => p.thumbFit || p.thumbBg).map((p) => p.id)), ['set']);
  assert.deepEqual(J(by('set').thumbFit), { tile: 'object-cover object-right', card: 'object-contain' });
  assert.equal(by('set').thumbBg, '#23252B');
});

test('計測が新しい棚を見ている', () => {
  assert.ok(read('assets/js/market-track.js').includes("'shelf-other'"));
});

/*
Version History
- ver1.1 (2027-01-02): 発信セットを足して 16 個に
- ver1.0 (2026-12-23): 新規（トップに 7 つ足したとき）
*/

test('決まったロゴがある製品は、AI に描かせず実物のマークで組む', () => {
  const read = (f) => require('fs').readFileSync(require('path').join(__dirname, '../../scripts', f), 'utf8');
  const gen = read('gen_thumbs.py');
  const compose = read('compose_thumbs.py');
  for (const k of ['affilia', 'irodori', 'xdiag', 'relist']) {
    assert.ok(!gen.includes(`"${k}": {`), `${k} が gen_thumbs.py にある`);
    assert.ok(compose.includes(`"${k}": dict(`), `${k} が compose_thumbs.py にない`);
  }
  assert.ok(compose.includes('M16 49 L32 14 L48 49'), 'Affilia の A-1 の線');
});
