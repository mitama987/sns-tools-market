/* 機能投票 API の中身（Vercel Function api/vote.js から使う・依存なし）。テストは tests/vote/vote.test.js
   保存先は Upstash Redis（REST に fetch で話す）。鍵は製品ごと:
     vote:<製品>:counts               HASH 候補ID → 票数
     vote:<製品>:mine:<投票者ID>       SET  その人が今入れている候補ID
     vote:<製品>:ideas                LIST 追加の案（JSON 文字列 {at, voter, text}・古い順）
     vote:<製品>:ideas:day:<日付>:<投票者ID>  その人のその日（日本時間）の案の数（2 日で消える）
   3 票の上限と案の 1 日 5 件は Lua（EVAL）の中で判定と書き込みを 1 度にやる（2 つ同時に押しても超えない）
   候補・締切・票数は vote/config/<製品>.json が正本（ページも同じ物を読む） */
'use strict';
const fs = require('node:fs');
const path = require('node:path');

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const PRODUCT_RE = /^[a-z0-9][a-z0-9-]{0,31}$/;
const IDEA_MAX = 200;
const IDEA_DAILY_CAP = 5;
const IDEA_DAY_TTL = 2 * 86400;

// KEYS[1]=その人の SET, KEYS[2]=票数の HASH / ARGV[1]=候補ID, ARGV[2]='1' 入れる・'0' 外す, ARGV[3]=1 人の票数, ARGV[4..]=今の候補ID 全部
// 返す物: { 'ok' か 'limit', 票数の HASH（平たい配列）, その人の SET }
const VOTE_LUA = [
  'local opt = ARGV[1]',
  "local status = 'ok'",
  "if ARGV[2] == '1' then",
  "  if redis.call('SISMEMBER', KEYS[1], opt) == 0 then",
  '    local n = 0',
  '    for i = 4, #ARGV do',
  "      if redis.call('SISMEMBER', KEYS[1], ARGV[i]) == 1 then n = n + 1 end",
  '    end',
  "    if n >= tonumber(ARGV[3]) then status = 'limit'",
  "    else redis.call('SADD', KEYS[1], opt); redis.call('HINCRBY', KEYS[2], opt, 1) end",
  '  end',
  "elseif redis.call('SREM', KEYS[1], opt) == 1 then",
  "  if redis.call('HINCRBY', KEYS[2], opt, -1) < 0 then redis.call('HSET', KEYS[2], opt, 0) end",
  'end',
  "return {status, redis.call('HGETALL', KEYS[2]), redis.call('SMEMBERS', KEYS[1])}",
].join('\n');

// KEYS[1]=その人のその日の数, KEYS[2]=案の LIST / ARGV[1]=1 日の上限, ARGV[2]=数の寿命（秒）, ARGV[3]=入れる JSON
const IDEA_LUA = [
  "local n = redis.call('INCR', KEYS[1])",
  "if n == 1 then redis.call('EXPIRE', KEYS[1], tonumber(ARGV[2])) end",
  "if n > tonumber(ARGV[1]) then redis.call('DECR', KEYS[1]); return 'too_many_ideas' end",
  "redis.call('RPUSH', KEYS[2], ARGV[3])",
  "return 'ok'",
].join('\n');

const STATUS = {
  bad_product: 400, bad_voter: 400, bad_option: 400, bad_text: 400, bad_request: 400,
  closed: 403, limit: 409, too_many_ideas: 429, server_error: 500,
};

function fail(code) { return { status: STATUS[code] || 400, body: { ok: false, error: code } }; }

function isValidVoter(v) { return typeof v === 'string' && UUID_RE.test(v); }

/** 締切を過ぎたら true。読めない締切は締切扱い（安全側） */
function isClosed(deadline, nowMs) {
  const t = Date.parse(deadline);
  if (isNaN(t)) return true;
  return nowMs > t;
}

/** 日本時間の 'YYYY-MM-DDTHH:mm:ss+09:00' */
function jstIso(ms) {
  return new Date(ms + 9 * 3600000).toISOString().slice(0, 19) + '+09:00';
}

const configCache = new Map();
/** vote/config/<製品>.json を読む。無い・形が違う → null */
function loadConfig(dir, product) {
  if (typeof product !== 'string' || !PRODUCT_RE.test(product)) return null;
  const key = dir + '|' + product;
  if (configCache.has(key)) return configCache.get(key);
  let cfg = null;
  try {
    const raw = JSON.parse(fs.readFileSync(path.join(dir, product + '.json'), 'utf8'));
    if (raw && raw.product === product && Array.isArray(raw.options) && typeof raw.deadline === 'string') {
      const max = parseInt(raw.maxVotes, 10);
      cfg = {
        product,
        title: String(raw.title || ''),
        deadline: raw.deadline,
        maxVotes: max > 0 ? max : 3,
        options: raw.options
          .filter((o) => o && typeof o.id === 'string' && o.id)
          .map((o) => ({ no: Number(o.no), id: o.id, title: String(o.title || '') })),
      };
    }
  } catch (e) {
    cfg = null;
  }
  configCache.set(key, cfg);
  return cfg;
}

function keys(product, voter) {
  return {
    counts: 'vote:' + product + ':counts',
    mine: 'vote:' + product + ':mine:' + voter,
    ideas: 'vote:' + product + ':ideas',
  };
}

function hashToObject(flat) {
  const o = {};
  for (let i = 0; i + 1 < (flat || []).length; i += 2) o[flat[i]] = Number(flat[i + 1]) || 0;
  return o;
}

/** 今の候補だけで答えを作る（設定から消えた候補の票は出さない） */
function shape(cfg, nowMs, countsFlat, members) {
  const raw = hashToObject(countsFlat);
  const have = new Set(members || []);
  const counts = {};
  cfg.options.forEach((o) => { counts[o.id] = Math.max(0, raw[o.id] || 0); });
  return {
    ok: true,
    product: cfg.product,
    closed: isClosed(cfg.deadline, nowMs),
    maxVotes: cfg.maxVotes,
    counts,
    mine: cfg.options.filter((o) => have.has(o.id)).map((o) => o.id),
  };
}

/**
 * @param {{configDir:string, redis:{eval:Function, pipeline:Function}, now?:()=>number}} deps
 */
function makeService(deps) {
  const now = deps.now || Date.now;
  const redis = deps.redis;
  const cfgOf = (p) => loadConfig(deps.configDir, p);

  async function state(product, voter) {
    const cfg = cfgOf(product);
    if (!cfg) return fail('bad_product');
    const v = isValidVoter(voter) ? voter.toLowerCase() : null;
    const k = keys(cfg.product, v);
    const cmds = [['HGETALL', k.counts]];
    if (v) cmds.push(['SMEMBERS', k.mine]);
    const out = await redis.pipeline(cmds);
    return { status: 200, body: shape(cfg, now(), out[0], v ? out[1] : []) };
  }

  async function vote(b) {
    const cfg = cfgOf(b.product);
    if (!cfg) return fail('bad_product');
    if (!isValidVoter(b.voter)) return fail('bad_voter');
    if (typeof b.on !== 'boolean') return fail('bad_request');
    const t = now();
    if (isClosed(cfg.deadline, t)) return fail('closed');
    const ids = cfg.options.map((o) => o.id);
    if (typeof b.option !== 'string' || ids.indexOf(b.option) < 0) return fail('bad_option');
    const k = keys(cfg.product, b.voter.toLowerCase());
    const res = await redis.eval(VOTE_LUA, [k.mine, k.counts],
      [b.option, b.on ? '1' : '0', String(cfg.maxVotes)].concat(ids));
    if (!Array.isArray(res)) throw new Error('unexpected eval result');
    if (res[0] === 'limit') return fail('limit');
    return { status: 200, body: shape(cfg, t, res[1], res[2]) };
  }

  async function idea(b) {
    const cfg = cfgOf(b.product);
    if (!cfg) return fail('bad_product');
    if (!isValidVoter(b.voter)) return fail('bad_voter');
    const t = now();
    if (isClosed(cfg.deadline, t)) return fail('closed');
    if (typeof b.text !== 'string') return fail('bad_text');
    const text = b.text.trim();
    const len = Array.from(text).length;
    if (len < 1 || len > IDEA_MAX) return fail('bad_text');
    const voter = b.voter.toLowerCase();
    const at = jstIso(t);
    const k = keys(cfg.product, voter);
    const dayKey = k.ideas + ':day:' + at.slice(0, 10) + ':' + voter;
    const res = await redis.eval(IDEA_LUA, [dayKey, k.ideas],
      [String(IDEA_DAILY_CAP), String(IDEA_DAY_TTL), JSON.stringify({ at, voter, text })]);
    if (res === 'too_many_ideas') return fail('too_many_ideas');
    if (res !== 'ok') throw new Error('unexpected eval result');
    return { status: 200, body: { ok: true } };
  }

  return { state, vote, idea };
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

/** 1 回のリクエスト → { status, body } */
async function handle(svc, req) {
  try {
    if (req.method === 'GET') {
      const q = req.query || {};
      return await svc.state(q.product, q.voter);
    }
    if (req.method === 'POST') {
      const b = parseBody(req.body);
      if (!b) return fail('bad_request');
      if (b.action === 'vote') return await svc.vote(b);
      if (b.action === 'idea') return await svc.idea(b);
      return fail('bad_request');
    }
    return { status: 405, body: { ok: false, error: 'bad_request' } };
  } catch (e) {
    return fail('server_error');
  }
}

/** Upstash の REST（fetch だけ）。eval(台本, 鍵, 引数) と pipeline([[コマンド…]…]) */
function upstash(url, token, fetchImpl) {
  const base = String(url).replace(/\/+$/, '');
  const f = fetchImpl || fetch;
  async function send(endpoint, payload) {
    const r = await f(endpoint, {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!r.ok) throw new Error('upstash http ' + r.status);
    return r.json();
  }
  return {
    async eval(script, ks, args) {
      const j = await send(base, ['EVAL', script, String(ks.length)].concat(ks, args.map(String)));
      if (j && j.error) throw new Error(j.error);
      return j.result;
    },
    async pipeline(cmds) {
      const j = await send(base + '/pipeline', cmds.map((c) => c.map(String)));
      if (!Array.isArray(j)) throw new Error('upstash pipeline');
      return j.map((x) => {
        if (x && x.error) throw new Error(x.error);
        return x.result;
      });
    },
  };
}

/** Vercel の Marketplace（Upstash）が入れる環境変数の名前は 2 通りある */
function redisEnv(env) {
  const url = env.KV_REST_API_URL || env.UPSTASH_REDIS_REST_URL;
  const token = env.KV_REST_API_TOKEN || env.UPSTASH_REDIS_REST_TOKEN;
  return url && token ? { url, token } : null;
}

module.exports = {
  VOTE_LUA, IDEA_LUA, IDEA_MAX, IDEA_DAILY_CAP,
  isValidVoter, isClosed, jstIso, loadConfig, makeService, handle, upstash, redisEnv,
};

/*
Version History
- ver2.0 (2026-12-07): 新規。GAS（gas/vote/logic.js）の決まりを Vercel Functions＋Upstash Redis に移した。
                       設定は vote/config/<製品>.json、3 票の上限と案の 1 日 5 件は Lua で 1 度に判定・書き込み、エラーの名前は前と同じ
*/
