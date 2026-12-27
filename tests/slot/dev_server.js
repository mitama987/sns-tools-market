/* 手元の確認用サーバー: リポジトリの静的ファイル＋ /api/slot（Redis と Stripe は偽物・メモリだけ・本物の Stripe には行かない）
   node tests/slot/dev_server.js [ポート] [等の固定 0〜3 か rand] [API の遅れ ms] [今の時刻 ISO]
   例: node tests/slot/dev_server.js 5610            → http://127.0.0.1:5610/xtp3/slot/（設定どおりの確率）
       node tests/slot/dev_server.js 5610 1 800      → 毎回 1 位を引く（在庫が切れたら下の等）・0.8 秒遅れて返す
       node tests/slot/dev_server.js 5610 rand 0 2026-12-06T12:00:00+09:00 → 始まる前（closed）を見る
       node tests/slot/dev_server.js 5610 seq:0,3,2,1   → 見せる用: 結果をこの順にくり返す・ページを読み直すと回数と在庫が戻る

   スロット B（campaign=market）は 6 つ目に on／off／out（省くと assets/market-campaign.json のまま）。API とページの両方に同じスイッチを返す
       node tests/slot/dev_server.js 5610 rand 0 "" on  → 始まっている（きのうから・段の終わりはファイルの日付。過ぎていれば 28 日後）
         → http://127.0.0.1:5610/slot/（スロット B のページ。動画は 30 秒）
       … off → 一番上の on が false ／ out → on だが期間の外（きのう終わった）／ pre → on だが始まる前（あした始まる）
       … ny → 2027/1/1（確変の日）にする: サーバーとページの時計を、今の時刻のまま日付だけ 1/1 へずらす。スイッチはファイルのまま on
         （ふだんの確率の日は /__dev/skip?ms=86400000 で 1/2 に）。1 回線 1 日 3 回も本物どおり（別の回線は x-forwarded-for で名乗る）
       3 つ目の等の指定（1・seq:1,0,3,2・rand）は、スロット B では「引く等」（0＝¥2,000）。ny のように抽選の日だけ効く。在庫と持っている札の決まりは本物どおり
         回せた回だけ seq が進む（年末と違い、ページを読み直しても回数と在庫は戻さない。1 日 1 回なので、次の等を見るのは /__dev/reset か /__dev/skip のあと）
         例: node tests/slot/dev_server.js 5610 seq:1,0,3,2 0 "" ny demo
       … on demo → 見本を人に見せる用: 購入ボタンは本番の決済に行かず「見本です」の画面に・計測のタグを外す
         → http://127.0.0.1:5610/ ・ /xtp3/#plans ・ /spike/
     確認用の入口（本番には無い）: /__dev/use?code=SLOT-…（決済で使ったことにする）・/__dev/skip?ms=86400000（API の時計だけ進める。
       ny は、読み直すとページの時計も進む＝1/2 の画面）・/__dev/left?n=0,5,30（1等〜3等の残り）・/__dev/reset（回数・在庫・時計をはじめから。seq は続きから） */
'use strict';
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const S = require('../../api/_lib/slot.js');
const { FakeRedis, FakeStripe } = require('./fakes.js');

const ROOT = path.join(__dirname, '..', '..');
const PORT = Number(process.argv[2]) || 5610;
const SEQ = /^seq:[0-3](,[0-3])*$/.test(process.argv[3] || '') ? process.argv[3].slice(4).split(',').map(Number) : null;
let seqAt = 0;
const FIX = !SEQ && process.argv[3] && process.argv[3] !== 'rand' ? Number(process.argv[3]) : null;
const DELAY = Number(process.argv[4]) || 0;
const NOW = process.argv[5] ? Date.parse(process.argv[5]) : null;
const CAMP = process.argv[6] || '';
const DEMO = process.argv[7] === 'demo';
const DAY = 86400000;
let skipped = 0, shift = 0;
const clock = () => (NOW || Date.now()) + skipped + shift;
const cfg = S.loadConfig(path.join(ROOT, 'slot', 'config'), 'nenmatsu');
const ROLL_OF = { 1: 0, 2: cfg.prizes[0].bp, 3: cfg.prizes[0].bp + cfg.prizes[1].bp, 0: S.ROLL_MAX - 1 };
const stripeApi = new FakeStripe();
const makeSvc = () => S.makeService({
  config: cfg, redis: new FakeRedis(), stripe: S.stripeRest('sk_test_dev_server_fake', stripeApi.fetch),
  now: NOW ? () => NOW : undefined,
  roll: SEQ ? () => ROLL_OF[SEQ[seqAt++ % SEQ.length]] : FIX == null ? undefined : () => ROLL_OF[FIX],
});
let svc = makeSvc();
/** スイッチの JSON（6 つ目の指定で on・期間を差し替える） */
function campaignJson() {
  const j = JSON.parse(fs.readFileSync(path.join(ROOT, 'assets', 'market-campaign.json'), 'utf8'));
  if (!CAMP) return j;
  const iso = (days) => new Date((NOW || Date.now()) + days * DAY + 9 * 3600000).toISOString().slice(0, 10);
  j.on = CAMP !== 'off';
  if (CAMP === 'ny') return j;
  const start = iso(CAMP === 'out' ? -30 : CAMP === 'pre' ? 1 : -1) + 'T00:00:00+09:00';
  // on: 段の終わりはファイルの日付のまま（見本の「1/31（日）23:59 まで」を本物と同じにする）。もう過ぎていれば 28 日後
  const fileEnd = Date.parse(j.bulk.end) > (NOW || Date.now()) ? j.bulk.end : null;
  const end = CAMP === 'out' ? iso(-1) + 'T23:59:59+09:00' : fileEnd || iso(28) + 'T23:59:59+09:00';
  Object.assign(j.bulk, { on: true, start, end });
  Object.assign(j.slot, { on: true, start, end: CAMP === 'out' ? end : null });
  return j;
}
/** スロット B: その等を引く目（確変の日と、ふだんの日で境目が違う） */
function marketRoll(tier) {
  if (!tier) return S.ROLL_MAX - 1;
  const boost = S.jstDate(clock()) === LOTTERY.boostDay && campaignJson().slot.special === LOTTERY.boostDay;
  return LOTTERY.prizes.slice(0, tier - 1).reduce((s, p) => s + (boost ? p.boostBp : p.bp), 0);
}
const marketDeps = {
  config: S.loadConfig(path.join(ROOT, 'slot', 'config'), 'market'), redis: new FakeRedis(),
  stripe: S.stripeRest('sk_test_dev_server_fake', stripeApi.fetch), now: clock,
  roll: SEQ ? () => marketRoll(SEQ[seqAt++ % SEQ.length]) : FIX == null ? undefined : () => marketRoll(FIX),
};
const LOTTERY = marketDeps.config.lottery;
if (CAMP === 'ny') shift = Date.parse(LOTTERY.boostDay) - Date.parse(S.jstDate(clock()));
/** ny: ページの時計もサーバーと同じだけずらす（期限・「1/1」の文・段の期間が、本物の 1/1 と同じになる） */
const pageClock = () => '<script>(function(){var D=Date,s=' + (clock() - Date.now()) + ';window.Date=new Proxy(D,{construct:function(t,a){return a.length?new t(...a):new t(t.now()+s);},'
  + 'apply:function(){return new D(D.now()+s).toString();},get:function(t,k){return k==="now"?function(){return t.now()+s;}:t[k];}});})();</script>';
const marketSvc = () => S.makeService(Object.assign({ switch: S.normalizeSwitch(campaignJson(), 'slot') }, marketDeps));
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.png': 'image/png', '.ico': 'image/x-icon', '.webp': 'image/webp', '.svg': 'image/svg+xml',
  '.jpg': 'image/jpeg', '.mp3': 'audio/mpeg', '.woff2': 'font/woff2', '.mp4': 'video/mp4' };

http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  const json = (status, obj) => {
    res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    res.end(JSON.stringify(obj));
  };
  if (u.pathname === '/assets/market-campaign.json') { json(200, campaignJson()); return; }
  if (u.pathname === '/__dev/use') { json(200, { ok: stripeApi.redeem(u.searchParams.get('code')) }); return; }
  if (u.pathname === '/__dev/skip') { skipped += Number(u.searchParams.get('ms')) || 0; json(200, { now: clock() }); return; }
  if (u.pathname === '/__dev/reset') { marketDeps.redis = new FakeRedis(); skipped = 0; json(200, { ok: true }); return; }
  if (u.pathname === '/__dev/left') {
    const left = (u.searchParams.get('n') || '').split(',');
    LOTTERY.prizes.forEach((p, i) => marketDeps.redis.call('HSET', 'slot:market:lot:' + LOTTERY.from, p.tier, Number(left[i]) || 0));
    json(200, { ok: true });
    return;
  }
  if (u.pathname === '/api/slot') {
    let raw = '';
    req.on('data', (c) => { raw += c; });
    req.on('end', async () => {
      await new Promise((r) => setTimeout(r, DELAY));
      const q = Object.fromEntries(u.searchParams);
      const campaign = ((req.method === 'POST' ? S.parseBody(raw) : q) || {}).campaign;
      if (campaign === 'market') {
        const at = seqAt;
        const r = await S.handle(marketSvc(), { method: req.method, query: q, body: raw, ip: req.headers['x-forwarded-for'] || '127.0.0.1' });
        if (r.status !== 200) seqAt = at; // 断られた回（too_early・limit など）は、次に回した人が同じ等を引く
        json(r.status, r.body);
        return;
      }
      if (campaign !== undefined && campaign !== 'nenmatsu') { json(400, { ok: false, error: 'bad_request' }); return; }
      if (SEQ && req.method === 'GET') svc = makeSvc(); // 見せる用: 読み直すたびに回数と在庫を戻す
      const out = await S.handle(svc, { method: req.method, query: q, body: raw, ip: '127.0.0.1' });
      json(out.status, out.body);
    });
    return;
  }
  if (DEMO && u.pathname.startsWith('/api/buy/')) {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end('<meta name="viewport" content="width=device-width"><p style="font:16px/1.8 sans-serif;margin:40px">見本です。本番では、ここで決済画面が開きます<br>' + u.pathname.replace(/[^a-z0-9_/]/g, '').slice(9)
      + (u.searchParams.get('promo') ? '（コードを入れる欄が出る方）' : '') + (u.searchParams.get('slot') ? '（クーポンスロットのコードつき）' : '') + '</p>');
    return;
  }
  if (u.pathname.startsWith('/slot/config/')) { res.writeHead(302, { Location: '/' }); res.end(); return; } // 本番と同じく配らない
  let p = path.normalize(path.join(ROOT, decodeURIComponent(u.pathname)));
  if (!p.startsWith(ROOT)) { res.writeHead(403); res.end(); return; }
  if (fs.existsSync(p) && fs.statSync(p).isDirectory()) p = path.join(p, 'index.html');
  if (!fs.existsSync(p)) { res.writeHead(404); res.end('not found'); return; }
  if ((DEMO || CAMP === 'ny') && p.endsWith('.html')) {
    let html = fs.readFileSync(p, 'utf8');
    if (DEMO) html = html.replace(/https:\/\/stripe-webhook-[^/"]+(?=\/api\/buy\/)/g, '').replace(/<script[^>]*googletagmanager[^>]*><\/script>/g, '');
    if (CAMP === 'ny') html = html.replace(/<head>/, () => '<head>' + pageClock());
    res.writeHead(200, { 'Content-Type': TYPES['.html'], 'Cache-Control': 'no-store' });
    res.end(html);
    return;
  }
  const type = TYPES[path.extname(p)] || 'application/octet-stream', size = fs.statSync(p).size;
  const m = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range || ''); // 動画の途中から（本番の Vercel と同じく 206 で返す）
  if (m && Number(m[1]) < size) {
    const from = Number(m[1]), to = Math.min(size - 1, m[2] ? Number(m[2]) : size - 1);
    res.writeHead(206, { 'Content-Type': type, 'Accept-Ranges': 'bytes', 'Content-Range': `bytes ${from}-${to}/${size}`, 'Content-Length': to - from + 1 });
    fs.createReadStream(p, { start: from, end: to }).pipe(res);
    return;
  }
  res.writeHead(200, { 'Content-Type': type, 'Accept-Ranges': 'bytes', 'Content-Length': size });
  fs.createReadStream(p).pipe(res);
}).listen(PORT, '127.0.0.1', () => console.log('http://127.0.0.1:' + PORT + (CAMP ? '/slot/' : '/xtp3/slot/') + ' (roll ' + (SEQ ? 'seq ' + SEQ.join(',') : FIX == null ? 'rand' : FIX)
  + ', api delay ' + DELAY + 'ms' + (NOW ? ', now ' + process.argv[5] : '') + (CAMP ? ', campaign ' + CAMP : '') + ')'));

/*
Version History
- ver1.6 (2026-12-26): スロット B でも引く等を決められる（1・seq:1,0,3,2）・ny は確変の日・/__dev/fc → /__dev/left（先に回した順は無くなった）
- ver1.5 (2026-12-25): 6 つ目に ny（先着の日 2027/1/1 にする）と pre（始まる前）・/__dev/fc・/__dev/reset・別の回線（x-forwarded-for）
- ver1.4 (2026-12-24): on のとき、段の終わりはファイルの日付のまま（トップ・/xtp3/・/spike/ の見本用）・7 つ目に demo（見本: 購入ボタンを本番につながない）
- ver1.3 (2026-12-24): 動画の途中から返せる（Range → 206）・起動の表示にスロット B のページ /slot/
- ver1.2 (2026-12-24): スロット B（campaign=market・6 つ目の on／off／out・/__dev/use・/__dev/skip）
- ver1.1 (2026-12-07): 見せる用の seq:<等の並び>（結果をくり返す・GET のたびに回数と在庫を戻す）
- ver1.0 (2026-12-07): 新規
*/
