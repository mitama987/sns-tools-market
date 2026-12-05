#!/usr/bin/env python3
"""TTP2 手順書のページを、手元のサーバーで開いて全体を撮る（見せる用・窓なし）。

    uv run --no-project --with playwright==1.64.1 python scripts/ttp2_manual/screens.py --out <フォルダ> [--pages / tree/ …]

- サーバーは空きのポートで立て、撮り終わったら止める（常駐を残さない）
- 幅 1280 と 375 で、ページ全体を 1 枚ずつ（<名前>-1280.png・<名前>-375.png）
- `playwright install` は実行しない（1.64.1 の Chromium は入っている）
"""
from __future__ import annotations

import argparse
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", nargs="*", default=["/"], help="ttp2/ から見た住所（例: / tree/）")
    ap.add_argument("--widths", nargs="*", type=int, default=[1280, 375])
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(REPO)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            for w in args.widths:
                ctx = browser.new_context(viewport={"width": w, "height": 900 if w > 600 else 812},
                                          device_scale_factor=2 if w < 600 else 1, is_mobile=w < 600, has_touch=w < 600)
                page = ctx.new_page()
                for rel in args.pages:
                    rel = rel.strip("/")
                    page.goto(f"{base}/ttp2/{rel + '/' if rel else ''}", wait_until="load")
                    page.evaluate("document.fonts.ready")
                    # loading="lazy" の絵は画面に入るまで読まれない → 全体を撮る前に全部読ませる
                    page.evaluate(
                        "async () => { for (const i of document.images) { i.loading = 'eager';"
                        " i.scrollIntoView({block: 'center'}); try { await i.decode(); } catch (e) {} }"
                        " window.scrollTo(0, 0); }"
                    )
                    page.wait_for_timeout(300)
                    name = rel.replace("/", "_") or "top"
                    f = out / f"{name}-{w}.png"
                    page.screenshot(path=str(f), full_page=True)
                    print(f"{f}  {f.stat().st_size:,} bytes")
                ctx.close()
            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Version History
# ver1.0 (2026-12-05): 初版（P1a）。手元のサーバー（空きポート・終わったら止める）でページ全体を 1280 と 375 で撮る
# ver1.1 (2026-12-05): 全体を撮る前に loading="lazy" の絵を全部読ませる（2 枚目から下が白い箱で写っていた）
