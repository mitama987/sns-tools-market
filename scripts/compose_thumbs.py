"""決まったロゴがある製品のサムネを、実物のマークのまま組む（AI に描かせない・0 円）。

ロゴの正本（ここの値は写し。変えるときは正本を先に見る）:
  affilia  28_Affilia/.docs/design/logo.md（A-1・2026-11-15 ゆうさん決定。文字は大文字の AFFILIA）
  irodori  35_Irodori/src/components/logoShape.ts（明朝の I とローズの点・グラデーションなし）
  xdiag    83_x-operation-diagnosis/public/favicon.svg
  relist   60_furima-relist/icons/icon128.png（黒っぽい地に回る矢印。赤は使わない決まり）
  spike    29_xsched-ext/.docs/icon-candidates/a.svg

    uv run --no-project --with pillow --with playwright python scripts/compose_thumbs.py affilia irodori
    （--out <フォルダ> で thumbs/ の外に書き出す＝見比べ用）
"""
from __future__ import annotations

import argparse
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
JP = "'Noto Sans JP',sans-serif"
MINCHO = "'Shippori Mincho',serif"

MARKS = {
    "affilia": dict(
        bg="#E6FAFE,#C9ECFA", glow="#38BDF8",
        svg='<svg viewBox="0 0 64 64"><defs><linearGradient id="t" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5EEAF7"/>'
            '<stop offset="1" stop-color="#0EA5E9"/></linearGradient></defs><rect width="64" height="64" rx="15" fill="url(#t)"/>'
            '<path d="M16 49 L32 14 L48 49" fill="none" stroke="#04222A" stroke-width="5.2" stroke-linecap="round" stroke-linejoin="round"/>'
            '<circle cx="32" cy="40" r="3.6" fill="#04222A"/></svg>',
        name="AFFILIA", css="font-family:Bahnschrift,'Segoe UI',sans-serif;font-weight:600;letter-spacing:.2em;margin-right:-.2em;font-size:84px;color:#04222A"),
    "irodori": dict(
        bg="#FFFAF2,#F3E6D8", glow="#B79C86",
        svg=f'<svg viewBox="0 0 512 512"><rect width="512" height="512" rx="115" fill="#4a3d34"/></svg>'
            f'<span style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center"><span style="display:inline-flex;align-items:baseline;'
            f'font-family:{MINCHO};font-weight:500;font-size:276px;line-height:1;color:#fffaf2">I<i style="width:.2em;height:.2em;margin-left:.06em;border-radius:50%;background:#d9574c"></i></span></span>',
        name='Irodori<i style="display:inline-block;width:.17em;height:.17em;margin-left:.12em;border-radius:50%;background:#d9574c"></i>',
        css=f"font-family:{MINCHO};font-weight:500;letter-spacing:.1em;font-size:92px;color:#4a3d34"),
    "xdiag": dict(
        bg="#EEF4EC,#DCE8DA", glow="#7FA68B",
        svg='<svg viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#f6f1e4"/><circle cx="32" cy="32" r="20" fill="none" stroke="#3f6b4f" stroke-width="5"/>'
            '<path d="M22 33l7 7 13-15" fill="none" stroke="#c48a2d" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
        name="X運用かんたん診断", css=f"font-family:{JP};font-weight:600;font-size:84px;color:#274534"),
    "relist": dict(
        bg="#F6F4F1,#E3DFDA", glow="#8D8A93",
        svg='<svg viewBox="0 0 24 24"><rect width="24" height="24" rx="5.4" fill="#26262B"/><g transform="translate(12 12) scale(.62) translate(-12 -12)">'
            '<path d="M4 12a8 8 0 0 1 13.7-5.6L20 8.7M20 4v4.7h-4.7M20 12a8 8 0 0 1-13.7 5.6L4 15.3M4 20v-4.7h4.7" fill="none" '
            'stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></g></svg>',
        name="メルカリ再出品", css=f"font-family:{JP};font-weight:600;font-size:84px;color:#26262B"),
    "spike": dict(
        bg="#E3E9F7,#FBF4E6", glow="#6B8AE0",
        svg='<svg viewBox="0 0 128 128"><rect width="128" height="128" rx="28" fill="#1C3474"/><polyline points="18,92 44,92 64,36 84,74 110,74" fill="none" '
            'stroke="#FFB020" stroke-width="16" stroke-linejoin="miter" stroke-miterlimit="8"/></svg>',
        name="Spike", css="font-family:Inter,sans-serif;font-weight:700;font-size:104px;letter-spacing:-.02em;color:#14265A"),
}


def html(m: dict) -> str:
    return f"""<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@700&family=Noto+Sans+JP:wght@600&family=Shippori+Mincho:wght@500&display=block">
<style>*{{box-sizing:border-box}}body{{margin:0;width:1024px;height:1024px;position:relative;overflow:hidden;background:linear-gradient(135deg,{m['bg']})}}
.dots{{position:absolute;inset:0;background:radial-gradient({m['glow']}2e 1.6px,transparent 2px) 0 0/34px 34px}}
.mark{{position:absolute;left:282px;top:204px;width:460px;height:460px;filter:drop-shadow(0 18px 30px {m['glow']}80)}}
.mark svg{{width:460px;height:460px;display:block}}
.name{{position:absolute;left:0;right:0;top:814px;transform:translateY(-50%);text-align:center;white-space:nowrap;line-height:1.1}}</style>
<div class="dots"></div><div class="mark">{m['svg']}</div><div class="name"><span style="display:inline-block;{m['css']}">{m['name']}</span></div>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("keys", nargs="+", choices=list(MARKS))
    ap.add_argument("--out", type=Path, default=ROOT / "thumbs")
    a = ap.parse_args()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        page = b.new_page(viewport={"width": 1024, "height": 1024})
        for k in a.keys:
            page.set_content(html(MARKS[k]), wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            im = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
            out = a.out / f"{k}.webp"
            im.resize((640, 640), Image.LANCZOS).save(out, "WEBP", quality=90, method=6)
            print(out, out.stat().st_size)
        b.close()


if __name__ == "__main__":
    main()

# Version History
# - ver1.0 (2026-12-23): 新規作成。ゆうさん「Affilia のロゴ違くない？」→ 実物のマークで組む形にした
