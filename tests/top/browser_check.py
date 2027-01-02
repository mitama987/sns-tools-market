"""トップを実際の Chrome で開いて確かめる（360px〜1280px）。

使い方:
    uv run --no-project --with playwright python tests/top/browser_check.py --out <フォルダ>
    … --url https://market.youpapatools.com/   本番を見る（計測は ?notrack=1 で止める）
    … --shots-only --prefix before            撮るだけ
ブラウザは PC に入っている Chrome を使う（playwright install はしない）。
"""
from __future__ import annotations

import argparse
import functools
import http.server
import sys
import threading
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
N_TILES, N_SHELVES, COLS_LG = 16, 5, 8
EXPECT = {  # data-pid → 棚のカードのボタンの data-cta（上から）
    "spike": ["free", "paid"],
    "set": ["product_page"],
    "affilia": ["free"],
    "xdiag": ["free"],
    "irodori": ["waitlist"],
    "bsky": [], "fb": [], "ameblo": [],  # 販売お休み中
    "relist": ["free", "paid"],
    "shift": ["sample", "sample"],
    "shorts": ["external"],
}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # noqa: D102
        pass


def serve() -> tuple[http.server.ThreadingHTTPServer, str]:
    h = functools.partial(Quiet, directory=str(ROOT))
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)  # 0 = 空いているポート
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_address[1]}/"


JS = """() => {
  const q = (s, r) => [...(r || document).querySelectorAll(s)];
  const vis = (e) => { const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0; };
  const tiles = q('#tools li');
  const rows = {};
  tiles.forEach((t) => { const y = Math.round(t.getBoundingClientRect().top); rows[y] = (rows[y] || 0) + 1; });
  const cards = q('article[id^="p-"]').map((a) => {
    const tag = a.querySelector('.border-l-4, .border-dashed');
    return {
      id: a.id.slice(2), shelf: a.closest('section').id,
      top: Math.round(a.getBoundingClientRect().top), tag: Math.round(tag.getBoundingClientRect().top),
      tagH: Math.round(tag.getBoundingClientRect().height),
      ctas: q('a.h-11', a).map((x) => x.dataset.cta), text: a.innerText,
    };
  });
  return {
    over: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    tiles: tiles.length, rows: Object.values(rows), cards,
    shelves: q('section[id^="shelf-"]').length,
    dialogs: q('[role=dialog]').length, open: q('[aria-expanded=true]').length,
    faqs: q('#faq li').length,
    broken: q('img').filter((i) => i.complete && !i.naturalWidth).map((i) => i.src),
    clipped: q('#tools li div, article a.h-11, nav a').filter((e) => vis(e) && e.scrollWidth > e.clientWidth + 1).map((e) => e.innerText.slice(0, 40)),
  };
}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--out", required=True)
    ap.add_argument("--prefix", default="after")
    ap.add_argument("--shots-only", action="store_true")
    ap.add_argument("--part", choices=["360", "390", "768", "1024", "1280", "moves"], help="1 つだけ回す（6 つを同時に走らせると速い）。付けなければ全部")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    server = None
    url = a.url
    if not url:
        server, url = serve()
    bad: list[str] = []

    def need(ok: bool, what: str) -> None:
        print(("OK  " if ok else "NG  ") + what)
        if not ok:
            bad.append(what)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="chrome")

        def open_page(w: int, when: str | None = None):
            page = browser.new_page(viewport={"width": w, "height": 900}, locale="ja-JP", timezone_id="Asia/Tokyo")
            errs: list[str] = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text else None)
            page.route("**/*googletagmanager.com/**", lambda r: r.abort())
            page.route("**/*clarity.ms/**", lambda r: r.abort())
            if when:
                page.clock.set_fixed_time(datetime.fromisoformat(when))
            page.goto(url + "?notrack=1", wait_until="networkidle")
            page.wait_for_selector("#tools li", timeout=60000)
            page.evaluate("document.querySelectorAll('img[loading=lazy]').forEach((i) => { i.loading = 'eager'; })")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(600)
            return page, errs

        for w in [x for x in (360, 390, 768, 1024, 1280) if a.part in (None, str(x))]:
            page, errs = open_page(w)
            page.screenshot(path=str(out / f"{a.prefix}_{w}.png"), full_page=True)
            if a.shots_only:
                page.close()
                continue
            d = page.evaluate(JS)
            need(d["over"] <= 0, f"{w}: 横はみ出し {d['over']}")
            need(not errs, f"{w}: コンソールエラー {errs}")
            need(d["tiles"] == N_TILES, f"{w}: マス {d['tiles']}")
            need(len(d["cards"]) == N_TILES, f"{w}: カード {len(d['cards'])}")
            need(d["shelves"] == N_SHELVES, f"{w}: 棚 {d['shelves']}")
            need(d["dialogs"] == 0 and d["open"] == 0, f"{w}: (i) と FAQ は最初ぜんぶ閉じている")
            need(d["faqs"] == 7, f"{w}: FAQ {d['faqs']}")
            need(not d["broken"], f"{w}: 出ない絵 {d['broken']}")
            need(not d["clipped"], f"{w}: 切れている字 {d['clipped']}")
            for pid, ctas in EXPECT.items():
                c = next((x for x in d["cards"] if x["id"] == pid), None)
                need(bool(c) and c["ctas"] == ctas, f"{w}: {pid} の data-cta {c and c['ctas']}")
            if w == 1280:
                need(d["rows"] == [COLS_LG, N_TILES - COLS_LG], f"{w}: マスの段 {d['rows']}")
            line: dict = {}
            for c in d["cards"]:
                line.setdefault((c["shelf"], c["top"]), set()).add((c["tag"], c["tagH"]))
            need(all(len(v) == 1 for v in line.values()), f"{w}: 同じ段の値札の上端と高さがそろう")
            shift = next((c for c in d["cards"] if c["id"] == "shift"), {"text": ""})
            if datetime.now().timestamp() < datetime.fromisoformat("2027-02-01T00:00:00+09:00").timestamp():
                need("カフェ版 抽選中" in shift["text"], f"{w}: 抽選の札が出ている")
            # (i) を全部開いて、中身がカードからはみ出さないか
            over = page.evaluate("""async () => {
              const r = [];
              for (const a of document.querySelectorAll('article[id^="p-"]')) {
                a.querySelector('button').click();
                await new Promise((f) => setTimeout(f, 60));
                const g = a.querySelector('[role=dialog]');
                if (g.scrollHeight > g.clientHeight + 1) r.push(a.id + ' ' + g.scrollHeight + '/' + g.clientHeight);
              }
              return r;
            }""")
            print(f"--  {w}: (i) の中で縦に送る物 {over}")
            page.screenshot(path=str(out / f"{a.prefix}_{w}_info.png"), full_page=True)
            page.close()

        if not a.shots_only and a.part in (None, "moves"):
            page, _ = open_page(1280)
            page.click("header a[href='#shelf-other']")
            page.wait_for_timeout(1500)
            top = page.evaluate("document.getElementById('shelf-other').getBoundingClientRect().top")
            need(-5 <= top < 900, f"ナビから新しい棚へ飛べる（top {round(top)}）")
            page.click("#tools a[data-pid=shift]")
            page.wait_for_timeout(1500)
            need(page.url.endswith("#p-shift"), "シフト表のマスは棚のカードへ")
            page.close()
            page, _ = open_page(1280, "2027-02-01T00:00:00+09:00")
            page.click("#p-shift button")
            t = page.inner_text("#p-shift")
            need("抽選" not in t and "夜勤版: 希望の方が" in t, "2027-02-01 に抽選の札と行が消える")
            page.close()
        browser.close()
    if server:
        server.shutdown()
    print(f"\n{'NG ' + str(len(bad)) + ' 件' if bad else 'すべて OK'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

# Version History
# - ver1.0 (2026-12-23): 新規（トップに 7 つ足したとき）
# - ver1.1 (2027-01-02): 発信セットを足して 16 個に・幅 360 を足した
