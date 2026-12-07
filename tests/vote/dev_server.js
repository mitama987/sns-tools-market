/* 手元の確認用サーバー: リポジトリの静的ファイル＋ /api/vote（Redis の代わりに FakeRedis・メモリだけ）
   node tests/vote/dev_server.js [ポート] [API の遅れ ms]
   例: node tests/vote/dev_server.js 5602 800 → http://127.0.0.1:5602/vote/ttp2/（数が 0.8 秒遅れて届く） */
'use strict';
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const V = require('../../api/_lib/vote.js');
const FakeRedis = require('./fake_redis.js');

const ROOT = path.join(__dirname, '..', '..');
const PORT = Number(process.argv[2]) || 5602;
const DELAY = Number(process.argv[3]) || 0;
const redis = new FakeRedis();
const svc = V.makeService({ configDir: path.join(ROOT, 'vote', 'config'), redis });
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.png': 'image/png', '.ico': 'image/x-icon', '.webp': 'image/webp', '.svg': 'image/svg+xml' };

http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x');
  if (u.pathname === '/api/vote') {
    let raw = '';
    req.on('data', (c) => { raw += c; });
    req.on('end', async () => {
      await new Promise((r) => setTimeout(r, DELAY));
      const out = await V.handle(svc, { method: req.method, query: Object.fromEntries(u.searchParams), body: raw });
      res.writeHead(out.status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify(out.body));
    });
    return;
  }
  let p = path.normalize(path.join(ROOT, decodeURIComponent(u.pathname)));
  if (!p.startsWith(ROOT)) { res.writeHead(403); res.end(); return; }
  if (fs.existsSync(p) && fs.statSync(p).isDirectory()) p = path.join(p, 'index.html');
  if (!fs.existsSync(p)) { res.writeHead(404); res.end('not found'); return; }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
}).listen(PORT, '127.0.0.1', () => console.log('http://127.0.0.1:' + PORT + '/vote/ttp2/ (api delay ' + DELAY + 'ms)'));

/*
Version History
- ver2.0 (2026-12-07): 新規
*/
