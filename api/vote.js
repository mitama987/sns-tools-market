/* 機能投票 API（Vercel Function・/api/vote）。中身は ./_lib/vote.js、設定は vote/config/<製品>.json
   GET  /api/vote?product=ttp2&voter=<uuid>            → {ok, product, closed, maxVotes, counts:{id:n}, mine:[id]}
   POST /api/vote {action:'vote', product, voter, option, on} → 同じ形
   POST /api/vote {action:'idea', product, voter, text}       → {ok:true}
   失敗は {ok:false, error}（closed・limit・bad_option・bad_voter・bad_product・bad_text・too_many_ideas・bad_request・server_error）
   Upstash の URL と鍵は Vercel の環境変数（KV_REST_API_URL / KV_REST_API_TOKEN）。コードには書かない */
'use strict';
const path = require('node:path');
const V = require('./_lib/vote.js');

const CONFIG_DIR = path.join(__dirname, '..', 'vote', 'config');

module.exports = async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  const env = V.redisEnv(process.env);
  let out;
  if (!env) {
    out = { status: 500, body: { ok: false, error: 'server_error' } };
  } else {
    const svc = V.makeService({ configDir: CONFIG_DIR, redis: V.upstash(env.url, env.token) });
    let body = null;
    try { body = req.body; } catch (e) { body = null; } // 壊れた JSON だと req.body を読む時点で投げる → bad_request
    out = await V.handle(svc, { method: req.method, query: req.query, body });
  }
  res.statusCode = out.status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.end(JSON.stringify(out.body));
};

/*
Version History
- ver2.0 (2026-12-07): 新規。GAS の Web アプリの代わり（同じオリジン・転送なし・Upstash Redis）
*/
