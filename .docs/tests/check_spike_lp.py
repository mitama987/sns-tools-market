"""Spike の販売ページ（spike/index.html）の見本の確かめ。手元のサーバーで開いて、販売前・販売中の 2 状態を幅 1280 と 390 で撮る。

コマンド（Playwright は page-kit の環境を借りる。`playwright install` はしない）:
    （11_Market の一番上で）uv run python -m http.server <ポート>
    cd <page-kit> && uv run python <このファイルの絶対パス> --base http://127.0.0.1:<ポート>/spike/ --out <11_Market>/.docs/spike-lp

- 販売中の状態は、ファイルを書き換えずに、読み込むときだけ <html data-sale="before"> を "open" に替えて見る
- GA4（googletagmanager）は止めてから開く（確かめを数に入れない）
- 見ること: 横のはみ出し／1〜2 文字だけ次の行に落ちる所／見えている購入ボタンの数と行き先（ref.js の流入元つき）／
  販売前に押せる購入リンクが 0／コンソールのエラー
- 購入ボタンは押さない（押すと本番の Stripe に未払いの Checkout ができる）。行き先は印字だけ
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ORPHAN_JS = r"""
() => {
  const sel = 'h1,h2,h3,p,li,summary,.btn,b,.note,.safe,.status,.small,.label,.sub,.kicker,.csv-head';
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    if (el.closest('pre') || el.closest('[data-mk-footer]') || !el.offsetParent) continue;
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const tops = [];
    let n;
    while ((n = walker.nextNode())) {
      for (let i = 0; i < n.data.length; i++) {
        const ch = n.data[i];
        if (/\s/.test(ch)) continue;
        const r = document.createRange();
        r.setStart(n, i); r.setEnd(n, i + 1);
        const rect = r.getClientRects()[0];
        if (!rect) continue;
        tops.push({ top: Math.round(rect.top), ch });
      }
    }
    if (!tops.length) continue;
    const lines = [];
    for (const t of tops) {
      const last = lines[lines.length - 1];
      if (last && Math.abs(last.top - t.top) <= 4) last.s += t.ch;
      else lines.push({ top: t.top, s: t.ch });
    }
    if (lines.length > 1 && lines[lines.length - 1].s.length <= 2) {
      out.push({ tag: el.tagName, cls: el.className, lines: lines.map(l => l.s) });
    }
  }
  return out;
}
"""

STATE_JS = r"""
() => {
  const vis = el => !!el.offsetParent || el.getClientRects().length > 0;
  const buys = [...document.querySelectorAll('a[href*="/api/buy/"]')];
  const store = [...document.querySelectorAll('a[href*="chromewebstore.google.com"]')];
  return {
    sale: document.documentElement.dataset.sale,
    overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    buyVisible: buys.filter(vis).map(a => a.href),
    storeVisible: store.filter(vis).length,
    offVisible: [...document.querySelectorAll('.btn.is-off')].filter(vis).length,
    preTexts: [...document.querySelectorAll('.pre-sale')].filter(vis).map(e => e.innerText.replace(/\s+/g, ' ').trim()),
    robots: document.querySelector('meta[name="robots"]')?.content,
    h1: document.querySelector('h1').innerText,
  };
}
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    ok = True

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for state in ("before", "open"):
            for width, height in ((1280, 900), (390, 844)):
                ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
                ctx.add_init_script("try{localStorage.setItem('mkt_notrack','1')}catch(e){}")
                ctx.route("**/*googletagmanager.com/**", lambda r: r.abort())
                ctx.route("**/*google-analytics.com/**", lambda r: r.abort())
                if state == "open":
                    def swap(route):
                        resp = route.fetch()
                        body = resp.text().replace('<html lang="ja" data-sale="before">', '<html lang="ja" data-sale="open">', 1)
                        route.fulfill(response=resp, body=body)
                    ctx.route(lambda u: urlparse(u).path in ("/spike/", "/spike/index.html"), swap)
                pg = ctx.new_page()
                errors: list[str] = []
                pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                pg.on("pageerror", lambda e: errors.append(str(e)))
                resp = pg.goto(a.base + "?utm_source=lp-check", wait_until="networkidle")
                pg.evaluate("document.fonts.ready")
                st = pg.evaluate(STATE_JS)
                orphans = pg.evaluate(ORPHAN_JS)
                shot = a.out / f"spike-lp_{state}_{width}.png"
                pg.screenshot(path=str(shot), full_page=True)
                key = f"{state}_{width}"
                report[key] = {"status": resp.status if resp else None, **st, "orphans": orphans,
                               "errors": [e for e in errors if "googletagmanager" not in e and "ERR_FAILED" not in e],
                               "shot": str(shot), "bytes": shot.stat().st_size}
                bad = (st["overflowX"] > 0 or orphans or report[key]["errors"] or st["sale"] != state
                       or (state == "before" and (st["buyVisible"] or st["storeVisible"] or st["offVisible"] != 2))
                       or (state == "open" and (len(st["buyVisible"]) != 3 or st["offVisible"] != 0)))
                ok = ok and not bad
                ctx.close()
        browser.close()

    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("OK" if ok else "NG")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

# Version History
# - ver1.0 (2026-12-11): 新規。Spike の販売ページの見本（販売前・販売中 × 1280・390）の撮影と、はみ出し・1〜2 字落ち・購入ボタンの出し分けの確かめ
