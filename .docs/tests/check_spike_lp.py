"""Spike の販売ページ（spike/index.html）の見本の確かめ。手元のサーバーで開いて、販売前・販売中の 2 状態を幅 1280 と 390 で撮る。

コマンド（Playwright は page-kit の環境を借りる。`playwright install` はしない）:
    （11_Market の一番上で）uv run python -m http.server <ポート>
    cd <page-kit> && uv run python <このファイルの絶対パス> --base http://127.0.0.1:<ポート>/spike/ --out <11_Market>/.docs/spike-lp

- 2 つの状態は、ファイルを書き換えずに、読み込むときだけ <html data-sale="…"> を見たい方に替えて見る（ファイルが今どちらでも同じ）
- 頭の確かめ（ver1.1〜）: ファイルそのまま（＝本番に出る状態）で robots の noindex が無いか／og:url・canonical・og:image（手元で 200 か）／
  JSON-LD が読めて、価格が 10000 JPY で、評価・レビュー（aggregateRating・review）が入っていないか
- GA4（googletagmanager）は止めてから開く（確かめを数に入れない）
- 見ること: 横のはみ出し／1〜2 文字だけ次の行に落ちる所／見えている購入ボタンの数と行き先（ref.js の流入元つき）／
  販売前に押せる購入リンクが 0／コンソールのエラー
- 購入ボタンは押さない（押すと本番の Stripe に未払いの Checkout ができる）。行き先は印字だけ
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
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
    robots: document.querySelector('meta[name="robots"]')?.content || null,
    h1: document.querySelector('h1').innerText,
  };
}
"""


PROD = "https://market.youpapatools.com/spike/"


def make_swap(state: str):
    """読み込むときだけ <html data-sale> を state に替える（route ハンドラは (route, request) で呼ばれる）"""
    def swap(route, _request=None):
        resp = route.fetch()
        body = re.sub(r'<html lang="ja" data-sale="[a-z]+">', f'<html lang="ja" data-sale="{state}">', resp.text(), count=1)
        route.fulfill(response=resp, body=body)
    return swap


def check_head(base: str) -> dict:
    """ファイルそのまま（本番に出る状態）の <head> を読む。"""
    html = urllib.request.urlopen(base).read().decode("utf-8")
    meta = lambda prop: (re.search(rf'<meta (?:property|name)="{prop}" content="([^"]*)"', html) or [None, None])[1]
    canonical = (re.search(r'<link rel="canonical" href="([^"]*)"', html) or [None, None])[1]
    og_image = meta("og:image")
    img_status = None
    if og_image and og_image.startswith(PROD):
        img_status = urllib.request.urlopen(base + og_image[len(PROD):]).status
    ld_raw = re.search(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', html, re.S)
    ld = json.loads(ld_raw.group(1)) if ld_raw else {}
    offer = ld.get("offers", {})
    banned = [k for k in ("aggregateRating", "review", "reviewCount", "ratingValue") if k in json.dumps(ld)]
    r = {
        "sale": (re.search(r'<html lang="ja" data-sale="([a-z]+)">', html) or [None, None])[1],
        "robots": meta("robots"), "canonical": canonical, "og:url": meta("og:url"), "og:image": og_image,
        "og:image_local_status": img_status, "twitter:card": meta("twitter:card"),
        "ld_type": ld.get("@type"), "ld_url": ld.get("url"), "ld_price": offer.get("price"),
        "ld_currency": offer.get("priceCurrency"), "ld_banned": banned,
    }
    r["ok"] = (r["sale"] == "open" and not r["robots"] and canonical == PROD and r["og:url"] == PROD
               and img_status == 200 and r["ld_url"] == PROD and r["ld_price"] == "10000"
               and r["ld_currency"] == "JPY" and not banned)
    return r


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
                ctx.route(lambda u: urlparse(u).path in ("/spike/", "/spike/index.html"), make_swap(state))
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

    head = check_head(a.base)
    report["head"] = head
    ok = ok and head["ok"]
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("OK" if ok else "NG")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

# Version History
# - ver1.0 (2026-12-11): 新規。Spike の販売ページの見本（販売前・販売中 × 1280・390）の撮影と、はみ出し・1〜2 字落ち・購入ボタンの出し分けの確かめ
# - ver1.1 (2026-12-12): ファイルが販売中（open）になったので、状態の差し替えをどちら向きにも効くようにした。
#   頭の確かめ（noindex なし・canonical／og:url・og:image が手元で 200・JSON-LD の価格と、評価などが無いこと）を足した
