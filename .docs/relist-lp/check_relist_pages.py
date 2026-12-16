"""メルカリ再出品の販売ページ・手引き・プライバシーポリシー・購入完了ページの見本の確かめ（窓の無い Playwright）。

使い方（11_Market の一番上で。playwright install はしない＝入っている Chromium を使う）:
    uv run -q --no-project --with playwright==1.64.1 python .docs/relist-lp/check_relist_pages.py \
        --complete-root <13_xtools-docs-auth の public> --out <スクショを置くフォルダ>

- 手元のサーバーはこのスクリプトの中で立てて、終わりに止める（11_Market の一番上と、13 の public の 2 つ・空いているポート）
- 販売ページ: 色の案 3 つ（?tone=gray|navy|kaki）× 準備中／買える（?sale=before|open）× 幅 360・390・1280 を全部撮る
  （見本だけの帯の JS が URL の値で替える。ファイルそのものの値＝公開の時の状態も 1 回見る）
- 手引き・ポリシー・購入完了（?sku=relist_base）は幅 360・390・1280。購入完了は ?canceled=1 と、ほかの sku（spike_base・fb_like_base）の出方も見る
- 見ること: 横のはみ出し／1〜2 文字だけ次の行に落ちる所／コンソールのエラー／入れない語／製品名のほかの「メルカリ」の数／
  販売の状態ごとの購入ボタン・ストアへのリンクの出し分け／色の案ごとの押すボタンの色と白い字の明るさの差（4.5 以上）／動画は押した時だけ読み込む／
  リンク切れ（手元のファイル・外の URL。購入の口 /api/buy/ は押さない＝本番の Stripe に未払いの決済ができる。未公開の market.youpapatools.com/relist/ は手元のファイルで見て別に数える）
- GA4 と YouTube は止めて開く（確かめを数に入れない・通信しない）
- 最後に見比べの 1 枚（色の案 3 つ × スマホ 390／PC 1280 の最初の画面）を作る
"""

from __future__ import annotations

import argparse
import functools
import json
import re
import sys
import threading
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
WIDTHS = (360, 390, 1280)
TONES = ("gray", "navy", "kaki")
SALES = ("before", "open")
BANNED = ["安全", "凍結", "必ず売れる", "公式", "体験版", "自己責任", "絶対", "No.1", "満足度", "確実", "最短"]
BUY = "https://stripe-webhook-r260221-01.web.app/api/buy/relist_base"
STORE = "https://chromewebstore.google.com/detail/abldlgoickchbmpalalamfjmmpdlcdei"
UNPUBLISHED = "https://market.youpapatools.com/relist/"

ORPHAN_JS = r"""
() => {
  const sel = 'h1,h2,h3,p,li,summary,.btn,b,td,th,dt,dd,figcaption,.status,.safe,.terms,.vlabel,.label,.sub,.kicker,.lead,.notice,a.btn';
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    if (el.closest('pre') || el.closest('[data-mk-footer]') || el.closest('.mkf') || el.closest('.mock-bar') || !el.offsetParent) continue;
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const tops = [];
    let n;
    while ((n = walker.nextNode())) {
      if (!n.parentElement || !n.parentElement.offsetParent) continue;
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
      out.push({ tag: el.tagName, cls: String(el.className), lines: lines.map(l => l.s) });
    }
  }
  return out;
}
"""

STATE_JS = r"""
() => {
  const vis = el => !!(el.offsetParent || el.getClientRects().length);
  const main = document.querySelector('main') || document.body;
  const text = [...document.body.querySelectorAll('body > *:not([data-mk-footer]):not(.mkf):not(script):not(style)')]
    .filter(vis).map(e => e.innerText).join('\n');
  const btn = document.querySelector('.hero .btns:not([style*="none"]) .btn');
  const cs = el => el ? getComputedStyle(el) : null;
  const heroBtn = [...document.querySelectorAll('.hero .btn')].find(vis);
  const buyBtn = [...document.querySelectorAll('a[href*="/api/buy/"]')].find(vis);
  return {
    sale: document.documentElement.dataset.sale || null,
    tone: document.documentElement.dataset.tone || null,
    overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    buyVisible: [...document.querySelectorAll('a[href*="/api/buy/"]')].filter(vis).map(a => a.getAttribute('href')),
    storeVisible: [...document.querySelectorAll('a[href*="chromewebstore.google.com"]')].filter(vis).length,
    offVisible: [...document.querySelectorAll('.btn.off')].filter(vis).length,
    buyColor: buyBtn ? [cs(buyBtn).backgroundColor, cs(buyBtn).color] : null,
    heroBg: document.querySelector('.hero') ? cs(document.querySelector('.hero')).backgroundColor : null,
    markColor: document.querySelector('h2 .no') ? cs(document.querySelector('h2 .no')).color : null,
    text,
    h1: (document.querySelector('h1') || {}).innerText || '',
    links: [...document.querySelectorAll('a[href]')].map(a => ({ href: a.href, raw: a.getAttribute('href'), visible: vis(a) })),
    imgsBroken: [...document.images].filter(i => (!i.complete || i.naturalWidth === 0) && !i.src.includes('youtube')).map(i => i.src),
  };
}
"""


def serve(directory: Path) -> tuple[ThreadingHTTPServer, str]:
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(directory))
    handler.log_message = lambda *a, **k: None  # type: ignore[assignment]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def lum(rgb: str) -> float:
    vals = [int(v) for v in re.findall(r"\d+", rgb)[:3]]

    def ch(c: int) -> float:
        c2 = c / 255
        return c2 / 12.92 if c2 <= 0.03928 else ((c2 + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(v) for v in vals)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


def banned_in(text: str) -> list[str]:
    return [w for w in BANNED if w in text]


def extra_mercari(text: str) -> int:
    return len(re.findall(r"メルカリ(?!再出品)", text))


def check_url(url: str) -> int | str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (link check)"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:  # noqa: BLE001
        return f"ERR {type(e).__name__}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--complete-root", type=Path, required=True, help="13_xtools-docs-auth の public")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    mk_srv, mk = serve(ROOT)
    pc_srv, pc = serve(a.complete_root.resolve())
    report: dict = {"pages": {}, "links": {}, "problems": []}
    links: dict[str, set[str]] = {}
    problems: list[str] = report["problems"]

    shared: list[str] = []
    report["shared_preexisting"] = shared

    def visit(browser, key: str, url: str, width: int, shot: str | None, after=None, own: bool = True) -> dict:
        ctx = browser.new_context(viewport={"width": width, "height": 800 if width >= 1000 else 780}, device_scale_factor=1)
        ctx.add_init_script("try{localStorage.clear();localStorage.setItem('mkt_notrack','1')}catch(e){}")
        for pat in ("**/*googletagmanager.com/**", "**/*google-analytics.com/**", "**/*youtube.com/**", "**/*youtube-nocookie.com/**"):
            ctx.route(pat, lambda r: r.abort())
        pg = ctx.new_page()
        errors: list[str] = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        resp = pg.goto(url, wait_until="networkidle")
        pg.evaluate("document.fonts.ready")
        pg.wait_for_timeout(150)
        # 遅れて読む絵（loading="lazy"）を全部読ませてから撮る・数える
        pg.evaluate("""async () => { for (const i of document.images) i.loading = 'eager';
          await Promise.all([...document.images].filter(i => !i.complete).map(i => new Promise(r => { i.onload = i.onerror = r; setTimeout(r, 5000); }))); }""")
        extra = after(pg) if after else {}
        st = pg.evaluate(STATE_JS)
        orphans = pg.evaluate(ORPHAN_JS)
        # 購入完了の見出し「ご購入ありがとうございます」はどの sku も同じ（前からある・今回は変えない）。別に数える
        common = [o for o in orphans if o["tag"] == "H1" and "".join(o["lines"]).startswith("ご購入ありがとうございます")]
        if common:
            shared.append(f"{key}: {common[0]['lines']}")
            orphans = [o for o in orphans if o not in common]
        errs = [e for e in errors if "ERR_FAILED" not in e and "net::" not in e]
        rec = {
            "status": resp.status if resp else None, "overflowX": st["overflowX"], "orphans": orphans, "errors": errs,
            "banned": banned_in(st["text"]), "mercari_extra": extra_mercari(st["text"]), "imgsBroken": st["imgsBroken"],
            "sale": st["sale"], "tone": st["tone"], "buyVisible": st["buyVisible"], "storeVisible": st["storeVisible"],
            "offVisible": st["offVisible"], "buyColor": st["buyColor"], "heroBg": st["heroBg"], "markColor": st["markColor"], **extra,
        }
        if shot:
            p = a.out / shot
            pg.screenshot(path=str(p), full_page=True)
            rec["shot"] = p.name
            rec["bytes"] = p.stat().st_size
        for l in st["links"]:
            if l["visible"] and own:
                links.setdefault(l["href"], set()).add(key)
        bad = []
        if rec["status"] != 200:
            bad.append(f"status {rec['status']}")
        if rec["overflowX"] > 0:
            bad.append(f"横のはみ出し {rec['overflowX']}px")
        if orphans and own:
            bad.append(f"1〜2 字の行 {len(orphans)}")
        elif orphans:
            shared.append(f"{key}（ほかの sku・今回は変えていない）: {[o['lines'] for o in orphans]}")
        if errs:
            bad.append(f"エラー {errs}")
        if rec["banned"] and own:
            bad.append(f"入れない語 {rec['banned']}")
        if rec["imgsBroken"]:
            bad.append(f"絵が出ない {rec['imgsBroken']}")
        for b in bad:
            problems.append(f"{key}: {b}")
        report["pages"][key] = rec
        ctx.close()
        return rec

    def lp_checks(key: str, rec: dict, sale: str) -> None:
        if sale == "before":
            if rec["buyVisible"] or rec["storeVisible"] or rec["offVisible"] != 2:
                problems.append(f"{key}: 準備中なのに押せる物がある（購入 {rec['buyVisible']}・ストア {rec['storeVisible']}・押せない {rec['offVisible']}）")
        else:
            if len(rec["buyVisible"]) != 2 or any(not h.startswith(BUY) for h in rec["buyVisible"]) or rec["storeVisible"] != 2 or rec["offVisible"]:
                problems.append(f"{key}: 買える時の出し分けが違う（購入 {rec['buyVisible']}・ストア {rec['storeVisible']}・押せない {rec['offVisible']}）")
            if rec["buyColor"]:
                c = contrast(rec["buyColor"][0], rec["buyColor"][1])
                rec["buyContrast"] = c
                if c < 4.5:
                    problems.append(f"{key}: 購入ボタンの字の明るさの差 {c} < 4.5")

    def video_after(pg) -> dict:
        before = pg.locator("iframe").count()
        pg.locator(".video-play").scroll_into_view_if_needed()
        pg.locator(".video-play").click()
        pg.wait_for_timeout(200)
        src = pg.locator(".video iframe").get_attribute("src") if pg.locator(".video iframe").count() else None
        return {"iframesBefore": before, "videoSrc": src}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # 1) 販売ページ: ファイルそのまま（公開の時に出る状態）
        rec = visit(browser, "lp_file_390", f"{mk}/relist/", 390, None)
        if rec["sale"] != "before":
            problems.append(f"lp_file: ファイルの data-sale が before でない（{rec['sale']}）")
        lp_checks("lp_file_390", rec, "before")
        # 2) 色の案 × 販売の状態 × 幅
        for tone in TONES:
            for sale in SALES:
                for w in WIDTHS:
                    key = f"lp_{tone}_{sale}_{w}"
                    after = video_after if (tone, sale, w) == ("gray", "open", 1280) else None
                    rec = visit(browser, key, f"{mk}/relist/?tone={tone}&sale={sale}", w, f"lp_{tone}_{sale}_{w}.png", after)
                    if rec["tone"] != tone or rec["sale"] != sale:
                        problems.append(f"{key}: 切り替えが効いていない（{rec['tone']}・{rec['sale']}）")
                    lp_checks(key, rec, sale)
                    if after:
                        if rec.get("iframesBefore") or not (rec.get("videoSrc") or "").startswith("https://www.youtube-nocookie.com/embed/HCcgKhfqr-w"):
                            problems.append(f"{key}: 動画の読み込みが違う（前 {rec.get('iframesBefore')}・後 {rec.get('videoSrc')}）")
        # 色の案ごとに、押すボタン・番号の色・一番上の地が違うか
        colors = {t: (report["pages"][f"lp_{t}_open_1280"]["buyColor"], report["pages"][f"lp_{t}_open_1280"]["markColor"], report["pages"][f"lp_{t}_open_1280"]["heroBg"]) for t in TONES}
        report["toneColors"] = colors
        if len({json.dumps(v) for v in colors.values()}) != len(TONES):
            problems.append(f"色の案の色が重なっている {colors}")
        # 3) 手引き・ポリシー
        for name, path in (("manual", "/relist/manual/"), ("privacy", "/relist/privacy/")):
            for w in WIDTHS:
                visit(browser, f"{name}_{w}", f"{mk}{path}", w, f"{name}_{w}.png")
        # 4) 購入完了（13 の public）
        def done_after(pg) -> dict:
            vis = lambda sel: pg.locator(sel).is_visible()
            return {
                "doneTool": vis("#done-tool"), "slackVisible": vis("#tool-step-slack"),
                "lead": pg.locator("#done-tool .lead").inner_text() if vis("#done-tool") else "",
                "step1": pg.locator("#tool-step1-title").inner_text(), "step2": pg.locator("#tool-step2-title").inner_text(),
                "storeHref": pg.locator("#tool-download").get_attribute("href"), "manualHref": pg.locator("#tool-manual").get_attribute("href"),
                "title": pg.title(),
            }
        for w in WIDTHS:
            rec = visit(browser, f"complete_{w}", f"{pc}/purchase-complete.html?sku=relist_base", w, f"complete_{w}.png", done_after)
            if not rec["doneTool"] or rec["slackVisible"] or rec["storeHref"] != STORE or rec["manualHref"] != UNPUBLISHED + "manual/" \
                    or "「メルカリ再出品」ご購入ありがとうございます（ライセンスキーのご案内）" not in rec["lead"]:
                problems.append(f"complete_{w}: 完了の表示が違う {rec}")
        def cancel_after(pg) -> dict:
            return {"canceled": pg.locator("#canceled").is_visible(), "lead": pg.locator("#canceled-lead").inner_text(),
                    "link": pg.locator("#canceled-link").get_attribute("href"), "linkVisible": pg.locator("#canceled-link").is_visible()}
        rec = visit(browser, "complete_canceled_390", f"{pc}/purchase-complete.html?sku=relist_base&canceled=1", 390, "complete_canceled_390.png", cancel_after)
        if not rec["canceled"] or rec["link"] != UNPUBLISHED or not rec["linkVisible"]:
            problems.append(f"complete_canceled: 未完了の表示が違う {rec}")
        # ほかの sku は今までどおり（Slack の手順が出る・名前）
        for sku, name in (("spike_base", "Spike"), ("fb_like_base", "FacebookToolsPro（自動いいね）")):
            rec = visit(browser, f"complete_{sku}_390", f"{pc}/purchase-complete.html?sku={sku}", 390, None, done_after, own=False)
            if not rec["doneTool"] or not rec["slackVisible"] or name not in rec["lead"]:
                problems.append(f"complete_{sku}: 今までの出方と違う {rec}")
        visit(browser, "complete_spike_base_360", f"{pc}/purchase-complete.html?sku=spike_base", 360, None, done_after, own=False)

        # 5) 見比べの 1 枚（色の案 × スマホ 390／PC 1280 の最初の画面）
        cells = []
        for tone, label in zip(TONES, ("グレー", "紺", "柿色")):
            for w, h in ((390, 844), (1280, 800)):
                ctx = browser.new_context(viewport={"width": w, "height": h})
                ctx.add_init_script("try{localStorage.clear();localStorage.setItem('mkt_notrack','1')}catch(e){}")
                ctx.route("**/*googletagmanager.com/**", lambda r: r.abort())
                pg = ctx.new_page()
                pg.goto(f"{mk}/relist/?tone={tone}&sale=open", wait_until="networkidle")
                pg.evaluate("document.fonts.ready")
                f = a.out / f"_first_{tone}_{w}.png"
                pg.screenshot(path=str(f))
                cells.append((label, w, f))
                ctx.close()
        rows = "".join(
            f'<div class="row"><h2>{label}</h2>'
            + "".join(f'<figure class="w{w}"><img src="{f.as_uri()}"><figcaption>{"スマホ 390" if w == 390 else "PC 1280"}</figcaption></figure>' for (l2, w, f) in cells if l2 == label)
            + "</div>"
            for label in ("グレー", "紺", "柿色")
        )
        html = f"""<!doctype html><meta charset="utf-8"><style>
body{{margin:0;background:#E9E9E6;font-family:"Yu Gothic UI",Meiryo,sans-serif;}}
.sheet{{padding:24px;display:grid;gap:20px;width:max-content}}
.head{{font-size:22px;font-weight:700}} .head small{{font-weight:400;font-size:14px;margin-left:10px;color:#555}}
.row{{display:grid;grid-template-columns:90px auto auto;gap:16px;align-items:start;background:#fff;padding:16px;border-radius:10px}}
.row h2{{margin:0;font-size:20px}} figure{{margin:0}} figcaption{{font-size:13px;color:#555;margin-top:4px}}
.w390 img{{width:300px;border:1px solid #ccc}} .w1280 img{{width:960px;border:1px solid #ccc}}
</style><div class="sheet"><div class="head">メルカリ再出品 販売ページ 色の案 3 つ<small>最初の画面・「買える」の状態</small></div>{rows}</div>"""
        sheet = a.out / "_compare.html"
        sheet.write_text(html, encoding="utf-8")
        ctx = browser.new_context(viewport={"width": 1500, "height": 900})
        pg = ctx.new_page()
        pg.goto(sheet.as_uri())
        pg.wait_for_timeout(300)
        cmp = a.out / "compare_tones.png"
        pg.locator(".sheet").screenshot(path=str(cmp))
        ctx.close()
        report["compare"] = {"path": str(cmp), "bytes": cmp.stat().st_size}
        for _, _, f in cells:
            f.unlink()
        sheet.unlink()
        browser.close()

    # 6) リンク
    checked: dict[str, dict] = {}
    for href, where in sorted(links.items()):
        u = urlparse(href)
        if u.scheme == "mailto":
            continue
        rec: dict = {"from": sorted(where)[:3]}
        if href.startswith((mk, pc)):
            base = mk if href.startswith(mk) else pc
            path = urlparse(href).path
            rec["kind"] = "手元"
            rec["status"] = check_url(urljoin(base, path))
            if u.fragment:
                rec["fragment"] = u.fragment
        elif "/api/buy/" in href:
            rec["kind"] = "購入の口（押さない）"
            rec["status"] = "未確認（押さない）"
        elif href.startswith(UNPUBLISHED):
            rec["kind"] = "未公開"
            local = ROOT / "relist" / href[len(UNPUBLISHED):] / "index.html"
            rec["local"] = local.exists()
            rec["status"] = check_url(href)
        elif u.netloc.startswith("127.0.0.1"):
            continue
        else:
            rec["kind"] = "外"
            rec["status"] = check_url(href)
        checked[href] = rec
        if rec["kind"] in ("手元", "外") and not (isinstance(rec["status"], int) and rec["status"] < 400):
            problems.append(f"リンク切れ: {href} → {rec['status']}")
        if rec["kind"] == "未公開" and not rec.get("local"):
            problems.append(f"未公開のリンクの手元のファイルが無い: {href}")
    report["links"] = checked

    # 手元のリンクの #… が、その画面にあるか
    for href, rec in checked.items():
        if rec.get("kind") == "手元" and rec.get("fragment"):
            path = urlparse(href).path
            base = mk if href.startswith(mk) else pc
            html = urllib.request.urlopen(urljoin(base, path)).read().decode("utf-8")
            jsx = "".join(f.read_text(encoding="utf-8") for f in ROOT.glob("*.jsx")) if path in ("/", "/index.html") else ""
            if f'id="{rec["fragment"]}"' not in html and f'id="{rec["fragment"]}"' not in jsx:
                problems.append(f"リンク先の印が無い: {href}")

    mk_srv.shutdown()
    pc_srv.shutdown()
    summary = {
        "pages": len(report["pages"]),
        "links": {k: sum(1 for r in checked.values() if r["kind"] == k) for k in ("手元", "外", "未公開", "購入の口（押さない）")},
        "unpublished": {h: r["status"] for h, r in checked.items() if r["kind"] == "未公開"},
        "toneColors": report.get("toneColors"),
        "buyContrast": {k: v.get("buyContrast") for k, v in report["pages"].items() if "buyContrast" in v},
        "mercari_extra": {k: v["mercari_extra"] for k, v in report["pages"].items() if k.endswith("_390")},
        "shared_preexisting": shared,
        "problems": problems,
    }
    (a.out / "check_result.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("OK" if not problems else f"NG（{len(problems)} 件）")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())

# Version History
# ver1.0 (2026-12-16): 新規。メルカリ再出品の販売ページ（色の案 3 つ × 準備中／買える × 幅 3 つ）・手引き・ポリシー・購入完了（relist_base・未完了・ほかの sku）の
#   はみ出し・1〜2 字の行・エラー・入れない語・出し分け・ボタンの字の明るさの差・動画の読み込み・リンクを確かめ、見比べの 1 枚を作る。サーバーは中で立てて止める。
#   ほかの sku（spike_base・fb_like_base）は出方が今までどおりかだけを見て、その画面の 1〜2 字の行・リンク・入れない語は数えない（今回は変えていないため。別に印字）
