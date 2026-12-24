"""スロットのページ（/slot/）と assets/js/coupon.js を、実際の Chrome で開いて確かめる（偽の Redis と Stripe だけ）。

使い方:
    uv run --no-project --with playwright python tests/slot/browser_check.py --out <フォルダ>
    … --part 390        1 つだけ回す（同時に走らせると速い）。付けなければ全部
部品:
    360／390／1280  開く → 動画（2 秒の物に差し替え）→ 回す → 札 → 読み直しても札 → 持っている間は回せない → 使ったあと → 次の日 → 期限切れ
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
PARTS = ["360", "390", "1280", "video", "novideo", "trouble", "keys", "coupon"]
JST = timezone(timedelta(hours=9))
DAY = 86400000
CODE = re.compile(r"^SLOT-[A-HJ-NP-Z2-9]{8}$")
BUY = 'a[href*="/api/buy/"]'

T_LEAD = "かならず ¥2,000 引き"
T_PLAY = "紹介動画を見る（30 秒）"
T_SUB = "最後まで見ると、スロットを 1 回まわせます"
T_USE = "¥10,000 以上のお買い物で使えます。このブラウザで購入ボタンを押すと、自動で入ります"
T_HOLD = "クーポンをお持ちです"
T_AGAIN = "使うか、期限が切れると、また回せます"
T_CLOSED = "クーポンスロットは、いまお休み中です"
T_NET = "うまくつながりませんでした。少し待って、もう一度お試しください"
T_FAIL = "クーポンを作れませんでした。回数は減っていません。もう一度お試しください"
T_EARLY = "動画を最後まで見ると回せます"
T_IP = "今日は、この回線からの回数が上限になりました。明日また回せます"
T_NOVIDEO = "動画を読み込めませんでした。30 秒たつと回せます"
RULES = [
    "回せるのは 1 日 1 回です（0 時に戻ります）",
    "クーポンは、¥10,000 以上のお買い物 1 回に使えます",
    "期限は、回した日の 3 日後の 23:59 です",
    "持てるクーポンは 1 枚です。使うか、期限が切れると、また回せます",
    "ほかの値引き・クーポンコードとは一緒に使えません。大きい方が自動で入ります",
]
T_INFO = "別の端末や、アプリの中の購入画面では、決済画面の「プロモーションコード」にこのコードを入れてください"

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
        need("カート" not in t and "試作" not in t and "抽選" not in t, f"{L}: 試作の言葉が残っていない")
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
        page.click("#go")
        wait_view(page, "spinning")
        need(flat(page.inner_text("#go")) == "回転中…", f"{L}: 回転中…")
        page.wait_for_selector("#stamp.on")
        need(page.evaluate("[...document.querySelectorAll('#reels .reel')].length") == 3 and "¥2,000" in page.inner_text("#stamp"), f"{L}: はんこ ¥2,000 引き")
        kit.shot(page, f"{w}_3_win")
        wait_view(page, "done")
        code = page.inner_text("#code")
        need(bool(CODE.match(code)), f"{L}: コードの形")
        saved = page.evaluate("window.MarketCoupon.get()")
        need(bool(saved) and saved["code"] == code, f"{L}: ブラウザが覚えた")
        t = text(page)
        until = md(saved["expiresAt"]) + " 23:59 まで"
        need(flat("クーポン ¥2,000 引き") in t and flat(T_USE) in t and flat(until) in t and flat("コード: " + code) in t, f"{L}: 札の文（{until}）")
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
        need(flat(T_HOLD) in t and code in t and flat(T_AGAIN) in t, f"{L}: 読み直しても札がある・持っている間は回せない")
        need(page.locator("#go").count() == 0 or not page.is_visible("#go"), f"{L}: 回すボタンが無い")
        layout(page, f"{L} お持ち")
        kit.shot(page, f"{w}_5_held")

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
        page.evaluate("localStorage.setItem('mkt_slot_ready', String(Date.now() + 600000))")
        page.route("**/api/slot?*", lambda r: r.fulfill(json={"ok": True, "closed": False, "left": 1, "best": None, "gone": None, "nextAt": 0, "amountOff": 2000, "minAmount": 10000, "videoSec": 30}))
        page.reload(wait_until="networkidle")
        wait_view(page, "ready")
        page.click("#go")
        wait_view(page, "held")
        need(page.inner_text("#code") == code, "持っている間は回せない（API が断る → 札を出す）")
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
        clean(page, "キーボード")
        page.context.close()


def slots_of(page) -> dict:
    return page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('a[href*="/api/buy/"]')].map((a) => {
      const u = new URL(a.href); return [u.pathname.split('/').pop() + (u.searchParams.get('promo') ? '?promo' : ''), u.searchParams.get('slot')]; }))""")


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
        need(page.evaluate("[MarketCoupon.shows('spike_base'), MarketCoupon.shows('xtp3_full')]") == [True, False], "coupon.js: 「¥2,000 引きが入ります」を出すのは slot.skus だけ")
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
            else:
                globals()["part_" + part](kit)
        kit.browser.close()
    print(f"\n{'NG ' + str(len(bad)) + ' 件' if bad else 'すべて OK'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

# Version History
# - ver1.1 (2026-12-24): coupon.js はページが自分で読む（差し込むのをやめた）・4 ページの版がそろっているか
# - ver1.0 (2026-12-24): 新規（スロット B のページと coupon.js）
