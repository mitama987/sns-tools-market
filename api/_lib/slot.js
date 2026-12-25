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
   期間・回数・在庫・確率・クーポン ID は slot/config/<キャンペーン>.json が正本（ページには配らない・vercel.json で塞ぐ）

   スロット B（キャンペーン market・設定に switch がある物）は makeMarketService: 動画を見てから 1 日 1 回・はずれなし。
   設定に lottery があり、スイッチの lottery が true で、日本時間の今日が from〜to の間は、1等〜3等の抽選（当たらなければ、ふだんの ¥2,000）。
   ほかの日は全員が同じ額（乱数も引かない）。確率は、boostDay とスイッチの special と今日が同じ日だけ boost（確変）、ほかは prob。
   確率は、購入の有無・回した回数・回線では変えない。どの確率と在庫かは、spin が届いた時刻の日付で決める。
   持っている札（期限内・未使用）の方が大きいか同じ等なら kept（回数だけ数える）。ほかは新しいコード（前のコードは無効にしない・覚えるのは新しい 1 枚）。
   入切と期間は設定ではなく assets/market-campaign.json（スイッチ）。上の鍵のうち stock・total・orphans は使わず、足すのは
     slot:<キャンペーン>:start:<player>                動画を見始めた時刻 ms（1 時間で消える・発行できたら／kept なら消す）
     slot:<キャンペーン>:days                          HASH 日本の日付 → 発行できた数（消えない・あとで数える用）
     slot:<キャンペーン>:lot:<抽選の from>             HASH 等 → 期間の合計の残り（消えない・無ければ設定から入れる）
     slot:<キャンペーン>:undo:<player>                 発行に失敗したら戻す印（20 秒で消える・戻しは印を消せた 1 回だけ）
     slot:<キャンペーン>:selftest                      発行の試し（selftest）を 60 秒に 1 回にする印
     best の used                                      使ったと分かったコードの Stripe の ID（promo と同じなら「持っていない」）
     best の off / tier / only                         額・等（0＝ふだん）・使える商品（空＝限定なし）。off が無い記録は、ふだんの額 */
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
const START_TTL = 3600;                // 動画を見始めた時刻の寿命（秒）
const WATCH_SLACK_MS = 3000;          // 動画の秒 − 3 秒たっていれば回せる（通信と時計のずれの分）
const SELFTEST_TTL = 60;               // selftest は 60 秒に 1 回
const SELFTEST_CODE_SEC = 120;         // selftest のコードの期限（秒）。無効にできなくても、これで切れる
const DAY_MS = 86400000;
const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;
const SKU_RE = /^[a-z0-9_]{1,64}$/;
const ODDS_RE = /^1\/([1-9]\d{0,4})$/;   // 確率の文字（"1/100"）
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
// KEYS[6]=まだ戻していない印（スロット B だけ渡す）。印が無ければ何もしない＝2 回呼んでも戻しすぎない
// 返す物: {今日の回数, 在庫 HASH}
const REFUND_LUA = [
  "local function num(v) return tonumber(v or '0') or 0 end",
  "if KEYS[6] and redis.call('DEL', KEYS[6]) == 0 then return {num(redis.call('GET', KEYS[1])), redis.call('HGETALL', KEYS[3])} end",
  "if num(redis.call('GET', KEYS[1])) > 0 then redis.call('DECR', KEYS[1]) end",
  "if num(redis.call('GET', KEYS[2])) > 0 then redis.call('DECR', KEYS[2]) end",
  "if num(redis.call('GET', KEYS[5])) > 0 then redis.call('DECR', KEYS[5]) end",
  'local rank = tonumber(ARGV[1])',
  "if rank > 0 and redis.call('HEXISTS', KEYS[3], tostring(rank)) == 1 then redis.call('HINCRBY', KEYS[3], tostring(rank), 1) end",
  "redis.call('DEL', KEYS[4])",
  "return {num(redis.call('GET', KEYS[1])), redis.call('HGETALL', KEYS[3])}",
].join('\n');

// スロット B の 1 回。今日の回数・IP の回数・動画の時間を見て、通れば数え、引いた等の在庫（無ければ下の等）と持っている札を比べて決める。
// 戻すのは REFUND_LUA
// KEYS[1]=その人の回数 KEYS[2]=IP の回数 KEYS[3]=その人の best HASH KEYS[4]=その人のロック KEYS[5]=動画を見始めた時刻
// KEYS[6]=抽選の残り HASH KEYS[7]=まだ戻していない印
// ARGV[1]=1 日の回数 ARGV[2]=IP の 1 日の回数 ARGV[3]=回数の寿命（秒） ARGV[4]=ロックと印の寿命（ms） ARGV[5]=今の時刻（ms）
// ARGV[6]=見始めてから回せるまで（ms） ARGV[7]=ふだんの額 ARGV[8]=引いた等（0=ふだん）
// ARGV[9..]=抽選の日だけ「等, 初めの数, 額」の組（1等から順に）。無ければ全員ふだん（等 0）
// 返す物: {'busy'} / {'limit'} / {'ip_limit'} / {'too_early', あと何 ms（見始めていなければ -1）}（ここまでは何も書かない）/
//         {'kept', 今日の回数, 等, 残り HASH, best HASH} / {'win', 今日の回数, 等, 残り HASH（1 減らした後）}。等は、下の等へ落とした後
const DRAW_LUA = [
  "local function num(v) return tonumber(v or '0') or 0 end",
  'local now = tonumber(ARGV[5])',
  "if redis.call('EXISTS', KEYS[4]) == 1 then return {'busy'} end",
  "if num(redis.call('GET', KEYS[1])) >= tonumber(ARGV[1]) then return {'limit'} end",
  "if num(redis.call('GET', KEYS[2])) >= tonumber(ARGV[2]) then return {'ip_limit'} end",
  "local started = num(redis.call('GET', KEYS[5]))",
  "if started == 0 then return {'too_early', -1} end",
  'local wait = started + tonumber(ARGV[6]) - now',
  "if wait > 0 then return {'too_early', wait} end",
  'local tier = 0',
  'local off = tonumber(ARGV[7])',
  'local drawn = tonumber(ARGV[8])',
  'for i = 9, #ARGV - 2, 3 do',
  "  redis.call('HSETNX', KEYS[6], ARGV[i], ARGV[i + 1])",
  "  if drawn > 0 and tier == 0 and tonumber(ARGV[i]) >= drawn and num(redis.call('HGET', KEYS[6], ARGV[i])) > 0 then",
  '    tier = tonumber(ARGV[i])',
  '    off = tonumber(ARGV[i + 2])',
  '  end',
  'end',
  "local used = redis.call('INCR', KEYS[1])",
  "redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))",
  "redis.call('INCR', KEYS[2])",
  "redis.call('EXPIRE', KEYS[2], tonumber(ARGV[3]))",
  "local promo = redis.call('HGET', KEYS[3], 'promo')",
  "if promo and num(redis.call('HGET', KEYS[3], 'expiresAt')) > now and redis.call('HGET', KEYS[3], 'used') ~= promo then",
  "  local held = num(redis.call('HGET', KEYS[3], 'off') or ARGV[7])",
  '  if held > off or (tier > 0 and held == off) then',
  "    redis.call('DEL', KEYS[5])",
  "    return {'kept', used, tier, redis.call('HGETALL', KEYS[6]), redis.call('HGETALL', KEYS[3])}",
  '  end',
  'end',
  "if tier > 0 then redis.call('HINCRBY', KEYS[6], tostring(tier), -1) end",
  "redis.call('SET', KEYS[4], '1', 'PX', tonumber(ARGV[4]))",
  "redis.call('SET', KEYS[7], '1', 'PX', tonumber(ARGV[4]))",
  "return {'win', used, tier, redis.call('HGETALL', KEYS[6])}",
].join('\n');

const STATUS = {
  bad_player: 400, bad_request: 400, closed: 403, limit: 409, too_early: 409, ip_limit: 429, too_soon: 429,
  try_again: 503, server_error: 500,
};

function fail(code, extra) { return { status: STATUS[code] || 400, body: Object.assign({ ok: false, error: code }, extra) }; }

function isValidPlayer(v) { return typeof v === 'string' && UUID_RE.test(v); }

/** 日本時間の日付 'YYYY-MM-DD' */
function jstDate(ms) { return new Date(ms + 9 * 3600000).toISOString().slice(0, 10); }

/** その日（日本時間）の n 日後の 0 時（ms） */
function jstMidnight(ms, days) { return Date.parse(jstDate(ms + days * DAY_MS) + 'T00:00:00+09:00'); }

/** コードの期限: 回した日（日本時間）の codeDays 日後の 23:59:59（ms） */
function codeExpiryMs(cfg, ms) { return jstMidnight(ms, cfg.codeDays + 1) - 1000; }

/** 'YYYY-MM-DD' で、本当にある日か */
function isDay(v) {
  if (typeof v !== 'string' || !DAY_RE.test(v)) return false;
  const ms = Date.parse(v + 'T00:00:00Z');
  return !isNaN(ms) && new Date(ms).toISOString().slice(0, 10) === v;
}

/** 確率の文字（"1/100"）→ 1 万分の 1 刻み。切り上げ＝表示より不利にしない（1/30 → 334）。形が違う・刻みより細かい → 0 */
function oddsToBp(text) {
  const m = typeof text === 'string' ? ODDS_RE.exec(text) : null;
  const n = m ? Number(m[1]) : 0;
  return n && n <= ROLL_MAX ? Math.ceil(ROLL_MAX / n) : 0;
}

/** 設定の lottery（抽選・スロット B だけ）→ {from, to, boostDay, redeemByMs, prizes}。おかしければ null（設定ごと読めない扱い＝閉じる側）。
 *  確変の日は期間の中・等は 1 からの連番・数は正の整数・確率は "1/n"（確変はふだんより高い・合計は 1 まで）・
 *  額は大きい順で、ふだんの額より大きい・最低金額より小さい（¥0 にしない）・
 *  クーポンの期限（redeemBy）は、最後の日に配るコードの期限より後（先に来ると Stripe がコードを作らせない） */
function normalizeLottery(raw, usual, codeDays) {
  const isPosInt = (v) => typeof v === 'number' && Number.isInteger(v) && v > 0;
  if (typeof raw !== 'object' || Array.isArray(raw) || !Array.isArray(raw.prizes) || !raw.prizes.length) return null;
  if (![raw.from, raw.to, raw.boostDay].every(isDay) || raw.from > raw.boostDay || raw.boostDay > raw.to) return null;
  const redeemByMs = typeof raw.redeemBy === 'string' ? Date.parse(raw.redeemBy) : NaN;
  if (!(redeemByMs > codeExpiryMs({ codeDays }, Date.parse(raw.to + 'T00:00:00+09:00')))) return null;
  const list = raw.prizes;
  const ok = list.every((p, i) => p && typeof p === 'object' && p.tier === i + 1 && isPosInt(p.stock) && isPosInt(p.amountOff) && isPosInt(p.minAmount)
    && oddsToBp(p.prob) > 0 && oddsToBp(p.boost) > oddsToBp(p.prob)
    && p.amountOff > usual.amountOff && p.amountOff < p.minAmount && (i === 0 || p.amountOff < list[i - 1].amountOff)
    && typeof p.coupon === 'string' && p.coupon && (p.only == null || (typeof p.only === 'string' && SKU_RE.test(p.only))));
  if (!ok || new Set(list.map((p) => p.coupon).concat(usual.coupon)).size !== list.length + 1) return null;
  if (list.reduce((s, p) => s + oddsToBp(p.boost), 0) > ROLL_MAX) return null;
  return { from: raw.from, to: raw.to, boostDay: raw.boostDay, redeemByMs, prizes: list.map((p) => ({
    tier: p.tier, prob: p.prob, bp: oddsToBp(p.prob), boost: p.boost, boostBp: oddsToBp(p.boost),
    stock: p.stock, amountOff: p.amountOff, minAmount: p.minAmount, only: p.only || null, coupon: p.coupon, name: String(p.name || ''),
  })) };
}

/** 設定の JSON → 使う形。おかしければ null。確率は 1 万分の 1 刻み（bp）に。
 *  switch がある設定（スロット B）は期間を持たず、賞は「100%・在庫なし」の 1 つだけ（はずれなし＝当たらなかった全員に渡す額）。1等〜3等は lottery */
function normalizeConfig(raw) {
  if (!raw || typeof raw !== 'object') return null;
  if (typeof raw.campaign !== 'string' || !CAMPAIGN_RE.test(raw.campaign)) return null;
  const sure = raw.switch != null;
  if (sure && (typeof raw.switch !== 'string' || !CAMPAIGN_RE.test(raw.switch))) return null;
  const startMs = sure ? null : Date.parse(raw.start);
  const endMs = sure ? null : Date.parse(raw.end);
  if (!sure && (isNaN(startMs) || isNaN(endMs) || endMs <= startMs)) return null;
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
  if (sure) {
    if (prizes.length !== 1 || prizes[0].bp !== ROLL_MAX || prizes[0].stock !== null || !isPosInt(prizes[0].amountOff)) return null;
    if (![raw.codeLength, raw.codeDays, raw.minAmount, raw.videoSec].every(isPosInt)) return null;
  }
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
  let lottery = null;
  if (raw.lottery != null) {
    lottery = sure ? normalizeLottery(raw.lottery, prizes[0], raw.codeDays) : null;
    if (!lottery) return null;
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
    // ここから下はスロット B だけ（年末では ''／0）
    switchKey: sure ? raw.switch : '',
    codeLength: sure ? raw.codeLength : 0,
    codeDays: sure ? raw.codeDays : 0,
    minAmount: sure ? raw.minAmount : 0,
    videoSec: sure ? raw.videoSec : 0,
    lottery,
  };
}

/** スイッチ（assets/market-campaign.json）の中身と見出し（slot）→ {on, start, end, startMs, endMs, special, lottery}。
 *  形が違えば null。一番上の on と見出しの on の両方が true のときだけ on。日時がおかしければ off（閉じる側に倒す）。end は null なら期限なし。
 *  special は確変の日（YYYY-MM-DD・形が違えば null＝確変なし）。lottery は true のときだけ抽選（ほかは全員ふだんの額）。どちらもスロットは止めない */
function normalizeSwitch(raw, key) {
  const part = raw && typeof raw === 'object' && !Array.isArray(raw) ? raw[key] : null;
  if (!part || typeof part !== 'object' || Array.isArray(part)) return null;
  const startMs = typeof part.start === 'string' ? Date.parse(part.start) : NaN;
  const endMs = part.end === null ? Infinity : typeof part.end === 'string' ? Date.parse(part.end) : NaN;
  const datesOk = !isNaN(startMs) && !isNaN(endMs) && endMs > startMs;
  return {
    on: raw.on === true && part.on === true && datesOk,
    start: typeof part.start === 'string' ? part.start : null,
    end: typeof part.end === 'string' ? part.end : null,
    startMs,
    endMs,
    special: isDay(part.special) ? part.special : null,
    lottery: part.lottery === true,
  };
}

/** スイッチのファイルを読む（小さいので毎回読む）。読めない・形が違う → null */
function loadSwitch(file, key) {
  try {
    return normalizeSwitch(JSON.parse(fs.readFileSync(file, 'utf8')), key);
  } catch (e) {
    return null;
  }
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

/** 紛らわしい字（0 O 1 I）なしの n 文字 */
function randomChars(n) {
  let s = '';
  for (let i = 0; i < n; i++) s += CODE_CHARS[crypto.randomInt(CODE_CHARS.length)];
  return s;
}

/** NENMATSU-<等>-<6 文字> */
function makeCode(prefix, rank) { return prefix + '-' + rank + '-' + randomChars(6); }

/** スロット B の 1 枚分（Stripe に渡す物）: SLOT-<8 文字>・3 日後 23:59:59・最低金額は賞の物（ふだんは ¥10,000）。
 *  prize は lottery の賞（省くと、ふだんの賞）。API と stripe-setup.js の --e2e-code が同じ物を使う */
function sureCode(cfg, t, metadata, prize) {
  const p = prize || cfg.prizes[0];
  return {
    coupon: p.coupon, code: cfg.codePrefix + '-' + randomChars(cfg.codeLength), expiresAt: codeExpiryMs(cfg, t) / 1000,
    minAmount: p.minAmount || cfg.minAmount,
    metadata: Object.assign({ campaign: cfg.campaign, rank: 1 }, p.tier ? { tier: p.tier } : null, metadata),
  };
}

/** 呼んだ人の IP: x-forwarded-for の 1 つ目 → x-real-ip。形がおかしければ 'unknown' */
function clientIp(headers) {
  const h = headers || {};
  const xff = String(h['x-forwarded-for'] || '').split(',')[0].trim();
  const ip = xff || String(h['x-real-ip'] || '').trim();
  return IP_RE.test(ip) ? ip : 'unknown';
}

/** epoch は在庫の鍵の版（1 は今の名前のまま・2 以上は stock:<epoch>）。from は抽選の始まりの日（スロット B だけ） */
function keys(campaign, day, player, ip, epoch, from) {
  const b = 'slot:' + campaign + ':';
  return {
    spins: b + 'spins:' + day + ':' + player,
    ipspins: b + 'ipspins:' + day + ':' + ip,
    stock: b + 'stock' + (epoch > 1 ? ':' + epoch : ''),
    total: b + 'total:' + player,
    best: b + 'best:' + player,
    lock: b + 'lock:' + player,
    orphans: b + 'orphans',
    start: b + 'start:' + player,
    days: b + 'days',
    lot: b + 'lot:' + (from || '-'),
    undo: b + 'undo:' + player,
    selftest: b + 'selftest',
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

/** best HASH → ページに出す形 {rank, code, expiresAt}（promo は出さない）。スロット B の記録（off がある）だけ {amountOff, tier, only} も */
function shapeBest(flat) {
  const b = flatToObject(flat);
  const rank = Number(b.rank) || 0;
  if (!rank || !b.code) return null;
  const out = { rank, code: b.code, expiresAt: Number(b.expiresAt) || 0 };
  return b.off ? Object.assign(out, { amountOff: Number(b.off), tier: Number(b.tier) || 0, only: b.only || null }) : out;
}

/** コードを Stripe で作る → best に保存してロックを外す（extra は best に足す項目・more は一緒に送る命令）。作れない・保存できないときは戻して {error} */
async function issueCode({ redis, stripe }, { k, rank, t, keepTtl, create, extra, more, refund }) {
  let pc;
  try {
    pc = await stripe.createPromotionCode(create);
  } catch (e) {
    console.error('[slot] promotion code create failed:', e && e.message);
    await refund();
    return { error: 'try_again' };
  }
  const flat = ['rank', String(rank), 'code', pc.code || create.code, 'promo', pc.id, 'expiresAt', String(create.expiresAt * 1000), 'at', String(t)].concat(extra || []);
  try {
    await redis.pipeline([
      ['HSET', k.best].concat(flat),
      ['EXPIRE', k.best, String(keepTtl)],
      ['DEL', k.lock],
    ].concat(more || []));
  } catch (e) {
    console.error('[slot] save failed after create:', e && e.message);
    try { await stripe.deactivatePromotionCode(pc.id); } catch (e2) { console.error('[slot] deactivate new failed:', e2 && e2.message); }
    try { await refund(); } catch (e3) { return { error: 'server_error' }; }
    return { error: 'try_again' };
  }
  return { best: shapeBest(flat) };
}

/**
 * 設定に switch があればスロット B（makeMarketService）、無ければ年末
 * @param {{config:object, redis:{eval:Function, pipeline:Function}, stripe:{createPromotionCode:Function, deactivatePromotionCode:Function},
 *          now?:()=>number, roll?:()=>number, switch?:object|null}} deps
 */
function makeService(deps) {
  const cfg = deps.config;
  if (cfg.switchKey) return makeMarketService(deps);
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
    const expSec = Math.floor(Math.min(t + cfg.codeHours * 3600000, cfg.endMs) / 1000);
    const issued = await issueCode(deps, { k, rank, t, keepTtl, refund: () => refund(k, rank),
      create: { coupon: prize.coupon, code: makeCode(cfg.codePrefix, rank), expiresAt: expSec, metadata: { campaign: cfg.campaign, rank, player } } });
    if (issued.error) return fail(issued.error);
    const best = issued.best;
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

/** スロット B: 動画を見て（start）→ 回す（spin）。抽選の期間は 1等〜3等を引く（当たらなければ、ふだんの額）・ほかの日は全員ふだんの額。
 *  返りの形は年末の物＋ページが使う項目 */
function makeMarketService(deps) {
  const cfg = deps.config;
  const redis = deps.redis;
  const stripe = deps.stripe;
  const now = deps.now || Date.now;
  const roll = deps.roll || (() => crypto.randomInt(ROLL_MAX));
  const sw = deps.switch || { on: false, start: null, end: null };
  const isClosed = (t) => !sw.on || t < sw.startMs || t > sw.endMs;
  const usual = cfg.prizes[0];
  const lottery = cfg.lottery;
  const waitAll = cfg.videoSec * 1000 - WATCH_SLACK_MS;
  const keysOf = (t, player, ip) => keys(cfg.campaign, jstDate(t), player.toLowerCase(), ip || 'unknown', 1, lottery && lottery.from);
  const facts = (t) => ({ nextAt: jstMidnight(t, 1), amountOff: usual.amountOff, minAmount: cfg.minAmount });

  /** その時刻の抽選: {list, boost}。list は賞（確率つき）・抽選しない日は空。boost は、設定の boostDay とスイッチの special と今日（日本時間）が同じ日だけ */
  const lotteryAt = (t) => {
    const day = jstDate(t);
    if (!lottery || !sw.lottery || day < lottery.from || day > lottery.to) return { list: [], boost: false };
    const boost = day === lottery.boostDay && sw.special === day;
    return { boost, list: lottery.prizes.map((p) => Object.assign({}, p, { odds: boost ? p.boost : p.prob, rank: p.tier, bp: boost ? p.boostBp : p.bp })) };
  };
  /** 残り（Redis に無ければ初めの数）と確率 → ページに出す形。prob は今日の確率・usual はふだんの確率 */
  const shapeTiers = (list, flat) => {
    const have = flatToObject(flat);
    return list.map((p) => {
      const v = have[String(p.tier)];
      return { tier: p.tier, amountOff: p.amountOff, total: p.stock, left: Math.max(0, v == null ? p.stock : Number(v) || 0), prob: p.odds, usual: p.prob };
    });
  };
  /** 持っている札。額の無い古い記録は、ふだんの額 */
  const heldBest = (flat) => {
    const b = shapeBest(flat);
    return b && Object.assign({ amountOff: usual.amountOff, tier: 0, only: null }, b);
  };

  /** 期限内のコードを持っていれば、Stripe でまだ使えるかを見る。使った後なら印を付ける。読めなければ生きている扱い。
   *  返す物: {best, gone}（gone は前のコードがなぜ無いか。どちらも null なら、はじめから持っていない） */
  async function readHeld(k, bestFlat, t) {
    const best = heldBest(bestFlat);
    if (!best) return { best: null, gone: null };
    const { promo, used } = flatToObject(bestFlat);
    const gone = (reason) => ({ best: null, gone: { reason, expiresAt: best.expiresAt, amountOff: best.amountOff } });
    if (used && used === promo) return gone('used');
    if (best.expiresAt <= t) return gone('expired');
    try {
      const pc = await stripe.getPromotionCode(promo);
      if (pc.active !== false && !(pc.max_redemptions && pc.times_redeemed >= pc.max_redemptions)) return { best, gone: null };
    } catch (e) {
      console.error('[slot] promotion code read failed:', e && e.message);
      return { best, gone: null };
    }
    await redis.pipeline([['HSET', k.best, 'used', promo]]);
    return gone('used');
  }

  async function state(player) {
    if (!isValidPlayer(player)) return fail('bad_player');
    const t = now();
    const k = keysOf(t, player);
    const { list, boost } = lotteryAt(t);
    const out = await redis.pipeline([['GET', k.spins], ['HGETALL', k.best]].concat(list.length ? [['HGETALL', k.lot]] : []));
    const held = await readHeld(k, out[1], t);
    return { status: 200, body: Object.assign({
      ok: true, closed: isClosed(t), start: sw.start, end: sw.end, daily: cfg.dailySpins,
      left: Math.max(0, cfg.dailySpins - (Number(out[0]) || 0)), stock: {}, best: held.best, gone: held.gone,
    }, facts(t), { videoSec: cfg.videoSec, tiers: shapeTiers(list, out[2]), boost }) };
  }

  /** 動画を見始めた。回せない人には見る前に知らせる。持っている札を使ったかも、ここで確かめておく（spin の「持っている札」の比べのため） */
  async function start(b, ip) {
    if (!isValidPlayer(b.player)) return fail('bad_player');
    const t = now();
    if (isClosed(t)) return fail('closed');
    const k = keysOf(t, b.player, ip);
    const out = await redis.pipeline([['GET', k.spins], ['GET', k.ipspins], ['HGETALL', k.best]]);
    if ((Number(out[0]) || 0) >= cfg.dailySpins) return fail('limit');
    if ((Number(out[1]) || 0) >= cfg.ipDailySpins) return fail('ip_limit');
    await readHeld(k, out[2], t);
    await redis.pipeline([['SET', k.start, String(t), 'EX', String(START_TTL)]]);
    return { status: 200, body: { ok: true, videoSec: cfg.videoSec, waitMs: waitAll } };
  }

  async function spin(b, ip) {
    if (!isValidPlayer(b.player)) return fail('bad_player');
    const t = now();
    if (isClosed(t)) return fail('closed');
    const player = b.player.toLowerCase();
    const k = keysOf(t, player, ip);
    const { list, boost } = lotteryAt(t);
    const drawn = list.length ? rankFromRoll({ prizes: list }, roll()) : 0;
    const res = await redis.eval(DRAW_LUA, [k.spins, k.ipspins, k.best, k.lock, k.start, k.lot, k.undo],
      [cfg.dailySpins, cfg.ipDailySpins, COUNT_TTL, LOCK_MS, t, waitAll, usual.amountOff, drawn]
        .concat(...list.map((p) => [p.tier, p.stock, p.amountOff])).map(String));
    if (!Array.isArray(res)) throw new Error('unexpected eval result');
    if (res[0] === 'busy') return fail('try_again');
    if (res[0] === 'too_early') return fail('too_early', { waitMs: Number(res[1]) < 0 ? null : Number(res[1]) });
    if (res[0] !== 'win' && res[0] !== 'kept') return fail(res[0]);

    const tier = Number(res[2]) || 0;
    const reply = (best, kept) => ({ status: 200, body: Object.assign({
      ok: true, rank: usual.rank, left: Math.max(0, cfg.dailySpins - (Number(res[1]) || 0)), stock: {}, best, replaced: null, kept,
    }, facts(t), { tier, tiers: shapeTiers(list, res[3]), boost }) });
    if (res[0] === 'kept') return reply(heldBest(res[4]), true);

    const prize = tier ? list[tier - 1] : usual;
    const create = sureCode(cfg, t, { player }, prize);
    const doRefund = () => redis.eval(REFUND_LUA, [k.spins, k.ipspins, k.lot, k.lock, k.total, k.undo], [String(tier)]);
    const issued = await issueCode(deps, {
      k, rank: usual.rank, t, create,
      extra: ['off', String(prize.amountOff), 'tier', String(tier), 'only', prize.only || ''],
      keepTtl: Math.ceil((create.expiresAt * 1000 + BEST_KEEP_MS - t) / 1000), // 期限のあと 7 日は「期限が切れました」を出せるように
      more: [['DEL', k.start], ['HINCRBY', k.days, jstDate(t), '1']],
      refund: () => doRefund().catch(doRefund), // 在庫を失わないように、落ちたらもう 1 回（印があるので 2 回は戻らない）
    });
    return issued.error ? fail(issued.error) : reply(issued.best, false);
  }

  /** 本番の鍵で発行できるかの試し（だれでも呼べる入口なので 60 秒に 1 回だけ）。在庫も回数も変えない・スイッチが off でも動く。
   *  SLOTTEST-<8 文字>（SLOT- の形でないので、決済の自動適用には乗らない）・120 秒のコードを作って、すぐ無効にする。コードも ID も返さない。
   *  出切った等は試さない（もう発行しない・使い切った Stripe のクーポンでは作れないのが正しい）。failed は だめだった等（0＝ふだん） */
  async function selftest() {
    const t = now();
    const list = lottery && jstDate(t) <= lottery.to ? lottery.prizes : [];
    const k = keysOf(t, 'selftest');
    const out = await redis.pipeline([['SET', k.selftest, String(t), 'NX', 'EX', String(SELFTEST_TTL)]].concat(list.length ? [['HGETALL', k.lot]] : []));
    if (!out[0]) return fail('too_soon');
    const tiers = shapeTiers(list, out[1]);
    const failed = (await Promise.all([usual].concat(list.filter((p, i) => tiers[i].left > 0)).map(async (p) => {
      const create = Object.assign(sureCode(cfg, t, { player: 'selftest' }, p), {
        code: cfg.codePrefix + 'TEST-' + randomChars(cfg.codeLength), expiresAt: Math.floor(t / 1000) + SELFTEST_CODE_SEC,
      });
      try {
        const pc = await stripe.createPromotionCode(create);
        const usable = pc.active !== false; // できた時点で使えないコード＝クーポンが無効
        await stripe.deactivatePromotionCode(pc.id);
        return usable ? null : p.tier || 0;
      } catch (e) {
        console.error('[slot] selftest failed:', e && e.message);
        return p.tier || 0;
      }
    }))).filter((x) => x !== null);
    return failed.length ? fail('server_error', { failed }) : { status: 200, body: { ok: true } };
  }

  return { state, start, spin, selftest, config: cfg };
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
      if (b.action === 'start' && svc.start) return await svc.start(b, req.ip);
      if (b.action === 'selftest' && svc.selftest) return await svc.selftest();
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
    // minAmount（円）があれば最低金額つき（Stripe は通貨も必須）
    createPromotionCode({ coupon, code, expiresAt, minAmount, metadata }) {
      return call('POST', '/v1/promotion_codes', {
        promotion: { type: 'coupon', coupon }, code, max_redemptions: 1, expires_at: expiresAt,
        restrictions: minAmount ? { minimum_amount: minAmount, minimum_amount_currency: 'jpy' } : null, metadata,
      });
    },
    getPromotionCode(id) {
      return call('GET', '/v1/promotion_codes/' + encodeURIComponent(id));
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
  SPIN_LUA, DRAW_LUA, REFUND_LUA, STRIPE_VERSION, CODE_CHARS, ROLL_MAX,
  isValidPlayer, jstDate, codeExpiryMs, normalizeConfig, loadConfig, normalizeSwitch, loadSwitch, rankFromRoll, makeCode, sureCode, clientIp,
  makeService, parseBody, handle, formEncode, stripeRest, redisEnv,
};

/*
Version History
- ver1.4 (2026-12-26): スロット B を抽選に（計画 market-slot-lottery-plan.md の L1）: SURE_LUA → DRAW_LUA（引いた等の在庫が無ければ下の等・
  持っている札の方が大きいか同じ等なら kept）・設定の lottery（確率の文字が正本・1 万分の 1 刻みに切り上げ）・スイッチの lottery・
  返りに tiers の prob／usual と boost。消した物: 先に回した順（firstCome）・expect／changed・now・ipHeld・回線の印・holding。
  REFUND_LUA の KEYS[6] は「まだ戻していない印」に（渡さない年末の動きは変えない）
- ver1.3 (2026-12-25): スロット B: 持っていても毎日回せる（holding は、持っている額の方が大きいときだけ）・先着の日（firstCome と special）だけ
  回した順に 1等 → 2等 → 3等・1 回線 1 枚・見せた額（expect）と違えば changed・返りに now／tiers／best と gone の額・selftest。
  SURE_LUA の KEYS に先着の残りと回線の印、ARGV にふだんの額・expect・先着の組。REFUND_LUA に回線の印（年末の動きと返りの形は変えない）
- ver1.2 (2026-12-24): スロット B（キャンペーン market）: makeSureService（start → spin・抽選なし・持っている間は holding・使ったかを Stripe で確かめる）・
  SURE_LUA・スイッチ（assets/market-campaign.json）・期限は 3 日後 23:59:59・最低金額つきのコード。コードを作って保存する所を issueCode に分けて
  年末と共用（年末の動きと返りの形は変えない）
- ver1.1 (2026-12-12): 延長（12/14 まで）に合わせて: 設定の stockEpoch（在庫の鍵を stock:<epoch> に替えて数え直す）と guarantee
  （通算 spin 回目以降は rank を確定・在庫切れなら下の等へ）を読む。通算の回数の鍵 total:<player>（終わり＋7 日・REFUND_LUA で戻す・
  busy／limit／ip_limit では数えない）。期限の切れたコードは持っていない扱い（kept にしない・replaced にしない・Stripe の無効化を呼ばない）。
  SPIN_LUA の KEYS に通算・ARGV に今の時刻／通算の寿命／guarantee を足し、在庫の組は ARGV[11..] に。API の返りの形は変えない
- ver1.0 (2026-12-07): 新規。年末大感謝祭クーポンスロット（1 日 3 回・IP 9 回・在庫・いちばん良い 1 つだけ持つ・Stripe のプロモーションコード）
*/
