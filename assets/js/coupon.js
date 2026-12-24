// クーポンスロット（campaign=market）のクーポンを覚えて、購入ボタン（/api/buy/）に slot=<コード> を付ける（2026-12-24 ver1.0）
//
// 1) スイッチ: assets/market-campaign.json を読む（入・切と期間だけ。止めるのも始めるのもこの 1 ファイル）
// 2) クーポン: スロットのページ（/slot/）が save() で覚えさせる。保存キー mkt_slot（{code, expiresAt}）・player は mkt_slot_player
//    期限切れ・使用済みは「持っていない」。使ったかは、持っている人が開いたときだけ GET /api/slot で確かめる（読めなければ生きている扱い）
// 3) 購入ボタン: 持っていて、一番上の on が true なら slot=<コード> を付ける。やり方は ref.js の decorate と同じ
//    （読み込み時＋押す直前。React で後から描くボタンにも効く）。付けない・外すのは: 期限切れ／使用済み／off／promo=1（コード欄を使う道）
//    どの商品で値引きになるかは決済のサーバー（12_stripe-webhook の /api/buy）が定価で決める。ここでは商品を見分けない
//    （¥10,000 未満や、段の値引きの方が大きいときは、サーバーが使わずに残す）
// 4) 表示用: MarketCoupon.shows(sku)＝「¥2,000 引きが入ります」を出すボタンか（market-campaign.json の slot.skus）
//
// 使う側: window.MarketCoupon ＝ { ready, campaign(), isOn(), slotOpen(), shows(sku), get(), save(best), clear(), player(), refresh() }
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

  var mem = {};   // localStorage が使えない端末では、このページの間だけ覚える
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return mem[k] || null; } },
    set: function (k, v) { mem[k] = v; try { localStorage.setItem(k, v); } catch (e) {} },
    del: function (k) { delete mem[k]; try { localStorage.removeItem(k); } catch (e) {} }
  };

  var camp = null;      // 読めた設定
  var known = false;    // 設定を読めたか（読めないうちは付ける。最後に決めるのは決済のサーバー）

  var isOn = function () { return !!(camp && camp.on === true); };
  var slotOpen = function (now) {
    var s = isOn() && camp.slot;
    if (!s || s.on !== true) return false;
    var t = now || Date.now(), a = Date.parse(s.start), b = s.end == null ? Infinity : Date.parse(s.end);
    return t >= a && t <= b;      // 日付がおかしければ false
  };

  /** 期限内のクーポン {code, expiresAt} か null */
  var get = function () {
    var v = null;
    try { v = JSON.parse(store.get(KEY) || 'null'); } catch (e) { v = null; }
    if (!v || typeof v !== 'object' || !CODE.test(v.code) || !(Number(v.expiresAt) > Date.now())) return null;
    return { code: v.code, expiresAt: Number(v.expiresAt) };
  };
  var save = function (best) {
    if (!best || !CODE.test(best.code) || !(Number(best.expiresAt) > 0)) { clear(); return; }
    store.set(KEY, JSON.stringify({ code: best.code, expiresAt: Number(best.expiresAt) }));
    decorateAll();
  };
  var clear = function () { store.del(KEY); decorateAll(); };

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

  /** 持っている人だけ: 使ったか・期限が切れたかをサーバーに聞いて、覚えている物を直す */
  var refresh = function () {
    var had = get();
    if (!had || !isOn()) return Promise.resolve(had);
    return fetch(API + '?campaign=market&player=' + encodeURIComponent(player()), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (j && j.ok) { if (j.best) save(j.best); else clear(); }
        return get();
      })
      .catch(function () { return get(); });
  };

  var ready = fetch(CAMPAIGN_URL, { cache: 'no-cache' })
    .then(function (r) { if (!r.ok) throw new Error('campaign ' + r.status); return r.json(); })
    .then(function (j) { if (j && typeof j === 'object' && typeof j.on === 'boolean') { camp = j; known = true; } })
    .catch(function () {})
    .then(function () { decorateAll(); return camp; });

  window.MarketCoupon = {
    ready: ready,
    campaign: function () { return camp; },
    isOn: isOn,
    slotOpen: slotOpen,
    shows: function (sku) { var s = isOn() && camp.slot; return !!(s && Array.isArray(s.skus) && s.skus.indexOf(sku) >= 0); },
    get: get, save: save, clear: clear, player: player, refresh: refresh
  };

  try {
    // スロットのページは自分で API を読むので、ここでは聞かない（Stripe への確かめを 2 回にしない）
    var own = /^\/slot\/(index\.html)?$/.test(location.pathname);
    if (!own) ready.then(refresh);
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', decorateAll);
    // 決済から「戻る」で帰ってきた（ページが保存されていて読み直されない）
    window.addEventListener('pageshow', function (ev) { if (ev.persisted) { decorateAll(); if (!own) refresh(); } });
    window.addEventListener('storage', function (ev) { if (ev.key === KEY || ev.key === null) decorateAll(); });
    var onPress = function (ev) {
      var t = ev.target;
      var a = t && t.closest ? t.closest('a[href*="' + BUY + '"]') : null;
      if (a) decorate(a);
    };
    ['pointerdown', 'touchstart', 'mousedown', 'click', 'auxclick', 'contextmenu', 'keydown'].forEach(function (n) {
      document.addEventListener(n, onPress, true);
    });
  } catch (e) {}
})();

/*
Version History
- ver1.0 (2026-12-24): 新規。スイッチを読む・クーポンを覚える・購入ボタンに slot= を付ける。今読み込んでいるのは slot/ だけ（販売ページは次の作業 B3）
*/
