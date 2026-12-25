#!/usr/bin/env node
'use strict';

// クーポンスロットの見張り（読むだけ＋発行の試し selftest・依存なし＝fetch だけ）。1/1 の 0:03 と 0:30 に、だれも見ていない所で動かす。
// 回す（spin）と見始め（start）は送らない＝先着の残りも、だれの回数も変えない。
//   1) スイッチ: /assets/market-campaign.json の一番上と slot が on か
//   2) GET /api/slot?campaign=market: 開いていて、先着の 3 段（残りの数）と「いま回すと届く物」があるか
//   3) POST selftest: 本番の鍵で、ふだんと 1等〜3等のコードを発行できるか（サーバーがすぐ無効にする。コードは返らない）
//
//   node scripts/slot/probe.js                 # 3 つ全部（先着の日に使う。ほかの日は 2 が NG になるのが正しい）
//   node scripts/slot/probe.js --selftest      # 3 だけ（始める前・スイッチが off でも使える）
//   オプション: --base https://…（既定 https://market.youpapatools.com）
//
// 終了コード: 0＝全部 OK・1＝NG がある・2＝指定がおかしい。1 行 = 1 つの確かめ（日本時間 OK|NG 中身）。
// selftest は 60 秒に 1 回しか通らないので、当たった・1 回こけたときは 61 秒待ってやり直す（3 回まで＝長くて約 2 分半）

const crypto = require('node:crypto');

const BASE = 'https://market.youpapatools.com';
const TIERS = 3;
const TIMEOUT_MS = 15000;
const TRIES = 3;
const RETRY_MS = 61000;

/** 終了コードを返す。fetchImpl・log・sleep はテストで差し替える */
async function run({ argv, fetchImpl, log, sleep = (ms) => new Promise((ok) => setTimeout(ok, ms)), now = Date.now }) {
  const f = fetchImpl || fetch;
  let base = BASE, only = false;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--selftest') only = true;
    else if (argv[i] === '--base' && /^https?:\/\/[^/]/.test(argv[i + 1] || '')) base = argv[++i].replace(/\/+$/, '');
    else {
      log(`使い方: node scripts/slot/probe.js [--selftest] [--base https://…]（わからない指定: ${argv[i]}）`);
      return 2;
    }
  }
  let ng = 0;
  const line = (ok, text) => {
    if (!ok) ng += 1;
    log(`${new Date(now() + 9 * 3600000).toISOString().slice(0, 19)} ${ok ? 'OK' : 'NG'} ${text}`);
  };
  /** 読めた JSON か、{error: 理由} */
  const json = async (path, body) => {
    try {
      const r = await f(base + path, Object.assign({ cache: 'no-store', signal: AbortSignal.timeout(TIMEOUT_MS) },
        body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : null));
      const j = await r.json();
      return j && typeof j === 'object' ? j : { error: 'JSON の形が違う' };
    } catch (e) {
      return { error: String((e && e.message) || e) };
    }
  };

  if (!only) {
    const sw = await json('/assets/market-campaign.json');
    const on = [sw.on, sw.slot && sw.slot.on];
    line(on[0] === true && on[1] === true, sw.error ? `スイッチ: ${sw.error}` : `スイッチ: on ${on[0]}・slot.on ${on[1]}`);

    const g = await json(`/api/slot?campaign=market&player=${crypto.randomUUID()}`);
    const tiers = Array.isArray(g.tiers) ? g.tiers : [];
    const why = g.ok !== true ? g.error || 'ok でない'
      : g.closed !== false ? '閉じている（closed）'
        : tiers.length !== TIERS || !tiers.every((t) => t && Number.isInteger(t.left) && t.left >= 0 && t.left <= t.total) ? `先着の ${TIERS} 段がそろっていない（${tiers.length} 段）`
          : !(g.now && g.now.amountOff > 0) ? 'now が無い' : '';
    line(!why, `GET: ${why || tiers.map((t) => `${t.tier}等 ${t.left}/${t.total}`).join('・') + `・いま回すと ¥${g.now.amountOff}`}`);
  }

  let r;
  for (let i = 0; i < TRIES; i++) {
    if (i) await sleep(RETRY_MS);
    r = await json('/api/slot', { campaign: 'market', action: 'selftest' });
    if (r.ok === true) break;
  }
  const names = Array.isArray(r.failed) ? `（だめだった物: ${r.failed.map((t) => (t ? t + '等' : 'ふだん')).join('・')}）` : '';
  line(r.ok === true, r.ok === true ? 'selftest: 発行できる' : `selftest: ${r.error || 'ok でない'}${names}`);
  return ng ? 1 : 0;
}

if (require.main === module) {
  run({ argv: process.argv.slice(2), log: console.log }).then((code) => { process.exitCode = code; }, (e) => {
    console.error('失敗:', e && e.message);
    process.exitCode = 1;
  });
}

module.exports = { run };

// Version History
// ver1.0 - 2026-12-25 - 新規。スイッチ・GET（先着の 3 段）・selftest の 3 つ
