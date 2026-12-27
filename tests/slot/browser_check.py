"""スロットのページ（/slot/）と assets/js/coupon.js を、実際の Chrome で開いて確かめる（偽の Redis と Stripe だけ）。

使い方:
    uv run --no-project --with playwright python tests/slot/browser_check.py --out <フォルダ>
    … --part ny390        1 つだけ回す（同時に走らせると速い）。付けなければ全部
部品（ny＝1/1 の確変中・day＝1/2 のふだん）:
    ny360／ny390／ny1280／day360／day390／day1280  最初の画面 → 動画（2 秒の物に差し替え）→ 1等・2等・3等・¥2,000（リーチあり・なし）→ 券 → 今日は終わり
    left            残っている一番上の等が 2等／3等／なしのとき（ふだんと 1/1）・賞の一覧の線・当たらない等ではリーチしない
    kept／prev      持っている方が大きい・同じ等・¥2,000／前の札の行（等・¥2,000）・次の日・期限が切れた・使ったあと・開いている間に切れた
    feb             抽選しない日（2/1）
    clock           0 時をまたいだ読み直し（1/1 → 1/2）・端末の日付がずれていても決まりは API の日付・始まる前から開いたまま → 始まる
    video           30 秒をそのまま最後まで（先送りできない・別タブで止まる・音のボタン・あと◯秒・機械の高さが変わらない）
    novideo         動画が読めない → 30 秒待てば回せる
    trouble         お休み中・期間の外・始まる前・つながらない・発行の失敗・回線の上限・早すぎる・別のタブで回していた
    keys            キーボードだけ＋prefers-reduced-motion・読み上げの文・レバー
    coupon          購入ボタンに slot= が付く・期限切れ／使用済み／off では付かない（/xtp3/・/spike/。表示の方は tests/coupon/browser_check.py）
文の正本は 10_ClaudeCompany .docs/market-slot-lottery-plan.md の 4-2（ここの T_ は一字一句そのまま）。見せる前のレビューの直し（2026-12-26）は、ここの T_ と L_ が正。
サーバーは tests/slot/dev_server.js（空いているポート・引く等は seq: で決める）。外への通信は、書体（Google Fonts・見た目の幅が変わるため）のほかは全部止める。ブラウザは PC の Chrome（playwright install はしない）。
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
WIDTHS = (360, 390, 1280)
PARTS = [f"{d}{w}" for d in ("ny", "day") for w in WIDTHS] + ["left", "kept", "prev", "feb", "clock", "video", "order", "tail", "novideo", "trouble", "keys", "coupon"]
JST = timezone(timedelta(hours=9))
DAY = 86400000
CODE = re.compile(r"^SLOT-[A-HJ-NP-Z2-9]{8}$")
BUY = 'a[href*="/api/buy/"]'
CONFIG = json.loads((ROOT / "slot/config/market.json").read_text(encoding="utf-8"))["lottery"]["prizes"]

# ── 文（計画 4-2。一字一句） ──
T_TITLE = "Youパパツールマーケット クーポンスロット"
T_CHIPS = {"day": ["毎日1回", "はずれなし"], "ny": ["確変中", "1/1だけ"]}
T_FACTS = ["1日1回", "買わなくても回せます", "登録なし・無料"]
T_PLATE = {"day": "MARKET JACKPOT EVERY DAY", "ny": "MARKET JACKPOT NEW YEAR 2027"}
T_ROTATE = "スロットを回して、割引クーポンを当てよう"
T_ONE = {1: "1等は XToolsPro3 フル買切り（¥30,000）が ¥10,000 に", 2: "2等は XToolsPro3 フル買切り（¥30,000）が ¥20,000 に", 3: "3等は ¥10,000 以上の買い切りが 5,000円引きに"}
T_UP = {1: "今日だけ、1等が当たる確率 1/100 → 1/10", 2: "今日だけ、2等が当たる確率 1/30 → 1/5", 3: "今日だけ、3等が当たる確率 1/10 → 1/3"}
OFF = {0: "2,000", 1: "20,000", 2: "10,000", 3: "5,000"}
T_HEAD = {
    "day": {k: f"はずれなしで最大 {OFF[k]}円引き" for k in (1, 2, 3)},
    "ny": {1: "1等の確率10倍・最大 20,000円引き", 2: "確変中・最大 10,000円引き", 3: "確変中・最大 5,000円引き"},
}
T_HEAD0, T_LEAD0 = "はずれなしで全員 2,000円引き", "¥10,000 以上の買い切りに使えます"
B_PLAY, B_SPIN, B_BUSY, B_NEXT = "紹介動画を見て回す（30秒）", "スロットを回す", "回転中…", "また明日0時から"
B_WAIT, B_FAIL, B_CLOSED = "準備中…", "読み込めませんでした", "いまお休み中です"
OLD_SUB = "1回まわせます"   # 見る前の 1 行はやめた（ボタンと同じことを言うため）
T_STOCK_END = "1等〜3等は、1月分が終了しました"
T_STAMP = {0: "はずれなし 2,000円引き", 1: "1等 当たり！ 20,000円引き", 2: "2等 当たり！ 10,000円引き", 3: "3等 当たり！ 5,000円引き"}
T_ZERO = {True: "おしい！ でも、はずれなし。2,000円引きのクーポンが届きました", False: "はずれなし。2,000円引きのクーポンが届きました"}
T_TICKET = {0: "あなたのクーポン 2,000円引き", 1: "1等のクーポン 20,000円引き", 2: "2等のクーポン 10,000円引き", 3: "3等のクーポン 5,000円引き"}
T_CODE_L, T_COPY, T_COPIED = "クーポンコード（別の端末・アプリの中で買うとき用）", "コードをコピー", "コピーしました"
T_PRICE = {0: "通常 ¥10,000 ¥8,000（税込）", 1: "通常 ¥30,000 ¥10,000（税込）", 2: "通常 ¥30,000 ¥20,000（税込）", 3: "通常 ¥10,000 ¥5,000（税込）"}
T_BUY = {True: "このクーポンでフル買切りを買う", False: "使えるツールを見る"}
T_NOTE = {True: "このブラウザなら、押すだけでクーポンが入ります", False: "このブラウザなら、購入ボタンを押すだけでクーポンが入ります"}
# 行を分ける所まで決まっている文（L_ は、画面の行ごと）
L_BULK = ["XToolsPro3 のフル買切り・セットは、", "お年玉値引きの方が入ります"]
L_MIN = ["¥10,000 以上の買い切りに使えます。", "¥10,000 のツールなら"]
T_DONE = "今日の分は終わりです。また明日0時から回せます"
T_IP = "同じ回線からの回数が上限に届きました。また明日0時から回せます"
T_FAIL = "クーポンの発行に失敗しました。回数は減っていないので、もう一度回してください"
T_NET = "通信に失敗しました。少し待ってから、もう一度お試しください"
T_EARLY = "動画を最後まで見ると回せます"
T_NOVIDEO = "動画を読み込めませんでした。30秒たつと回せます"
T_MORE = "もう回せます。動画の続きも見られます"
T_CLOSED = "クーポンスロットは、いまお休み中です"
STEPS = ["30秒の紹介動画を見る", "スロットを回す（1日1回・毎日0時に戻ります）", "このブラウザで購入ボタンを押すと、クーポンが自動で入ります"]
RULES = [
    "回せるのは1日1回です（毎日0時に戻ります）。買わなくても回せます",
    "抽選で1等〜3等が当たります。当たらなかった方にも、全員に2,000円引きのクーポンが届きます",
    "当たる確率は、1等 1/100・2等 1/30・3等 1/10 です。" + "1/1だけ、1等 1/10・2等 1/5・3等 1/3 になります",
    "確率は、スロットを回したときの日付で決まります",
    "1等〜3等は、1月の合計で3名・5名・30名までです。なくなった等を引いたときは、下の等になります",
    "1等・2等は XToolsPro3 フル買切り（¥30,000）だけに、3等と2,000円引きは ¥10,000 以上の買い切りに使えます",
    "クーポンは1回限りで、期限は回した日の3日後の 23:59 です",
    "より大きいクーポンをお持ちの間に小さいものを引いたときは、お持ちのクーポンのままです",
    "ほかの値引き・クーポンコードとは一緒に使えません。大きい方が自動で入ります",
]
RULE_FLAT = "スロットを回した方全員に、2,000円引きのクーポンが届きます。¥10,000 以上の買い切りに使えます"
RULES_OF = {   # 1/1 は 9 つ・1/2 からは「1/1だけ」と 4 番が無い・抽選しない日は 2〜6 番が 1 つに
    "ny": RULES,
    "day": RULES[:2] + ["当たる確率は、1等 1/100・2等 1/30・3等 1/10 です。"] + RULES[4:],
    "feb": [RULES[0], RULE_FLAT] + RULES[6:],
}
T_ODDS = {"day": {1: "確率 1/100", 2: "確率 1/30", 3: "確率 1/10"}, "ny": {1: "確率 1/10（ふだん 1/100）", 2: "確率 1/5（ふだん 1/30）", 3: "確率 1/3（ふだん 1/10）"}}
T_USE = {1: "XToolsPro3 フル買切りが ¥10,000", 2: "XToolsPro3 フル買切りが ¥20,000", 3: "¥10,000 以上の買い切りに"}
OLD_WORDS = ("先に回した", "先着", "くじ引き", "XTP3 JACKPOT", "オプチャ", "プロモーションコード", "本数")   # 前の画面・前の決まりの言葉が残っていない


def t_prizes(day: str, left: tuple[int, int, int]) -> list[str]:
    """賞の一覧（右は残り。4 行目は ∞）"""
    return [flat(f"{k}等 {OFF[k]}円引き {T_USE[k]} {T_ODDS[day][k]} 残り{left[k - 1]}名") for k in (1, 2, 3)] + [flat("はずれなし 2,000円引き ¥10,000 以上の買い切りに 当たらなかった全員 ∞")]


def l_prizes(day: str) -> list[list[str]]:
    """賞の一覧の説明。どの幅でも 2 行"""
    return [[T_USE[k], T_ODDS[day][k]] for k in (1, 2, 3)] + [["¥10,000 以上の買い切りに", "当たらなかった全員"]]


def l_prev(name: str, old: dict) -> list[str]:
    end = datetime.fromtimestamp(old["expiresAt"] / 1000, JST)
    return [f"前の{name}（{old['code']}）も、", f"{end.month}/{end.day} 23:59 まで使えます"]


def t_stock(left: tuple[int, int, int]) -> str:
    return flat("・".join(f"{k}等 残り{n}名" if n else f"{k}等 終了" for k, n in zip((1, 2, 3), left))) if any(left) else flat(T_STOCK_END)


def t_held(tier: int, best: int) -> str:
    if not tier:
        return f"今日は2,000円引きでした。お持ちの{best}等のほうが上なので、クーポンはそのままです"
    return f"{tier}等！ 同じ{tier}等をお持ちなので、クーポンはそのままです" if tier == best else f"{tier}等！ ただ、お持ちの{best}等のほうが上なので、クーポンはそのままです"


bad: list[str] = []


def need(ok: bool, what: str) -> None:
    print(("OK  " if ok else "NG  ") + what, flush=True)
    if not ok:
        bad.append(what)


@contextmanager
def server(camp: str = "on", draw: str = "rand", delay: int = 0):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen(["node", str(ROOT / "tests/slot/dev_server.js"), str(port), draw, str(delay), "", camp],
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
  const blocks = [...main.querySelectorAll('h1,h1 .title,p,li,button,a,b,summary,.headline,.ticket-head,.code,.price,.logo,.left,.pz-txt b,.pz-txt > span')].filter((e) => shown(e) && !e.matches('.prizes li') && !(e.closest('details:not([open])') && !e.closest('summary')) && !e.closest('.sr,#reels,.stamp,.lever,.pz-sym,#screen,#vplay'));
  const short = [], cut = [];
  for (const e of blocks) {
    if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') cut.push(e.innerText.slice(0, 30));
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


FONTS = ("https://fonts.googleapis.com/", "https://fonts.gstatic.com/")
_fonts: dict[str, tuple[bytes, str]] = {}


def font(route) -> None:
    """書体は 1 回だけ読んで使い回す"""
    u = route.request.url
    if u not in _fonts:
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": ua}), timeout=30) as r:
            _fonts[u] = (r.read(), r.headers.get("content-type", "text/css"))
    body, kind = _fonts[u]
    route.fulfill(status=200, body=body, content_type=kind, headers={"access-control-allow-origin": "*"})


# リーチの出方を決める（ページの Math.random。0.4 より小さければリーチ）。抽選はサーバーなので、結果は変わらない
RND = {True: "[.1,.2,.3,.05]", False: "[.5,.7,.9,.45]"}


class Kit:
    fonts = True   # 書体を読むか（tests/coupon は止める。差し替わりのずれを数えないように）

    def __init__(self, p, out: Path):
        self.out = out
        self.browser = p.chromium.launch(headless=True, channel="chrome", args=["--mute-audio"])
        self.short = None
        self.n = 0

    def short_video(self) -> bytes:
        """30 秒の頭 2 秒（待ち時間を縮めるため。サーバー側の 30 秒は /__dev/skip で進める）"""
        if self.short is None:
            f = Path(tempfile.mkdtemp()) / "short.mp4"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ROOT / "assets/video/slot-intro.mp4"), "-t", "2",
                            "-c", "copy", "-movflags", "+faststart", str(f)], check=True)
            self.short = f.read_bytes()
            f.unlink()
            f.parent.rmdir()
        return self.short

    def page(self, w: int, url: str, video: str = "short", reach: bool | None = None, **kw):
        self.n += 1
        kw.setdefault("extra_http_headers", {"x-forwarded-for": f"10.0.0.{self.n}"})   # 1 人ずつ別の回線（1 回線 1 日 3 回に当たらないように）
        ctx = self.browser.new_context(viewport={"width": w, "height": 860}, locale="ja-JP", timezone_id="Asia/Tokyo", **kw)
        ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=url)
        page = ctx.new_page()
        page.errs = []
        page.outside = []
        page.allow = ()
        if reach is not None:
            page.add_init_script(f"(() => {{ const s = {RND[reach]}; let i = 0; Math.random = () => s[i++ % s.length]; }})();")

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
            if self.fonts and u.startswith(FONTS):
                font(route)
                return
            page.outside.append(u)
            # 計測などは空の返事で止める（ネットに出ない・コンソールにも出さない）
            route.fulfill(status=200, body="", content_type="text/javascript" if route.request.resource_type == "script" else "text/css" if route.request.resource_type == "stylesheet" else "text/plain")
        page.route("**/*", gate)
        if video == "short":
            body = self.short_video()
            page.route("**/assets/video/*.mp4*", lambda r: r.fulfill(status=200, body=body, content_type="video/mp4"))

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
            page.route("**/assets/video/*.mp4*", lambda r: r.fulfill(status=404, body=""))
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


def seen(page, sel: str) -> str:
    """見えている文（見えていなければ空）"""
    e = page.locator(sel)
    return flat(e.inner_text()) if e.is_visible() else ""


LINES = """(e) => {
  const rows = [], w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) for (let i = 0; i < n.data.length; i++) {
    const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 1);
    const b = r.getBoundingClientRect(); if (!b.height || !n.data[i].trim()) continue;
    const y = b.top + b.height / 2, last = rows[rows.length - 1];
    if (last && Math.abs(last.y - y) < 8) last.t += n.data[i]; else rows.push({ y, t: n.data[i] });
  }
  return rows.map((x) => x.t);
}"""


def lines(page, sel: str) -> list[str]:
    """見えている文を、画面の行ごとに（見えていなければ空）"""
    e = page.locator(sel)
    return e.evaluate(LINES) if e.is_visible() else []


def same_lines(got: list[str], want: list[str]) -> bool:
    return got == [flat(x) for x in want]


def rules(page, L: str, day: str) -> None:
    """決まり（開いてあること）。3 番の「1/1だけ」は、必ず行の頭から・確率の途中では折れない"""
    got = [flat(x) for x in page.locator(".rules li:visible").all_inner_texts()]
    want = [flat(x) for x in RULES_OF[day]]
    need(got == want, f"{L}: 決まり {len(want)} 行 {[x for x in got if x not in want]}")
    if day == "feb":
        return
    odds = lines(page, ".rules li:nth-child(3)")
    k = [i for i, x in enumerate(odds) if x.startswith("1/1だけ、")]
    head = "".join(odds[:k[0]] if k else odds)
    need(head == flat(RULES_OF["day"][2]) and bool(k) == (day == "ny") and all(x[-1] in "、。す" for x in odds), f"{L}: 決まり 3 の行 {odds}")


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


def goto(page, url: str, *views: str) -> None:
    page.goto(url + "/slot/", wait_until="networkidle")
    wait_view(page, *views)


def watch(page, url: str) -> None:
    """locked → ready（短い動画。見始めたあと API の時計を 30 秒進める）"""
    with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST"):
        page.click("#spin")
    dev(url, "skip?ms=30000")
    wait_view(page, "ready")


def spin(page) -> dict:
    """回して、結果（券か、そのままの文）が出るまで待つ"""
    with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST") as got:
        page.click("#spin")
    page.wait_for_selector("#stamp.on", timeout=20000)
    wait_view(page, "over")
    return got.value.json()


def play(page, url: str, *views: str) -> dict:
    goto(page, url, "locked")
    watch(page, url)
    return spin(page)


def button(page) -> tuple[str, bool]:
    return flat(page.inner_text("#spin")), page.get_attribute("#spin", "aria-disabled") != "true"


def top_text(page, L: str, day: str, top: int) -> None:
    """見出しと一言（残っている一番上の等。0＝全部終了）。確変の札は、等が残っている 1/1 だけ"""
    hot = day == "ny" and top > 0
    need([flat(x) for x in page.locator("#chips .chip").all_inner_texts()] == T_CHIPS["ny" if hot else "day"], f"{L}: 札")
    need(seen(page, ".logo") == flat(T_PLATE["ny" if hot else "day"]), f"{L}: 機械の名札 {seen(page, '.logo')}")
    head = T_HEAD["ny" if hot else "day"][top] if top else T_HEAD0
    need(seen(page, ".headline") == flat(head), f"{L}: 見出し {seen(page, '.headline')}")
    lead = (T_UP[top] if hot else T_ROTATE) + T_ONE[top] if top else T_LEAD0
    need(seen(page, "#lead") == flat(lead), f"{L}: 一言 {seen(page, '#lead')}")


def first_screen(kit: Kit, page, url: str, L: str, day: str) -> None:
    api = page.evaluate("fetch('/api/slot?campaign=market&player=' + MarketCoupon.player()).then((r) => r.json())")
    need(api["boost"] == (day == "ny") and [x["prob"] for x in api["tiers"]] == [c["boost" if day == "ny" else "prob"] for c in CONFIG] and [x["usual"] for x in api["tiers"]] == [c["prob"] for c in CONFIG], f"{L}: API の確率 ＝ 設定の文字")
    left = tuple(x["left"] for x in api["tiers"])
    need(page.get_attribute('meta[name="robots"]', "content").startswith("noindex"), f"{L}: noindex")
    need(seen(page, "h1") == flat(T_TITLE), f"{L}: 題 {seen(page, 'h1')}")
    top_text(page, L, day, 1)
    need([flat(x) for x in page.locator(".facts li").all_inner_texts()] == [flat(x) for x in T_FACTS], f"{L}: 3 つの点")
    need(button(page) == (B_PLAY, True), f"{L}: ボタン {button(page)}")
    need(seen(page, ".left") == flat("今日の残り 1 回 音：オン"), f"{L}: ボタンの下 {seen(page, '.left')}")
    need(seen(page, "#msg") == "" and flat(OLD_SUB) not in text(page), f"{L}: ボタンの下に、紹介動画の 1 行は無い {seen(page, '#msg')}")
    need(seen(page, "#stockline") == t_stock(left), f"{L}: 残り ＝ API の数 {seen(page, '#stockline')}")
    need(not page.is_visible("#ticket"), f"{L}: 券はまだ無い")
    need(page.locator("details.fold[open]").count() == 0, f"{L}: 3 つはたたんである")
    if day == "day":
        need("確率" not in text(page) and "確変" not in text(page), f"{L}: ふだんの確率は、たたんだ中だけ")
    layout(page, L)
    page.evaluate("document.querySelectorAll('details.fold').forEach((d) => { d.open = true; })")
    rows = [flat(x) for x in page.locator("#prizes li").all_inner_texts()]
    drop = lambda s: s.replace("777", "").replace("BARBAR" * 3, "").replace("★" * 3, "").replace("¥◆XTP", "", 1)  # noqa: E731  図柄の字
    need([drop(x) for x in rows] == t_prizes(day, left), f"{L}: 賞の一覧 {rows}")
    two = [lines(page, f"#prizes li:nth-child({i}) .pz-txt > span") for i in (1, 2, 3, 4)]
    need(all(same_lines(a, b) for a, b in zip(two, l_prizes(day))), f"{L}: 賞の一覧の説明は 2 行 {two}")
    shown = re.findall(r"確率(1/\d+)", "".join(rows))
    need(shown == [x["prob"] for x in api["tiers"]], f"{L}: 画面の確率 ＝ API の prob {shown}")
    need([flat(x) for x in page.locator(".steps li").all_inner_texts()] == [flat(x) for x in STEPS], f"{L}: 使い方")
    rules(page, L, day)
    want = "・".join(f"{c['tier']}等 {{0[{i}]}}" for i, c in enumerate(CONFIG))
    odds = "当たる確率は、" + want.format([c["prob"] for c in CONFIG]) + " です。" + ("1/1だけ、" + want.format([c["boost"] for c in CONFIG]) + " になります" if day == "ny" else "")
    need(seen(page, ".rules li:nth-child(3)") == flat(odds), f"{L}: 決まりの確率 ＝ 設定の文字")
    need(not [x for x in OLD_WORDS if flat(x) in text(page)], f"{L}: 前の言葉が残っていない {[x for x in OLD_WORDS if flat(x) in text(page)]}")
    layout(page, f"{L}（全部開いた）")


def ticket(page, L: str, tier: int, best: dict, bulk: bool = True) -> None:
    full = tier in (1, 2)
    need(seen(page, ".ticket-head") == flat(T_TICKET[tier]), f"{L}: 券の頭 {seen(page, '.ticket-head')}")
    need(seen(page, "#tCode") == best["code"] and bool(CODE.match(best["code"])), f"{L}: 券のコード")
    t = seen(page, "#ticket")
    end = datetime.fromtimestamp(best["expiresAt"] / 1000, JST)
    need(f"{end:%H:%M}" == "23:59" and flat(f"{end.month}/{end.day} 23:59 で使えなくなります") in t and flat("このクーポンが使えるのは あと") in t, f"{L}: 券の期限 {end.month}/{end.day}")
    need(bool(re.fullmatch(r"\d{1,3}:\d\d:\d\d", seen(page, "#tLeft"))), f"{L}: 残り時間 {seen(page, '#tLeft')}")
    need(flat(T_CODE_L) in t and seen(page, "#copy") == T_COPY, f"{L}: コードの見出しとボタン")
    need(seen(page, ".price") == flat(T_PRICE[tier]), f"{L}: 値段 {seen(page, '.price')}")
    need(seen(page, "#buyFull" if full else "#buyTools") == T_BUY[full] and not page.is_visible("#buyTools" if full else "#buyFull"), f"{L}: ボタンは 1 つ")
    need(seen(page, "#tNote") == T_NOTE[full], f"{L}: ボタンの下 {seen(page, '#tNote')}")
    need(same_lines(lines(page, "#tBulk"), L_BULK if bulk and not full else []), f"{L}: お年玉の行 {lines(page, '#tBulk')}")
    need(same_lines(lines(page, "#tMin"), [] if full else L_MIN), f"{L}: 値段の上の 2 行 {lines(page, '#tMin')}")
    if full:
        gap = page.evaluate("document.querySelector('.price').getBoundingClientRect().top - document.querySelector('.expire').getBoundingClientRect().bottom")
        need(gap >= 15, f"{L}: 値段の上の余白は前のまま（{gap:.0f}px）")
    else:
        gap = page.evaluate("document.querySelector('.price').getBoundingClientRect().top - document.querySelector('#tMin').getBoundingClientRect().bottom")
        need(0 <= gap <= 16, f"{L}: 値段のすぐ上（{gap:.0f}px）")
    if full:
        href = page.get_attribute("#buyFull", "href")
        need("/api/buy/xtp3_full" in href and f"slot={best['code']}" in href and "a_src=" in href, f"{L}: 購入ボタンに slot= と流入元")
    else:
        need(page.get_attribute("#buyTools", "href") == "../#products", f"{L}: ツールの棚へ")


def part_day(kit: Kit, day: str, w: int) -> None:
    """最初の画面から、出る結果の全部。1 人ずつ別の人が回す"""
    until = "1/4" if day == "ny" else "1/5"
    left = [3, 5, 30]
    with server("ny", "seq:1,2,3,0,0") as url:
        if day == "day":
            dev(url, f"skip?ms={DAY}")
        for i, (tier, reach) in enumerate(((1, None), (2, None), (3, None), (0, True), (0, False))):
            L = f"{'1/1' if day == 'ny' else '1/2'} {w} {T_STAMP[tier][:2] if tier else '¥2,000' + ('（リーチ）' if reach else '')}"
            page = kit.page(w, url, reach=reach)
            goto(page, url, "locked")
            if i == 0:
                first_screen(kit, page, url, L[:len(L) - 3], day)
                page.evaluate("document.querySelectorAll('details.fold').forEach((d) => { d.open = false; })")
                kit.shot(page, f"{day}{w}_first")
            tall = page.evaluate("document.querySelector('#machine').getBoundingClientRect().height")
            with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST"):
                page.click("#spin")
            if i == 0:
                need(page.get_attribute("#slot", "data-view") == "watching" and bool(re.fullmatch(r"あと\d+秒で回せます", button(page)[0])) and not button(page)[1], f"{L}: 再生中 {button(page)}")
                box = page.evaluate("(() => { const v = document.querySelector('#v').getBoundingClientRect(), c = document.querySelector('.cabinet-inner').getBoundingClientRect(); return [v.left - c.left, v.top - c.top, c.right - v.right, c.bottom - v.bottom, v.width]; })()")
                need(min(box[:4]) >= -1 and box[4] >= 260, f"{L}: 動画は機械の黒い面の中（幅 {box[4]:.0f}px）")
                need(tall == page.evaluate("document.querySelector('#machine').getBoundingClientRect().height"), f"{L}: 機械の高さが変わらない")
                layout(page, f"{L} 再生中")
            dev(url, "skip?ms=30000")
            wait_view(page, "ready")
            need(button(page) == (B_SPIN, True) and seen(page, "#msg") == "", f"{L}: 見終わったら「スロットを回す」")
            with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST") as got:
                page.click("#spin")
            j = got.value.json()
            need(j["tier"] == tier and not j["kept"], f"{L}: （サーバーの結果）")
            page.wait_for_timeout(500)
            need(button(page) == (B_BUSY, False), f"{L}: 回転中")
            need(seen(page, "#stockline") == t_stock(tuple(left)), f"{L}: 止まるまで、残りの数で結果をもらさない")
            if tier:
                page.wait_for_selector('#machine[data-state="reach"]', timeout=5000)
                need(seen(page, "#reach") in ("リーチ！", "チャンス！", "激アツ！", "超激アツ！！"), f"{L}: リーチの札 {seen(page, '#reach')}")
                left[tier - 1] -= 1
            elif reach:
                page.wait_for_selector("#reach.miss", timeout=8000)
                need(seen(page, "#reach") == "おしい…" and not page.locator("#stamp.on").count(), f"{L}: おしい… のあとに、はんこ")
            page.wait_for_selector("#stamp.on", timeout=12000)
            need(seen(page, "#stamp") == flat(T_STAMP[tier]), f"{L}: はんこ {seen(page, '#stamp')}")
            if tier:
                need(page.get_attribute("#machine", "data-state") == "win" and page.locator(".reel.hit").count() == 3, f"{L}: 3 つそろって光る")
            else:
                need(page.get_attribute("#machine", "data-state") == "idle" and not page.locator("#flash.on, .machine.shake").count() and not page.get_attribute("#machine", "data-ray"), f"{L}: 光・揺れは出さない")
            wait_view(page, "over")
            need(seen(page, "#msg") == ("" if tier else flat(T_ZERO[reach])), f"{L}: 結果の 1 行 {seen(page, '#msg')}")
            ticket(page, L, tier, j["best"])
            need(md(j["best"]["expiresAt"]) == until, f"{L}: 期限は 3 日後")
            need(not page.is_visible("#tPrev"), f"{L}: 前の札の行は無い")
            need(button(page) == (B_NEXT, False) and flat("今日の残り 0 回") in seen(page, ".left"), f"{L}: 回した後のボタン")
            need(seen(page, "#stockline") == t_stock(tuple(left)), f"{L}: 残りが 1 減る {seen(page, '#stockline')}")
            layout(page, L)
            page.wait_for_function("!document.querySelector('#stamp.on') && !document.querySelector('#scrim.on')", timeout=6000)
            page.wait_for_timeout(700)
            b = page.evaluate("(() => { const r = document.querySelector('#ticket').getBoundingClientRect(); return [r.top, r.bottom, innerHeight]; })()")
            need(b[0] < b[2] * 0.6 and b[1] > 0, f"{L}: 券へ動く（top {b[0]:.0f}）")
            kit.shot(page, f"{day}{w}_ticket{tier}")
            if i in (0, 3):
                page.click("#copy")
                need(page.evaluate("navigator.clipboard.readText()") == j["best"]["code"] and seen(page, "#toast") == T_COPIED, f"{L}: コピー")
                need(events(page) == ["slot_open", "slot_video_start", "slot_video_end", "slot_spin"], f"{L}: 計測 {events(page)}")
                page.goto("about:blank")
                goto(page, url, "over")
                need(seen(page, "#msg") == T_DONE and button(page) == (B_NEXT, False), f"{L}: 開き直したら、今日は終わり")
                ticket(page, f"{L}（開き直し）", tier, j["best"])
                need(page.evaluate("scrollY") == 0, f"{L}: 開き直しでは動かさない")
                layout(page, f"{L} 今日は終わり")
                kit.shot(page, f"{day}{w}_over{tier}")
            clean(page, L)
            page.context.close()


def part_left(kit: Kit) -> None:
    with server("ny", "seq:0") as url:
        for day in ("ny", "day"):
            if day == "day":
                dev(url, f"skip?ms={DAY}")
            for top, left in ((2, (0, 5, 30)), (3, (0, 0, 30)), (0, (0, 0, 0)), (1, (3, 0, 1))):
                dev(url, "left?n=" + ",".join(map(str, left)))
                for w in WIDTHS:
                    L = f"残り {left} {'1/1' if day == 'ny' else '1/2'} {w}"
                    page = kit.page(w, url)
                    goto(page, url, "locked")
                    top_text(page, L, day, top)
                    need(seen(page, "#stockline") == t_stock(left), f"{L}: 残り {seen(page, '#stockline')}")
                    page.evaluate("document.querySelectorAll('details.fold').forEach((d) => { d.open = true; })")
                    rows = page.locator("#prizes li")
                    for k in (1, 2, 3):
                        n = left[k - 1]
                        out = rows.nth(k - 1).locator(".pz-left.out .num")
                        need(flat(rows.nth(k - 1).inner_text()).endswith(f"残り{n}名") and out.count() == (n == 0)
                             and (n > 0 or "line-through" in out.evaluate("(e) => getComputedStyle(e).textDecorationLine")), f"{L}: {k}等の残り（無くなったら線）")
                    layout(page, L)
                    page.evaluate("document.querySelectorAll('details.fold').forEach((d) => { d.open = false; })")
                    if w != 390:
                        kit.shot(page, f"left_{day}{w}_top{top}")
                    clean(page, L)
                    page.context.close()
        # もう出ない等では「おしい」と言わない
        for left, want in (("0,0,0", False), ("0,0,5", True)):
            dev(url, "left?n=" + left)
            page = kit.page(390, url, reach=True)
            goto(page, url, "locked")
            watch(page, url)
            page.evaluate("window.__s = []; new MutationObserver(() => window.__s.push(document.querySelector('#machine').dataset.state)).observe(document.querySelector('#machine'), { attributes: true, attributeFilter: ['data-state'] })")
            spin(page)
            got = "reach" in page.evaluate("window.__s")
            faces = page.evaluate("""[...document.querySelectorAll('.reel')].slice(0, 2).map((r) => { const b = r.getBoundingClientRect(); const c = b.top + b.height / 2;
              return [...r.querySelectorAll('.sym')].find((s) => { const q = s.getBoundingClientRect(); return q.top <= c && q.bottom > c; }).innerText; })""")
            need(got == want and (not want or faces == ["★", "★"]), f"残り {left}: リーチは、まだ出る等の図柄だけ（リーチ {got}・{faces}）")
            page.context.close()


def part_kept(kit: Kit) -> None:
    """1/1 に 1等 → 1/2 に 3等（1等のまま）→ 1/3 に 1等（同じ等）→ 1/4 に ¥2,000（1等のまま）"""
    with server("ny", "seq:1,3,1,0") as url:
        page = kit.page(360, url)
        first = play(page, url)["best"]
        for n, (tier, day) in enumerate(((3, "1/2"), (1, "1/3"), (0, "1/4"))):
            L = f"持っている方が大きい {day} {T_STAMP[tier][:2] if tier else '¥2,000'}"
            dev(url, f"skip?ms={DAY}")
            goto(page, url, "locked")
            need(button(page) == (B_PLAY, True) and seen(page, "#msg") == "", f"{L}: 持っていても回せる")
            ticket(page, f"{L}（回す前）", 1, first)
            layout(page, f"{L}（回す前）")
            stock = seen(page, "#stockline")
            watch(page, url)
            j = spin(page)
            need(j["kept"] and j["tier"] == tier, f"{L}: （サーバーの結果）")
            need(seen(page, "#stamp") == flat(T_STAMP[tier]), f"{L}: はんこは、今日出た方")
            need(seen(page, "#msg") == flat(t_held(tier, 1)), f"{L}: 文 {seen(page, '#msg')}")
            ticket(page, L, 1, first)
            need(not page.is_visible("#tPrev") and seen(page, "#stockline") == stock, f"{L}: 前の札の行は無い・残りは減らない")
            layout(page, L)
            page.wait_for_timeout(3500)
            page.evaluate("scrollTo(0, document.querySelector('#machine').offsetTop)")
            kit.shot(page, f"kept_{n}")
        clean(page, "持っている方が大きい")
        page.context.close()


def part_prev(kit: Kit) -> None:
    with server("ny", "seq:3,1,0") as url:
        page = kit.page(360, url)
        old = play(page, url)["best"]
        dev(url, f"skip?ms={DAY}")
        goto(page, url, "locked")
        watch(page, url)
        j = spin(page)
        need(same_lines(lines(page, "#tPrev"), l_prev("3等", old)) and "1/423:59" in seen(page, "#tPrev") and seen(page, "#msg") == "", f"前の札: {lines(page, '#tPrev')}")
        ticket(page, "前の札", 1, j["best"])
        layout(page, "前の札")
        page.wait_for_timeout(3500)
        kit.shot(page, "prev")
        # 期限が切れた（1/2 の券は 1/5 まで → 1/6）
        dev(url, f"skip?ms={4 * DAY}")
        goto(page, url, "locked")
        need(seen(page, "#msg") == flat("前のクーポン（20,000円引き）は、1/5 で期限が切れました") and not page.is_visible("#ticket"), f"期限が切れた: {seen(page, '#msg')}")
        need(page.evaluate("MarketCoupon.get()") is None, "期限が切れた: 購入ボタンにも付けない")
        layout(page, "期限が切れた")
        page.evaluate("document.querySelector('#msg').scrollIntoView({ block: 'center' })")
        kit.shot(page, "expired")
        # 使ったあと（次の日）: 券も「期限が切れた」も出さない
        watch(page, url)
        j = spin(page)
        dev(url, "use?code=" + j["best"]["code"])
        page.reload(wait_until="networkidle")
        wait_view(page, "over")
        need(not page.is_visible("#ticket") and seen(page, "#msg") == T_DONE, "使ったあと（同じ日）: 券は消える・今日は終わり")
        dev(url, f"skip?ms={DAY}")
        goto(page, url, "locked")
        need(not page.is_visible("#ticket") and button(page) == (B_PLAY, True) and seen(page, "#msg") == "", "使ったあと（次の日）: また回せる")
        clean(page, "前の札")
        page.context.close()

        # 開いている間に切れた
        page = kit.page(360, url)
        now = dev(url, "skip?ms=0")["now"]

        def soon(route):
            j = route.fetch().json()
            j.update(left=0, best={"rank": 1, "code": "SLOT-ABCD2345", "expiresAt": now + 6000, "amountOff": 20000, "tier": 1, "only": "xtp3_full"})
            route.fulfill(json=j)
        page.route("**/api/slot?*", soon)
        goto(page, url, "over")
        need(page.is_visible("#buyFull") and seen(page, "#tLeft") != "期限切れ", "開いている間に切れる: まだ使える")
        page.wait_for_function("document.querySelector('#tLeft').innerText === '期限切れ'", timeout=12000)
        need(not page.is_visible("#buyFull") and not page.is_visible(".price") and not page.is_visible("#tNote"), "開いている間に切れる: 「期限切れ」・買うボタンと値段は消える")
        layout(page, "期限切れ")
        kit.shot(page, "expired_open")
        page.context.close()


    # 前の札が ¥2,000: 新しい札が 1等・2等のときだけ書く（3等・¥2,000 のときは書かない）
    for tier, widths in ((1, WIDTHS), (2, WIDTHS), (3, (360,)), (0, (360,))):
        for w in widths:
            with server("ny", f"seq:0,{tier}") as url:
                L = f"前の札が ¥2,000 → {f'{tier}等' if tier else '¥2,000'} {w}"
                page = kit.page(w, url)
                old = play(page, url)["best"]
                dev(url, f"skip?ms={DAY}")
                goto(page, url, "locked")
                need(not page.is_visible("#tPrev"), f"{L}: 回す前は出さない")
                watch(page, url)
                j = spin(page)
                need(j["tier"] == tier and not j["kept"] and j["best"]["code"] != old["code"], f"{L}: （サーバーの結果）")
                need(same_lines(lines(page, "#tPrev"), l_prev("2,000円引き", old) if tier in (1, 2) else []), f"{L}: 行 {lines(page, '#tPrev')}")
                ticket(page, L, tier, j["best"])
                layout(page, L)
                if tier in (1, 2):
                    # 字の幅がいちばん広いコードでも、同じ 2 行
                    page.evaluate("(c) => { const w = document.createTreeWalker(document.querySelector('#tPrev'), NodeFilter.SHOW_TEXT); for (let n = w.nextNode(); n; n = w.nextNode()) n.data = n.data.replace(c, 'SLOT-WWWWWWWW'); }", old["code"])
                    need(same_lines(lines(page, "#tPrev"), l_prev("2,000円引き", {**old, "code": "SLOT-WWWWWWWW"})), f"{L}: 幅の広いコード {lines(page, '#tPrev')}")
                    layout(page, f"{L}（幅の広いコード）")
                need(dev(url, "use?code=" + old["code"])["ok"], f"{L}: 前のコードは、まだ使える")
                clean(page, L)
                page.context.close()


def part_feb(kit: Kit) -> None:
    """抽選しない日（2/1）: 全員 ¥2,000。1等〜3等・確率・抽選のことは書かない"""
    with server("ny", "seq:0") as url:
        dev(url, f"skip?ms={31 * DAY}")
        for w in WIDTHS:
            L = f"2/1 {w}"
            page = kit.page(w, url, reach=True)
            goto(page, url, "locked")
            top_text(page, L, "day", 0)
            need(seen(page, "#stockline") == "", f"{L}: 残りの行は無い")
            page.evaluate("document.querySelectorAll('details.fold').forEach((d) => { d.open = true; })")
            t = text(page)
            need(not [x for x in ("1等", "2等", "3等", "抽選", "確率", "当てよう") if x in t], f"{L}: 抽選のことを書かない {[x for x in ('1等', '2等', '3等', '抽選', '確率', '当てよう') if x in t]}")
            rules(page, L, "feb")
            row = flat(page.inner_text("#prizes")).replace("¥◆XTP", "", 1)
            need(page.locator("#prizes li").count() == 1 and row == flat("はずれなし 2,000円引き ¥10,000 以上の買い切りに使えます ∞"), f"{L}: 賞の一覧 1 行 {row}")
            need(same_lines(lines(page, "#prizes .pz-txt > span"), ["¥10,000 以上の買い切りに使えます"]), f"{L}: 賞の一覧の説明は 1 行 {lines(page, '#prizes .pz-txt > span')}")
            layout(page, L)
            page.evaluate("document.querySelectorAll('details.fold').forEach((d) => { d.open = false; })")
            kit.shot(page, f"feb{w}_first")
            watch(page, url)
            j = spin(page)
            need(seen(page, "#msg") == flat(T_ZERO[False]), f"{L}: リーチは出さない {seen(page, '#msg')}")
            ticket(page, L, 0, j["best"], bulk=False)
            layout(page, f"{L} 券")
            clean(page, L)
            page.context.close()


def part_clock(kit: Kit) -> None:
    with server("ny", "seq:0") as url:
        a, b, c = kit.page(390, url), kit.page(390, url), kit.page(390, url)   # 見る前・今日は終わり・見終わって回す前
        play(b, url)
        goto(c, url, "locked")
        watch(c, url)
        now = dev(url, "skip?ms=0")["now"]
        ms = int(datetime(2027, 1, 2, tzinfo=JST).timestamp() * 1000) - now - 6000
        dev(url, f"skip?ms={ms}")
        goto(a, url, "locked")
        goto(b, url, "over")
        c.evaluate("localStorage.setItem('mkt_slot_ready', String(Date.now() + 2 * 86400000))")
        goto(c, url, "ready")
        top_text(a, "1/1 23:59（見る前）", "ny", 1)
        unfold = "document.querySelectorAll('details.fold').forEach((d) => { d.open = true; })"
        a.evaluate(unfold)
        rules(a, "1/1 23:59", "ny")
        need(seen(b, "#msg") == T_DONE and button(b)[0] == B_NEXT, "1/1 23:59（今日は終わり）")
        a.wait_for_function("document.querySelector('#chips').innerText.includes('毎日1回')", timeout=20000)
        top_text(a, "0 時をまたいだ（見る前）", "day", 1)
        rules(a, "0 時をまたいだ", "day")
        need(a.locator("#prizes").evaluate("(e) => e.textContent").count("ふだん") == 0, "0 時をまたいだ: 賞の一覧の確率も、ふだんに")
        wait_view(b, "locked", timeout=20000)
        need(button(b) == (B_PLAY, True) and b.is_visible("#ticket") and seen(b, "#msg") == "", "0 時をまたいだ（今日は終わり）: また回せる・券はそのまま")
        c.wait_for_function("document.querySelector('#chips').innerText.includes('毎日1回')", timeout=20000)
        need(button(c) == (B_SPIN, True), "0 時をまたいだ（回す前）: 見直さずに回せる")
        top_text(c, "0 時をまたいだ（回す前）", "day", 1)
        for x in (a, b, c):
            clean(x, "0 時をまたいだ")
            x.context.close()
    # 端末の日付が 1 日ずれている: 決まりは、API の日付で出す
    with server("ny", "seq:0") as url:
        for off, day in ((1, "ny"), (-1, "day")):
            if day == "day":
                dev(url, f"skip?ms={DAY}")
            page = kit.page(390, url)
            page.add_init_script("(() => { const D = Date, s = %d; window.Date = new Proxy(D, { construct: (t, a) => a.length ? new t(...a) : new t(t.now() + s), get: (t, k) => k === 'now' ? () => t.now() + s : t[k] }); })();" % (off * DAY))
            goto(page, url, "locked")
            page.evaluate(unfold)
            real, dev_day = md(dev(url, "skip?ms=0")["now"]), md(page.evaluate("Date.now()"))
            need(real != dev_day, f"端末の日付が {dev_day}・本当は {real}（検査の前提）")
            rules(page, f"端末の日付が {dev_day}・本当は {real}", day)
            clean(page, "端末の日付のずれ")
            page.context.close()
    # 端末の時計が 3 分進んでいる: 0 時（端末）に聞き直しても、まだ前の日 → 始まるまで聞き直す
    with server("pre") as url:
        st = datetime.fromisoformat(json.loads(urllib.request.urlopen(url + "/assets/market-campaign.json").read())["slot"]["start"]).timestamp()
        page = kit.page(390, url)
        page.clock.install(time=st - 20)
        goto(page, url, "closed")
        need(button(page) == (B_CLOSED, False) and seen(page, "#msg") == T_CLOSED, "始まる前: お休み中")
        page.clock.run_for(23000)
        page.wait_for_timeout(300)
        need(page.get_attribute("#slot", "data-view") == "closed", "端末の時計が進んでいて、まだ始まっていない: そのまま")
        dev(url, f"skip?ms={DAY}")
        page.clock.run_for(21000)
        wait_view(page, "locked")
        need(button(page) == (B_PLAY, True), "始まる前から開いたまま → 始まる")
        clean(page, "始まる前")
        page.context.close()


SETHIDDEN = """(h) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => h });
  document.dispatchEvent(new Event('visibilitychange')); }"""


def part_video(kit: Kit) -> None:
    with server("ny", "seq:0") as url:
        page = kit.page(390, url, video="real")
        goto(page, url, "locked")
        need(round(page.evaluate("document.querySelector('video').duration")) == 30, "動画: 30 秒・読み込めている")
        t0 = time.time()
        page.click("#spin")
        wait_view(page, "watching")
        page.wait_for_function("document.querySelector('video').currentTime > 1")
        need(not page.evaluate("document.querySelector('video').muted"), "動画: 音あり")
        m = re.fullmatch(r"あと(\d+)秒で回せます", button(page)[0])
        need(bool(m) and 26 <= int(m.group(1)) <= 30, f"動画: {button(page)[0]}")
        kit.shot(page, "video_playing")
        page.evaluate("document.querySelector('#spin').click()")
        need(page.get_attribute("#slot", "data-view") == "watching" and not button(page)[1], "動画: 再生中のボタンは押せない")
        page.click("#sound")
        need(page.evaluate("document.querySelector('video').muted") and seen(page, "#sound") == "音：オフ", "動画: 音のボタンで消える")
        page.click("#sound")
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
        page.wait_for_timeout(500)
        need(not page.is_visible("#screen"), "動画: 終わったら機械に戻る")
        page.reload(wait_until="networkidle")
        need(wait_view(page, "ready", "locked") == "ready", "動画: 見終わったあとに読み直しても、見直さずに回せる")
        spin(page)
        need(page.is_visible("#ticket"), "動画: 券まで（API の時計は進めていない）")
        clean(page, "動画")
        page.context.close()


VIDEOS = re.findall(r"'([a-z0-9-]+)'", re.search(r"const VIDEOS = \[(.*?)\]", (ROOT / "slot/index.html").read_text(encoding="utf-8")).group(1))
NOW_VIDEO = "(document.querySelector('video').getAttribute('src') || '').replace(/^.*slot-|\\.mp4$/g, '')"
DAY_MS = 86400000


def part_order(kit: Kit) -> None:
    """同じ人が毎日来たとき: 上から順に 1 本ずつ・全部見るまで同じ物は出ない・途中でやめたら同じ物から・覚えられない端末は日替わり"""
    n = len(VIDEOS)
    for v in VIDEOS:
        need((ROOT / f"assets/video/slot-{v}.mp4").stat().st_size > 100000 and (ROOT / f"assets/video/slot-{v}.jpg").exists(), f"順番: {v} の動画と最初のコマがある")
    with server("on", "0") as url:
        page = kit.page(390, url)
        goto(page, url, "locked")
        first = page.evaluate(NOW_VIDEO)
        page.reload(wait_until="networkidle")
        wait_view(page, "locked")
        need(first == page.evaluate(NOW_VIDEO) == VIDEOS[0], f"順番: 見る前に読み直しても、1 本目のまま（{first}）")
        got = []
        for i in range(n + 2):
            wait_view(page, "locked")
            got.append(page.evaluate(NOW_VIDEO))
            watch(page, url)
            need(json.loads(page.evaluate("localStorage.getItem('mkt_slot_videos')"))[-1] == got[-1], f"順番: {i + 1} 日目に見た物を覚える（{got[-1]}）")
            spin(page)
            dev(url, f"skip?ms={DAY_MS}")
            page.reload(wait_until="networkidle")
        need(got[:n] == VIDEOS, f"順番: {n} 日、上から順に別の動画（{got[:n]}）")
        need(got[n:] == VIDEOS[:2], f"順番: 全部見たら、最初に見た物から（{got[n:]}）")
        # あとから足した動画（まだ見ていない物）は、先に出る
        page.evaluate("localStorage.setItem('mkt_slot_videos', JSON.stringify(%s))" % json.dumps([v for v in VIDEOS if v != VIDEOS[4]] + ["mukashi"]))
        page.reload(wait_until="networkidle")
        wait_view(page, "locked")
        need(page.evaluate(NOW_VIDEO) == VIDEOS[4], "順番: まだ見ていない物が先・無くなった動画の名前は気にしない")
        page.evaluate("localStorage.setItem('mkt_slot_videos', '{こわれた')")
        page.reload(wait_until="networkidle")
        wait_view(page, "locked")
        need(page.evaluate(NOW_VIDEO) == VIDEOS[0], "順番: 記録が壊れていたら、はじめから")
        clean(page, "順番")
        page.context.close()

        page = kit.page(390, url)
        page.add_init_script("Storage.prototype.setItem = () => { throw new Error('x'); };")
        goto(page, url, "locked")
        want = VIDEOS[page.evaluate("Math.floor((Date.now() + 9 * 3600e3) / 864e5)") % n]
        need(page.evaluate(NOW_VIDEO) == want, f"順番: 覚えられない端末は日替わり（{want}）")
        page.context.close()


def part_tail(kit: Kit) -> None:
    """30 秒より長い動画: 30 秒で回せる・続きは流れたまま・回したら止まる・最後まで見たら機械に戻る"""
    v = "document.querySelector('video')"
    with server("on", "0") as url:
        for end in (False, True):
            L = "続き（最後まで）" if end else "続き（途中で回す）"
            page = kit.page(390, url, video="real")
            page.add_init_script("if (!localStorage.getItem('mkt_slot_videos')) localStorage.setItem('mkt_slot_videos', '[\"intro\",\"xtp6\"]');")
            goto(page, url, "locked")
            need(page.evaluate(NOW_VIDEO) == "spike" and page.evaluate(f"{v}.duration") > 35, f"{L}: 30 秒より長い動画")
            t0 = time.time()
            page.click("#spin")
            wait_view(page, "ready", timeout=45000)
            need(29.5 <= time.time() - t0 <= 34, f"{L}: 30 秒で回せる（{time.time() - t0:.1f} 秒）")
            page.wait_for_timeout(700)
            a = page.evaluate(f"{v}.currentTime")
            need(a > 30 and not page.evaluate(f"{v}.paused") and page.is_visible("#screen") and button(page) == (B_SPIN, True), f"{L}: 動画は流れたまま、ボタンは押せる")
            need(seen(page, "#msg") == T_MORE and not page.is_visible("#vplay"), f"{L}: 文 {seen(page, '#msg')}")
            layout(page, L)
            page.evaluate(SETHIDDEN, True)
            page.wait_for_timeout(200)
            need(page.evaluate(f"{v}.paused"), f"{L}: 別タブにしたら止まる")
            page.evaluate(SETHIDDEN, False)
            page.wait_for_timeout(500)
            need(not page.evaluate(f"{v}.paused"), f"{L}: 戻ったら続きから")
            if end:
                page.wait_for_function("document.querySelector('#slot').dataset.tail === undefined", timeout=20000)
                page.wait_for_timeout(500)
                need(not page.is_visible("#screen") and seen(page, "#msg") == "" and button(page) == (B_SPIN, True), f"{L}: 機械に戻る・文は消える")
            else:
                kit.shot(page, "video_tail")
            spin(page)
            need(page.evaluate(f"{v}.paused") and not page.is_visible("#screen") and page.is_visible("#ticket"), f"{L}: 回したら動画は止まる・券まで")
            need("slot_video_end" in events(page), f"{L}: 見た数に入る")
            clean(page, L)
            page.context.close()


def part_novideo(kit: Kit) -> None:
    with server("ny", "seq:0") as url:
        page = kit.page(360, url, video="none")
        page.allow = ("404",)
        goto(page, url, "locked")
        t0 = time.time()
        page.click("#spin")
        page.wait_for_function("document.querySelector('#msg').innerText.includes('読み込めませんでした')")
        need(seen(page, "#msg") == T_NOVIDEO, "動画なし: 文")
        need(bool(re.fullmatch(r"あと\d+秒で回せます", button(page)[0])), "動画なし: あと◯秒")
        layout(page, "動画なし")
        kit.shot(page, "novideo")
        wait_view(page, "ready", timeout=40000)
        need(29 <= time.time() - t0 <= 33, f"動画なし: 30 秒で回せる（{time.time() - t0:.1f} 秒）")
        need(seen(page, "#msg") == "", "動画なし: 回せるようになったら文が消える")
        spin(page)
        need(bool(CODE.match(seen(page, "#tCode"))), "動画なし: 券まで")
        need("slot_video_end" not in events(page), "動画なし: 最後まで見た数には入れない")
        clean(page, "動画なし")
        page.context.close()


def part_trouble(kit: Kit) -> None:
    for camp, w in (("off", 360), ("off", 390), ("off", 1280), ("out", 390), ("pre", 360)):
        with server(camp) as url:
            L = f"お休み中（{camp}・{w}）"
            page = kit.page(w, url)
            goto(page, url, "closed")
            t = text(page)
            need(seen(page, "#msg") == flat(T_CLOSED) and button(page) == (B_CLOSED, False), f"{L}: 文とボタン")
            need("円引き" not in t and "はずれなし" not in t and "確率" not in t and not page.is_visible(".folds") and not page.is_visible(".left"), f"{L}: 値引きをうたわない")
            need(seen(page, "h1") == flat(T_TITLE) and page.is_visible("#machine"), f"{L}: 題と機械は見える")
            page.evaluate("document.querySelector('#lever').click()")
            need(page.get_attribute("#slot", "data-view") == "closed", f"{L}: レバーでも始まらない")
            layout(page, L)
            if camp == "off":
                kit.shot(page, f"closed{w}")
            held = {"rank": 1, "code": "SLOT-ABCD2345", "expiresAt": int(time.time() * 1000) + 2 * DAY, "amountOff": 20000, "tier": 1, "only": "xtp3_full"}

            def with_ticket(route):
                j = route.fetch().json()
                j["best"] = held  # noqa: B023
                route.fulfill(json=j)
            page.route("**/api/slot?*", with_ticket)
            page.reload(wait_until="networkidle")
            wait_view(page, "closed")
            need(held["code"] in text(page) and page.is_visible("#tNote") == (camp != "off"), f"{L}: 配った券は見える・「押すだけで入る」は効くときだけ")
            layout(page, f"{L}＋券")
            clean(page, L)
            page.context.close()

    with server("ny", "seq:0") as url:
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
        wait_view(page, "failed")
        need(button(page) == (B_FAIL, False) and seen(page, "#msg") == T_NET and "円引き" not in text(page), "つながらない（開いたとき）")
        layout(page, "つながらない")
        kit.shot(page, "failed")
        page.evaluate("localStorage.mkt_slot = JSON.stringify({ code: 'SLOT-ABCD2345', expiresAt: Date.now() + 86400000, amountOff: 5000, tier: 3, only: null })")
        page.reload(wait_until="networkidle")
        wait_view(page, "failed")
        need("SLOT-ABCD2345" in text(page), "つながらない: 覚えている券は見せる")
        layout(page, "つながらない＋券")
        page.evaluate("localStorage.removeItem('mkt_slot')")
        mode["GET"] = None
        page.goto(url + "/slot/", wait_until="commit")
        page.wait_for_selector("#spin")
        page.reload(wait_until="networkidle")
        wait_view(page, "locked")

        for label, answer, want in (("つながらない", "down", T_NET), ("サーバーの不調", (500, {"ok": False, "error": "server_error"}), T_NET)):
            mode["start"] = answer
            page.click("#spin")
            page.wait_for_function("(t) => document.querySelector('#msg').innerText.replace(/\\s/g, '') === t", arg=want)
            need(page.get_attribute("#slot", "data-view") == "locked" and button(page) == (B_PLAY, True) and page.evaluate("document.querySelector('video').paused"), f"{label}（見始め）: 動画を止めて知らせる")
            page.wait_for_timeout(300)
        mode["start"] = (429, {"ok": False, "error": "ip_limit"})
        page.click("#spin")
        wait_view(page, "ip")
        need(seen(page, "#msg") == T_IP and button(page) == (B_NEXT, False), "回線の上限")
        layout(page, "回線の上限")
        kit.shot(page, "ip")
        mode["start"] = None

        page.reload(wait_until="networkidle")
        wait_view(page, "locked")
        watch(page, url)
        for label, answer, want in (("発行の失敗", (503, {"ok": False, "error": "try_again"}), T_FAIL), ("つながらない（回したとき）", "down", T_NET)):
            mode["spin"] = answer
            page.click("#spin")
            page.wait_for_function("(t) => document.querySelector('#msg').innerText.replace(/\\s/g, '') === t", arg=flat(want))
            need(page.get_attribute("#slot", "data-view") == "ready" and button(page) == (B_SPIN, True) and flat("今日の残り 1 回") in seen(page, ".left"), f"{label}: 見直さずにもう一度回せる")
            layout(page, label)
        kit.shot(page, "spin_failed")
        mode["spin"] = (409, {"ok": False, "error": "too_early", "waitMs": 2500})
        page.click("#spin")
        page.wait_for_function("document.querySelector('#msg').innerText.includes('最後まで')")
        need(seen(page, "#msg") == T_EARLY and bool(re.fullmatch(r"あと\d+秒で回せます", button(page)[0])), "早すぎる: 文と、あと◯秒")
        page.wait_for_function("document.querySelector('#spin').innerText.includes('スロットを回す')")
        mode["spin"] = (409, {"ok": False, "error": "too_early", "waitMs": None})
        page.click("#spin")
        wait_view(page, "locked")
        need(seen(page, "#msg") == T_EARLY, "見始めた記録が無い: 動画からやり直し")
        layout(page, "早すぎる")
        mode["spin"] = None
        watch(page, url)
        code = spin(page)["best"]["code"]
        # 別のタブで回していた（この窓はまだ回せるつもり）
        page.evaluate("localStorage.setItem('mkt_slot_ready', String(Date.now() + 600000))")
        mode["GET"] = (200, {"ok": True, "closed": False, "left": 1, "best": None, "gone": None, "nextAt": 0, "amountOff": 2000, "minAmount": 10000, "videoSec": 30, "tiers": [], "boost": False})
        page.reload(wait_until="networkidle")
        wait_view(page, "ready")
        mode["GET"] = None
        page.click("#spin")
        wait_view(page, "over")
        need(code in text(page) and seen(page, "#msg") == T_DONE, "別のタブで回していた（limit）→ 券と、今日は終わり")
        clean(page, "つながらない")
        page.context.close()

    # 読み込みの間: 額や等を先に見せない
    with server("ny", "seq:0", delay=1500) as url:
        page = kit.page(390, url)
        page.goto(url + "/slot/", wait_until="domcontentloaded")
        page.wait_for_timeout(300)
        need(page.get_attribute("#slot", "data-view") == "loading" and button(page) == (B_WAIT, False) and not page.is_visible(".headline"), "読み込みの間: 準備中…・見出しはまだ出さない")
        y = page.evaluate("document.querySelector('#machine').getBoundingClientRect().top")
        wait_view(page, "locked")
        need(abs(y - page.evaluate("document.querySelector('#machine').getBoundingClientRect().top")) < 1, "読み込みのあと、機械の場所がずれない")
        page.context.close()


def part_keys(kit: Kit) -> None:
    with server("ny", "seq:1,0") as url:
        page = kit.page(1280, url, reduced_motion="reduce")
        goto(page, url, "locked")
        focus = "(() => { const e = document.activeElement; return e ? e.id || e.className || e.tagName : ''; })()"
        path = []
        for _ in range(8):
            page.keyboard.press("Tab")
            path.append(page.evaluate(focus))
            if path[-1] == "spin":
                break
        need(path[-1] == "spin" and "lever" in path, f"キーボード: レバー → ボタンへ進める {path}")
        need(page.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none", "キーボード: 今いる所の枠が見える")
        with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST"):
            page.keyboard.press("Enter")
        dev(url, "skip?ms=30000")
        wait_view(page, "ready")
        need(page.evaluate(focus) == "spin", "キーボード: 見終わっても同じボタンにいる")
        need(seen(page, "#live") == "スロットを回す", "読み上げ: 回せるようになった")
        need(page.evaluate("getComputedStyle(document.querySelector('.bulb')).animationName") == "none", "動きを減らす: 電球が止まっている")
        page.evaluate("window.__n = 0; for (const k of ['fillRect', 'ellipse']) { const f = CanvasRenderingContext2D.prototype[k]; CanvasRenderingContext2D.prototype[k] = function (...a) { window.__n++; return f.apply(this, a); }; } 0")
        t0 = time.time()
        page.keyboard.press("Enter")
        page.wait_for_selector("#stamp.on")
        need(time.time() - t0 < 1.0, "動きを減らす: リールは回さず結果を出す")
        wait_view(page, "over")
        page.wait_for_timeout(400)
        need(page.evaluate("window.__n") == 0 and not page.locator("#flash.on, .machine.shake, #scrim.on").count(), "動きを減らす: 1等でも紙吹雪・光・揺れ・暗転なし")
        need(seen(page, "#live") == flat(T_STAMP[1]), f"読み上げ: {page.inner_text('#live')}")
        need(page.evaluate(focus) == "spin", "キーボード: 回したあとも同じボタンにいる")
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        need(page.evaluate(focus) == "copy", "キーボード: 音 → コピー")
        page.keyboard.press("Tab")
        need(page.evaluate(focus) == "buyFull", "キーボード: 次は買うボタン")
        clean(page, "キーボード")
        page.context.close()
        # レバー
        page = kit.page(390, url)
        goto(page, url, "locked")
        with page.expect_response(lambda r: "/api/slot" in r.url and r.request.method == "POST"):
            page.click("#lever")
        dev(url, "skip?ms=30000")
        need(wait_view(page, "ready") == "ready", "レバー: 見る前に引くと、動画が始まる")
        page.click("#lever")
        need(page.locator("#lever.pulled").count() == 1, "レバー: 下がる")
        wait_view(page, "over")
        need(page.is_visible("#ticket"), "レバーで回せる")
        clean(page, "レバー")
        page.context.close()


SLOTS = """() => Object.fromEntries([...document.querySelectorAll('a[href*="/api/buy/"]')].map((a) => { const u = new URL(a.href);
  return [u.pathname.split('/').pop() + (u.searchParams.get('promo') ? '?promo' : ''), u.searchParams.get('slot')]; }))"""


def slots_of(page) -> dict:
    return page.evaluate(SLOTS)


def part_coupon(kit: Kit) -> None:
    vers = {f: re.findall(r"coupon\.js\?v=(\w+)", (ROOT / f).read_text(encoding="utf-8")) for f in ("index.html", "xtp3/index.html", "spike/index.html", "slot/index.html")}
    need(all(len(v) == 1 for v in vers.values()) and len({v[0] for v in vers.values()}) == 1, f"coupon.js: 4 ページが同じ版を 1 回ずつ読む {vers}")
    with server("on") as url:
        page = kit.page(1280, url)
        code = play(page, url)["best"]["code"]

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
        wait_view(page, "over")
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
            m = re.fullmatch(r"(ny|day)(\d+)", part)
            if m:
                part_day(kit, m.group(1), int(m.group(2)))
            else:
                globals()["part_" + part](kit)
        kit.browser.close()
    print(f"\n{'NG ' + str(len(bad)) + ' 件' if bad else 'すべて OK'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

# Version History
# - ver2.3 (2026-12-27): 残り時間が 10 時間を切ると 1 桁（9:17:22）になるのを正しい表示として扱う（14 時より後に流すと落ちていた）
# - ver2.2 (2026-12-26): 紹介動画の順番（order）と、30 秒より長い動画の続き（tail）
# - ver2.1 (2026-12-26): 見せる前のレビューの直し 8 つ（値段の上の 2 行・お年玉の行・賞の一覧は 2 行・前の札の行と ¥2,000・決まりは 1/1 と 1/2 からと抽選しない日で替わる）。行を分ける所まで見る
# - ver2.0 (2026-12-26): 抽選と前の画面（黒×金）に合わせて作り直し（文は market-slot-lottery-plan.md の 4-2）。先に回した順の筋書きは消した
# - ver1.2 (2026-12-25): 毎日回せる形（今日の分・今日は回した・額の大きい方）と 1/1 の先着（ny360／ny390／ny1280・clock）
# - ver1.1 (2026-12-24): coupon.js はページが自分で読む（差し込むのをやめた）・4 ページの版がそろっているか
# - ver1.0 (2026-12-24): 新規（スロット B のページと coupon.js）
