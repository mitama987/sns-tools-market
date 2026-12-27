"""クーポンの表示（トップ・/xtp3/・/spike/）を、実際の Chrome で開いて確かめる（偽の Redis と Stripe だけ）。

使い方:
    uv run --no-project --with playwright python tests/coupon/browser_check.py --out <フォルダ>
    … --part 390        1 つだけ回す（同時に走らせると速い）。付けなければ全部
部品:
    360／390／1280  スイッチ off・on・期間の外・設定が読めない・クーポンを持っている × 3 ページ: 文・リンク・はみ出し・1〜2 文字だけの行・コンソール
    ny360／ny390／ny1280  1/1: 1等・2等・3等・ふだんを持つ人の /xtp3/・/spike/（決済で入る値引きと同じか）・段が終わったあと・トップの「確変中」
    moves           /slot/ →「使えるツールを見る」で棚まで動く・トップの #・(i)・計測・段だけ／スロットだけ・開いている間に終わる・使ったあと
    shift           設定が遅れて届いても、画面がずれない（layout-shift を数える）
文の正本は 10_ClaudeCompany .docs/market-coupon-plan.md の 4-1〜4-3。期限は設定の end から作る（ここにも日付を書かない）。
「off のとき今の画面と 1 画素も変わらない」は tests/coupon/same_check.py。
外への通信は止める（トップが使う React・Babel・Tailwind の 4 つだけ読む）。購入ボタンは押しても開かない。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("slot_check", ROOT / "tests/slot/browser_check.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
need, flat, server, dev = S.need, S.flat, S.server, S.dev

PARTS = ["360", "390", "1280", "ny360", "ny390", "ny1280", "moves", "shift"]
PAGES = {"top": "/", "xtp3": "/xtp3/", "spike": "/spike/"}
CDN = ("https://unpkg.com/", "https://cdn.tailwindcss.com/")
JST = timezone(timedelta(hours=9))
CODE = "SLOT-ABCD2345"
SW = "**/assets/market-campaign.json*"

T_OTO = "お年玉値引き"   # 2027/1 の段の値引きの呼び名（段の期間だけ出る）
T_GET = "クーポンスロットで ¥2,000 引き"
T_CODE = "クーポンコードをお持ちの方"
T_SUB = "¥30,000 以上のお買い物の値引きです。マーケットの購入ボタンから進むと、決済画面で自動で入ります（アプリの中からのご購入は対象外）"
T_FULL_I = "この値引きとコードは、一緒には使えません。コードの方が大きい方は、こちらからお進みください（コードを入れる欄が出ます）"
T_SET = "フル買切り＋バズ追撃セット"
T_SUM = "フル買切り ¥30,000 ＋ バズ追撃パック ¥10,000 ＝ ¥40,000"
T_ONE = "フル（いま ¥25,000）に ＋¥5,000 で、バズ追撃パックが付きます"
T_WHAT = "バズ追撃パック：自分のポストが伸びたら、返信・引用・新しいポストを自動で投稿します"
T_SET_BTN = "セットで買う"
T_SET_I = "¥40,000 以上のお買い物の値引きです。決済画面で自動で入ります。マーケットの購入ボタンからのご購入が対象です"


def t_end(ms: float) -> str:
    d = datetime.fromtimestamp(ms / 1000, JST)
    return f"{d.month}/{d.day}（{'月火水木金土日'[d.weekday()]}）{d:%H:%M}"


def t_day(ms: float) -> str:
    d = datetime.fromtimestamp(ms / 1000, JST)
    return f"{d.month}/{d.day}"


def t_held(ms: float) -> str:
    d = datetime.fromtimestamp(ms / 1000, JST)
    return f"クーポンスロットの ¥2,000 引きが入ります（{d.month}/{d.day} {d:%H:%M} まで） 別のコードを使う"


def t_strip(ms: float) -> str:
    return f"{T_OTO} {t_day(ms)} まで ¥30,000 以上で ¥5,000 引き・¥40,000 以上で ¥10,000 引き 対象を見る"


# キャンペーンで出した物（隠していた物・上の帯）だけを見る。切れている字・最後の行が 1〜2 文字だけの所
LAYOUT = """() => {
  const shown = (e) => { const b = e.getBoundingClientRect(); return b.width > 1 && b.height > 1; };
  const roots = [...document.querySelectorAll('[data-mc-show],[data-mc-strip]')].filter(shown);
  const blocks = roots.flatMap((r) => [r, ...r.querySelectorAll('h1,h3,p,button,a,b')]).concat(roots.map((r) => r.closest('a')).filter(Boolean)).filter(shown);
  const short = [], cut = [];
  for (const e of new Set(blocks)) {
    if (e.matches('.mc-i')) continue;
    if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') cut.push(e.innerText.slice(0, 30));
    const lines = new Map(), w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (n.parentElement.closest('.mc-i')) continue;
      for (let i = 0; i < n.data.length; i++) {
        if (!n.data[i].trim()) continue;
        const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 1);
        const b = r.getBoundingClientRect(); if (!b.height) continue;
        const y = Math.round((b.top + b.height / 2) / 9);
        const k = lines.has(y) ? y : lines.has(y - 1) ? y - 1 : lines.has(y + 1) ? y + 1 : y;
        lines.set(k, (lines.get(k) || '') + n.data[i]);
      }
    }
    if (lines.size > 1) for (const t of lines.values()) if (t.length <= 2) short.push(e.innerText.slice(0, 20) + ' → ' + t);
  }
  return { n: roots.length, over: document.documentElement.scrollWidth - document.documentElement.clientWidth, short, cut };
}"""

LINKS = """() => [...document.querySelectorAll('a[href*="/api/buy/"]')].filter((a) => a.getBoundingClientRect().height > 0).map((a) => {
  const u = new URL(a.href); return { sku: u.pathname.split('/').pop(), promo: u.searchParams.get('promo'), slot: u.searchParams.get('slot'), src: u.searchParams.get('a_src'), text: a.innerText.replace(/\\s+/g, '') }; })"""

_cdn: dict[str, tuple[bytes, str]] = {}


def cdn(route) -> None:
    """トップの React・Babel・Tailwind。1 回だけ読んで使い回す"""
    u = route.request.url
    if u not in _cdn:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            _cdn[u] = (r.read(), r.headers.get("content-type", "text/javascript"))
    body, kind = _cdn[u]
    route.fulfill(status=200, body=body, content_type=kind, headers={"access-control-allow-origin": "*"})


class Kit(S.Kit):
    fonts = False

    def open(self, w: int, url: str, where: str, *, wait: bool = True, sw=None, init: str = "", **kw):
        """sw: 設定の返し方（関数）を差し替える"""
        page = self.page(w, url, video="", **kw)
        for c in CDN:
            page.route(c + "**", cdn)
        if sw:
            page.route(SW, sw)
        # 購入ボタン・外のページは開かない（押したことだけ確かめる。本番の決済に空の Customer を作らない）
        page.add_init_script("""addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[href]');
          if (a && new URL(a.href).origin !== location.origin) e.preventDefault(); });
          window.__cls = []; new PerformanceObserver((l) => l.getEntries().forEach((x) => { if (!x.hadRecentInput) window.__cls.push(x.value); })).observe({ type: 'layout-shift', buffered: true });""")
        if init:
            page.add_init_script(init)
        page.goto(url + where, wait_until="domcontentloaded")
        if wait:
            self.settle(page)
        return page

    def settle(self, page) -> None:
        if page.evaluate("!!document.getElementById('root')"):
            page.wait_for_selector("#tools li", timeout=60000)
        page.wait_for_load_state("networkidle")
        page.evaluate("window.MarketCoupon && window.MarketCoupon.ready")
        page.wait_for_timeout(300)


def hold(page, ms: float) -> None:
    """クーポンを持っている人にする（読み直すと効く）"""
    page.evaluate("([c, t]) => { localStorage.mkt_slot = JSON.stringify({ code: c, expiresAt: t }); }", [CODE, ms])


def held_until() -> float:
    d = (datetime.now(JST) + timedelta(days=3)).replace(hour=23, minute=59, second=59, microsecond=0)
    return d.timestamp() * 1000


def alive(route) -> None:
    """GET /api/slot: 持っているコードは生きている"""
    route.fulfill(json={"ok": True, "closed": False, "left": 0, "best": {"rank": 1, "code": CODE, "expiresAt": held_until()}, "gone": None, "nextAt": 0, "amountOff": 2000, "minAmount": 10000, "videoSec": 30})


# ── 1/1（確変の日）。文は計画 market-slot-lottery-plan.md 4-3・決済で入る値引きの表（market-slot-kakuhen-plan.md 4-3）と、画面の額が同じかを見る ──
LIST = {"xtp3_base": 10000, "spike_base": 10000, "xtp3_full": 30000, "xtp3_full_buzz": 40000}
BULK = {"xtp3_full": 5000, "xtp3_full_buzz": 10000}
OFF = {0: 2000, 1: 20000, 2: 10000, 3: 5000}
NY_UNTIL = datetime(2027, 1, 4, 23, 59, 59, tzinfo=JST).timestamp() * 1000


def pays(sku: str, tier: int | None, bulk: bool = True) -> tuple[int, bool]:
    """決済での値段と、クーポンの方が入るか（段とクーポンの大きい方・同額は段・1等と 2等はフルだけ）"""
    b = BULK.get(sku, 0) if bulk else 0
    s = 0 if tier is None or (tier in (1, 2) and sku != "xtp3_full") else OFF[tier]
    return LIST[sku] - max(b, s), s > b


def yen(n: int) -> str:
    return f"¥{n:,}"


def alive_ny(tier: int):
    best = {"rank": 1, "code": CODE, "expiresAt": NY_UNTIL, "amountOff": OFF[tier], "tier": tier, "only": "xtp3_full" if tier in (1, 2) else None}
    return lambda r: r.fulfill(json={"ok": True, "closed": False, "left": 0, "best": best, "gone": None, "nextAt": 0, "amountOff": 2000, "minAmount": 10000, "videoSec": 30, "tiers": []})


def ny_xtp3(page, L: str, tier: int | None, bulk: bool = True, until: str = "1/4 23:59", day: str = "1/4") -> None:
    cards = page.locator("#plans .plan")
    base, full = (flat(cards.nth(i).inner_text()) for i in (1, 2))
    price, won = pays("xtp3_base", tier, bulk)
    line = flat(f"クーポンスロットの {yen(LIST['xtp3_base'] - price)} 引きが入ります（{until} まで） 別のコードを使う")
    need((line in base) == won and ("引きが入ります" in base) == won and (flat(T_GET) in base) == (tier is None), f"{L}: ベースの下 {base[-60:]}")
    price, won = pays("xtp3_full", tier, bulk)
    name = ("お年玉値引きではなく、" if bulk else "") + f"クーポンスロット（{tier}等）の" if tier else "クーポンスロットの"
    need((flat(T_CODE) in full) == (bulk or won), f"{L}: フルの、コードの道")
    line = flat(f"{name} {yen(LIST['xtp3_full'] - price)} 引きが入ります → {yen(price)}（{until} まで）")
    need((line in full) == won and ("引きが入ります" in full) == won, f"{L}: フルのボタンの下 {full[-90:]}")
    cta = flat(page.locator(".final a", has_text="フル装備で買う").inner_text())
    if not bulk:
        need(cta == flat("フル装備で買う ¥30,000"), f"{L}: 最後の CTA {cta}")
        return
    need(cta == flat(f"フル装備で買う ¥30,000（{day if won else '1/28'} まで {yen(price)}）"), f"{L}: 最後の CTA {cta}")
    pack = flat(cards.nth(3).inner_text())
    both, _ = pays("xtp3_full_buzz", tier)
    need(flat(f"フル（いま {yen(price)}）に ＋{yen(both - price)} で、バズ追撃パックが付きます") in pack and flat("引き → ¥30,000") in pack, f"{L}: セットの文の額")
    note = flat(f"お持ちのクーポン（{tier}等）は、フル買切り用です。セットには入りません")
    need((note in pack) == (tier in (1, 2)) and ("お持ちのクーポン" in pack) == (tier in (1, 2)), f"{L}: セットの下の 1 行")


def ny_spike(page, L: str, tier: int | None) -> None:
    t = flat(page.inner_text(".hero"))
    price, won = pays("spike_base", tier)
    need((flat(f"クーポンスロットの {yen(10000 - price)} 引きが入ります（1/4 23:59 まで）") in t) == won and ("引きが入ります" in t) == won and (flat(T_GET) in t) == (tier is None), f"{L}: 主のボタンの下")


def level(page, L: str) -> None:
    for w in (1280, 1000):
        page.set_viewport_size({"width": w, "height": 860})
        ys = page.evaluate("[...document.querySelectorAll('#plans .plan:not(.plan-set) > .btn')].map((b) => Math.round(b.getBoundingClientRect().bottom))")
        need(len(ys) == 3 and max(ys) - min(ys) <= 2, f"{L}: 3 枚のボタンの高さがそろう（{w}） {ys}")
    page.set_viewport_size({"width": 1280, "height": 860})


def part_ny(kit: Kit, w: int) -> None:
    with server("ny") as url:
        for tier in (None, 0, 1, 2, 3):
            for name, seen in (("xtp3", ny_xtp3), ("spike", ny_spike)):
                L = f"1/1 {w} {name} {'なし' if tier is None else '¥2,000' if tier == 0 else str(tier) + '等'}"
                page = kit.open(w, url, PAGES[name], reduced_motion="reduce")
                if tier is not None:
                    page.route("**/api/slot?*", alive_ny(tier))
                    hold(page, NY_UNTIL)          # 額を覚えていない古い記録 → API の返りで直る
                    page.reload(wait_until="domcontentloaded")
                    kit.settle(page)
                    need(page.evaluate("MarketCoupon.get().amountOff") == OFF[tier], f"{L}: 額を API から覚え直す")
                    need(all(bool(x["slot"]) != bool(x["promo"]) for x in page.evaluate(LINKS)), f"{L}: 購入リンクに slot=（コード欄の道には付けない）")
                seen(page, L, tier)
                check(page, L)
                if name == "xtp3" and w == 1280:
                    level(page, L)
                spot(kit, page, name, f"ny{w}_{name}_{'none' if tier is None else tier}")
                page.context.close()
        # トップ: 1/1 で、1等〜3等が残る間だけ「確変中」
        def nav(page) -> str:
            return flat(page.locator("header a", has_text="スロット").inner_text())
        page = kit.open(w, url, "/")
        got: list[str] = []
        page.on("request", lambda r: got.append(r.url) if "/api/slot" in r.url else None)
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need(nav(page) == flat("確変中 クーポンスロット") and len(got) == 1, f"1/1 {w} トップ: 下の帯 {nav(page)}（読むのは {len(got)} 回）")
        g = page.evaluate("""() => { const a = document.querySelector('.nav-gold'), t = document.querySelector('.nav-gold-tag'), n = document.querySelector('.nav-scroll');
            return a && t && { tag: t.innerText, right: Math.round(a.getBoundingClientRect().right), size: parseFloat(getComputedStyle(t).fontSize), over: n.scrollHeight - n.clientHeight, bar: n.clientHeight } }""")
        need(bool(g) and g["tag"] == "確変中" and g["size"] >= 15 and g["right"] <= w and g["over"] <= 0 and g["bar"] == 40, f"1/1 {w} トップ: 確変中は金の札・横に動かさずに見える・帯の高さは同じ {g}")
        check(page, f"1/1 {w} トップ")
        spot(kit, page, "top", f"ny{w}_top")
        dev(url, "left?n=0,0,0")
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need(nav(page) == "お年玉クーポンスロット", f"1/1 {w} トップ: 1等〜3等が無くなったら「お年玉」に戻る {nav(page)}")
        dev(url, "left?n=0,0,1")
        page.route("**/api/slot?*", lambda r: r.fulfill(json=dict(r.fetch().json(), boost=False)))
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need(nav(page) == "お年玉クーポンスロット" and page.locator(".nav-gold").count() == 0, f"1/1 {w} トップ: 確率アップを止めていたら出さない（special と API が合わない）")
        page.unroute("**/api/slot?*")
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need("確変中" in nav(page), f"1/1 {w} トップ: 3等が 1 名でも残れば出す")
        page.route("**/api/slot?*", lambda r: r.fulfill(status=500, json={"ok": False, "error": "server_error"}))
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need(nav(page) == "お年玉クーポンスロット", f"1/1 {w} トップ: 残りが読めなければ出さない")
        page.unroute("**/api/slot?*")
        dev(url, "skip?ms=86400000")
        got.clear()
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need(nav(page) == "お年玉クーポンスロット" and not got, f"1/2 {w} トップ: ふだんのまま・読まない")
        page.context.close()
        # 段の期間のあと（2/1）: フルにも、ふだんのクーポンが入る
        dev(url, "skip?ms=2592000000")
        until = datetime(2027, 2, 3, 23, 59, 59, tzinfo=JST).timestamp() * 1000
        page = kit.open(w, url, "/xtp3/", reduced_motion="reduce")
        page.route("**/api/slot?*", lambda r: r.fulfill(json={"ok": False, "error": "server_error"}))   # 聞けなければ、覚えている物のまま
        hold(page, until)
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        ny_xtp3(page, f"2/1 {w} xtp3 ¥2,000", 0, bulk=False, until="2/3 23:59")
        check(page, f"2/1 {w} xtp3 ¥2,000")
        if w == 1280:
            level(page, "2/1 xtp3 ¥2,000")
        page.context.close()


def body(page) -> str:
    return flat(page.inner_text("body"))


def check(page, label: str) -> None:
    d = page.evaluate(LAYOUT)
    need(d["over"] <= 0, f"{label}: 横はみ出し {d['over']}")
    need(not d["cut"], f"{label}: 切れている字 {d['cut']}")
    need(not d["short"], f"{label}: 1〜2 文字だけの行 {d['short']}")
    S.clean(page, label)


def quiet(page, label: str, *, errs: bool = True) -> None:
    """今の画面のまま（キャンペーンの物が 1 つも出ていない）"""
    t = body(page)
    words = ["お年玉", "クーポンスロット", "引き→", "¥25,000）", "以上のお買い物", T_SET, T_SET_BTN, "以上で"]
    found = [x for x in words if flat(x) in t]
    d = page.evaluate(LAYOUT)
    links = page.evaluate(LINKS)
    need(not found and d["n"] == 0, f"{label}: 何も出ていない {found} {d['n']}")
    need(not any(x["slot"] or x["promo"] or x["sku"] == "xtp3_full_buzz" for x in links), f"{label}: 購入リンクは今のまま")
    need(d["over"] <= 0, f"{label}: 横はみ出し {d['over']}")
    if errs:
        S.clean(page, label)


def on_top(page, L: str, end: float) -> None:
    nav = page.locator("header a", has_text="クーポンスロット")
    need(nav.count() == 1 and nav.get_attribute("href") == "/slot/", f"{L}: 下の帯に「クーポンスロット」→ /slot/")
    need(nav.count() == 1 and flat(nav.inner_text()) == "お年玉クーポンスロット", f"{L}: 下の帯の札「お年玉」")
    strip = page.locator("[data-mc-strip]")
    need(strip.count() == 1 and flat(strip.inner_text()) == flat(t_strip(end)), f"{L}: 帯の下の 1 行 {strip.count() and strip.inner_text()!r}")
    need(strip.count() == 1 and strip.get_attribute("href") == "/xtp3/#plans", f"{L}: 1 行 → /xtp3/#plans")


def on_xtp3(page, L: str, end: float, held: float | None) -> None:
    t = body(page)
    cards = page.locator("#plans .plan")
    need([flat(x) for x in page.locator("#plans .plan-name").all_inner_texts()] == ["無料版", "買い切り＋アドオン", "フル買切り", T_SET], f"{L}: プラン 4 つ")
    full, pack, base = (flat(cards.nth(i).inner_text()) for i in (2, 3, 1))
    need("¥30,000（一括）" in full and flat(f"{T_OTO} {t_end(end)} まで ¥5,000 引き → ¥25,000") in full, f"{L}: フルの値引き")
    need(flat(T_SUB) in full and flat(T_CODE) in full and flat(T_FULL_I) not in full, f"{L}: フルの下の 1 行・コードの道・(i) は閉じている")
    want = [T_SET, T_SUM, f"{T_OTO} {t_end(end)} まで ¥10,000 引き → ¥30,000", T_ONE, T_WHAT, T_SET_BTN]
    need(all(flat(x) in pack for x in want), f"{L}: セットの文 {[x for x in want if flat(x) not in pack]}")
    at = [pack.find(flat(x)) for x in want[1:3]]
    need(0 <= at[0] < at[1] and "定価" not in pack and "安い" not in pack and "お得" not in pack, f"{L}: セットは内訳の足し算が先（定価・安いと書かない）")
    need(page.locator("#plans s, #plans del").count() == 0, f"{L}: 取り消し線の値段を出さない")
    btn = page.locator(".final a", has_text="フル装備で買う")
    need(flat(btn.inner_text()) == flat(f"フル装備で買う ¥30,000（{t_day(end)} まで ¥25,000）"), f"{L}: 最後の CTA {btn.inner_text()!r}")
    slot_line(page, L, base, held, "xtp3_base")
    links = page.evaluate(LINKS)
    promo = {x["sku"]: x for x in links if x["promo"] == "1"}
    need("xtp3_full" in promo and promo["xtp3_full"]["src"] and not promo["xtp3_full"]["slot"], f"{L}: コードの道は promo=1（slot= なし・流入元あり）")
    need(any(x["sku"] == "xtp3_full_buzz" and x["text"] == T_SET_BTN for x in links), f"{L}: セットの購入リンク")
    for n, want_i in ((2, T_FULL_I), (3, T_SET_I)):
        b = cards.nth(n).locator(".mc-i")
        b.click()
        need(b.get_attribute("aria-expanded") == "true" and flat(want_i) in flat(cards.nth(n).inner_text()), f"{L}: (i) が開く {want_i[:12]}")
    check(page, L + " (i) を開いた")
    page.keyboard.press("Escape")
    need(page.locator(".mc-i[aria-expanded=true]").count() == 0, f"{L}: Esc で (i) が閉じる")
    need(t.count("XToolsPro3") > 0 and "比較" in t, f"{L}: ほかの節は残っている")


def slot_line(page, L: str, near: str, held: float | None, sku: str) -> None:
    links = page.evaluate(LINKS)
    mine = [x for x in links if x["sku"] == sku]
    if held:
        need(flat(t_held(held)) in near and flat(T_GET) not in near, f"{L}: 「¥2,000 引きが入ります」")
        need(all(x["slot"] == CODE for x in links if not x["promo"]), f"{L}: 購入リンクに slot=")
        need([x["promo"] for x in mine if x["text"] == "別のコードを使う"] == ["1"] and not any(x["slot"] for x in links if x["promo"]), f"{L}: 別のコードを使う＝promo=1（slot= なし）")
    else:
        need(flat(T_GET) in near and "引きが入ります" not in near, f"{L}: 「クーポンスロットで ¥2,000 引き」")
        need(not any(x["slot"] for x in links) and not any(x["promo"] for x in mine), f"{L}: slot= も promo=1 も無い")
        a = page.locator("a:visible", has_text="クーポンスロットで")
        need(a.count() == 1 and a.evaluate("(e) => new URL(e.href).pathname") == "/slot/", f"{L}: → /slot/（1 か所だけ）")


def on_spike(page, L: str, held: float | None) -> None:
    slot_line(page, L, flat(page.inner_text(".hero")), held, "spike_base")
    n = page.evaluate("document.querySelectorAll('[data-mc-show]:not([hidden])').length")
    need(n == 1, f"{L}: 出るのは主のボタンの下の 1 か所だけ {n}")


def part_width(kit: Kit, w: int) -> None:
    for camp in ("off", "out"):
        with server(camp) as url:
            for name, where in PAGES.items():
                page = kit.open(w, url, where)
                quiet(page, f"{w} {name} {camp}")
                page.context.close()
    with server("on") as url:
        end = page_end(url)
        until = held_until()
        for name, where in PAGES.items():
            L = f"{w} {name} on"
            page = kit.open(w, url, where, reduced_motion="reduce")
            page.route("**/api/slot?*", alive)
            check(page, L)
            {"top": lambda: on_top(page, L, end), "xtp3": lambda: on_xtp3(page, L, end, None), "spike": lambda: on_spike(page, L, None)}[name]()
            spot(kit, page, name, f"{w}_{name}_on")
            hold(page, until)
            page.reload(wait_until="domcontentloaded")
            kit.settle(page)
            L += "・クーポンあり"
            check(page, L)
            {"top": lambda: on_top(page, L, end), "xtp3": lambda: on_xtp3(page, L, end, until), "spike": lambda: on_spike(page, L, until)}[name]()
            spot(kit, page, name, f"{w}_{name}_held")
            page.context.close()
        for how, f in {"404": lambda r: r.fulfill(status=404, body=""), "形が違う": lambda r: r.fulfill(json=[]), "通信の失敗": lambda r: r.abort()}.items():
            for name, where in PAGES.items():
                page = kit.open(w, url, where, sw=f)
                quiet(page, f"{w} {name} 設定が読めない（{how}）", errs=False)
                need(not [e for e in page.errs if "Failed to load resource" not in e], f"{w} {name} 設定が読めない（{how}）: ほかのエラーなし {page.errs}")
                page.context.close()


def spot(kit: Kit, page, name: str, file: str) -> None:
    sel = {"top": "header", "xtp3": "#plans", "spike": ".hero"}[name]
    page.add_style_tag(content=".site-header{position:static!important}")
    page.locator(sel).first.screenshot(path=str(kit.out / f"{file}.png"))


def switch(url: str) -> dict:
    return json.loads(urllib.request.urlopen(url + "/assets/market-campaign.json", timeout=5).read())


def page_end(url: str) -> float:
    return datetime.fromisoformat(switch(url)["bulk"]["end"]).timestamp() * 1000


def events(page) -> list:
    return page.evaluate("(window.dataLayer || []).filter((a) => a[0] === 'event').map((a) => [a[1], a[2] || {}])")


TOP_OF = "(id) => Math.round(document.getElementById(id).getBoundingClientRect().top)"


def part_moves(kit: Kit) -> None:
    with server("on") as url:
        end = page_end(url)
        # /slot/ の「ツールを見る」→ トップの棚まで動く
        page = kit.open(390, url, "/slot/", wait=False)
        page.route("**/api/slot?*", alive)
        page.reload(wait_until="domcontentloaded")
        S.wait_view(page, "over")
        page.click("#buyTools")
        page.wait_for_selector("#products", timeout=60000)
        page.wait_for_timeout(1500)
        y = page.evaluate(TOP_OF, "products")
        need(page.url.endswith("/#products") and -5 <= y <= 40, f"「使えるツールを見る」→ 棚まで動く（top {y}）")
        S.clean(page, "使えるツールを見る")
        page.context.close()
        for w in (390, 1280):
            for h in ("products", "faq", "tools"):
                page = kit.open(w, url, "/#" + h)
                page.wait_for_timeout(700)
                y, last = page.evaluate(TOP_OF, h), page.evaluate("Math.round(scrollY + innerHeight - document.documentElement.scrollHeight) >= -1")
                need(-5 <= y <= 40 or (last and y > 0), f"{w} トップの #{h} へ直に来た（top {y}）")
                page.context.close()
        page = kit.open(390, url, "/")
        need(page.evaluate("scrollY") == 0, "# なしで開いたら一番上のまま")
        page.goto(url + "/#nashi", wait_until="domcontentloaded")
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need(page.evaluate("scrollY") == 0, "無い # では動かない")
        S.clean(page, "無い #")
        # 帯の 1 行 → プランの所
        page.click("[data-mc-strip]")
        page.wait_for_selector("#plans")
        kit.settle(page)
        y = page.evaluate(TOP_OF, "plans")
        need(page.url.endswith("/xtp3/#plans") and 0 <= y <= 200, f"1 行 → プランの所（top {y}）")
        # 計測
        page.locator("#plans a:visible", has_text=T_CODE).click()
        ev = events(page)
        need(["promo_link_click", {"campaign": "market", "sku": "xtp3_full"}] in ev, f"GA4: promo_link_click {[e for e in ev if 'promo' in e[0]]}")
        need(any(e[0] == "begin_checkout" and e[1]["sku"] == "xtp3_full" for e in ev), "GA4: begin_checkout は今のまま")
        page.locator("#plans a:visible", has_text=T_SET_BTN).click()
        ev = events(page)
        need(ev[-1][0] == "begin_checkout" and ev[-1][1]["sku"] == "xtp3_full_buzz" and sum(e[0] == "promo_link_click" for e in ev) == 1, "GA4: ふつうの購入ボタンでは promo_link_click を送らない")
        # キーボードで (i)
        page.locator("#plans .mc-i").first.focus()
        page.keyboard.press("Enter")
        need(page.locator(".mc-i[aria-expanded=true]").count() == 1, "キーボードで (i) が開く")
        page.keyboard.press("Escape")
        need(page.evaluate("document.activeElement.matches('.mc-i') && document.activeElement.getAttribute('aria-expanded') === 'false'"), "Esc で閉じて、同じ (i) にいる")
        page.context.close()

        # 段だけ／スロットだけ／始まる前／end が無い
        base = switch(url)

        def sw(**ch):
            j = json.loads(json.dumps(base))
            for k, v in ch.items():
                j[k].update(v)
            return lambda r: r.fulfill(json=j)
        tomorrow = (datetime.now(JST) + timedelta(days=1)).isoformat(timespec="seconds")
        for label, ch, bulk, slot in (
            ("段だけ", {"slot": {"on": False}}, True, False),
            ("スロットだけ", {"bulk": {"on": False}}, False, True),
            ("始まる前", {"bulk": {"start": tomorrow}, "slot": {"start": tomorrow}}, False, False),
            ("日付がおかしい", {"bulk": {"end": "x"}, "slot": {"start": "x"}}, False, False),
            ("段の end が無い", {"bulk": {"end": None}}, False, True),
        ):
            for name, where in PAGES.items():
                page = kit.open(1280, url, where, sw=sw(**ch))
                t = body(page)
                got = ("¥5,000引き" in t, "クーポンスロット" in t)
                need(got == (bulk and name != "spike", slot), f"{label}: {name} {got}")
                need(("お年玉" in t) == (bulk and name != "spike"), f"{label}: {name} お年玉は段の期間だけ")
                if name == "xtp3":
                    need((flat(T_SET) in t) == bulk, f"{label}: セットのカード")
                page.context.close()
        # スロットを切っても、配ったコードは期限まで効く（3-4）
        page = kit.open(1280, url, "/spike/", sw=sw(slot={"on": False}))
        page.route("**/api/slot?*", alive)
        hold(page, held_until())
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need("¥2,000引きが入ります" in body(page) and all(x["slot"] for x in page.evaluate(LINKS) if not x["promo"]), "スロットを切っても、持っている人には出る")
        # 使ったあと（サーバーが「持っていない」と答える）
        page.unroute("**/api/slot?*")
        page.reload(wait_until="domcontentloaded")
        kit.settle(page)
        need("引きが入ります" not in body(page) and not any(x["slot"] for x in page.evaluate(LINKS)), "使ったあと: 行も slot= も消える")
        page.context.close()

        # 開いている間に始まる（12/31 の夜から開いたまま）
        with server("pre") as pre:
            st = datetime.fromisoformat(switch(pre)["slot"]["start"]).timestamp()
            for name in ("top", "spike"):
                page = kit.page(1280, pre, video="")
                for c in CDN:
                    page.route(c + "**", cdn)
                page.clock.install(time=st - 60)
                page.goto(pre + PAGES[name], wait_until="domcontentloaded")
                if name == "top":
                    page.wait_for_selector("#tools li", timeout=60000)
                page.evaluate("window.MarketCoupon.ready")
                page.wait_for_timeout(300)
                need("クーポンスロット" not in body(page) and "お年玉" not in body(page), f"始まる前: {name} は今のまま")
                page.clock.run_for(70000)
                page.wait_for_timeout(200)
                need("クーポンスロット" in body(page), f"開いている間に始まった: {name} に出る")
                S.clean(page, f"開いている間に始まった {name}")
                page.context.close()

        # 開いている間に期間が終わる
        for name in ("top", "xtp3"):
            page = kit.page(1280, url, video="")
            for c in CDN:
                page.route(c + "**", cdn)
            page.clock.install(time=datetime.fromtimestamp(end / 1000 - 60, JST))
            page.goto(url + PAGES[name], wait_until="domcontentloaded")
            if name == "top":
                page.wait_for_selector("#tools li", timeout=60000)
            page.wait_for_function("document.body.innerText.replace(/\\s+/g, '').includes('¥5,000引き')")
            page.clock.run_for(70000)
            page.wait_for_timeout(200)
            t = body(page)
            need("¥5,000引き" not in t and "お年玉" not in t and flat(T_SET) not in t and "クーポンスロット" in t, f"開いている間に終わった: {name} の段とセットが消える（スロットは残る）")
            S.clean(page, f"開いている間に終わった {name}")
            page.context.close()


def part_shift(kit: Kit) -> None:
    def late(ms: int) -> str:
        return f"""(() => {{ const f = window.fetch; window.fetch = (u, o) => String(u).includes('market-campaign') ? new Promise((r) => setTimeout(r, {ms})).then(() => f(u, o)) : f(u, o); }})();"""
    with server("on") as on, server("off") as off:
        for w in (390, 1280):
            for where in ("/spike/", "/xtp3/", "/xtp3/#plans", "/xtp3/#ai-link", "/"):
                got, tops = {}, {}   # # つきは、着いた所が off と同じか。# なしは layout-shift を数える
                for name, url in (("off", off), ("on", on)):
                    page = kit.open(w, url, where, init=late(400), reduced_motion="reduce")
                    page.wait_for_timeout(400)
                    got[name] = round(sum(page.evaluate("window.__cls")), 4)
                    if "#" in where:
                        page.wait_for_timeout(1500)   # なめらかに動き終わるまで
                        tops[name] = page.evaluate(TOP_OF, where.split("#")[1])
                    if name == "on":
                        need("¥2,000引き" in body(page) or where == "/", f"{w} {where}: 0.4 秒遅れても出る")
                        need(page.evaluate("!document.documentElement.classList.contains('mc-wait')"), f"{w} {where}: 待つ印が外れている")
                    page.context.close()
                if "#" in where:
                    need(abs(tops["on"] - tops["off"]) <= 1, f"{w} {where}: 着く所が off と同じ {tops}")
                    continue
                need(got["on"] <= got["off"] + 0.001, f"{w} {where}: 設定が 0.4 秒遅れても画面がずれない（on {got['on']}・off {got['off']}）")
            # とても遅いとき: 見えている所には後から足さない（下にある物は足す）
            for where, shown in (("/spike/", False), ("/xtp3/", True), ("/", False)):
                page = kit.open(w, on, where, wait=False, init=late(8000 if where == "/" else 2500), reduced_motion="reduce")
                if where == "/":
                    page.wait_for_selector("#tools li", timeout=60000)
                page.wait_for_timeout(1300)
                early = "引き" in body(page) and flat(T_GET) in body(page)
                need(not early and page.evaluate("getComputedStyle(document.querySelector('.hero, #tools')).visibility") == "visible", f"{w} {where}: 1 秒で待つのをやめて見せる")
                page.evaluate("window.MarketCoupon.ready")
                kit.settle(page)
                cls = round(sum(page.evaluate("window.__cls")), 4)
                has = "¥2,000引き" in body(page) if where != "/" else "以上で¥5,000引き" in body(page)
                need(has == shown and cls <= 0.001, f"{w} {where}: 2.5 秒遅れ → 出る={has}・ずれ {cls}")
                page.context.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--part", choices=PARTS, help="1 つだけ回す。付けなければ全部")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        kit = Kit(p, out)
        for part in [a.part] if a.part else PARTS:
            if part.isdigit():
                part_width(kit, int(part))
            elif part[:2] == "ny":
                part_ny(kit, int(part[2:]))
            else:
                globals()["part_" + part](kit)
        kit.browser.close()
    print(f"\n{'NG ' + str(len(S.bad)) + ' 件' if S.bad else 'すべて OK'}")
    return 1 if S.bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

# Version History
# - ver1.4 (2026-12-27): 1/1 の「確変中」は金の札（大きさ・はみ出し・帯の高さ・確変でない日は出さない）
# - ver1.3 (2026-12-27): 1/1 のトップの下の帯は、札「確変中」＋「クーポンスロット」だけ（ゆうさん）
# - ver1.2 (2026-12-26): 抽選に（「（1等）」・トップの「当たる確率アップ」・確率アップを止めていたら出さない）・/slot/ の新しい部品の名前
# - ver1.1 (2026-12-25): 1/1 の先着（ny360／ny390／ny1280: 決済の表と画面の額が同じか・トップの「確変中」）・開いている間に始まる
# - ver1.0 (2026-12-24): 新規（トップ・/xtp3/・/spike/ のクーポンの表示）
