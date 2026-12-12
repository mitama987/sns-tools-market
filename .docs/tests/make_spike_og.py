"""Spike の og:image（spike/img/og.jpg・1200×630）を .docs/spike-lp/og.html から撮る。有料の画像生成は使わない。

コマンド（Playwright は page-kit の環境を借りる。`playwright install` はしない）:
    cd <page-kit> && uv run python <このファイルの絶対パス>
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]  # 11_Market
SRC = ROOT / ".docs" / "spike-lp" / "og.html"
OUT = ROOT / "spike" / "img" / "og.jpg"


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        pg = browser.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=1)
        pg.goto(SRC.as_uri(), wait_until="networkidle")
        pg.evaluate("document.fonts.ready")
        pg.screenshot(path=str(OUT), type="jpeg", quality=88, clip={"x": 0, "y": 0, "width": 1200, "height": 630})
        browser.close()
    print(OUT, OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Version History
# - ver1.0 (2026-12-12): 新規。Spike の og:image を HTML → スクショで作る
