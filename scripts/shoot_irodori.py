"""Irodori の棚カード用の絵（画面 2 つ）を、公開ずみの LP の見本画面から撮って組む → thumbs/irodori-shots.webp

    uv run --no-project --with pillow --with playwright python scripts/shoot_irodori.py
LP の見本は架空の @irodori_sample（本物の垢・個人の情報は写らない）。LP の画面が変わったら撮り直す。
"""
import base64
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "thumbs" / "irodori-shots.webp"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    g = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=3)
    g.goto("https://irodori.youpapatools.com/", wait_until="networkidle")
    phones = g.locator("article figure[role=img]")
    assert phones.count() == 3, phones.count()
    imgs = []
    for i in range(3):
        phones.nth(i).scroll_into_view_if_needed()
        g.wait_for_timeout(500)
        imgs.append("data:image/png;base64," + base64.b64encode(phones.nth(i).screenshot()).decode())
    c = b.new_page(viewport={"width": 960, "height": 720})
    pos = [(62, 156, 1), (498, 60, 2)]  # 左は札（左上）の下から。小さいカードでも読めるよう 2 台を大きく、下は切る
    order = [0, 1]  # 投稿の画面・Instagram ではこう出ます
    tags = "".join(
        f'<div style="left:{x}px;top:{y}px;z-index:{z}"><img src="{imgs[k]}"></div>' for (x, y, z), k in zip(pos, order)
    )
    c.set_content(f"""<style>body{{margin:0;width:960px;height:720px;overflow:hidden;position:relative;background:linear-gradient(135deg,#FFFAF2,#EFDFCF)}}
    div{{position:absolute;width:400px;border-radius:54px;overflow:hidden;box-shadow:0 14px 34px #4a3d3455}}img{{width:100%;display:block}}</style>{tags}""", wait_until="load")
    c.wait_for_timeout(300)
    im = Image.open(io.BytesIO(c.screenshot())).convert("RGB")
    im.save(OUT, "WEBP", quality=88, method=6)
    print(OUT, OUT.stat().st_size)
    b.close()

# Version History
# - ver1.0 (2026-12-23): 新規作成（ゆうさん「Irodori 中身のスクショとかもありつつ、Waiting list いれておいて」）
