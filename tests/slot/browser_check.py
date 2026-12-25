"""スロットのページ（/slot/）と assets/js/coupon.js を、実際の Chrome で開いて確かめる（偽の Redis と Stripe だけ）。

使い方:
    uv run --no-project --with playwright python tests/slot/browser_check.py --out <フォルダ>
    … --part 390        1 つだけ回す（同時に走らせると速い）。付けなければ全部
部品:
    360／390／1280  開く → 動画（2 秒の物に差し替え）→ 回す → 札 → 読み直しても札・今日は回した → 次の日は持っていても回せる → 使ったあと → 期限切れ
    ny360／ny390／ny1280  1/1（先着の日）: 回す前の表 → 1等の札 → 順番が変わった → 2等 → 同じ回線 → 3等 → 先着の終わり → 1/2
    clock           時計で変わる物: 始まる前から開いたまま → 0 時に始まる・1/1 の 20 秒ごとの読み直し・1/1 から 1/2 へ
    video           仮の 30 秒をそのまま最後まで（先送りできない・別タブで止まる・音のボタン・あと◯秒）
    novideo         動画が読めない → 30 秒待てば回せる（長さは API の videoSec）
    trouble         お休み中・期間の外・つながらない・発行の失敗・回線の上限・早すぎる
    keys            キーボードだけ＋prefers-reduced-motion・読み上げの文
    coupon          購入ボタンに slot= が付く・期限切れ／使用済み／off では付かない（/xtp3/・/spike/。表示の方は tests/coupon/browser_check.py）
サーバーは tests/slot/dev_server.js（空いているポート）。外への通信は全部止める。ブラウザは PC の Chrome（playwright install はしない）。
"""
from __future__ import annotations

import argparse
import json
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PARTS = ["360", "390", "1280", "ny360", "ny390", "ny1280", "clock", "video", "novideo", "trouble", "keys", "coupon"]
JST = timezone(timedelta(hours=9))
DAY = 86400000
CODE = re.compile(r"^SLOT-[A-HJ-NP-Z2-9]{8}$")
BUY = 'a[href*="/api/buy/"]'

T_LEAD = "かならず ¥2,000 引き"
T_PLAY = "紹介動画を見る（30 秒）"
T_SUB = "最後まで見ると、スロットを 1 回まわせます"
T_USE = "¥10,000 以上のお買い物で使えます。このブラウザで購入ボタンを押すと、自動で入ります"
T_HOLD = "クーポンをお持ちです"
T_AGAIN = "このクーポンを使うか、期限が切れると、また回せます"
T_DAILY = "今日の分を回すと、期限が延びます（回した日の 3 日後の 23:59 まで）"
T_DAILY_BTN = "今日の分を回す（動画 30 秒）"
T_BULK = "フル買切り・セットは、お年玉値引きの方が入ります"
T_USE_FULL = "XToolsPro3 フル買切り（¥30,000 → ¥10,000）に使えます。このブラウザで「フル装備で買う」を押すと、自動で入ります"
T_USE_FULL2 = T_USE_FULL.replace("→ ¥10,000", "→ ¥20,000")
T_GIVEN = "1/1 に、先に回した順でお渡ししたクーポンです"
T_HELDNOW = "いま回すと届く額が変わりました。よければ、もう一度押してください"
T_NY = "確変中 1/1 だけ・先に回した順"
T_NY_FOOT = "そのあとは、全員 ¥2,000 引き（はずれなし）。くじ引きではありません"
T_NY_OVER = "1/1 の先着 30 名は終了しました"
T_NOW = {1: "いま回すと 1等 ¥20,000 引き（XToolsPro3 フル買切り ¥30,000 → ¥10,000）", 2: "いま回すと 2等 ¥10,000 引き（XToolsPro3 フル買切り ¥30,000 → ¥20,000）",
         3: "いま回すと 3等 ¥5,000 引き（¥10,000 以上のお買い物に）"}
T_IPHELD = "この回線では、先着のクーポンをお渡し済みです。いま回すと ¥2,000 引きです"
T_ORDER = "順番が決まるのは、スロットを回したときです"
T_MOVED = "順番が進みました。いま回すと 2等 ¥10,000 引きです。よければ、もう一度押してください"
T_ENDED = "先着 30 名は終了しました。いま回すと ¥2,000 引きです。よければ、もう一度押してください"
BANNED = ("当たる", "抽選", "確率", "運だめし")   # 使わない言葉（先に回した順で、くじではない）
T_CLOSED = "クーポンスロットは、いまお休み中です"
T_NET = "うまくつながりませんでした。少し待って、もう一度お試しください"
T_FAIL = "クーポンを作れませんでした。回数は減っていません。もう一度お試しください"
T_EARLY = "動画を最後まで見ると回せます"
T_IP = "今日は、この回線からの回数が上限になりました。明日また回せます"
T_NOVIDEO = "動画を読み込めませんでした。30 秒たつと回せます"
RULES = [
    "回せるのは 1 日 1 回です（0 時に戻ります）",
    "はずれなしで、全員に ¥2,000 引きのクーポンが届きます",
    "クーポンは、¥10,000 以上のお買い物 1 回に使えます",
    "期限は、回した日の 3 日後の 23:59 です。次の日に回すと、新しいクーポン（新しい期限）が届きます",
    "お持ちのクーポンの方が大きいときは、使うか期限が切れるまで回せません",
    "ほかの値引き・クーポンコードとは一緒に使えません。大きい方が自動で入ります",
]
RULES_NY = [
    "1/1 は、先に回した順に、1等 ¥20,000 引き（3 名）・2等 ¥10,000 引き（次の 5 名）・3等 ¥5,000 引き（次の 22 名）です。くじ引きではありません",
    "順番は、スロットを回したときに決まります（動画を見始めたときではありません）",
    "1等・2等は XToolsPro3 フル買切り（¥30,000）だけに使えます。3等は ¥10,000 以上のお買い物に使えます",
    "1等〜3等は、1 つの回線につき 1 枚です",
    "31 人目からと 1/2 以降は、全員 ¥2,000 引きです",
    RULES[0], *RULES[2:],
]
T_INFO = "別の端末や、アプリの中の購入画面では、決済画面の「プロモーションコード」にこのコードを入れてください"
T_INFO_FULL = "別の端末では XToolsPro3 のページの「クーポンコードをお持ちの方」から、アプリの中ではフル買切りの購入から進み、決済画面の「プロモーションコード」にこのコードを入れてください"

bad: list[str] = []


def need(ok: bool, what: str) -> None:
    print(("OK  " if ok else "NG  ") + what, flush=True)
    if not ok:
        bad.append(what)


@contextmanager
def server(camp: str = "on"):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen(["node", str(ROOT / "tests/slot/dev_server.js"), str(port), "rand", "0", "", camp],
                         cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(url + "/assets/market-campaign.json", timeout=1).read()
                break
            except OSError:
                time.sleep(0.1)
        yield url
    finally:
        p.kill()
        p.wait()


def dev(url: str, path: str) -> dict:
    return json.loads(urllib.request.urlopen(url + "/__dev/" + path, timeout=5).read())


# 横はみ出し・切れている字・最後の行が 1〜2 文字だけの所
LAYOUT = """() => {
  const main = document.querySelector('main');
  const shown = (e) => { const b = e.getBoundingClientRect(); return b.width > 1 && b.height > 1 && getComputedStyle(e).visibility !== 'hidden'; };
  const blocks = [...main.querySelectorAll('h1,p,li,button,a,b')].filter((e) => shown(e) && !e.closest('.sr,#reels,.stamp'));
  const short = [], cut = [];
  for (const e of blocks) {
    if (!e.matches(".ibtn") && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') cut.push(e.innerText.slice(0, 30));
    const lines = new Map(), w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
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
  return { over: document.documentElement.scrollWidth - document.documentElement.clientWidth, short, cut };
}"""


def flat(s: str) -> str:
    """折り返しと空白のゆれを消して比べる"""
    return re.sub(r"\s+", "", s)


class Kit:
    def __init__(self, p, out: Path):
        self.out = out
        self.browser = p.chromium.launch(headless=True, channel="chrome", args=["--mute-audio"])
        self.short = None

    def short_video(self) -> bytes:
        """仮の 30 秒の頭 2 秒（待ち時間を縮めるため。サーバー側の 30 秒は /__dev/skip で進める）"""
        if self.short is None:
            f = Path(tempfile.mkdtemp()) / "short.mp4"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ROOT / "assets/video/slot-intro.mp4"), "-t", "2",
                            "-c", "copy", "-movflags", "+faststart", str(f)], check=True)
            self.short = f.read_bytes()
            f.unlink()
            f.parent.rmdir()
        return self.short

    def page(self, w: int, url: str, video: str = "short", **kw):
        ctx = self.browser.new_context(viewport={"width": w, "height": 860}, locale="ja-JP", timezone_id="Asia/Tokyo", **kw)
        ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=url)
        page = ctx.new_page()
        page.errs = []
        page.outside = []
        page.allow = ()
        def on_console(m):
            if m.type == "error" and not any(x in m.text for x in page.allow):
                page.errs.append(m.text)
        page.on("pageerror", lambda e: page.errs.append(str(e)))
        page.on("console", on_console)

        def gate(route):
            u = route.request.url
            if u.startswith(url) or u.startswith(("data:", "blob:")):
                route.fallback()
                return
            page.outside.append(u)
            # 外の書体・計測は空の返事で止める（ネットに出ない・コンソールにも出さない）
            route.fulfill(status=200, body="", content_type="text/javascript" if route.request.resource_type == "script" else "text/css" if route.request.resource_type == "stylesheet" else "text/plain")
        page.route("**/*", gate)
        if video == "short":
            body = self.short_video()
            page.route("**/slot-intro.mp4*", lambda r: r.fulfill(status=200, body=body, content_type="video/mp4"))

            def sooner(route):
                """画面が待つ秒（start の waitMs・27 秒）も短く。サーバーの時計は watch() で進める"""
                if route.request.method != "POST" or json.loads(route.request.post_data)["action"] != "start":
                    route.fallback()
                    return
                r = route.fetch()
                j = r.json()
                if j.get("ok"):
                    j["waitMs"] = 1500
                route.fulfill(status=r.status, json=j)
            page.route("**/api/slot", sooner)
        elif video == "none":
            page.route("**/slot-intro.mp4*", lambda r: r.fulfill(status=404, body=""))
        return page

    def shot(self, page, name: str) -> None:
        page.mouse.move(0, 0)
        page.wait_for_timeout(250)
        page.screenshot(path=str(self.out / f"{name}.png"), full_page=False)


def wait_view(page, *names: str, timeout: int = 15000) -> str:
    sel = ",".join(f'#slot[data-view="{n}"]' for n in names)
    page.wait_for_selector(sel, timeout=timeout)
    return page.get_attribute("#slot", "data-view")


def text(page) -> str:
    return flat(page.inner_text("main"))


def layout(page, label: str) -> None:
    d = page.evaluate(LAYOUT)
    need(d["over"] <= 0, f"{label}: 横はみ出し {d['over']}")
    need(not d["cut"], f"{label}: 切れている字 {d['cut']}")
    need(not d["short"], f"{label}: 1〜2 文字だけの行 {d['short']}")


def clean(page, label: str) -> None:
    need(not page.errs, f"{label}: コンソールエラー {page.errs}")


def md(ms: float) -> str:
    d = datetime.fromtimestamp(ms / 1000, JST)
    return f"{d.month}/{d.day}"


def events(page) -> list[str]:
    return page.evaluate("(window.dataLayer || []).filter((a) => a[0] === 'event').map((a) => a[1])")


def watch(page, url: str) -> None:
    """locked → ready（短い動画。見始めたあと API の時計を 30 秒進める）"""
    with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST"):
        page.click("#go")
    dev(url, "skip?ms=30000")


def flow(kit: Kit, w: int) -> None:
    with server("on") as url:
        page = kit.page(w, url)
        page.goto(url + "/slot/", wait_until="networkidle")
        L = str(w)
        need(wait_view(page, "locked") == "locked", f"{L}: 最初は「動画を見る」")
        need(page.get_attribute('meta[name="robots"]', "content").startswith("noindex"), f"{L}: noindex")
        need(flat(page.inner_text("h1")) == "お年玉クーポンスロット", f"{L}: 題（段の期間は「お年玉」の札つき）")
        t = text(page)
        need("はずれなし" in t and flat(T_LEAD) in t, f"{L}: 頭の 1 行")
        need([flat(x) for x in page.locator("#slotSteps li").all_inner_texts()] == ["動画を見る", "回す", "クーポンが届く"], f"{L}: 3 つの段")
        need(flat(page.inner_text("#go")) == flat(T_PLAY) and flat(T_SUB) in t, f"{L}: 回す前のボタンと、その下")
        need(not page.query_selector("#slot[data-view=locked] video[controls]"), f"{L}: 動画に標準の操作（先送り）が無い")
        need(page.get_attribute("video", "preload") == "metadata" and page.evaluate("document.querySelector('video').paused"), f"{L}: preload=metadata・押すまで再生しない")
        need(not [x for x in ("カート", "試作", *BANNED) if x in t], f"{L}: 使わない言葉が無い")
        need(not [x for x in ("確変中", "いま回すと", "1等", "先着", flat(T_ORDER)) if x in t], f"{L}: ふだんは先着の物が 1 つも出ない")
        need(page.locator(".mk-back").count() == 1 and page.locator("[data-mkf]").count() == 1, f"{L}: 共通の帯とフッター")
        layout(page, f"{L} 回す前")
        kit.shot(page, f"{w}_1_before")
        page.click("#ruleBtn")
        need([flat(x) for x in page.locator("#slotRule li").all_inner_texts()] == [flat(x) for x in RULES], f"{L}: 決まり（(i) の中）")
        layout(page, f"{L} 決まり")
        kit.shot(page, f"{w}_1_rule")
        page.click("#ruleBtn")

        watch(page, url)
        need(bool(re.fullmatch(r"あと\d+秒で回せます", flat(page.inner_text("#go")))) or page.get_attribute("#slot", "data-view") == "ready", f"{L}: 再生中のボタン")
        wait_view(page, "ready")
        need(flat(page.inner_text("#go")) == "スロットを回す", f"{L}: 見終わったボタン")
        layout(page, f"{L} 回せる")
        kit.shot(page, f"{w}_2_ready")
        with page.expect_request(lambda r: "/api/slot" in r.url and r.method == "POST") as q:
            page.click("#go")
        wait_view(page, "spinning")
        need(json.loads(q.value.post_data).get("expect") == 2000, f"{L}: 見せていた額を送る {q.value.post_data}")
        need(flat(page.inner_text("#go")) == "回転中…", f"{L}: 回転中…")
        page.wait_for_selector("#stamp.on")
        need(page.evaluate("[...document.querySelectorAll('#reels .reel')].length") == 3 and "¥2,000" in page.inner_text("#stamp"), f"{L}: はんこ ¥2,000 引き")
        kit.shot(page, f"{w}_3_win")
        wait_view(page, "done")
        code = page.inner_text("#code")
        need(bool(CODE.match(code)), f"{L}: コードの形")
        saved = page.evaluate("window.MarketCoupon.get()")
        need(bool(saved) and (saved["code"], saved["amountOff"], saved["tier"], saved["only"]) == (code, 2000, 0, None), f"{L}: ブラウザが覚えた {saved}")
        t = text(page)
        until = md(saved["expiresAt"]) + " 23:59 まで"
        need(flat("クーポン ¥2,000 引き") in t and flat(T_USE + "。" + T_BULK) in t and flat(until) in t and flat("コード: " + code) in t, f"{L}: 札の文（{until}）")
        need(md(saved["expiresAt"]) == md(dev(url, "skip?ms=0")["now"] + 3 * DAY), f"{L}: 期限は 3 日後")
        layout(page, f"{L} 札")
        kit.shot(page, f"{w}_4_ticket")
        page.click("#copy")
        page.wait_for_timeout(150)
        need(page.evaluate("navigator.clipboard.readText()") == code, f"{L}: コピー")
        page.click("#codeBtn")
        need(flat(T_INFO) in text(page), f"{L}: 札の (i)")
        layout(page, f"{L} 札の (i)")
        kit.shot(page, f"{w}_4_ticket_info")
        tops = page.evaluate("['#code', '#copy', '#codeBtn'].map((s) => { const b = document.querySelector(s).getBoundingClientRect(); return Math.round(b.top + b.height / 2); })")
        need(max(tops) - min(tops) <= 3, f"{L}: コード・コピー・(i) が 1 行に並ぶ {tops}")
        need(page.get_attribute("#toShop", "href") == "../#products" and page.inner_text("#toShop") == "ツールを見る", f"{L}: ツールを見る")
        ev = events(page)
        need([e for e in ev if e.startswith("slot_")] == ["slot_open", "slot_video_start", "slot_video_end", "slot_spin"], f"{L}: GA4 のイベント {ev}")

        page.reload(wait_until="networkidle")
        wait_view(page, "held")
        t = text(page)
        nxt = md(dev(url, "skip?ms=0")["now"] + DAY)
        need(flat(T_HOLD) in t and code in t and flat(f"次に回せるのは {nxt} の 0 時からです") in t and flat(T_AGAIN) not in t, f"{L}: 読み直しても札がある・今日は回した")
        need(not page.is_visible("#go") and not page.is_visible("#daily"), f"{L}: 回すボタンが無い")
        layout(page, f"{L} お持ち（今日は回した）")
        kit.shot(page, f"{w}_5_held_done")

        # 次の日: 持っていても回せる。押したその場で動画が始まる。前のコードは死なない
        old = page.evaluate("window.MarketCoupon.get()")
        dev(url, f"skip?ms={DAY}")
        page.reload(wait_until="networkidle")
        wait_view(page, "held")
        t = text(page)
        need(code in t and flat(T_DAILY) in t and flat(page.inner_text("#daily")) == flat(T_DAILY_BTN) and "次に回せるのは" not in t, f"{L}: 持っていて、今日まだ回せる")
        layout(page, f"{L} お持ち（今日まだ回せる）")
        kit.shot(page, f"{w}_5_held_daily")
        with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST"):
            page.click("#daily")
        need(page.get_attribute("#slot", "data-view") == "watching" and not page.evaluate("document.querySelector('video').paused"), f"{L}: 押したその場で動画が始まる")
        need(page.evaluate("document.activeElement.id") == "go", f"{L}: 今いる所が「あと◯秒」のボタンへ移る")
        dev(url, "skip?ms=30000")
        wait_view(page, "ready")
        page.click("#go")
        wait_view(page, "done")
        new = page.evaluate("window.MarketCoupon.get()")
        need(new["code"] != code and page.inner_text("#code") == new["code"] and new["expiresAt"] - old["expiresAt"] == DAY, f"{L}: 新しい 1 枚が届いて、期限が 1 日延びる")
        need(dev(url, "use?code=" + code)["ok"], f"{L}: 前のコードも、まだ使える（無効にしない）")
        code = new["code"]

        need(dev(url, "use?code=" + code)["ok"], f"{L}: （決済で使ったことにする）")
        page.reload(wait_until="networkidle")
        wait_view(page, "next")
        nxt = md(dev(url, "skip?ms=0")["now"] + DAY)
        need(flat(f"次に回せるのは {nxt} の 0 時からです") in text(page), f"{L}: 使ったあと（{nxt}）")
        need(page.evaluate("window.MarketCoupon.get()") is None, f"{L}: 使ったコードは忘れる")
        layout(page, f"{L} 使ったあと")
        kit.shot(page, f"{w}_6_used")

        dev(url, f"skip?ms={DAY}")
        page.reload(wait_until="networkidle")
        need(wait_view(page, "locked", "next") == "locked" and "期限が切れました" not in text(page), f"{L}: 次の日はまた回せる")
        watch(page, url)
        wait_view(page, "ready")
        page.click("#go")
        wait_view(page, "done")
        exp = page.evaluate("window.MarketCoupon.get()")["expiresAt"]
        dev(url, f"skip?ms={4 * DAY}")
        page.reload(wait_until="networkidle")
        wait_view(page, "locked")
        need(flat(f"前のクーポン（¥2,000 引き）は、{md(exp)} で期限が切れました") in text(page), f"{L}: 期限切れの文")
        need(flat(page.inner_text("#go")) == flat(T_PLAY), f"{L}: 期限切れのあと、また見られる")
        need(page.evaluate("window.MarketCoupon.get()") is None, f"{L}: 期限切れのコードは忘れる")
        layout(page, f"{L} 期限切れ")
        kit.shot(page, f"{w}_7_expired")
        need(not [u for u in page.outside if "google" in u and "fonts" not in u], f"{L}: 計測の読み込み 0 {page.outside}")
        clean(page, L)
        page.goto(url + "/slot/", wait_until="networkidle")
        page.evaluate("document.querySelector('footer').scrollIntoView()")
        kit.shot(page, f"{w}_8_footer")
        page.context.close()


SETHIDDEN = """(h) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => h });
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => h ? 'hidden' : 'visible' });
  document.dispatchEvent(new Event('visibilitychange')); }"""


def part_video(kit: Kit) -> None:
    with server("on") as url:
        page = kit.page(390, url, video="real")
        page.goto(url + "/slot/", wait_until="networkidle")
        wait_view(page, "locked")
        need(round(page.evaluate("document.querySelector('video').duration")) == 30, "動画: 30 秒・読み込めている")
        t0 = time.time()
        page.click("#go")
        wait_view(page, "watching")
        page.wait_for_function("document.querySelector('video').currentTime > 1")
        need(not page.evaluate("document.querySelector('video').muted"), "動画: 音あり")
        m = re.fullmatch(r"あと(\d+)秒で回せます", flat(page.inner_text("#go")))
        need(bool(m) and 26 <= int(m.group(1)) <= 30, f"動画: {page.inner_text('#go')}")
        kit.shot(page, "390_video_playing")
        page.evaluate("document.querySelector('#go').click()")  # 押しても何も起きない（page.click は aria-disabled が消えるまで待ってしまう）
        need(page.get_attribute("#slot", "data-view") == "watching" and page.get_attribute("#go", "aria-disabled") == "true", "動画: 再生中のボタンは押せない")
        page.click("#snd")
        need(page.evaluate("document.querySelector('video').muted") and page.inner_text("#snd") == "音：オフ", "動画: 音のボタンで消える")
        page.click("#snd")
        need(not page.evaluate("document.querySelector('video').muted"), "動画: もう一度で戻る")
        need(page.evaluate("document.querySelector('video').seekable.end(0)") > 29, "動画: （サーバーは途中からも返せる＝先送りを止めているのはページ）")
        page.evaluate("(() => { const v = document.querySelector('video'); v.currentTime = 28; v.playbackRate = 8; })()")
        page.wait_for_timeout(700)
        c, r = page.evaluate("[document.querySelector('video').currentTime, document.querySelector('video').playbackRate]")
        need(c < 8 and r == 1, f"動画: 先送り・早回しができない（{c:.1f} 秒・{r} 倍）")
        page.evaluate(SETHIDDEN, True)
        page.wait_for_timeout(200)
        a = page.evaluate("document.querySelector('video').currentTime")
        page.wait_for_timeout(1500)
        b = page.evaluate("document.querySelector('video').currentTime")
        need(abs(a - b) < 0.05 and page.evaluate("document.querySelector('video').paused"), "動画: 別タブにしたら止まる")
        page.evaluate(SETHIDDEN, False)
        page.wait_for_timeout(1000)
        need(page.evaluate("document.querySelector('video').currentTime") > b, "動画: 戻ったら続きから")
        page.evaluate("document.querySelector('video').pause()")
        page.wait_for_timeout(200)
        need(page.is_visible("#vplay"), "動画: 外から止められたら、再生のボタンが出る")
        page.click("#vplay")
        wait_view(page, "ready", timeout=40000)
        need(time.time() - t0 >= 30, f"動画: 30 秒より前には回せない（{time.time() - t0:.1f} 秒）")
        page.reload(wait_until="networkidle")
        need(wait_view(page, "ready", "locked") == "ready", "動画: 見終わったあとに読み直しても、見直さずに回せる")
        page.click("#go")
        wait_view(page, "done")
        need(True, "動画: 札まで（API の時計は進めていない）")
        clean(page, "動画")
        page.context.close()


def part_novideo(kit: Kit) -> None:
    with server("on") as url:
        page = kit.page(360, url, video="none")
        page.allow = ("404",)
        page.goto(url + "/slot/", wait_until="networkidle")
        wait_view(page, "locked")
        t0 = time.time()
        page.click("#go")
        page.wait_for_function("document.querySelector('#msg').innerText.includes('読み込めませんでした')")
        need(flat(T_NOVIDEO) in text(page), "動画なし: 文")
        need(bool(re.fullmatch(r"あと\d+秒で回せます", flat(page.inner_text("#go")))), "動画なし: あと◯秒")
        layout(page, "動画なし")
        kit.shot(page, "360_novideo")
        wait_view(page, "ready", timeout=40000)
        need(29 <= time.time() - t0 <= 33, f"動画なし: 30 秒で回せる（{time.time() - t0:.1f} 秒）")
        need(flat("読み込めませんでした") not in text(page), "動画なし: 回せるようになったら文が消える")
        page.click("#go")
        wait_view(page, "done")
        need(bool(CODE.match(page.inner_text("#code"))), "動画なし: 札まで")
        clean(page, "動画なし")
        page.context.close()


def part_trouble(kit: Kit) -> None:
    for camp, w in (("off", 360), ("off", 390), ("off", 1280), ("out", 390)):
        with server(camp) as url:
            page = kit.page(w, url)
            page.goto(url + "/slot/", wait_until="networkidle")
            wait_view(page, "closed")
            t = text(page)
            need(flat(T_CLOSED) in t and flat(T_LEAD) not in t and not page.is_visible("#go"), f"お休み中（{camp}・{w}）: 文だけ・回せない・値引きをうたわない")
            layout(page, f"お休み中 {camp} {w}")
            if camp == "off":
                kit.shot(page, f"{w}_closed")
            held = {"rank": 1, "code": "SLOT-ABCD2345", "expiresAt": int(time.time() * 1000) + 2 * DAY}

            def with_ticket(route):
                j = route.fetch().json()
                j["best"] = held  # noqa: B023
                route.fulfill(json=j)
            page.route("**/api/slot?*", with_ticket)
            page.reload(wait_until="networkidle")
            wait_view(page, "closed")
            t = text(page)
            auto = flat("自動で入ります") in t
            need(flat(T_CLOSED) in t and held["code"] in t and auto == (camp == "out"), f"お休み中（{camp}・{w}）: 配ったコードは見える・自動の文は効くときだけ")
            layout(page, f"お休み中＋札 {camp} {w}")
            if camp == "off":
                kit.shot(page, f"{w}_closed_held")
            clean(page, f"お休み中 {camp} {w}")
            page.context.close()

    with server("on") as url:
        page = kit.page(360, url)
        page.allow = ("ERR_FAILED", "503", "429", "409", "500")
        mode = {"GET": None, "start": None, "spin": None}

        def api(route):
            q = route.request
            k = "GET" if q.method == "GET" else json.loads(q.post_data)["action"]
            m = mode[k]
            if m is None:
                route.fallback()
            elif m == "down":
                route.abort()
            else:
                route.fulfill(status=m[0], json=m[1])
        page.route("**/api/slot*", api)

        mode["GET"] = "down"
        page.goto(url + "/slot/", wait_until="networkidle")
        wait_view(page, "locked")
        need(flat(T_NET) in text(page), "つながらない（開いたとき）")
        layout(page, "つながらない")
        kit.shot(page, "360_offline")
        mode["GET"] = None
        mode["start"] = "down"
        page.click("#go")
        page.wait_for_timeout(500)
        need(page.get_attribute("#slot", "data-view") == "locked" and flat(T_NET) in text(page) and page.evaluate("document.querySelector('video').paused"), "つながらない（見始め）: 動画を止めて知らせる")
        mode["start"] = (500, {"ok": False, "error": "server_error"})
        page.click("#go")
        page.wait_for_timeout(500)
        need(flat(T_NET) in text(page), "サーバーの不調も同じ文")
        mode["start"] = (429, {"ok": False, "error": "ip_limit"})
        page.click("#go")
        wait_view(page, "ip")
        need(flat(T_IP) in text(page) and not page.is_visible("#slotSteps"), "回線の上限")
        layout(page, "回線の上限")
        kit.shot(page, "360_ip")
        mode["start"] = None

        page.reload(wait_until="networkidle")
        wait_view(page, "locked")
        watch(page, url)
        wait_view(page, "ready")
        mode["spin"] = (503, {"ok": False, "error": "try_again"})
        page.click("#go")
        page.wait_for_function("document.querySelector('#msg').innerText.includes('作れませんでした')")
        need(page.get_attribute("#slot", "data-view") == "ready" and flat(T_FAIL) in text(page), "発行の失敗: 見直さずにもう一度回せる")
        layout(page, "発行の失敗")
        kit.shot(page, "360_fail")
        mode["spin"] = "down"
        page.click("#go")
        page.wait_for_function("document.querySelector('#msg').innerText.includes('つながりませんでした')")
        need(page.get_attribute("#slot", "data-view") == "ready", "つながらない（回したとき）: もう一度回せる")
        mode["spin"] = (409, {"ok": False, "error": "too_early", "waitMs": 2500})
        page.click("#go")
        page.wait_for_function("document.querySelector('#msg').innerText.includes('最後まで')")
        need(flat(T_EARLY) in text(page) and flat(page.inner_text("#go")).startswith("あと"), "早すぎる: 文と、あと◯秒")
        page.wait_for_function("document.querySelector('#go').innerText.includes('スロットを回す')")
        mode["spin"] = (409, {"ok": False, "error": "too_early", "waitMs": None})
        page.click("#go")
        wait_view(page, "locked")
        need(flat(T_EARLY) in text(page), "見始めた記録が無い: 動画からやり直し")
        layout(page, "早すぎる")
        mode["spin"] = None
        watch(page, url)
        wait_view(page, "ready")
        page.click("#go")
        wait_view(page, "done")
        code = page.inner_text("#code")
        # 別のタブで回していた（この窓はまだ回せるつもり）
        empty = {"ok": True, "closed": False, "left": 1, "best": None, "gone": None, "nextAt": 0, "amountOff": 2000, "minAmount": 10000, "videoSec": 30}
        for label, answer, want in (
            ("同じ日の 2 回目（limit）→ 札と、次に回せる日", None, "次に回せるのは"),
            ("持っている額の方が大きい（holding）→ 札", (409, {"ok": False, "error": "holding", "best": {"rank": 1, "code": "SLOT-ABCD2345", "expiresAt": int(time.time() * 1000) + 2 * DAY, "amountOff": 20000, "tier": 1, "only": "xtp3_full"}}), flat(T_AGAIN)),
        ):
            page.evaluate("localStorage.setItem('mkt_slot_ready', String(Date.now() + 600000))")
            mode["GET"] = (200, empty)
            page.reload(wait_until="networkidle")
            wait_view(page, "ready")
            mode["GET"], mode["spin"] = None, answer
            page.click("#go")
            wait_view(page, "held")
            t = text(page)
            need((code if answer is None else "SLOT-ABCD2345") in t and want in t and not page.is_visible("#daily"), f"{label}")
            layout(page, label)
            mode["spin"] = None
        # 今日の分を始められなかった → 札に戻る（クーポンが消えたように見せない）
        dev(url, f"skip?ms={DAY}")
        page.reload(wait_until="networkidle")
        wait_view(page, "held")
        mode["start"] = "down"
        page.click("#daily")
        page.wait_for_function("document.querySelector('#msg').innerText.includes('つながりませんでした')")
        need(page.get_attribute("#slot", "data-view") == "held" and code in text(page) and page.is_visible("#daily") and page.evaluate("document.querySelector('video').paused"), "今日の分を始められない: 札のまま知らせる")
        need(page.evaluate("document.activeElement.id") == "daily", "今日の分を始められない: 今いる所が戻る")
        mode["start"] = None
        clean(page, "つながらない")
        page.context.close()


def part_keys(kit: Kit) -> None:
    with server("on") as url:
        page = kit.page(1280, url, reduced_motion="reduce")
        page.goto(url + "/slot/", wait_until="networkidle")
        wait_view(page, "locked")
        focus = "(() => { const e = document.activeElement; return e ? e.id || e.className || e.tagName : ''; })()"
        seen = []
        for _ in range(8):
            page.keyboard.press("Tab")
            seen.append(page.evaluate(focus))
            if seen[-1] == "go":
                break
        need(seen[-1] == "go" and "ruleBtn" in seen, f"キーボード: 決まり → ボタンへ進める {seen}")
        need(page.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none", "キーボード: 今いる所の枠が見える")
        kit.shot(page, "1280_keys_focus")
        with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST"):
            page.keyboard.press("Enter")
        dev(url, "skip?ms=30000")
        wait_view(page, "ready")
        need(page.evaluate(focus) == "go", "キーボード: 見終わっても同じボタンにいる")
        need(flat(page.inner_text("#live")) == "スロットを回す", "読み上げ: 回せるようになった")
        need(page.evaluate("getComputedStyle(document.querySelector('.bulbs i')).animationName") == "none", "動きを減らす: 電球が止まっている")
        t0 = time.time()
        page.keyboard.press("Enter")
        page.wait_for_selector("#stamp.on")
        need(time.time() - t0 < 1.0, "動きを減らす: リールは回さず結果を出す")
        wait_view(page, "done")
        need(flat("クーポン ¥2,000 引き") in flat(page.inner_text("#live")), f"読み上げ: {page.inner_text('#live')}")
        need(page.evaluate(focus) == "ticket", "キーボード: 札へ移る")
        page.keyboard.press("Tab")
        need(page.evaluate(focus) == "copy", "キーボード: 次はコピー")
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")
        need(page.is_visible("#codeInfo") and page.get_attribute("#codeBtn", "aria-expanded") == "true", "キーボード: 札の (i) が開く")
        page.keyboard.press("Escape")
        need(not page.is_visible("#codeInfo"), "キーボード: Esc で閉じる")
        page.keyboard.press("Tab")
        need(page.evaluate(focus) == "toShop", "キーボード: ツールを見る")
        # 次の日: キーボードだけで、今日の分を始める
        dev(url, f"skip?ms={DAY}")
        goto(page, url, "held")
        page.focus("#toShop")
        page.keyboard.press("Tab")
        need(page.evaluate(focus) == "daily", "キーボード: ツールを見る → 今日の分を回す")
        page.keyboard.press("Enter")
        wait_view(page, "watching")
        need(page.evaluate(focus) == "go", "キーボード: 始めたら「あと◯秒」のボタンにいる")
        clean(page, "キーボード")
        page.context.close()
    with server("ny") as url:
        page = kit.page(1280, url, reduced_motion="reduce")
        go_ready(page, url)
        need(page.evaluate("getComputedStyle(document.querySelector('#kaku')).animationName") == "none", "動きを減らす: 「確変中」が光らない")
        page.evaluate("window.__n = 0; const f = CanvasRenderingContext2D.prototype.fillRect; CanvasRenderingContext2D.prototype.fillRect = function (...a) { window.__n++; return f.apply(this, a); }; 0")
        page.click("#go")
        wait_view(page, "done")
        need(page.evaluate("window.__n") == 0 and "1等" in text(page), "動きを減らす: 1等でも紙吹雪なし")
        page.context.close()
        page = kit.page(1280, url, extra_http_headers={"x-forwarded-for": "10.0.0.9"})
        goto(page, url, "locked")
        need(page.evaluate("getComputedStyle(document.querySelector('#kaku')).animationName") != "none", "ふだんの設定: 「確変中」がゆっくり光る")
        page.context.close()


def slots_of(page) -> dict:
    return page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('a[href*="/api/buy/"]')].map((a) => {
      const u = new URL(a.href); return [u.pathname.split('/').pop() + (u.searchParams.get('promo') ? '?promo' : ''), u.searchParams.get('slot')]; }))""")


def goto(page, url: str, view: str) -> None:
    page.goto(url + "/slot/", wait_until="networkidle")
    wait_view(page, view)


def go_ready(page, url: str, view: str = "locked") -> None:
    goto(page, url, view)
    watch(page, url)
    wait_view(page, "ready")


def table(page) -> list[str]:
    return [flat(x) for x in page.locator("#fc li").all_inner_texts()] if page.is_visible("#fc") else []


def spin_ok(page) -> dict:
    page.click("#go")
    wait_view(page, "done")
    return page.evaluate("window.MarketCoupon.get()")


def part_ny(kit: Kit, w: int) -> None:
    """1/1（先着の日）。人ごとに別の回線（x-forwarded-for）"""
    L = f"1/1 {w}"
    with server("ny") as url:
        def person(n: int, **kw):
            page = kit.page(w, url, extra_http_headers={"x-forwarded-for": f"10.0.0.{n}"}, **kw)
            page.allow = ("409",)   # changed の返事
            return page
        # ── 1 人目: 1等
        page = person(1)
        dev(url, "fc?left=2,5,22")
        goto(page, url, "locked")
        t = text(page)
        need(flat(page.inner_text("h1")) == "お年玉確変中クーポンスロット", f"{L}: 題の札 {page.inner_text('h1')!r}")
        need(flat(page.inner_text("#slotLead")) == flat(T_NY), f"{L}: 案内 {page.inner_text('#slotLead')!r}")
        need(table(page) == [flat(x) for x in ("1等 ¥20,000 引き 残り 2／3 名 いま回すとここ", "2等 ¥10,000 引き 残り 5／5 名", "3等 ¥5,000 引き 残り 22／22 名")], f"{L}: 先着の表 {table(page)}")
        need(flat(T_NY_FOOT) in t and flat(T_NY_OVER) not in t, f"{L}: 表の下の 1 行")
        need(flat(page.inner_text("#now")) == flat(T_NOW[1]), f"{L}: いま回すと {page.inner_text('#now')!r}")
        need(flat(page.inner_text("#sub")) == flat(T_SUB + T_ORDER), f"{L}: 動画ボタンの下は 2 行")
        need(not [x for x in BANNED if x in t], f"{L}: 使わない言葉が無い")
        layout(page, f"{L} 回す前")
        kit.shot(page, f"ny{w}_1_before")
        page.click("#ruleBtn")
        got = [flat(x) for x in page.locator("#slotRule li").all_inner_texts()]
        need(got == [flat(x) for x in RULES_NY], f"{L}: 決まり {[x for x in got if x not in [flat(y) for y in RULES_NY]]}")
        layout(page, f"{L} 決まり")
        kit.shot(page, f"ny{w}_1_rule")
        page.click("#ruleBtn")
        watch(page, url)
        wait_view(page, "watching", "ready")
        need(page.is_visible("#now") and page.is_visible("#fc"), f"{L}: 再生中も、いま回すと・表が見える")
        wait_view(page, "ready")
        need(page.is_visible("#now") and page.is_visible("#fc"), f"{L}: 回す前も、いま回すと・表が見える")
        layout(page, f"{L} 回せる")
        kit.shot(page, f"ny{w}_2_ready")
        with page.expect_request(lambda r: "/api/slot" in r.url and r.method == "POST") as q:
            page.click("#go")
        need(json.loads(q.value.post_data).get("expect") == 20000, f"{L}: 見せていた額を送る {q.value.post_data}")
        page.wait_for_selector("#stamp.on")
        need(flat(page.inner_text("#stamp")) == "1等¥20,000引き", f"{L}: 止まったときの印 {page.inner_text('#stamp')!r}")
        kit.shot(page, f"ny{w}_3_win")
        wait_view(page, "done")
        t = text(page)
        c = page.evaluate("window.MarketCoupon.get()")
        need((c["amountOff"], c["tier"], c["only"]) == (20000, 1, "xtp3_full"), f"{L}: ブラウザが、額・等・使える商品を覚えた {c}")
        need(flat("クーポン（1等） ¥20,000 引き") in t and flat(T_USE_FULL) in t and flat(T_GIVEN + "1/4 23:59 まで") in t and flat(T_USE) not in t and flat(T_BULK) not in t, f"{L}: 1等の札")
        need(page.inner_text("#toShop") == "フル買切りを見る" and page.get_attribute("#toShop", "href") == "../xtp3/#plans", f"{L}: 札の下のボタン → フルのプラン")
        need(not page.is_visible("#fc") and not page.is_visible("#now"), f"{L}: 届いたあとは表をたたむ")
        need(flat("クーポン（1等） ¥20,000 引き") in flat(page.inner_text("#live")), f"{L}: 読み上げ {page.inner_text('#live')!r}")
        page.click("#codeBtn")
        need(flat(T_INFO_FULL) in text(page) and flat(T_INFO) not in text(page), f"{L}: 1等の札の (i)")
        layout(page, f"{L} 1等の札")
        page.click("#codeBtn")
        kit.shot(page, f"ny{w}_4_ticket1")
        goto(page, url, "held")
        t = text(page)
        need(flat(T_AGAIN) in t and "次に回せるのは" not in t and not page.is_visible("#daily"), f"{L}: 1等を持っている間は回せない")
        layout(page, f"{L} 1等をお持ち")
        kit.shot(page, f"ny{w}_5_held1")
        clean(page, f"{L} 1 人目")

        # ── 2 人目: 1等を見ていたのに、回すまでに無くなった
        p2 = person(2)
        go_ready(p2, url)
        need(table(p2)[0] == flat("1等 ¥20,000 引き 残り 1／3 名 いま回すとここ"), f"{L}: 残りが 1 減った {table(p2)}")
        dev(url, "fc?left=0,5,22")
        p2.click("#go")
        p2.wait_for_function("document.querySelector('#msg').innerText.includes('順番が')")
        need(flat(p2.inner_text("#msg")) == flat(T_MOVED) and p2.get_attribute("#slot", "data-view") == "ready", f"{L}: 順番が変わった（動画は見直さない） {p2.inner_text('#msg')!r}")
        need(flat(p2.inner_text("#now")) == flat(T_NOW[2]) and table(p2)[:2] == [flat("1等 ¥20,000 引き 終了"), flat("2等 ¥10,000 引き 残り 5／5 名 いま回すとここ")], f"{L}: 表示も 2等に直る {table(p2)}")
        need(p2.evaluate("window.MarketCoupon.get()") is None and flat(p2.inner_text("#live")) == flat(T_MOVED), f"{L}: まだ何も届いていない・読み上げ")
        layout(p2, f"{L} 順番が変わった")
        kit.shot(p2, f"ny{w}_6_changed")
        # 押す前に、もう一度順番が進んだ（戻ってきたときの読み直し）→ 前の額の文を残さない
        for left, tier in (("0,0,22", 3), ("0,5,22", 2)):
            dev(url, "fc?left=" + left)
            p2.evaluate(SETHIDDEN, False)
            p2.wait_for_function("(n) => document.querySelector('#now').innerText.includes(n + '等')", arg=tier)
            need(not p2.inner_text("#msg") and flat(p2.inner_text("#now")) == flat(T_NOW[tier]) == flat(p2.inner_text("#live")), f"{L}: 読み直しで {tier}等になったら、前の額の文が消える・読み上げ")
        c = spin_ok(p2)
        t = text(p2)
        need((c["amountOff"], c["tier"]) == (10000, 2) and flat("クーポン（2等） ¥10,000 引き") in t and flat(T_USE_FULL2) in t and flat(T_GIVEN) in t and p2.inner_text("#toShop") == "フル買切りを見る", f"{L}: もう一度押して 2等")
        layout(p2, f"{L} 2等の札")
        kit.shot(p2, f"ny{w}_7_ticket2")
        clean(p2, f"{L} 2 人目")
        p2.context.close()

        # ── 同じ回線の別の人
        p3 = person(1)
        goto(p3, url, "locked")
        need(flat(p3.inner_text("#now")) == flat(T_IPHELD) and "いま回すとここ" not in text(p3) and len(table(p3)) == 3, f"{L}: 同じ回線 {p3.inner_text('#now')!r}")
        need(flat(T_ORDER) not in text(p3), f"{L}: 同じ回線には、順番の行を出さない")
        layout(p3, f"{L} 同じ回線")
        kit.shot(p3, f"ny{w}_8_sameip")
        watch(p3, url)
        wait_view(p3, "ready")
        c = spin_ok(p3)
        need((c["amountOff"], c["tier"]) == (2000, 0) and flat("クーポン ¥2,000 引き") in text(p3), f"{L}: 同じ回線は ¥2,000")
        p3.context.close()

        # ── 見ている間に、同じ回線の別の人が先に取った（文は「いま回すと」の行だけ）
        p4 = person(4)
        go_ready(p4, url)
        p5 = person(4)
        go_ready(p5, url)
        need(spin_ok(p5)["tier"] == 2, f"{L}: （同じ回線の人が 2等）")
        p5.context.close()
        p4.click("#go")
        p4.wait_for_function("document.querySelector('#now').innerText.includes('お渡し済み')")
        wait_view(p4, "ready")
        need(flat(p4.inner_text("#now")) == flat(T_IPHELD) and flat(p4.inner_text("#msg")) == flat(T_HELDNOW) and flat(p4.inner_text("#live")) == flat(T_IPHELD + "。" + T_HELDNOW), f"{L}: 途中で回線の決まりに当たった")
        need(spin_ok(p4)["amountOff"] == 2000, f"{L}: もう一度押して ¥2,000")
        p4.context.close()

        # ── 3等 → 使える商品はふだんと同じ
        p6 = person(6)
        dev(url, "fc?left=0,0,1")
        go_ready(p6, url)
        need(flat(p6.inner_text("#now")) == flat(T_NOW[3]), f"{L}: いま回すと 3等")
        layout(p6, f"{L} 3等の前")
        c = spin_ok(p6)
        t = text(p6)
        need((c["amountOff"], c["tier"], c["only"]) == (5000, 3, None) and flat("クーポン（3等） ¥5,000 引き") in t and flat(T_USE + "。" + T_BULK) in t and p6.inner_text("#toShop") == "ツールを見る", f"{L}: 3等の札")
        layout(p6, f"{L} 3等の札")
        kit.shot(p6, f"ny{w}_9_ticket3")
        p6.context.close()

        # ── 先着が終わった
        p7 = person(7)
        dev(url, "fc?left=0,0,1")
        go_ready(p7, url)
        dev(url, "fc?left=0,0,0")
        p7.click("#go")
        p7.wait_for_function("document.querySelector('#msg').innerText.includes('先着')")
        t = text(p7)
        need(flat(p7.inner_text("#msg")) == flat(T_ENDED) and flat(T_NY_OVER) in t and not table(p7) and not p7.is_visible("#now"), f"{L}: 先着が終わった {p7.inner_text('#msg')!r}")
        need(flat(T_LEAD) in t and flat(p7.inner_text("h1")) == "お年玉クーポンスロット", f"{L}: 札と案内がふだんに戻る")
        layout(p7, f"{L} 先着が終わった（押したとき）")
        kit.shot(p7, f"ny{w}_10_ended_msg")
        need(spin_ok(p7)["amountOff"] == 2000, f"{L}: 31 人目は ¥2,000")
        clean(p7, f"{L} 先着の終わり")
        p7.context.close()
        p8 = person(8)
        goto(p8, url, "locked")
        need(flat(T_NY_OVER) in text(p8) and flat(T_ORDER) not in text(p8), f"{L}: 終わったあとに来た人")
        layout(p8, f"{L} 先着の終わり")
        kit.shot(p8, f"ny{w}_11_ended")
        c8 = None
        watch(p8, url)
        wait_view(p8, "ready")
        c8 = spin_ok(p8)

        # ── 1/2
        dev(url, f"skip?ms={DAY}")
        goto(p8, url, "held")
        t = text(p8)
        need(c8["code"] in t and flat(T_DAILY) in t and "先着" not in t and "確変中" not in t, f"1/2 {w}: ¥2,000 の人は、今日の分を回せる")
        kit.shot(p8, f"ny{w}_12_next_day")
        need([flat(x) for x in p8.locator("#slotRule li").all_text_contents()] == [flat(x) for x in RULES], f"1/2 {w}: 決まりはふだんの 6 行")
        goto(page, url, "held")
        t = text(page)
        need(flat("クーポン（1等） ¥20,000 引き") in t and flat(T_AGAIN) in t and flat(T_GIVEN) in t and flat(T_LEAD) not in t and not page.is_visible("#daily"), f"1/2 {w}: 1等の人は、使うか期限が切れるまで回せない")
        # 期限が切れたら
        dev(url, f"skip?ms={3 * DAY}")
        goto(page, url, "locked")
        need(flat("前のクーポン（¥20,000 引き）は、1/4 で期限が切れました") in text(page), f"1/5 {w}: 期限切れの 1 行は、本物の額")
        layout(page, f"1/5 {w} 期限切れ")
        clean(page, f"{L} 1 人目")
        page.context.close()
        p8.context.close()


def part_clock(kit: Kit) -> None:
    def gets(page) -> list:
        got: list[str] = []
        page.on("request", lambda r: got.append(r.url) if "/api/slot?" in r.url else None)
        return got
    # 始まる前から開いたまま → 始まりの 0.5〜2 秒後に、自分で読み直す
    with server("pre") as url:
        now = dev(url, "skip?ms=0")["now"]
        start = (now + 9 * 3600000) // DAY * DAY + DAY - 9 * 3600000
        dev(url, f"skip?ms={start - now - 60000}")
        page = kit.page(390, url)
        page.clock.install(time=(start - 60000) / 1000)
        goto(page, url, "closed")
        t = text(page)
        need(flat(T_CLOSED) in t and "お年玉" not in t and flat(T_LEAD) not in t, "始まる前: いまお休み中です")
        n = gets(page)
        page.clock.run_for(50000)
        page.wait_for_timeout(200)
        need(not n and page.get_attribute("#slot", "data-view") == "closed", "始まる前: 始まるまで読み直さない")
        dev(url, "skip?ms=62500")
        page.clock.run_for(12500)
        need(wait_view(page, "locked") == "locked" and len(n) == 1, f"0 時に、自分で始まる（読み直し {len(n)} 回）")
        need(flat(page.inner_text("h1")) == "お年玉クーポンスロット" and flat(T_LEAD) in text(page), "0 時に始まった画面")
        clean(page, "始まり")
        page.context.close()
    with server("ny") as url:
        now = dev(url, "skip?ms=0")["now"]
        noon = 1798772400000   # 2027/1/1 12:00（日本時間）
        dev(url, f"skip?ms={noon - now}")
        page = kit.page(390, url)
        page.clock.install()
        goto(page, url, "locked")
        n = gets(page)
        dev(url, "fc?left=0,4,22")
        page.clock.run_for(19000)
        page.wait_for_timeout(200)
        need(not n and table(page)[0].endswith("いま回すとここ"), "1/1: 20 秒たつまでは読まない")
        page.clock.run_for(1500)
        page.wait_for_function("document.querySelector('#now').innerText.includes('2等')")
        need(len(n) == 1 and table(page)[1] == flat("2等 ¥10,000 引き 残り 4／5 名 いま回すとここ"), f"1/1: 20 秒ごとに残りを読み直す {table(page)}")
        page.evaluate(SETHIDDEN, True)
        page.clock.run_for(60000)
        page.wait_for_timeout(200)
        need(len(n) == 1, "1/1: 見ていない間は読まない")
        page.evaluate(SETHIDDEN, False)
        page.wait_for_timeout(300)
        need(len(n) == 2, "1/1: 戻ったら、すぐ読み直す")
        dev(url, "fc?left=0,0,0")
        page.clock.run_for(20500)
        page.wait_for_function("!document.querySelector('#over').hidden")
        k = len(n)
        page.clock.run_for(60000)
        page.wait_for_timeout(200)
        need(k == 3 and len(n) == k and not table(page), f"1/1: 先着が 0 になったら、読み直しをやめる（{len(n)} 回）")
        # 読めないときは、数を変えない
        dev(url, "fc?left=0,0,3")
        goto(page, url, "locked")
        page.allow = ("ERR_FAILED",)
        page.route("**/api/slot?*", lambda r: r.abort())
        page.clock.run_for(20500)
        page.wait_for_timeout(300)
        need(table(page)[2].startswith(flat("3等 ¥5,000 引き 残り 3／22 名")), "1/1: 読み直しに失敗しても、画面は壊れない")
        page.unroute("**/api/slot?*")
        # 札を持ったまま 0 時をまたぐ
        dev(url, "fc?left=0,0,0")
        goto(page, url, "locked")
        watch(page, url)
        page.clock.run_for(3000)
        for _ in range(40):
            if page.get_attribute("#slot", "data-view") == "ready":
                break
            page.clock.run_for(300)
            page.wait_for_timeout(100)
        page.click("#go")
        for _ in range(60):
            if page.get_attribute("#slot", "data-view") == "done":
                break
            page.clock.run_for(200)
            page.wait_for_timeout(30)
        need(page.get_attribute("#slot", "data-view") == "done", "1/1: （札が届いた）")
        now = dev(url, "skip?ms=0")["now"]
        dev(url, f"skip?ms={noon + DAY // 2 - 30000 - now}")
        goto(page, url, "held")
        need("次に回せるのは1/2の0時からです" in text(page), "1/1 23:59:30: 今日は回した")
        dev(url, "skip?ms=33000")
        for _ in range(40):   # 一気に進めると、返事を待つ 12 秒の見切りも来てしまう
            page.clock.run_for(1000)
            page.wait_for_timeout(50)
            if page.is_visible("#daily"):
                break
        need(flat(T_DAILY) in text(page) and "先着" not in text(page), "1/2 0:00: 開いたままでも、今日の分を回せるようになる")
        # 読み直しの返事を待つ間に動画を始めた → 動画を止めない
        page.evaluate("window.__f = window.fetch; window.fetch = (u, o) => String(u).includes('player=') ? new Promise((r) => { window.__go = () => r(window.__f(u, o)); }) : window.__f(u, o); 0")
        page.clock.run_for(61000)
        page.evaluate(SETHIDDEN, False)
        page.wait_for_function("!!window.__go")
        page.click("#daily")
        wait_view(page, "watching")
        page.evaluate("window.__go()")
        page.wait_for_timeout(500)
        need(page.get_attribute("#slot", "data-view") == "watching" and not page.evaluate("document.querySelector('video').paused"), "読み直しの返事が、始めた動画を止めない")
        clean(page, "1/1 から 1/2 へ")
        page.context.close()


def part_coupon(kit: Kit) -> None:
    vers = {f: re.findall(r"coupon\.js\?v=(\w+)", (ROOT / f).read_text(encoding="utf-8")) for f in ("index.html", "xtp3/index.html", "spike/index.html", "slot/index.html")}
    need(all(len(v) == 1 for v in vers.values()) and len({v[0] for v in vers.values()}) == 1, f"coupon.js: 4 ページが同じ版を 1 回ずつ読む {vers}")
    with server("on") as url:
        page = kit.page(1280, url)
        page.goto(url + "/slot/", wait_until="networkidle")
        wait_view(page, "locked")
        watch(page, url)
        wait_view(page, "ready")
        page.click("#go")
        wait_view(page, "done")
        code = page.inner_text("#code")

        def load(path: str) -> None:
            page.goto(url + path, wait_until="domcontentloaded")
            page.evaluate("window.MarketCoupon.ready")
            page.wait_for_timeout(300)

        for path in ("/xtp3/", "/spike/"):
            load(path)
            s = slots_of(page)
            need(bool(s) and all(v == (None if k.endswith("?promo") else code) for k, v in s.items()), f"coupon.js: {path} の購入ボタンに slot= が付く（promo=1 の道には付けない） {s}")
            href = page.get_attribute(BUY, "href")
            need("a_src=" in href and "slot=" in href, f"coupon.js: {path} ref.js の印も残る")
        need(page.evaluate("[MarketCoupon.shows('spike_base'), MarketCoupon.shows('xtp3_full'), MarketCoupon.shows('xtp3_full_buzz')]") == [True, True, False], "coupon.js: 「引きが入ります」を出すのは slot.skus だけ")
        # 後から描いたボタン・コード欄を使う道（promo=1）
        page.evaluate("""() => { document.body.insertAdjacentHTML('afterbegin', '<a id="late" href="https://stripe-webhook-r260221-01.web.app/api/buy/xtp3_base">x</a><a id="promo" href="https://stripe-webhook-r260221-01.web.app/api/buy/xtp3_base?promo=1">y</a>');
          document.addEventListener('click', (e) => e.preventDefault()); }""")
        page.click("#late")
        page.click("#promo")
        need(f"slot={code}" in page.get_attribute("#late", "href"), "coupon.js: 後から描いたボタンは、押す直前に付く")
        need("slot=" not in page.get_attribute("#promo", "href"), "coupon.js: promo=1 には付けない")
        # 開いている間に期限が切れた
        page.evaluate("() => { const s = JSON.parse(localStorage.mkt_slot); s.expiresAt = Date.now() - 1000; localStorage.mkt_slot = JSON.stringify(s); }")
        page.click("#late")
        need("slot=" not in page.get_attribute("#late", "href"), "coupon.js: 開いている間に期限が切れたら外す")
        load("/spike/")
        need(not any(slots_of(page).values()), "coupon.js: 期限切れは付けない")
        # 読み直して札を取り戻す → 使ったあと
        page.goto(url + "/slot/", wait_until="networkidle")
        wait_view(page, "held")
        load("/spike/")
        need(all(v for k, v in slots_of(page).items() if not k.endswith("?promo")), "coupon.js: （札を取り戻すと付く）")
        dev(url, "use?code=" + code)
        load("/spike/")
        need(not any(slots_of(page).values()) and page.evaluate("MarketCoupon.get()") is None, "coupon.js: 使用済みは付けない")
        # 変な値
        for v in ("x", '{"code":"SLOT-<b>","expiresAt":9999999999999}', '{"code":"SLOT-ABCD2345"}'):
            page.evaluate("(v) => { localStorage.mkt_slot = v; }", v)
            need(page.evaluate("MarketCoupon.get()") is None, f"coupon.js: 変な値は無視 {v[:24]}")
        clean(page, "coupon.js")
        page.context.close()
    with server("off") as url:
        page = kit.page(1280, url)
        page.goto(url + "/spike/", wait_until="domcontentloaded")
        page.evaluate("localStorage.mkt_slot = JSON.stringify({ code: 'SLOT-ABCD2345', expiresAt: Date.now() + 86400000 })")
        page.evaluate("window.MarketCoupon.ready")
        calls: list[str] = []
        page.on("request", lambda r: calls.append(r.url) if "/api/slot" in r.url else None)
        page.reload(wait_until="domcontentloaded")
        page.evaluate("window.MarketCoupon.ready")
        page.wait_for_timeout(300)
        need(not any(slots_of(page).values()) and not calls, "coupon.js: スイッチが off なら付けない・API も呼ばない")
        clean(page, "coupon.js off")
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
                flow(kit, int(part))
            elif part[:2] == "ny":
                part_ny(kit, int(part[2:]))
            else:
                globals()["part_" + part](kit)
        kit.browser.close()
    print(f"\n{'NG ' + str(len(bad)) + ' 件' if bad else 'すべて OK'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

# Version History
# - ver1.2 (2026-12-25): 毎日回せる形（今日の分・今日は回した・額の大きい方）と 1/1 の先着（ny360／ny390／ny1280・clock）
# - ver1.1 (2026-12-24): coupon.js はページが自分で読む（差し込むのをやめた）・4 ページの版がそろっているか
# - ver1.0 (2026-12-24): 新規（スロット B のページと coupon.js）
