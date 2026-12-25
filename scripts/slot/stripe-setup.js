#!/usr/bin/env node
'use strict';

// クーポンスロット用の Stripe のクーポンを作る（冪等・何度流しても増えない・依存なし＝fetch だけ）。
// slot/config/<キャンペーン>.json の prizes ごとに、id＝coupon（例 slot_nenmatsu_1）・amount_off・jpy・once・
// applies_to.products＝[フル買切りの商品] のクーポンを、無ければ作る。あれば金額と商品の限定を確かめるだけ（直さない）。
// フル買切りの商品は 12_stripe-webhook と同じく Price の lookup_key（設定の stripeProductLookupKey＝xtp3_full）で探す。
// 商品の lookup_key が無い設定（スロット B＝market の MARKET_SLOT_2000）は、商品の限定なしで作る（コードの最低金額 ¥10,000 で守る）。
// lottery（抽選）がある設定は、1等〜3等のクーポンも作る（例 MARKET_SLOT_NY27_20000）: 使える回数の上限＝人数（stock）・期限＝redeemBy・
// 商品の限定＝賞の only（Price の lookup_key で探す）。API が出しすぎても、Stripe がこの上限で止める。
// プロモーションコード（1 人 1 つ・1 回限り）は API（api/slot.js）が当たりのたびに作る。ここでは作らない。
//
//   node scripts/slot/stripe-setup.js                       # テストモード（STRIPE_SECRET_KEY=sk_test_…）
//   node scripts/slot/stripe-setup.js --dry-run             # 読むだけ（作る物を出すだけ）
//   node scripts/slot/stripe-setup.js --live                # 本番キー（sk_live_ / rk_live_）は --live が無いと拒否する
//   node scripts/slot/stripe-setup.js --campaign market     # スロット B のクーポン（テスト。本番は --live）
//   node scripts/slot/stripe-setup.js --e2e-code            # 通し E2E 用: スロット B のコード SLOT-… を 1 つ作って出す（テストモードだけ・API と同じ条件）
//   node scripts/slot/stripe-setup.js --e2e-code --tier 1   # 同じく、1等（1|2|3）のコード
//   オプション: --campaign nenmatsu（既定。--e2e-code のときは market）  --env-file <パス>（KEY=VALUE の行・リポジトリの外に置く）  --product prod_…（フル買切りの商品を探さずに使う）
//
// キーは環境変数 STRIPE_SECRET_KEY か --env-file から読む。値は出力しない。
// ★ ここで使うキーはクーポンの書き込みと Price の読み取りができるもの。API（Vercel の STRIPE_SECRET_KEY）は
//   プロモーションコードの書き込みだけの制限つきキーにする（別のキー）

const fs = require('node:fs');
const path = require('node:path');
const S = require('../../api/_lib/slot.js');

const ROOT = path.join(__dirname, '..', '..');

function loadEnvFile(p, env) {
  for (const line of fs.readFileSync(p, 'utf8').split(/\r?\n/)) {
    const m = /^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/.exec(line);
    if (!m || line.trim().startsWith('#')) continue;
    if (env[m[1]] === undefined) env[m[1]] = m[2].replace(/^"(.*)"$/, '$1');
  }
}

/** フル買切りの商品 ID: 有効な Price を lookup_key で探して、その product（12_stripe-webhook の stripe-setup.js と同じ探し方） */
async function findProductId(api, lookupKey) {
  const list = await api.call('GET', '/v1/prices', { lookup_keys: [lookupKey], active: true, limit: 10 });
  const price = (list.data || []).find((p) => p.lookup_key === lookupKey);
  if (!price) throw new Error(`lookup_key ${lookupKey} の有効な Price がありません（12_stripe-webhook の scripts/stripe-setup.js で作る）`);
  return { productId: typeof price.product === 'string' ? price.product : price.product.id, priceId: price.id, amount: price.unit_amount };
}

async function retrieveCoupon(api, id) {
  try {
    return await api.call('GET', '/v1/coupons/' + encodeURIComponent(id), { expand: ['applies_to'] });
  } catch (e) {
    if (e.status === 404) return null;
    throw e;
  }
}

/** 日本時間の YYYY-MM-DD HH:MM */
const jstText = (ms) => new Date(ms + 9 * 3600000).toISOString().slice(0, 16).replace('T', ' ');

/** 既にあるクーポンが設定どおりか（金額・円・once・商品の限定）。productId が空なら限定なしが正しい。違えば理由の配列。
 *  limits（スロット B だけ）＝ {max, redeemBy（秒）}: 使える回数の上限と期限も確かめる（null は「付いていない」が正しい） */
function couponProblems(c, prize, productId, limits) {
  const out = [];
  if (c.amount_off !== prize.amountOff) out.push(`amount_off ${c.amount_off}（設定 ${prize.amountOff}）`);
  if (c.currency !== 'jpy') out.push(`currency ${c.currency}`);
  if (c.duration !== 'once') out.push(`duration ${c.duration}`);
  const products = (c.applies_to && c.applies_to.products) || [];
  if (!productId) {
    if (products.length) out.push(`applies_to ${products.join(',')}（商品の限定なしにする）`);
  } else if (products.length !== 1 || products[0] !== productId) out.push(`applies_to ${products.join(',') || 'なし'}（フル買切り ${productId} だけにする）`);
  if (limits) {
    if ((c.max_redemptions || null) !== limits.max) out.push(`max_redemptions ${c.max_redemptions || 'なし'}（設定 ${limits.max || 'なし'}）`);
    if ((c.redeem_by || null) !== limits.redeemBy) out.push(`redeem_by ${c.redeem_by || 'なし'}（設定 ${limits.redeemBy || 'なし'}）`);
  }
  if (c.valid === false) out.push('valid=false（無効）');
  return out;
}

/** 通し E2E 用のコードを 1 つ（API の spin と同じ sureCode で作る）。prize はふだんの賞か lottery の賞。クーポンが無ければ作らない */
async function makeE2eCode({ api, cfg, prize, dry, log, err, now }) {
  const coupon = await retrieveCoupon(api, prize.coupon);
  if (!coupon) {
    err(`クーポン ${prize.coupon} がありません。先に --campaign ${cfg.campaign} で作ってください`);
    return 1;
  }
  const c = S.sureCode(cfg, now(), { player: 'e2e' }, prize);
  const about = `${prize.tier ? prize.tier + '等 ' : ''}¥${prize.amountOff} OFF・¥${c.minAmount} 以上・1 回限り・${jstText(c.expiresAt * 1000)} まで（日本時間）`;
  if (dry) {
    log(`作る予定: ${cfg.codePrefix}-（${cfg.codeLength} 文字）（${about}）`);
    return 0;
  }
  const pc = await api.createPromotionCode(c);
  log(`作成: ${pc.code}（${about}・${pc.id}）`);
  return 0;
}

/** 終了コードを返す。argv・env・fetchImpl・log・now はテストで差し替える（鍵の値は log に出さない） */
async function run({ argv, env, fetchImpl, log, err = log, now }) {
  const hasFlag = (name) => argv.includes(name);
  const argValue = (name, fallback) => {
    const i = argv.indexOf(name);
    return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[i + 1] : fallback;
  };
  const envFile = argValue('--env-file', '');
  if (envFile) loadEnvFile(envFile, env);
  const key = env.STRIPE_SECRET_KEY;
  if (!key) {
    err('STRIPE_SECRET_KEY がありません（環境変数か --env-file に sk_test_… を入れてください）');
    return 2;
  }
  const isLive = /^(sk|rk)_live_/.test(key);
  const e2e = hasFlag('--e2e-code');
  if (e2e && !/^(sk|rk)_test_/.test(key)) {
    err('--e2e-code はテストモードのキー（*_test_）だけです（--live を付けても作りません）');
    return 2;
  }
  if (isLive && !hasFlag('--live')) {
    err('本番キー（*_live_）です。意図しているなら --live を付けてください');
    return 2;
  }
  const dry = hasFlag('--dry-run');
  const campaign = argValue('--campaign', e2e ? 'market' : 'nenmatsu');
  const cfg = S.loadConfig(path.join(ROOT, 'slot', 'config'), campaign);
  if (!cfg) {
    err(`slot/config/${campaign}.json が読めないか、形が違います`);
    return 2;
  }
  if (e2e && !cfg.switchKey) {
    err(`--e2e-code はスロット B（market）だけです（${campaign} では使えません）`);
    return 2;
  }
  let e2ePrize = cfg.prizes[0];
  if (hasFlag('--tier')) {
    const tier = argValue('--tier', '');
    e2ePrize = e2e && cfg.lottery ? cfg.lottery.prizes.find((p) => String(p.tier) === tier) : null;
    if (!e2ePrize) {
      err('--tier は --e2e-code と一緒に、設定の lottery にある等（1|2|3）で使います');
      return 2;
    }
  }
  log(`Stripe（${isLive ? '本番' : 'テスト'}モード${dry ? '・読むだけ' : ''}）キャンペーン ${cfg.campaign}`);
  const api = S.stripeRest(key, fetchImpl);
  if (e2e) return makeE2eCode({ api, cfg, prize: e2ePrize, dry, log, err, now });

  // 商品は lookup_key ごとに 1 回だけ探す（--product があればそれを使う）。限定なしの賞では探さない
  const given = argValue('--product', '');
  const products = new Map();
  const productOf = async (lookupKey) => {
    if (!lookupKey) return '';
    if (!products.has(lookupKey)) {
      const found = given ? null : await findProductId(api, lookupKey);
      products.set(lookupKey, given || found.productId);
      log(given ? `商品: ${given}（--product の指定）` : `商品: ${found.productId}（${lookupKey}・${found.priceId}・¥${found.amount}）`);
    }
    return products.get(lookupKey);
  };
  // 作る物: ふだん（年末）の賞と、抽選の賞（1等〜3等）。limits はスロット B だけ確かめる（年末のクーポンは上限も期限も付けていない）
  const lot = cfg.lottery;
  const targets = cfg.prizes.map((prize) => ({ prize, lookupKey: cfg.stripeProductLookupKey, label: `${prize.rank}位`, minAmount: cfg.minAmount,
    limits: cfg.switchKey ? { max: null, redeemBy: null } : null, metadata: { campaign: cfg.campaign, rank: prize.rank } }))
    .concat((lot ? lot.prizes : []).map((prize) => ({ prize, lookupKey: prize.only, label: `${prize.tier}等`, minAmount: prize.minAmount,
      limits: { max: prize.stock, redeemBy: lot.redeemByMs / 1000 }, metadata: { campaign: cfg.campaign, tier: prize.tier } })));

  let bad = 0;
  for (const { prize, lookupKey, label, minAmount, limits, metadata } of targets) {
    const productId = await productOf(lookupKey);
    const max = limits && limits.max;
    const about = `${label} ¥${prize.amountOff} OFF・${productId ? 'フル買切り限定' : '商品の限定なし'}${minAmount ? `・コードの最低金額 ¥${minAmount}` : ''}`
      + (max ? `・上限 ${max} 回・${jstText(limits.redeemBy * 1000)} まで（日本時間）` : '');
    const existing = await retrieveCoupon(api, prize.coupon);
    if (existing) {
      const problems = couponProblems(existing, prize, productId, limits);
      if (problems.length) {
        bad += 1;
        log(`★ 既にあるが設定と違う: ${prize.coupon} → ${problems.join(' / ')}（クーポンは金額を直せない。ダッシュボードで消すか config の id を変える）`);
      } else {
        log(`既にある: ${prize.coupon}（${about}・使われた ${existing.times_redeemed} 回）`);
      }
      continue;
    }
    if (dry) {
      log(`作る予定: ${prize.coupon}（${about}）`);
      continue;
    }
    await api.call('POST', '/v1/coupons', {
      id: prize.coupon,
      name: prize.name || `${cfg.title} ${prize.rank}位 ¥${prize.amountOff} OFF`,
      amount_off: prize.amountOff,
      currency: 'jpy',
      duration: 'once',
      applies_to: productId ? { products: [productId] } : null,
      max_redemptions: max || null,
      redeem_by: (limits && limits.redeemBy) || null,
      metadata,
    });
    // applies_to は既定では応答に含まれない（expand が要る）。読み直して商品の限定を確かめる
    const check = await retrieveCoupon(api, prize.coupon);
    const problems = check ? couponProblems(check, prize, productId, limits) : ['作ったのに読めない'];
    if (problems.length) {
      bad += 1;
      log(`★ 作ったが設定と違う: ${prize.coupon} → ${problems.join(' / ')}`);
    } else {
      log(`作成: ${prize.coupon}（${about}）`);
    }
  }
  if (bad) {
    err(`設定と違うクーポンが ${bad} 件あります`);
    return 1;
  }
  return 0;
}

if (require.main === module) {
  run({ argv: process.argv.slice(2), env: process.env, log: console.log, err: console.error, now: Date.now }).then((code) => { process.exitCode = code; }, (e) => {
    console.error('失敗:', e && e.message);
    process.exitCode = 1;
  });
}

module.exports = { couponProblems, findProductId, run };

// Version History
// ver1.3 - 2026-12-26 - 設定の lottery（抽選）を読む（3等の上限 30・期限 2/4 0:00 は設定のとおり）。先着の日（firstCome）は消した
// ver1.2 - 2026-12-25 - 先着の日（設定の firstCome）のクーポン 3 つも作る（上限＝人数・期限・フルだけ）。上限と期限も確かめる。--e2e-code に --tier 1|2|3。
//                       --product は「フル買切りの商品」の指定に（スロット B のふだんの ¥2,000 には付けない）
// ver1.1 - 2026-12-24 - スロット B（--campaign market・商品の限定なしの MARKET_SLOT_2000）と --e2e-code（テストモードに SLOT- のコードを 1 つ）。テストで動かせるよう main を run({argv, env, fetchImpl, log, err, now}) に
// ver1.0 - 2026-12-07 - 新規。年末大感謝祭クーポンスロットの 3 つのクーポン（slot_nenmatsu_1〜3・¥20,000／¥10,000／¥5,000 OFF・フル買切り限定・once）を冪等に作る
