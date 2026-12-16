"""make_imgs.mjs で作った HTML を窓の無い Playwright で写して、relist/img/*.webp を作る。

使い方（11_Market の一番上で。playwright install はしない＝入っている Chromium を使う）:
    RELIST_REPO=<60_furima-relist の場所> node .docs/relist-lp/make_imgs.mjs <tmp>/relist_imgs.html
    uv run -q --no-project --with playwright==1.64.1 --with pillow python .docs/relist-lp/shoot_imgs.py <tmp>/relist_imgs.html

- パネルの絵は 2 倍の細かさで撮る（幅 372 → 744px の webp。ページでは 372px 以下で見せる）
- 動画の置き場の絵は 1280x720（1 倍）
- 確かめ: エラー 0・外への通信 0（作り物の写真 https://example.invalid/ は数えない）
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "relist" / "img"
PANELS = ["panel-start", "step-1", "step-2", "step-3", "key-form", "key-on", "trial-out", "key-refused", "done"]


def save_webp(png: bytes, dest: Path, quality: int = 86) -> tuple[int, int]:
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im.save(dest, "WEBP", quality=quality, method=6)
    return im.size


def main() -> int:
    src = Path(sys.argv[1]).resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    outside: list[str] = []
    made: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for scale, ids in ((2, PANELS), (1, ["video-poster"])):
            page = browser.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=scale)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "example.invalid" not in m.text else None)
            page.on("request", lambda r: outside.append(r.url) if r.url.startswith("http") and "example.invalid" not in r.url else None)
            page.goto(src.as_uri())
            page.wait_for_timeout(300)
            for i in ids:
                png = page.locator(f"#{i}").screenshot()
                dest = OUT / f"{i}.webp"
                w, h = save_webp(png, dest)
                made.append(f"{dest.relative_to(ROOT)} {w}x{h} {dest.stat().st_size} bytes")
            page.close()
        browser.close()
    print("\n".join(made))
    errors = [e for e in errors if "ERR_NAME_NOT_RESOLVED" not in e]
    if errors:
        print("エラー:", errors)
    if outside:
        print("外への通信:", outside)
    return 0 if not errors and not outside else 1


if __name__ == "__main__":
    sys.exit(main())

# Version History
# ver1.0 (2026-12-16): 新規。パネルの絵 9 枚（2 倍）と動画の置き場の絵 1 枚を webp に
