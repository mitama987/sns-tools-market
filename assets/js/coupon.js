// マーケットのクーポン（計画: 10_ClaudeCompany .docs/market-coupon-plan.md・毎日 1 回の抽選は market-slot-lottery-plan.md）。2 つのことをする
//   A. クーポンスロット（campaign=market）のクーポンを覚えて、購入ボタン（/api/buy/）に slot=<コード> を付ける（下の 1〜4）
//   B. 販売ページとトップの、キャンペーンの表示を出し入れする（下の 5〜7）
//
// 1) スイッチ: assets/market-campaign.json を読む（入・切と期間だけ。止めるのも始めるのもこの 1 ファイル）
// 2) クーポン: スロットのページ（/slot/）が save() で覚えさせる。保存キー mkt_slot（{code, expiresAt, amountOff, tier, only}）・player は mkt_slot_player
//    amountOff＝額・tier＝当たった等（0＝¥2,000）・only＝使える商品が 1 つに決まっているときの sku（無ければ null）。額の無い古い記録は、ふだんの額
//    期限切れ・使用済みは「持っていない」。使ったかは、持っている人が開いたときだけ GET /api/slot で確かめる（読めなければ生きている扱い）
// 3) 購入ボタン: 持っていて、一番上の on が true なら slot=<コード> を付ける。やり方は ref.js の decorate と同じ
//    （読み込み時＋押す直前。React で後から描くボタンにも効く）。付けない・外すのは: 期限切れ／使用済み／off／promo=1（コード欄を使う道）
//    どの商品で値引きになるかは決済のサーバー（12_stripe-webhook の /api/buy）が定価で決める。ここでは商品を見分けない
//    （¥10,000 未満や、段の値引きの方が大きいときは、サーバーが使わずに残す）
// 4) 表示用: MarketCoupon.shows(sku)＝クーポンスロットの行を出すボタンか（market-campaign.json の slot.skus）
//
// 5) 表示: HTML に hidden で書いておいた物を、条件が合ったときだけ出す。off・期間の外・設定が読めないときは何もしない＝今の画面のまま
//      data-mc-show="bulk"              段の値引き（¥30,000 以上／¥40,000 以上）の期間だけ。セットの棚出しもこれ
//      data-mc-show="slot-get:<sku>"    スロットを回せる期間で、クーポンを持っていない人（→ /slot/）
//      data-mc-show="slot-in:<sku>"     その商品で、持っているクーポンが本当に入る人だけ（使える商品で、段の値引きより大きい。同額は段＝決済のサーバーと同じ決め方）
//      data-mc-show="slot-other:<sku>"  別の商品だけのクーポン（1等・2等）を持っている人
//      data-mc="<名前>"                 文字を入れる所。名前は下の text()（日付は market-campaign.json の end から・額は LIST と TIERS から作る）
//      data-mc-info（button）           (i)。aria-controls の id を開け閉めする
// 6) 額: 下の LIST・TIERS・SLOT_OFF だけ直せば、全部のページの文が変わる。値引きを決めるのは決済のサーバー（12_stripe-webhook の billing/campaign.js）
//      なので、変えるときは両方をそろえる。期間は market-campaign.json だけ
// 7) ずれ: 設定を読み終わるまで（長くて 1 秒）<html class="mc-wait"> を付け、ページの CSS が [data-mc-hold] を隠す（script に data-hold を書いたページだけ）。
//      1 秒を過ぎて届いたときは、もう見えている所には足さない（読んでいる途中で画面が動かないように）
//
// 8) 1/1 の確変中（slot.special の日）: kakuhen()＝{day}（API が確率アップ中と答えて、1等〜3等がまだ残っている間だけ。読めなければ null）。呼ばれたページだけ 1 回読む
//
// 使う側: window.MarketCoupon ＝ { ready, campaign(), isOn(), slotOpen(), bulkOpen(), kakuhen(), shows(sku), text(name), onChange(fn), get(), save(best), clear(), player(), refresh() }
// 計測も通信の失敗も、本体の邪魔をしない（例外は握りつぶす）
(function () {
  var BUY = '/api/buy/';
  var KEY = 'mkt_slot';
  var PLAYER_KEY = 'mkt_slot_player';
  var CODE = /^SLOT-[A-HJ-NP-Z2-9]{8}$/;
  var UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  var here = document.currentScript && document.currentScript.src;
  var CAMPAIGN_URL = new URL('../market-campaign.json', here || (location.origin + '/assets/js/coupon.js')).href;
  var API = '/api/slot';

  // ── 額（ここだけ直す。12_stripe-webhook の billing/campaign.js・products/*.js とそろえる） ──
  var LIST = { xtp3_base: 10000, xtp3_full: 30000, xtp3_addon_buzz: 10000, xtp3_full_buzz: 40000, spike_base: 10000 };   // 定価
  var TIERS = [{ min: 40000, off: 10000 }, { min: 30000, off: 5000 }];   // 段の値引き（大きい方から見て、最初に当たった 1 つ）
  var SLOT_OFF = 2000, SLOT_MIN = 10000;                                 // クーポンスロット（ふだんの額・使える定価。1等〜3等の額と使える商品は、API が返した物を覚える）

  var mem = {};   // localStorage が使えない端末では、このページの間だけ覚える
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return mem[k] || null; } },
    set: function (k, v) { mem[k] = v; try { localStorage.setItem(k, v); } catch (e) {} },
    del: function (k) { delete mem[k]; try { localStorage.removeItem(k); } catch (e) {} }
  };

  var camp = null;      // 読めた設定
  var known = false;    // 設定を読めたか（読めないうちは付ける。最後に決めるのは決済のサーバー）

  var isOn = function () { return !!(camp && camp.on === true); };
  var within = function (s, end) { var t = Date.now(); return !!s && s.on === true && t >= Date.parse(s.start) && t <= end; };   // 日付がおかしければ false
  var slotOpen = function () { var s = isOn() && camp.slot; return !!s && within(s, s.end == null ? Infinity : Date.parse(s.end)); };
  /** 段の値引きの期間か。「〜まで」と書くので、end が無ければ出さない */
  var bulkOpen = function () { var b = isOn() && camp.bulk; return !!b && within(b, Date.parse(b.end)); };

  var pick = function (b) {
    var off = Number(b.amountOff), tier = Number(b.tier);
    return { code: b.code, expiresAt: Number(b.expiresAt), amountOff: off > 0 ? off : SLOT_OFF, tier: tier > 0 ? tier : 0, only: typeof b.only === 'string' ? b.only : null };
  };
  /** 期限内のクーポン {code, expiresAt, amountOff, tier, only} か null */
  var get = function () {
    var v = null;
    try { v = JSON.parse(store.get(KEY) || 'null'); } catch (e) { v = null; }
    if (!v || typeof v !== 'object' || !CODE.test(v.code) || !(Number(v.expiresAt) > Date.now())) return null;
    return pick(v);
  };
  var save = function (best) {
    if (!best || !CODE.test(best.code) || !(Number(best.expiresAt) > 0)) { clear(); return; }
    store.set(KEY, JSON.stringify(pick(best)));
    update();
  };
  var clear = function () { store.del(KEY); update(); };

  var uuid = function () {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    var b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    var h = Array.prototype.map.call(b, function (x) { return (x + 256).toString(16).slice(1); }).join('');
    return h.slice(0, 8) + '-' + h.slice(8, 12) + '-' + h.slice(12, 16) + '-' + h.slice(16, 20) + '-' + h.slice(20);
  };
  /** この端末の番号（スロットの回数を数えるため。個人は特定しない） */
  var player = function () {
    var p = store.get(PLAYER_KEY);
    if (!p || !UUID.test(p)) { p = uuid(); store.set(PLAYER_KEY, p); }
    return p;
  };

  var decorate = function (a) {
    try {
      if (!a || !a.href || a.href.indexOf(BUY) < 0) return;
      var u = new URL(a.href), c = get();
      if (c && (!known || isOn()) && u.searchParams.get('promo') !== '1') u.searchParams.set('slot', c.code);
      else if (u.searchParams.has('slot')) u.searchParams.delete('slot');
      else return;
      var next = u.toString();
      if (next !== a.href) a.href = next;
    } catch (e) {}
  };
  var decorateAll = function () {
    try { document.querySelectorAll('a[href*="' + BUY + '"]').forEach(decorate); } catch (e) {}
  };

  // ── 表示 ──
  var shows = function (sku) { var s = isOn() && camp.slot; return !!(s && Array.isArray(s.skus) && s.skus.indexOf(sku) >= 0); };
  var yen = function (n) { return '¥' + n.toLocaleString('ja-JP'); };
  var offOf = function (sku) { var t = TIERS.filter(function (x) { return LIST[sku] >= x.min; })[0]; return t || { min: 0, off: 0 }; };
  var priceOf = function (sku) { return LIST[sku] - offOf(sku).off; };
  /** 持っているクーポンで、その商品から引ける額（使えなければ 0） */
  var slotOffOf = function (sku) { var c = get(); return c && LIST[sku] >= SLOT_MIN && (!c.only || c.only === sku) ? c.amountOff : 0; };
  /** 決済で、段ではなくクーポンの方が入るか */
  var slotWins = function (sku) { return slotOffOf(sku) > (bulkOpen() ? offOf(sku).off : 0); };
  /** この人の、決済での値段（クーポンと段の大きい方） */
  var bestOf = function (sku) { return slotWins(sku) ? LIST[sku] - slotOffOf(sku) : priceOf(sku); };
  var two = function (n) { return (n < 10 ? '0' : '') + n; };
  var jst = function (ms) {
    var d = new Date(ms + 9 * 3600000), day = (d.getUTCMonth() + 1) + '/' + d.getUTCDate();
    return { day: day, week: '日月火水木金土'.charAt(d.getUTCDay()), time: two(d.getUTCHours()) + ':' + two(d.getUTCMinutes()) };
  };
  /** 画面に入れる文字。例: end＝1/31（日）23:59・endday＝1/31・until＝1/7 23:59（持っているクーポン）・list:／off:／min:／price:<sku>・diff:<sku>:<元の sku>
      slotoff／slottier（「（1等）」。¥2,000 の人は空）／slotnot（1等〜3等の人に、段の期間だけ「お年玉値引きではなく、」）／slotprice:<sku>＝持っているクーポンの額・等・使ったあとの値段。less:<sku>:<額>＝定価からその額を引いた値段
      bestprice:／bestday:<sku>・bestdiff:＝price・endday・diff の、クーポンの方が大きい人にはクーポンの額と期限で出す版 */
  var text = function (name) {
    var a = name.split(':'), d, c;
    if (a[0] === 'end' || a[0] === 'endday') { d = jst(Date.parse(camp.bulk.end)); return a[0] === 'end' ? d.day + '（' + d.week + '）' + d.time : d.day; }
    if (a[0] === 'until') { c = get(); d = c && jst(c.expiresAt); return d ? d.day + ' ' + d.time : ''; }
    if (a[0] === 'slotoff') { c = get(); return yen(c ? c.amountOff : SLOT_OFF); }
    if (a[0] === 'slottier') { c = get(); return c && c.tier ? '（' + c.tier + '等）' : ''; }
    if (a[0] === 'slotnot') { c = get(); return c && c.tier && bulkOpen() ? 'お年玉値引きではなく、' : ''; }
    if (a[0] === 'slotprice') return yen(LIST[a[1]] - slotOffOf(a[1]));
    if (a[0] === 'less') return yen(LIST[a[1]] - Number(a[2]));
    if (a[0] === 'bestprice') return yen(bestOf(a[1]));
    if (a[0] === 'bestdiff') return yen(bestOf(a[1]) - bestOf(a[2]));
    if (a[0] === 'bestday') return slotWins(a[1]) ? jst(get().expiresAt).day : text('endday');
    if (a[0] === 'list') return yen(LIST[a[1]]);
    if (a[0] === 'off') return yen(offOf(a[1]).off);
    if (a[0] === 'min') return yen(offOf(a[1]).min);
    if (a[0] === 'price') return yen(priceOf(a[1]));
    if (a[0] === 'diff') return yen(priceOf(a[1]) - priceOf(a[2]));
    return '';
  };
  var wants = function (cond) {
    if (cond.indexOf('|') > 0) return cond.split('|').some(wants);   // 「A|B」＝どちらか
    var a = cond.split(':');
    if (a[0] === 'bulk') return bulkOpen();
    if (a[0] === 'slot-in') return shows(a[1]) && slotWins(a[1]);   // 配ったコードは、スロットを切っても期限まで効く
    if (a[0] === 'slot-other') { var c = get(); return isOn() && !!(c && c.only && c.only !== a[1]); }
    if (a[0] === 'slot-get') return shows(a[1]) && slotOpen() && !get();
    return false;
  };
  var skip = false;     // とても遅れて届き、もう見えている所に出すことになる → この回は出さない
  var paint = function () {
    if (skip) return 0;
    var n = 0;
    document.querySelectorAll('[data-mc-show]').forEach(function (el) {
      var on = wants(el.getAttribute('data-mc-show'));
      if (on) el.querySelectorAll('[data-mc]').forEach(function (x) { x.textContent = text(x.getAttribute('data-mc')); });
      if (el.hidden === on) { el.hidden = !on; n++; }
    });
    return n;
  };
  var subs = [], timer = 0;
  /** 状態が変わった・時刻が進んだとき: リンクと表示を作り直す */
  var update = function () {
    decorateAll();
    if (!known) return;
    try { paint(); subs.forEach(function (f) { f(); }); } catch (e) {}
    // 開いている間に始まる物・終わる物（段とスロットの期間・クーポンの期限・確変の日）は、その時刻に出し入れする
    clearTimeout(timer);
    var c = get(), t = Date.now(), b = (isOn() && camp.bulk) || {}, s = (isOn() && camp.slot) || {};
    var next = [b.start, b.end, s.start, s.end].map(function (x) { return x ? Date.parse(x) : 0; }).concat(c ? c.expiresAt : 0, special() ? dayStart(s.special) + 86400000 : 0)
      .filter(function (x) { return x > t && x - t < 86400000; });
    if (next.length) timer = setTimeout(update, Math.min.apply(null, next) - t + 1000);
  };

  // ── 1/1 の確変中 ──
  var dayStart = function (day) { return Date.parse(day + 'T00:00:00+09:00'); };
  /** 今日（日本時間）が確変の日か */
  var special = function () { var t = slotOpen() ? Date.now() - dayStart(camp.slot.special) : -1; return t >= 0 && t < 86400000; };
  var tiers = null, boost = false, asked = false, reading = null;
  /** GET /api/slot（同時に 2 回は聞かない）。読めなければ null */
  var read = function () {
    if (!reading) {
      reading = fetch(API + '?campaign=market&player=' + encodeURIComponent(player()), { cache: 'no-store' })
        .then(function (r) { return r.json(); })
        .then(function (j) { if (!j || !j.ok) return null; tiers = Array.isArray(j.tiers) ? j.tiers : []; boost = j.boost === true; return j; })
        .catch(function () { return null; })
        .then(function (j) { reading = null; return j; });
    }
    return reading;
  };
  var kakuhen = function () {
    if (!special()) return null;
    if (!tiers && !asked) { asked = true; read().then(update); }
    var open = boost && tiers.some(function (x) { return Number(x.left) > 0; });
    return open ? { day: jst(dayStart(camp.slot.special)).day } : null;
  };

  // 設定を待つ間（ver1.1・script に data-hold があるページだけ）
  var HOLD_MS = 1000, late = false, touched = false;
  var html = document.documentElement;
  var release = function () { html.classList.remove('mc-wait'); };
  if (document.currentScript && document.currentScript.hasAttribute('data-hold')) html.classList.add('mc-wait');
  setTimeout(function () { late = true; release(); }, HOLD_MS);
  ['wheel', 'touchmove', 'keydown', 'mousedown'].forEach(function (n) { addEventListener(n, function () { touched = true; }, { capture: true, passive: true, once: true }); });
  var firstPaint = function () {
    try {
      var box = document.querySelector('[data-mc-hold]');
      if (late && box && box.getBoundingClientRect().top < innerHeight) skip = true;
      var n = known && !skip ? paint() : 0;
      // #ai-link などへ直に来た人: 上に足した分だけ行き先が下がるので、動いている途中の行き先を合わせ直す（ページと同じなめらかな動きのまま）
      var to = n && !touched && location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
      if (to) to.scrollIntoView();
    } catch (e) {}
    release();
    update();
  };

  /** 持っている人だけ（と、確変中の札を出しているページ）: 使ったか・期限が切れたかをサーバーに聞いて、覚えている物を直す */
  var refresh = function () {
    if (!(get() || tiers) || !isOn()) return Promise.resolve(get());
    return read().then(function (j) {
      if (j) { if (j.best) save(j.best); else clear(); }
      return get();
    });
  };

  var ready = fetch(CAMPAIGN_URL, { cache: 'no-cache' })
    .then(function (r) { if (!r.ok) throw new Error('campaign ' + r.status); return r.json(); })
    .then(function (j) { if (j && typeof j === 'object' && typeof j.on === 'boolean') { camp = j; known = true; } })
    .catch(function () {})
    .then(function () {
      if (document.readyState !== 'loading') return;
      return new Promise(function (ok) { document.addEventListener('DOMContentLoaded', ok); });
    })
    .then(function () { firstPaint(); return camp; });

  window.MarketCoupon = {
    ready: ready,
    campaign: function () { return camp; },
    isOn: isOn,
    slotOpen: slotOpen, bulkOpen: bulkOpen, kakuhen: kakuhen,
    shows: shows, text: text,
    onChange: function (f) { subs.push(f); return function () { subs = subs.filter(function (x) { return x !== f; }); }; },
    get: get, save: save, clear: clear, player: player, refresh: refresh
  };

  try {
    // スロットのページは自分で API を読むので、ここでは聞かない（Stripe への確かめを 2 回にしない）
    var own = /^\/slot\/(index\.html)?$/.test(location.pathname);
    if (!own) ready.then(refresh);
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', decorateAll);
    // 決済から「戻る」で帰ってきた（ページが保存されていて読み直されない）
    window.addEventListener('pageshow', function (ev) { if (ev.persisted) { update(); if (!own) refresh(); } });
    window.addEventListener('storage', function (ev) { if (ev.key === KEY || ev.key === null) update(); });
    document.addEventListener('visibilitychange', function () { if (!document.hidden) update(); });
    var onPress = function (ev) {
      var t = ev.target;
      var a = t && t.closest ? t.closest('a[href*="' + BUY + '"]') : null;
      if (!a) return;
      decorate(a);
      // コード欄を使う道（「クーポンコードをお持ちの方」「別のコードを使う」）を押した数。begin_checkout は ref.js が今までどおり送る
      if (ev.type === 'click' && typeof window.gtag === 'function') {
        var u = new URL(a.href);
        if (u.searchParams.get('promo') === '1') window.gtag('event', 'promo_link_click', { campaign: 'market', sku: u.pathname.split('/').pop() });
      }
    };
    // (i)
    var info = function (b, on) { b.setAttribute('aria-expanded', on); document.getElementById(b.getAttribute('aria-controls')).hidden = !on; };
    document.addEventListener('click', function (ev) {
      var b = ev.target.closest && ev.target.closest('[data-mc-info]');
      if (b) info(b, b.getAttribute('aria-expanded') !== 'true');
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') document.querySelectorAll('[data-mc-info][aria-expanded="true"]').forEach(function (b) { info(b, false); });
    });
    ['pointerdown', 'touchstart', 'mousedown', 'click', 'auxclick', 'contextmenu', 'keydown'].forEach(function (n) {
      document.addEventListener(n, onPress, true);
    });
  } catch (e) {}
})();

/*
Version History
- ver1.4 (2026-12-26): 抽選に（「先に回した順」をやめて「（1等）」・kakuhen() は、確率アップ中で 1等〜3等が残っている間だけ {day}）
- ver1.3 (2026-12-25): 等の横に「先に回した順」・段より大きいときの「お年玉値引きではなく、」（slotnot）・出す条件の「A|B」（1/29 からもフルにコードの道を残す）
- ver1.2 (2026-12-25): 覚える物に額・等・使える商品。「引きが入ります」は、決済で本当に入る商品だけ（段の方が大きい・同額・別の商品だけのクーポンでは出さない）・開いている間に始まる物も出す・1/1 の先着の残り kakuhen()
- ver1.1 (2026-12-24): 販売ページとトップの表示の出し入れ（data-mc-show・data-mc・(i)）・段の期間 bulkOpen・額の表・遅れて届いたときに画面をずらさない（data-hold）・GA4 の promo_link_click
- ver1.0 (2026-12-24): 新規。スイッチを読む・クーポンを覚える・購入ボタンに slot= を付ける。この版で読み込んでいたのは slot/ だけ
*/
