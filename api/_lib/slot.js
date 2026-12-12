/* クーポンスロット API の中身（Vercel Function api/slot.js から使う・依存なし）。テストは tests/slot/slot.test.js
   抽選はサーバーだけ（crypto.randomInt）。確率・クーポン ID・プロモーションコードの ID はページに出さない。
   保存先は Upstash Redis（REST に fetch で話す・api/_lib/vote.js と同じ）。鍵はキャンペーンごと:
     slot:<キャンペーン>:spins:<日本の日付>:<player>    その人のその日の回数（2 日で消える）
     slot:<キャンペーン>:ipspins:<日本の日付>:<IP>      その IP のその日の回数（2 日で消える）
     slot:<キャンペーン>:stock                         HASH 等 → 残り（在庫に限りのある等だけ・無ければ設定から入れる）。
                                                       設定の stockEpoch が 2 以上なら slot:<キャンペーン>:stock:<epoch>（在庫を数え直すとき）
     slot:<キャンペーン>:total:<player>                その人の通算の回数（guarantee の判定用・終わり＋7 日で消える・ページには出さない）
     slot:<キャンペーン>:best:<player>                 HASH rank / code / promo（Stripe の ID）/ expiresAt / at（終わり＋7 日で消える）
     slot:<キャンペーン>:lock:<player>                 当たりのコードを Stripe で作っている間だけ立てる（20 秒で消える）
     slot:<キャンペーン>:orphans                       LIST 無効にできなかった古いコード（JSON {at, player, promo, code}・手で無効にする）
   回数の判定と加算・在庫の判定と減算・持っている等との比べは SPIN_LUA の中で 1 度にやる（同時に押しても超えない）。
   通算 guarantee.spin 回目以降は、引いた等が guarantee.rank より下（はずれ含む）なら guarantee.rank にする（在庫切れなら下の等へ）。
   期限（expiresAt）が過ぎたコードは「持っていない」扱い（同じ等・下の等でも新しいコード・古いコードは無効にしない）。
   当たり（今より良い等）は Stripe でプロモーションコード（1 回限り・72 時間か終わりの早いほう）を作り、保存してから古いコードを無効に。
   作るのに失敗したら回数と在庫を戻して try_again（REFUND_LUA）。
   期間・回数・在庫・確率・クーポン ID は slot/config/<キャンペーン>.json が正本（ページには配らない・vercel.json で塞ぐ） */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const CAMPAIGN_RE = /^[a-z0-9][a-z0-9-]{0,31}$/;
const IP_RE = /^[0-9a-fA-F:.]{2,45}$/;
const CODE_CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const ROLL_MAX = 10000;               // 確率は 1 万分の 1 刻み
const COUNT_TTL = 2 * 86400;          // 回数の鍵の寿命（秒）
const LOCK_MS = 20000;                // Stripe を待つ間のロック（関数の上限 10 秒より長く）
const BEST_KEEP_MS = 7 * 86400000;    // best は終わりから 7 日残す
const STRIPE_TIMEOUT_MS = 3000;
// Stripe の API の版を固定する（2025-09-30.clover から promotion_codes の作成は promotion[type]/promotion[coupon]。
// 12_stripe-webhook の stripe-node v23 と同じ書き方）。アカウントの既定の版が変わっても形が変わらないように
const STRIPE_VERSION = '2025-09-30.clover';

// KEYS[1]=その人の回数 KEYS[2]=IP の回数 KEYS[3]=在庫 HASH KEYS[4]=その人の best HASH KEYS[5]=その人のロック KEYS[6]=その人の通算の回数
// ARGV[1]=1 日の回数 ARGV[2]=IP の 1 日の回数 ARGV[3]=回数の寿命（秒） ARGV[4]=引いた等（0=はずれ） ARGV[5]=ロックの寿命（ms）
// ARGV[6]=いちばん下の等 ARGV[7]=今の時刻（ms・best の期限切れの判定） ARGV[8]=通算の寿命（秒）
// ARGV[9]=guarantee の通算回数（0=無し） ARGV[10]=guarantee の等 ARGV[11..]=在庫に限りのある等と初めの在庫の組（等, 数, 等, 数 …）
// 返す物: {'busy'} / {'limit'} / {'ip_limit'} / {'miss'|'kept'|'win', 等, 今日の回数, 在庫 HASH（平たい配列）, 前の best HASH}
// busy／limit／ip_limit では何も数えない（通算も）
const SPIN_LUA = [
  "local function num(v) return tonumber(v or '0') or 0 end",
  "if redis.call('EXISTS', KEYS[5]) == 1 then return {'busy'} end",
  "local used = num(redis.call('GET', KEYS[1]))",
  "if used >= tonumber(ARGV[1]) then return {'limit'} end",
  "if num(redis.call('GET', KEYS[2])) >= tonumber(ARGV[2]) then return {'ip_limit'} end",
  "for i = 11, #ARGV - 1, 2 do redis.call('HSETNX', KEYS[3], ARGV[i], ARGV[i + 1]) end",
  "used = redis.call('INCR', KEYS[1])",
  "redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))",
  "redis.call('INCR', KEYS[2])",
  "redis.call('EXPIRE', KEYS[2], tonumber(ARGV[3]))",
  "local total = redis.call('INCR', KEYS[6])",
  "redis.call('EXPIRE', KEYS[6], tonumber(ARGV[8]))",
  'local rank = tonumber(ARGV[4])',
  'local maxRank = tonumber(ARGV[6])',
  'local gSpin = tonumber(ARGV[9])',
  'local gRank = tonumber(ARGV[10])',
  'if gSpin > 0 and total >= gSpin and (rank == 0 or rank > gRank) then rank = gRank end',
  'while rank > 0 do',
  "  local s = redis.call('HGET', KEYS[3], tostring(rank))",
  '  if (not s) or tonumber(s) > 0 then break end',
  '  if rank >= maxRank then rank = 0 else rank = rank + 1 end',
  'end',
  "local held = num(redis.call('HGET', KEYS[4], 'rank'))",
  "if held > 0 and num(redis.call('HGET', KEYS[4], 'expiresAt')) <= tonumber(ARGV[7]) then held = 0 end",
  "local status = 'miss'",
  'if rank > 0 then',
  "  if held > 0 and held <= rank then status = 'kept'",
  '  else',
  "    if redis.call('HEXISTS', KEYS[3], tostring(rank)) == 1 then redis.call('HINCRBY', KEYS[3], tostring(rank), -1) end",
  "    redis.call('SET', KEYS[5], '1', 'PX', tonumber(ARGV[5]))",
  "    status = 'win'",
  '  end',
  'end',
  "return {status, rank, used, redis.call('HGETALL', KEYS[3]), redis.call('HGETALL', KEYS[4])}",
].join('\n');

// 当たりのコードを作れなかったときに戻す。KEYS[1]=その人の回数 KEYS[2]=IP の回数 KEYS[3]=在庫 HASH KEYS[4]=ロック
// KEYS[5]=その人の通算の回数（戻さないと次の 1 回が guarantee にならない） / ARGV[1]=等
// 返す物: {今日の回数, 在庫 HASH}
const REFUND_LUA = [
  "local function num(v) return tonumber(v or '0') or 0 end",
  "if num(redis.call('GET', KEYS[1])) > 0 then redis.call('DECR', KEYS[1]) end",
  "if num(redis.call('GET', KEYS[2])) > 0 then redis.call('DECR', KEYS[2]) end",
  "if num(redis.call('GET', KEYS[5])) > 0 then redis.call('DECR', KEYS[5]) end",
  'local rank = tonumber(ARGV[1])',
  "if rank > 0 and redis.call('HEXISTS', KEYS[3], tostring(rank)) == 1 then redis.call('HINCRBY', KEYS[3], tostring(rank), 1) end",
  "redis.call('DEL', KEYS[4])",
  "return {num(redis.call('GET', KEYS[1])), redis.call('HGETALL', KEYS[3])}",
].join('\n');

const STATUS = {
  bad_player: 400, bad_request: 400, closed: 403, limit: 409, ip_limit: 429, try_again: 503, server_error: 500,
};

function fail(code) { return { status: STATUS[code] || 400, body: { ok: false, error: code } }; }

function isValidPlayer(v) { return typeof v === 'string' && UUID_RE.test(v); }

/** 日本時間の日付 'YYYY-MM-DD' */
function jstDate(ms) { return new Date(ms + 9 * 3600000).toISOString().slice(0, 10); }

/** 設定の JSON → 使う形。おかしければ null。確率は 1 万分の 1 刻み（bp）に */
function normalizeConfig(raw) {
  if (!raw || typeof raw !== 'object') return null;
  if (typeof raw.campaign !== 'string' || !CAMPAIGN_RE.test(raw.campaign)) return null;
  const startMs = Date.parse(raw.start);
  const endMs = Date.parse(raw.end);
  if (isNaN(startMs) || isNaN(endMs) || endMs <= startMs) return null;
  if (!Array.isArray(raw.prizes) || !raw.prizes.length) return null;
  const prizes = raw.prizes.map((p) => ({
    rank: Number(p.rank),
    bp: Math.round(Number(p.prob) * ROLL_MAX),
    stock: p.stock == null ? null : Math.max(0, parseInt(p.stock, 10) || 0),
    amountOff: Number(p.amountOff),
    coupon: String(p.coupon || ''),
    name: String(p.name || ''),
  })).sort((a, b) => a.rank - b.rank);
  const ranksOk = prizes.every((p, i) => p.rank === i + 1 && p.bp >= 0 && p.coupon);
  const total = prizes.reduce((s, p) => s + p.bp, 0);
  if (!ranksOk || total > ROLL_MAX) return null;
  const pos = (v, d) => { const n = parseInt(v, 10); return n > 0 ? n : d; };
  const isPosInt = (v) => typeof v === 'number' && Number.isInteger(v) && v > 0;
  // 在庫の鍵の版（無ければ 1＝slot:<c>:stock）。書いてあって正の整数でなければ設定ごと null
  let stockEpoch = 1;
  if (raw.stockEpoch != null) {
    if (!isPosInt(raw.stockEpoch)) return null;
    stockEpoch = raw.stockEpoch;
  }
  // 通算 spin 回目以降は rank 以上を確定（無ければ無し）。書いてあって形がおかしければ設定ごと null
  let guarantee = null;
  if (raw.guarantee != null) {
    const g = raw.guarantee;
    if (typeof g !== 'object' || Array.isArray(g) || !isPosInt(g.spin) || !isPosInt(g.rank) || g.rank > prizes.length) return null;
    guarantee = { spin: g.spin, rank: g.rank };
  }
  return {
    raw,
    campaign: raw.campaign,
    title: String(raw.title || ''),
    start: raw.start,
    end: raw.end,
    startMs,
    endMs,
    dailySpins: pos(raw.dailySpins, 3),
    ipDailySpins: pos(raw.ipDailySpins, 9),
    codePrefix: String(raw.codePrefix || raw.campaign.toUpperCase()),
    codeHours: pos(raw.codeHours, 72),
    stripeProductLookupKey: String(raw.stripeProductLookupKey || ''),
    stockEpoch,
    guarantee,
    prizes,
  };
}

const configCache = new Map();
/** slot/config/<キャンペーン>.json を読む。無い・形が違う → null */
function loadConfig(dir, campaign) {
  if (typeof campaign !== 'string' || !CAMPAIGN_RE.test(campaign)) return null;
  const key = dir + '|' + campaign;
  if (configCache.has(key)) return configCache.get(key);
  let cfg = null;
  try {
    const raw = JSON.parse(fs.readFileSync(path.join(dir, campaign + '.json'), 'utf8'));
    cfg = raw && raw.campaign === campaign ? normalizeConfig(raw) : null;
  } catch (e) {
    cfg = null;
  }
  configCache.set(key, cfg);
  return cfg;
}

/** 0〜9999 の数 → 等（0=はずれ）。1 位から順に bp ずつ区切る */
function rankFromRoll(cfg, roll) {
  let edge = 0;
  for (const p of cfg.prizes) {
    edge += p.bp;
    if (roll < edge) return p.rank;
  }
  return 0;
}

/** NENMATSU-<等>-<紛らわしい字（0 O 1 I）なしの 6 文字> */
function makeCode(prefix, rank) {
  let s = '';
  for (let i = 0; i < 6; i++) s += CODE_CHARS[crypto.randomInt(CODE_CHARS.length)];
  return prefix + '-' + rank + '-' + s;
}

/** 呼んだ人の IP: x-forwarded-for の 1 つ目 → x-real-ip。形がおかしければ 'unknown' */
function clientIp(headers) {
  const h = headers || {};
  const xff = String(h['x-forwarded-for'] || '').split(',')[0].trim();
  const ip = xff || String(h['x-real-ip'] || '').trim();
  return IP_RE.test(ip) ? ip : 'unknown';
}

/** epoch は在庫の鍵の版（1 は今の名前のまま・2 以上は stock:<epoch>） */
function keys(campaign, day, player, ip, epoch) {
  const b = 'slot:' + campaign + ':';
  return {
    spins: b + 'spins:' + day + ':' + player,
    ipspins: b + 'ipspins:' + day + ':' + ip,
    stock: b + 'stock' + (epoch > 1 ? ':' + epoch : ''),
    total: b + 'total:' + player,
    best: b + 'best:' + player,
    lock: b + 'lock:' + player,
    orphans: b + 'orphans',
  };
}

function flatToObject(flat) {
  const o = {};
  for (let i = 0; i + 1 < (flat || []).length; i += 2) o[flat[i]] = flat[i + 1];
  return o;
}

/** 在庫に限りのある等だけ {"1":n,"2":n}。Redis に無ければ設定の数 */
function shapeStock(cfg, flat) {
  const have = flatToObject(flat);
  const out = {};
  cfg.prizes.forEach((p) => {
    if (p.stock == null) return;
    const v = have[String(p.rank)];
    out[String(p.rank)] = Math.max(0, v == null ? p.stock : Number(v) || 0);
  });
  return out;
}

/** best HASH → ページに出す形 {rank, code, expiresAt}（promo は出さない） */
function shapeBest(flat) {
  const b = flatToObject(flat);
  const rank = Number(b.rank) || 0;
  if (!rank || !b.code) return null;
  return { rank, code: b.code, expiresAt: Number(b.expiresAt) || 0 };
}

/**
 * @param {{config:object, redis:{eval:Function, pipeline:Function}, stripe:{createPromotionCode:Function, deactivatePromotionCode:Function},
 *          now?:()=>number, roll?:()=>number}} deps
 */
function makeService(deps) {
  const cfg = deps.config;
  const redis = deps.redis;
  const stripe = deps.stripe;
  const now = deps.now || Date.now;
  const roll = deps.roll || (() => crypto.randomInt(ROLL_MAX));
  const isClosed = (t) => t < cfg.startMs || t > cfg.endMs;
  const prizeOf = (rank) => cfg.prizes[rank - 1];
  const limited = [];
  cfg.prizes.forEach((p) => { if (p.stock != null) limited.push(String(p.rank), String(p.stock)); });

  async function state(player) {
    if (!isValidPlayer(player)) return fail('bad_player');
    const t = now();
    const k = keys(cfg.campaign, jstDate(t), player.toLowerCase(), '-', cfg.stockEpoch);
    const out = await redis.pipeline([['GET', k.spins], ['HGETALL', k.stock], ['HGETALL', k.best]]);
    const used = Number(out[0]) || 0;
    return { status: 200, body: {
      ok: true, closed: isClosed(t), start: cfg.start, end: cfg.end, daily: cfg.dailySpins,
      left: Math.max(0, cfg.dailySpins - used), stock: shapeStock(cfg, out[1]), best: shapeBest(out[2]),
    } };
  }

  async function refund(k, rank) {
    return redis.eval(REFUND_LUA, [k.spins, k.ipspins, k.stock, k.lock, k.total], [String(rank)]);
  }

  async function spin(b, ip) {
    if (!isValidPlayer(b.player)) return fail('bad_player');
    const t = now();
    if (isClosed(t)) return fail('closed');
    const player = b.player.toLowerCase();
    const k = keys(cfg.campaign, jstDate(t), player, ip || 'unknown', cfg.stockEpoch);
    const drawn = rankFromRoll(cfg, roll());
    const keepTtl = Math.max(1, Math.ceil((cfg.endMs + BEST_KEEP_MS - t) / 1000)); // best と通算は終わり＋7 日まで
    const g = cfg.guarantee;
    const res = await redis.eval(SPIN_LUA, [k.spins, k.ipspins, k.stock, k.best, k.lock, k.total],
      [cfg.dailySpins, cfg.ipDailySpins, COUNT_TTL, drawn, LOCK_MS, cfg.prizes.length, t, keepTtl, g ? g.spin : 0, g ? g.rank : 0]
        .concat(limited).map(String));
    if (!Array.isArray(res)) throw new Error('unexpected eval result');
    if (res[0] === 'busy') return fail('try_again');
    if (res[0] === 'limit' || res[0] === 'ip_limit') return fail(res[0]);
    const [status, rankRaw, usedRaw, stockFlat, bestFlat] = res;
    const rank = Number(rankRaw) || 0;
    const left = Math.max(0, cfg.dailySpins - (Number(usedRaw) || 0));
    const prev = shapeBest(bestFlat);
    // 期限の切れたコードは持っていない扱い（SPIN_LUA の held と同じ判定）。置き換えにも無効化にも数えない
    const prevLive = prev && prev.expiresAt > t ? prev : null;
    const base = { ok: true, rank, left, stock: shapeStock(cfg, stockFlat) };
    if (status !== 'win') {
      return { status: 200, body: Object.assign(base, { best: prev, replaced: null, kept: status === 'kept' }) };
    }

    // 当たり（今より良い等）: コードを作る → 保存 → 古いコードを無効に
    const prize = prizeOf(rank);
    const code = makeCode(cfg.codePrefix, rank);
    const expSec = Math.floor(Math.min(t + cfg.codeHours * 3600000, cfg.endMs) / 1000);
    let pc;
    try {
      pc = await stripe.createPromotionCode({ coupon: prize.coupon, code, expiresAt: expSec,
        metadata: { campaign: cfg.campaign, rank, player } });
    } catch (e) {
      console.error('[slot] promotion code create failed:', e && e.message);
      await refund(k, rank);
      return fail('try_again');
    }
    const best = { rank, code: pc.code || code, expiresAt: expSec * 1000 };
    try {
      await redis.pipeline([
        ['HSET', k.best, 'rank', String(rank), 'code', best.code, 'promo', pc.id, 'expiresAt', String(best.expiresAt), 'at', String(t)],
        ['EXPIRE', k.best, String(keepTtl)],
        ['DEL', k.lock],
      ]);
    } catch (e) {
      console.error('[slot] save failed after create:', e && e.message);
      try { await stripe.deactivatePromotionCode(pc.id); } catch (e2) { console.error('[slot] deactivate new failed:', e2 && e2.message); }
      try { await refund(k, rank); } catch (e3) { return fail('server_error'); }
      return fail('try_again');
    }
    const oldPromo = flatToObject(bestFlat).promo;
    if (prevLive && oldPromo) {
      try {
        await stripe.deactivatePromotionCode(oldPromo);
      } catch (e) {
        console.error('[slot] deactivate old failed:', e && e.message);
        try {
          await redis.pipeline([['RPUSH', k.orphans, JSON.stringify({ at: t, player, promo: oldPromo, code: prevLive.code })]]);
        } catch (e2) { console.error('[slot] orphan save failed:', e2 && e2.message); }
      }
    }
    return { status: 200, body: Object.assign(base, {
      best, replaced: prevLive ? { rank: prevLive.rank, code: prevLive.code } : null, kept: false,
    }) };
  }

  return { state, spin, config: cfg };
}

function parseBody(body) {
  if (body && typeof body === 'object' && !Array.isArray(body) && !Buffer.isBuffer(body)) return body;
  let s = body;
  if (Buffer.isBuffer(s)) s = s.toString('utf8');
  if (typeof s !== 'string' || !s) return null;
  try {
    const o = JSON.parse(s);
    return o && typeof o === 'object' && !Array.isArray(o) ? o : null;
  } catch (e) {
    return null;
  }
}

/** 1 回のリクエスト {method, query, body, ip} → { status, body } */
async function handle(svc, req) {
  try {
    if (req.method === 'GET') return await svc.state((req.query || {}).player);
    if (req.method === 'POST') {
      const b = parseBody(req.body);
      if (!b) return fail('bad_request');
      if (b.action === 'spin') return await svc.spin(b, req.ip);
      return fail('bad_request');
    }
    return { status: 405, body: { ok: false, error: 'bad_request' } };
  } catch (e) {
    console.error('[slot] server_error:', e && e.message);
    return fail('server_error');
  }
}

/** {a:{b:1}} → 'a[b]=1'（Stripe の form の形） */
function formEncode(obj, prefix, out) {
  const o = out || new URLSearchParams();
  Object.keys(obj).forEach((k) => {
    const v = obj[k];
    if (v == null) return;
    const name = prefix ? prefix + '[' + k + ']' : k;
    if (Array.isArray(v)) v.forEach((x, i) => {
      if (x && typeof x === 'object') formEncode(x, name + '[' + i + ']', o); else o.append(name + '[' + i + ']', String(x));
    });
    else if (typeof v === 'object') formEncode(v, name, o);
    else o.append(name, String(v));
  });
  return o;
}

/** Stripe の REST（fetch だけ）。鍵はヘッダーにだけ入れ、エラーに載せない */
function stripeRest(key, fetchImpl) {
  const f = fetchImpl || fetch;
  async function call(method, p, params) {
    const init = {
      method,
      headers: { Authorization: 'Bearer ' + key, 'Stripe-Version': STRIPE_VERSION, 'Content-Type': 'application/x-www-form-urlencoded' },
    };
    let url = 'https://api.stripe.com' + p;
    if (params && method === 'GET') url += '?' + formEncode(params).toString();
    else if (params) init.body = formEncode(params).toString();
    if (typeof AbortSignal !== 'undefined' && AbortSignal.timeout) init.signal = AbortSignal.timeout(STRIPE_TIMEOUT_MS);
    const r = await f(url, init);
    let j = null;
    try { j = await r.json(); } catch (e) { j = null; }
    if (!r.ok) {
      const err = (j && j.error) || {};
      const e = new Error('stripe ' + method + ' ' + p + ' ' + r.status + ' ' + (err.code || err.type || '') + ' ' + String(err.message || '').slice(0, 200));
      e.status = r.status;
      e.code = err.code;
      throw e;
    }
    return j;
  }
  return {
    call,
    createPromotionCode({ coupon, code, expiresAt, metadata }) {
      return call('POST', '/v1/promotion_codes', {
        promotion: { type: 'coupon', coupon }, code, max_redemptions: 1, expires_at: expiresAt, metadata,
      });
    },
    deactivatePromotionCode(id) {
      return call('POST', '/v1/promotion_codes/' + encodeURIComponent(id), { active: false });
    },
  };
}

/** Vercel の Marketplace（Upstash）が入れる環境変数の名前は 2 通りある（vote.js と同じ） */
function redisEnv(env) {
  const url = env.KV_REST_API_URL || env.UPSTASH_REDIS_REST_URL;
  const token = env.KV_REST_API_TOKEN || env.UPSTASH_REDIS_REST_TOKEN;
  return url && token ? { url, token } : null;
}

module.exports = {
  SPIN_LUA, REFUND_LUA, STRIPE_VERSION, CODE_CHARS, ROLL_MAX,
  isValidPlayer, jstDate, normalizeConfig, loadConfig, rankFromRoll, makeCode, clientIp,
  makeService, handle, formEncode, stripeRest, redisEnv,
};

/*
Version History
- ver1.1 (2026-12-12): 延長（12/14 まで）に合わせて: 設定の stockEpoch（在庫の鍵を stock:<epoch> に替えて数え直す）と guarantee
  （通算 spin 回目以降は rank を確定・在庫切れなら下の等へ）を読む。通算の回数の鍵 total:<player>（終わり＋7 日・REFUND_LUA で戻す・
  busy／limit／ip_limit では数えない）。期限の切れたコードは持っていない扱い（kept にしない・replaced にしない・Stripe の無効化を呼ばない）。
  SPIN_LUA の KEYS に通算・ARGV に今の時刻／通算の寿命／guarantee を足し、在庫の組は ARGV[11..] に。API の返りの形は変えない
- ver1.0 (2026-12-07): 新規。年末大感謝祭クーポンスロット（1 日 3 回・IP 9 回・在庫・いちばん良い 1 つだけ持つ・Stripe のプロモーションコード）
*/
