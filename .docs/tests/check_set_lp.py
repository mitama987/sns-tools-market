"""発信セットの販売ページ（set/index.html）の確かめ。手元か本番の URL を開いて、幅 360 と 1280 で見て、撮る。

コマンド（Playwright は page-kit の環境を借りる。`playwright install` はしない）:
    （11_Market の一番上で）uv run python -m http.server <ポート>
    cd <page-kit> && uv run python <このファイルの絶対パス> --base http://127.0.0.1:<ポート>/set/ --out <11_Market>/.docs/set-lp
    本番: --base https://market.youpapatools.com/set/ --prefix live

- 見ること: 横のはみ出し／1〜2 文字だけ次の行に落ちる所（FAQ は閉じた時と開いた時の両方）／コンソールのエラー／出ない絵／
  購入ボタンの数と行き先（ref.js の流入元つき・slot= が付いていない）／coupon.js を読んでいない／
  リンクの行き先が決めた物だけ（ダウンロード先などの、よその URL が混ざっていない）
- 頭の確かめ: noindex が無い／canonical・og:url／og:image が 200／JSON-LD が Product・13000 JPY で、評価・レビューが無い
- GA4（googletagmanager）は止めてから開く（確かめを数に入れない）
- 購入ボタンは押さない・購入 URL は開かない（押すと本番の Stripe に未払いの Checkout ができる）。行き先は読むだけ
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

PROD = "https://market.youpapatools.com/set/"
BUY = "https://stripe-webhook-r260221-01.web.app/api/buy/hasshin_set_base"
STORE = "https://chromewebstore.google.com/detail/jppbndbdebddhbchokbpipjpimjccdhf"
N_BUY = 3  # 見本 3 のまま: いちばん上・値段の欄・いちばん下
LINKS = {  # 共通フッターを除いた、ページの中のリンク（これ以外の行き先があれば NG）
    BUY: N_BUY, STORE: N_BUY, "../": 3, "../spike/": 2,
    "https://xtools-docs-auth.web.app/tokushoho.html": 1, "https://forms.gle/sDG46hdxTo9E4p4CA": 1,
}

ORPHAN_JS = r"""
() => {
  const sel = 'h1,h2,h3,p,li,summary,.btn,b,.note,.safe,.status,.small,.label,.sub,.kicker,.yen,dt,dd,td,th,small,em,span';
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
  const vis = el => el.getClientRects().length > 0;
  const buys = [...document.querySelectorAll('a[href*="/api/buy/"]')];
  return {
    overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    buy: buys.filter(vis).map(a => a.href),
    broken: [...document.images].filter(i => i.complete && !i.naturalWidth).map(i => i.src),
    footer: (document.querySelector('[data-mk-footer]')?.innerText || '').length,
    coupon: !!document.querySelector('script[src*="coupon.js"]'),
    h1: document.querySelector('h1').innerText,
  };
}
"""


def check_head(base: str) -> dict:
    """ファイルそのままの <head> とリンクを読む。"""
    html = urllib.request.urlopen(base).read().decode("utf-8")
    meta = lambda prop: (re.search(rf'<meta (?:property|name)="{prop}" content="([^"]*)"', html) or [None, None])[1]
    canonical = (re.search(r'<link rel="canonical" href="([^"]*)"', html) or [None, None])[1]
    og_image = meta("og:image") or ""
    img_status = urllib.request.urlopen(base + og_image[len(PROD):]).status if og_image.startswith(PROD) else None
    ld_raw = re.search(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', html, re.S)
    ld = json.loads(ld_raw.group(1)) if ld_raw else {}
    offer = ld.get("offers", {})
    banned = [k for k in ("aggregateRating", "review", "reviewCount", "ratingValue") if k in json.dumps(ld)]
    links: dict[str, int] = {}
    for h in re.findall(r'<a [^>]*href="([^"]*)"', html):
        links[h] = links.get(h, 0) + 1
    r = {
        "robots": meta("robots"), "canonical": canonical, "og:url": meta("og:url"), "og:image": og_image,
        "og:image_status": img_status, "twitter:card": meta("twitter:card"), "ld_type": ld.get("@type"),
        "ld_url": ld.get("url"), "ld_price": offer.get("price"), "ld_currency": offer.get("priceCurrency"),
        "ld_banned": banned, "links": links,
    }
    r["ok"] = (not r["robots"] and canonical == PROD and r["og:url"] == PROD and img_status == 200
               and r["ld_type"] == "Product" and r["ld_url"] == PROD and r["ld_price"] == "13000"
               and r["ld_currency"] == "JPY" and not banned and links == LINKS)
    return r


def buy_ok(href: str) -> bool:
    q = parse_qs(urlparse(href).query)
    return href.split("?")[0] == BUY and all(k in q for k in ("a_src", "a_lp", "a_first")) and "slot" not in q


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--prefix", default="set-lp")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    ok = True

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for width, height in ((360, 780), (1280, 900)):
            ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
            ctx.add_init_script("try{localStorage.setItem('mkt_notrack','1')}catch(e){}")
            ctx.route("**/*googletagmanager.com/**", lambda r: r.abort())
            ctx.route("**/*google-analytics.com/**", lambda r: r.abort())
            pg = ctx.new_page()
            errors: list[str] = []
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errors.append(str(e)))
            resp = pg.goto(a.base + "?utm_source=lp-check", wait_until="networkidle")
            pg.evaluate("document.fonts.ready")
            st = pg.evaluate(STATE_JS)
            orphans = pg.evaluate(ORPHAN_JS)
            shot = a.out / f"{a.prefix}_{width}.png"
            pg.screenshot(path=str(shot), full_page=True)
            pg.evaluate("document.querySelectorAll('details').forEach(d => { d.open = true; })")
            orphans_open = pg.evaluate(ORPHAN_JS)
            over_open = pg.evaluate(STATE_JS)["overflowX"]
            pg.screenshot(path=str(a.out / f"{a.prefix}_{width}_faq.png"), full_page=True)
            errors = [e for e in errors if "googletagmanager" not in e and "ERR_FAILED" not in e]
            good = (bool(resp) and resp.status == 200 and st["overflowX"] <= 0 and over_open <= 0 and not orphans
                    and not orphans_open and not errors and not st["broken"] and st["footer"] > 0 and not st["coupon"]
                    and len(st["buy"]) == N_BUY and all(map(buy_ok, st["buy"])))
            report[str(width)] = {"ok": good, "status": resp.status if resp else None, **st, "overflowX_open": over_open,
                                  "orphans": orphans, "orphans_open": orphans_open, "errors": errors,
                                  "shot": str(shot), "bytes": shot.stat().st_size}
            ok = ok and good
            ctx.close()
        browser.close()

    report["head"] = check_head(a.base)
    ok = ok and report["head"]["ok"]
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("OK" if ok else "NG")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

# Version History
# - ver1.0 (2027-01-02): 新規。check_spike_lp.py を写して、発信セットのページ用に（幅 360・1280／販売前・販売中の差し替えなし／
#   リンクの行き先の一覧と比べる・slot= が付かない・JSON-LD は Product 13000 JPY）
