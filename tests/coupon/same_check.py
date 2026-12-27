"""スイッチが off のとき、今の画面（main）と 1 画素も変わらないかを確かめる。

使い方:
    git archive main | tar -x -C <main を出したフォルダ>
    uv run --no-project --with playwright --with pillow python tests/coupon/same_check.py --base <main を出したフォルダ> --out <フォルダ>
    … --width 390 --page xtp3   1 つの幅・1 つのページだけ（同時に走らせると速い）
トップ・/xtp3/・/spike/ × off・期間の外・始まる前（on だが、あした始まる）・設定が読めない を、360・390・1280 でページ全体を撮って比べる。
両方を同じサーバー・同じ時刻・動きなしで撮る。外は書体と React・Babel・Tailwind だけ読む（計測と動画は止める）。
"""
from __future__ import annotations

import argparse
import functools
import http.server
import io
import json
import sys
import threading
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PAGES = {"top": "/", "xtp3": "/xtp3/", "spike": "/spike/"}
# 撮るたびに絵の縮め方や角の丸みがゆれないように（GPU を使わない・絵を後回しにしない・全部描いてから撮る）
FLAGS = ["--disable-gpu", "--disable-gpu-rasterization", "--disable-checker-imaging", "--disable-partial-raster", "--disable-lcd-text",
         "--disable-threaded-animation", "--disable-threaded-scrolling", "--run-all-compositor-stages-before-draw", "--disable-skia-runtime-opts", "--num-raster-threads=1"]
OPEN = ("https://unpkg.com/", "https://cdn.tailwindcss.com/", "https://fonts.googleapis.com/", "https://fonts.gstatic.com/")
SW = json.loads((ROOT / "assets/market-campaign.json").read_text(encoding="utf-8"))
TOMORROW = (datetime.now(timezone(timedelta(hours=9))) + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00+09:00")
CLOSED = {"ok": True, "closed": True, "start": TOMORROW, "end": None, "daily": 1, "left": 1, "stock": {}, "best": None, "gone": None, "nextAt": 0,
          "amountOff": 2000, "minAmount": 10000, "videoSec": 30, "tiers": [], "boost": False}
_seen: dict[str, tuple[int, bytes, dict]] = {}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # noqa: D102
        pass


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 256   # 既定の 5 だと、同時に走らせたときに絵を読み落とす


def serve(folder: Path) -> str:
    s = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_address[1]}"


def gate(url: str):
    def f(route):
        u = route.request.url
        if u.startswith(url + "/api/slot"):   # 始まっていない間の API の返り（main の画面も新しい画面も同じ物を受け取る）
            route.fulfill(json=CLOSED)
            return
        if u.startswith((url, "data:", "blob:")):
            route.fallback()
            return
        if not u.startswith(OPEN):
            route.fulfill(status=200, body="", content_type="text/html" if route.request.resource_type == "document" else "text/javascript")
            return
        if u not in _seen:
            ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": ua}), timeout=30) as r:
                _seen[u] = (200, r.read(), {"content-type": r.headers.get("content-type", "text/plain"), "access-control-allow-origin": "*"})
        st, body, h = _seen[u]
        route.fulfill(status=st, body=body, headers=h)
    return f


def shot(browser, url: str, where: str, w: int, sw=None) -> Image.Image:
    """読めなかった絵があれば撮り直す（3 回まで）。それでもだめなら止める＝比べない"""
    for _ in range(3):
        im, broken = take(browser, url, where, w, sw)
        if not broken:
            return im
    raise SystemExit(f"絵が読めない: {where} {broken[:3]}")


def take(browser, url: str, where: str, w: int, sw=None):
    page = browser.new_page(viewport={"width": w, "height": 900}, locale="ja-JP", timezone_id="Asia/Tokyo", reduced_motion="reduce")
    page.route("**/*", gate(url))
    if sw:
        page.route("**/assets/market-campaign.json*", sw)
    page.goto(url + where, wait_until="networkidle")
    if where == "/":
        page.wait_for_selector("#tools li", timeout=60000)
    page.add_style_tag(content="*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}")
    page.evaluate("""async () => {
      document.querySelectorAll('img[loading=lazy]').forEach((i) => { i.loading = 'eager'; });
      for (let y = 0; y < document.documentElement.scrollHeight; y += 700) { scrollTo({ top: y, behavior: 'instant' }); await new Promise((r) => setTimeout(r, 25)); }
      scrollTo({ top: 0, behavior: 'instant' });
      await document.fonts.ready;
      await Promise.all([...document.images].map((i) => i.decode().catch(() => {})));
    }""")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    broken = page.evaluate("[...document.images].filter((i) => i.currentSrc.startsWith(location.origin) && !i.naturalWidth).map((i) => i.currentSrc)")
    im = Image.open(io.BytesIO(page.screenshot(full_page=True))).convert("RGB")
    page.close()
    return im, broken


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="main を出したフォルダ")
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, choices=[360, 390, 1280])
    ap.add_argument("--page", choices=list(PAGES))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    old, new = serve(Path(a.base)), serve(ROOT)
    bad = 0
    past = json.loads(json.dumps(SW))
    past["on"] = True
    for k in ("bulk", "slot"):
        past[k].update(on=True, start="2026-01-01T00:00:00+09:00", end="2026-01-02T00:00:00+09:00")
    pre = json.loads(json.dumps(past))
    for k in ("bulk", "slot"):
        pre[k].update(start=TOMORROW, end="2099-01-01T00:00:00+09:00")
    off = dict(SW, on=False)
    states = {
        "off": lambda r: r.fulfill(json=off),
        "期間の外": lambda r: r.fulfill(json=past),
        "始まる前": lambda r: r.fulfill(json=pre),
        "設定が読めない": lambda r: r.fulfill(status=404, body=""),
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="chrome", args=FLAGS)
        for w in [a.width] if a.width else [360, 390, 1280]:
            for name, where in ([(a.page, PAGES[a.page])] if a.page else PAGES.items()):
                base = shot(browser, old, where, w)
                again = shot(browser, old, where, w)
                need_same = ImageChops.difference(base, again).getbbox() if base.size == again.size else "大きさが違う"
                print(("OK  " if need_same is None else "NG  ") + f"{w} {name}: 撮り方がゆれない（main どうし） {need_same or ''}", flush=True)
                bad += need_same is not None
                for s, sw in states.items():
                    im = shot(browser, new, where, w, sw)
                    box = ImageChops.difference(base, im).getbbox() if base.size == im.size else f"大きさ {base.size} → {im.size}"
                    print(("OK  " if box is None else "NG  ") + f"{w} {name} {s}: main との差 0（{im.size[0]}×{im.size[1]}） {box or ''}", flush=True)
                    if box is not None:
                        bad += 1
                        base.save(out / f"{w}_{name}_main.png")
                        im.save(out / f"{w}_{name}_{list(states).index(s)}.png")
        browser.close()
    print(f"\n{'NG ' + str(bad) + ' 件' if bad else 'すべて OK'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

# Version History
# - ver1.3 (2026-12-27): 手元のサーバーが混むと絵を読み落として NG になっていた → 受け付けを 256 に・読めない絵があれば撮り直す
# - ver1.2 (2026-12-26): /slot/ を外す（作り直したので main と違う）・API の返りを抽選の形に
# - ver1.1 (2026-12-25): /slot/（お休み中）と「始まる前」を足す
# - ver1.0 (2026-12-24): 新規
