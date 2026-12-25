/* クーポンスロット API（Vercel Function・/api/slot）。中身は ./_lib/slot.js、設定は slot/config/<キャンペーン>.json
   GET  /api/slot?player=<uuid v4>          → {ok, closed, start, end, daily, left, stock:{"1":n,"2":n}, best:null|{rank, code, expiresAt}}
   POST /api/slot {action:'spin', player}    → {ok, rank:0〜3, left, stock, best, replaced:null|{rank, code}, kept}
   キャンペーンは campaign で選ぶ（GET は ?campaign=・POST は本文の campaign・許可リストだけ・無ければ年末 nenmatsu）
   market（スロット B・入切は assets/market-campaign.json）は、上の形に項目が増え、start（動画を見始めた）が要る。持っていても 1 日 1 回まわせる:
   GET  ?campaign=market&player=            → {…, best, gone:null|{reason:'used'|'expired', expiresAt, amountOff}, nextAt, amountOff, minAmount, videoSec, tiers, boost}
   POST {campaign:'market', action:'start', player} → {ok, videoSec, waitMs}
   POST {campaign:'market', action:'spin', player}  → {…, best, kept, nextAt, amountOff, minAmount, tier, tiers, boost}
   POST {campaign:'market', action:'selftest'}      → {ok}（発行の試し・60 秒に 1 回・コードは返さない・在庫も回数も変えない・スイッチが off でも動く）
     best ＝ {rank, code, expiresAt, amountOff, tier, only}（tier は 0＝ふだん・1〜3＝抽選の等。only は使える商品・null は限定なし）
     tier ＝ 今回出た等（在庫が無くて下の等に落ちた後・0＝¥2,000）。kept ＝ 持っている札の方が大きいか同じ等なので、札（best）はそのまま
     tiers ＝ [{tier, amountOff, total, left, prob, usual}]（抽選の期間だけ。ほかの日は []）。prob は今日の確率・usual はふだんの確率（どちらも "1/100" の文字）
     boost ＝ 確変中か（1/1 だけ true）
     一番外の amountOff・minAmount は、いつもふだんの額（¥2,000・¥10,000）。届いた額は best を見る
   market だけの失敗: too_early（waitMs つき・見始めていなければ null）・selftest は too_soon（60 秒以内）と server_error（failed＝だめだった等・0 はふだん）
   失敗は {ok:false, error}（closed・limit・ip_limit・bad_player・bad_request・try_again・server_error）
   Upstash の URL と鍵（KV_REST_API_URL / KV_REST_API_TOKEN）と Stripe の制限つきキー（STRIPE_SECRET_KEY・プロモーションコードの書き込み）は
   Vercel の環境変数。コードには書かない・ログに出さない */
'use strict';
const path = require('node:path');
const S = require('./_lib/slot.js');
const V = require('./_lib/vote.js');

const CAMPAIGN = 'nenmatsu'; // campaign を書かない呼び方（年末のページ）
const CAMPAIGNS = ['nenmatsu', 'market'];
const CONFIG_DIR = path.join(__dirname, '..', 'slot', 'config');
const SWITCH_FILE = path.join(__dirname, '..', 'assets', 'market-campaign.json');

async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  const env = S.redisEnv(process.env);
  const stripeKey = process.env.STRIPE_SECRET_KEY;
  let body = null;
  try { body = req.body; } catch (e) { body = null; } // 壊れた JSON だと req.body を読む時点で投げる → bad_request
  const asked = (req.method === 'POST' ? S.parseBody(body) : req.query) || {};
  const campaign = asked.campaign === undefined ? CAMPAIGN : asked.campaign;
  const known = CAMPAIGNS.includes(campaign);
  const cfg = known ? S.loadConfig(CONFIG_DIR, campaign) : null;
  const sw = cfg && cfg.switchKey ? S.loadSwitch(SWITCH_FILE, cfg.switchKey) : null;
  let out;
  if (!known) {
    out = { status: 400, body: { ok: false, error: 'bad_request' } };
  } else if (!env || !stripeKey || !cfg || (cfg.switchKey && !sw)) {
    out = { status: 500, body: { ok: false, error: 'server_error' } };
  } else {
    const svc = S.makeService({ config: cfg, redis: V.upstash(env.url, env.token), stripe: S.stripeRest(stripeKey), switch: sw });
    out = await S.handle(svc, { method: req.method, query: req.query, body, ip: S.clientIp(req.headers) });
  }
  res.statusCode = out.status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.end(JSON.stringify(out.body));
}

module.exports = handler;
module.exports.CAMPAIGN = CAMPAIGN;
module.exports.CAMPAIGNS = CAMPAIGNS;

/*
Version History
- ver1.3 (2026-12-26): 頭のコメントだけ: market の抽選（tier・kept・tiers の prob／usual・boost）。now／expect／changed／holding は無くなった
- ver1.2 (2026-12-25): 頭のコメントだけ: market の now／tiers／expect／changed／selftest
- ver1.1 (2026-12-24): キャンペーンを選べる形に（campaign・許可リスト・無ければ年末のまま）。スロット B（market）のスイッチを読む
- ver1.0 (2026-12-07): 新規。年末大感謝祭クーポンスロット（キャンペーン nenmatsu）
*/
