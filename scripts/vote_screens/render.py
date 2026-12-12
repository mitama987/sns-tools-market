"""投票ページの「実画面モック」を描いて、カードに出す絵（1280x720 WebP）にする。

  uv run --no-project --with playwright --with pillow python scripts/vote_screens/render.py [--product ttp2] [写しを置くフォルダ]

- 製品（--product・既定 ttp2）: 並びと題は vote/config/<製品>.json
- 元: ttp2 は scripts/vote_screens/<id>.html、ほかは scripts/vote_screens/<製品>/<id>.html（1280x720・共通はそれぞれの base.css）
- 出す物: vote/img/<製品>/<id>.webp（1280x720・120KB 未満・2 倍で描いて縮める）
- 写しのフォルダを渡すと、<no>_<id>.png（1280x720）・<id>.webp・contact_sheet.png（2 列・番号つき）も置く
- はみ出し（画面の外に出た物・.fit の文字が切れた物）があれば名前を出して 1 で終わる
Uses an already installed Chromium. Do NOT run `playwright install` (it removes other projects' builds).
"""
import argparse
import json
import pathlib
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument('copy_dir', nargs='?', help='写しを置くフォルダ（PNG・WebP・contact_sheet.png）')
ap.add_argument('--product', default='ttp2', help='製品（vote/config/<製品>.json・既定 ttp2）')
args = ap.parse_args()

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PRODUCT = args.product
SRC = HERE if PRODUCT == 'ttp2' else HERE / PRODUCT  # ttp2 の元は今までどおり vote_screens/ の直下
OUT_IMG = ROOT / 'vote' / 'img' / PRODUCT
cfg = json.loads((ROOT / 'vote' / 'config' / (PRODUCT + '.json')).read_text(encoding='utf-8'))
copy_dir = pathlib.Path(args.copy_dir) if args.copy_dir else None
OUT_IMG.mkdir(parents=True, exist_ok=True)
if copy_dir:
    copy_dir.mkdir(parents=True, exist_ok=True)

CHECK = """() => {
  const bad = [];
  for (const e of document.querySelectorAll('body *')) {
    const r = e.getBoundingClientRect();
    if (r.width && (r.right > 1281 || r.bottom > 721 || r.left < -1 || r.top < -1)) bad.push('outside: ' + (e.className || e.tagName));
  }
  // 文字が枠から出た・切れた（.post はわざと「…」にしている）
  for (const e of document.querySelectorAll('body *')) {
    if (e.closest('svg') || e.classList.contains('post')) continue;
    if (e.scrollWidth > e.clientWidth + 1) bad.push('cut: ' + (e.className || e.tagName) + ' ' + e.textContent.trim().slice(0, 20));
  }
  // 右下の「イメージ」の札（今は描かない・ページの見出しの下に断り書き）。札があるときだけ重なりを見る
  const n = document.querySelector('.imgnote');
  if (n) {
    const note = n.getBoundingClientRect();
    for (const e of document.querySelectorAll('.card, .story')) {
      const r = e.getBoundingClientRect();
      if (r.bottom > note.top - 4 && r.right > note.left) bad.push('under badge: ' + e.className);
    }
  }
  return bad;
}"""

problems = []
made = []
with sync_playwright() as pw:
    try:
        b = pw.chromium.launch()
    except Exception as e:  # この版の Playwright 用の Chromium が無い → 入っている Chrome で描く（playwright install はしない）
        print('bundled Chromium not found, using channel=chrome:', str(e).splitlines()[0])
        b = pw.chromium.launch(channel='chrome')
    pg = b.new_page(viewport={'width': 1280, 'height': 720}, device_scale_factor=2)  # 2 倍で描いて 1280x720 に縮める（高精細の画面でも文字が荒れない）
    reqs = []
    pg.on('request', lambda r: reqs.append(r.url))
    for o in cfg['options']:
        oid, no = o['id'], o['no']
        pg.goto((SRC / (oid + '.html')).as_uri())
        pg.evaluate('document.fonts.ready')
        pg.wait_for_timeout(200)
        bad = pg.evaluate(CHECK)
        if bad:
            problems.append((oid, bad))
        png = (copy_dir or SRC) / ('%02d_%s.png' % (no, oid))
        pg.screenshot(path=str(png))
        im = Image.open(png).convert('RGB').resize((1280, 720), Image.LANCZOS)
        wp = OUT_IMG / (oid + '.webp')
        q = 90
        while True:
            im.save(wp, 'WEBP', quality=q, method=6)
            if wp.stat().st_size < 120000 or q <= 60:
                break
            q -= 6
        if copy_dir:
            shutil.copy(wp, copy_dir / wp.name)
        else:
            png.unlink()
        made.append((no, oid, o['title'], wp))
        print('%2d %s webp %5d B (q%d) %s' % (no, oid, wp.stat().st_size, q, ('PROBLEM ' + '; '.join(bad)) if bad else 'ok'))
    b.close()
    other = [u for u in reqs if not u.startswith('file:')]
    if other:
        problems.append(('requests', other))

if copy_dir:
    # 2 列の一覧（番号つき）。絵は 640x360 のまま
    font = None
    for f in ('C:/Windows/Fonts/NotoSansJP-VF.ttf', 'C:/Windows/Fonts/YuGothB.ttc', 'C:/Windows/Fonts/meiryob.ttc'):
        try:
            font = ImageFont.truetype(f, 26)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    W, H, CAP, GAP = 640, 360, 48, 24
    rows = (len(made) + 1) // 2
    sheet = Image.new('RGB', (GAP + 2 * (W + GAP), GAP + rows * (CAP + H + GAP)), '#fbf6ef')
    d = ImageDraw.Draw(sheet)
    for i, (no, oid, title, wp) in enumerate(made):
        x = GAP + (i % 2) * (W + GAP)
        y = GAP + (i // 2) * (CAP + H + GAP)
        d.text((x, y + 6), '%d. %s（%s）' % (no, title, oid), fill='#23201c', font=font)
        sheet.paste(Image.open(wp).convert('RGB').resize((W, H), Image.LANCZOS), (x, y + CAP))
    sheet.save(copy_dir / 'contact_sheet.png')
    print('contact sheet:', copy_dir / 'contact_sheet.png')

if problems:
    print('PROBLEMS:', problems)
    sys.exit(1)
print('all ok')

# Version History
# ver1.0 (2026-12-07): 新規。10 枚を描いて 640x360 WebP に（60KB 未満まで画質を下げる）・はみ出しの検査・2 列の一覧
# ver1.1 (2026-12-07): 2 倍で描いて 1280x720 WebP に（ゆうさん「解像度が荒い」・120KB 未満）
# ver1.2 (2026-12-07): 「イメージ」の札をやめた（ゆうさん・ページの見出しの下に断り書き）。札が無いときは重なりを見ない
# ver1.3 (2026-12-13): --product（既定 ttp2）。設定は vote/config/<製品>.json・元は ttp2 だけ直下、ほかは vote_screens/<製品>/・出力は vote/img/<製品>/。Playwright の Chromium が無いときは入っている Chrome（channel=chrome）で描く
