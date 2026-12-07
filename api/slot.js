/* クーポンスロット API（Vercel Function・/api/slot）。中身は ./_lib/slot.js、設定は slot/config/<キャンペーン>.json
   GET  /api/slot?player=<uuid v4>          → {ok, closed, start, end, daily, left, stock:{"1":n,"2":n}, best:null|{rank, code, expiresAt}}
   POST /api/slot {action:'spin', player}    → {ok, rank:0〜3, left, stock, best, replaced:null|{rank, code}, kept}
   失敗は {ok:false, error}（closed・limit・ip_limit・bad_player・bad_request・try_again・server_error）
   Upstash の URL と鍵（KV_REST_API_URL / KV_REST_API_TOKEN）と Stripe の制限つきキー（STRIPE_SECRET_KEY・プロモーションコードの書き込み）は
   Vercel の環境変数。コードには書かない・ログに出さない */
'use strict';
const path = require('node:path');
const S = require('./_lib/slot.js');
const V = require('./_lib/vote.js');

const CAMPAIGN = 'nenmatsu';
const CONFIG_DIR = path.join(__dirname, '..', 'slot', 'config');

async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  const env = S.redisEnv(process.env);
  const stripeKey = process.env.STRIPE_SECRET_KEY;
  const cfg = S.loadConfig(CONFIG_DIR, CAMPAIGN);
  let out;
  if (!env || !stripeKey || !cfg) {
    out = { status: 500, body: { ok: false, error: 'server_error' } };
  } else {
    const svc = S.makeService({ config: cfg, redis: V.upstash(env.url, env.token), stripe: S.stripeRest(stripeKey) });
    let body = null;
    try { body = req.body; } catch (e) { body = null; } // 壊れた JSON だと req.body を読む時点で投げる → bad_request
    out = await S.handle(svc, { method: req.method, query: req.query, body, ip: S.clientIp(req.headers) });
  }
  res.statusCode = out.status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.end(JSON.stringify(out.body));
}

module.exports = handler;
module.exports.CAMPAIGN = CAMPAIGN;

/*
Version History
- ver1.0 (2026-12-07): 新規。年末大感謝祭クーポンスロット（キャンペーン nenmatsu）
*/
