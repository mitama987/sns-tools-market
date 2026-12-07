/* 手元の確認用サーバー: リポジトリの静的ファイル＋ /api/slot（Redis と Stripe は偽物・メモリだけ・本物の Stripe には行かない）
   node tests/slot/dev_server.js [ポート] [等の固定 0〜3 か rand] [API の遅れ ms] [今の時刻 ISO]
   例: node tests/slot/dev_server.js 5610            → http://127.0.0.1:5610/xtp3/slot/（設定どおりの確率）
       node tests/slot/dev_server.js 5610 1 800      → 毎回 1 位を引く（在庫が切れたら下の等）・0.8 秒遅れて返す
       node tests/slot/dev_server.js 5610 rand 0 2026-12-06T12:00:00+09:00 → 始まる前（closed）を見る */
'use strict';
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const S = require('../../api/_lib/slot.js');
const { FakeRedis, FakeStripe } = require('./fakes.js');

const ROOT = path.join(__dirname, '..', '..');
const PORT = Number(process.argv[2]) || 5610;
const FIX = process.argv[3] && process.argv[3] !== 'rand' ? Number(process.argv[3]) : null;
const DELAY = Number(process.argv[4]) || 0;
const NOW = process.argv[5] ? Date.parse(process.argv[5]) : null;
const cfg = S.loadConfig(path.join(ROOT, 'slot', 'config'), 'nenmatsu');
const ROLL_OF = { 1: 0, 2: cfg.prizes[0].bp, 3: cfg.prizes[0].bp + cfg.prizes[1].bp, 0: S.ROLL_MAX - 1 };
const stripeApi = new FakeStripe();
const svc = S.makeService({
  config: cfg, redis: new FakeRedis(), stripe: S.stripeRest('sk_test_dev_server_fake', stripeApi.fetch),
  now: NOW ? () => NOW : undefined,
  roll: FIX == null ? undefined : () => ROLL_OF[FIX],
});
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.png': 'image/png', '.ico': 'image/x-icon', '.webp': 'image/webp', '.svg': 'image/svg+xml',
  '.jpg': 'image/jpeg', '.mp3': 'audio/mpeg', '.woff2': 'font/woff2' };

http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  if (u.pathname === '/api/slot') {
    let raw = '';
    req.on('data', (c) => { raw += c; });
    req.on('end', async () => {
      await new Promise((r) => setTimeout(r, DELAY));
      const out = await S.handle(svc, { method: req.method, query: Object.fromEntries(u.searchParams), body: raw, ip: '127.0.0.1' });
      res.writeHead(out.status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify(out.body));
    });
    return;
  }
  if (u.pathname.startsWith('/slot/config/')) { res.writeHead(302, { Location: '/' }); res.end(); return; } // 本番と同じく配らない
  let p = path.normalize(path.join(ROOT, decodeURIComponent(u.pathname)));
  if (!p.startsWith(ROOT)) { res.writeHead(403); res.end(); return; }
  if (fs.existsSync(p) && fs.statSync(p).isDirectory()) p = path.join(p, 'index.html');
  if (!fs.existsSync(p)) { res.writeHead(404); res.end('not found'); return; }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
}).listen(PORT, '127.0.0.1', () => console.log('http://127.0.0.1:' + PORT + '/xtp3/slot/ (roll ' + (FIX == null ? 'rand' : FIX)
  + ', api delay ' + DELAY + 'ms' + (NOW ? ', now ' + process.argv[5] : '') + ')'));

/*
Version History
- ver1.0 (2026-12-07): 新規
*/
