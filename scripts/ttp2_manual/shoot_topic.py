"""TTP2 手順書の絵（トピックの 3 枚＋トピックの欄で古くなった絵）を、手元の本番ビルドの仮のページで撮る。

- 手元の本番ビルド（TTP2 の feature/topic-tag・環境変数はダミーだけ・DB は存在しない 127.0.0.1:1）に、撮影専用の
  仮のページ /zz-topic-tag-preview（?d= の base64url の JSON {view, props} を本物の Content 部品に渡すだけ）を足して next start
- /api/* はサーバーへ通さず、ブラウザの中で偽の返事を返す（一覧・設定・画像プール・AI の状態と案）。
  書き込み（POST/PUT/PATCH/DELETE）は全部止める（AI の案の POST だけ、ブラウザの中で偽の返事）
- 見た目は 2026-12-05 の shots.py（本番で撮った道具）にそろえる: DPR 2・ライト・赤枠 3px #F2416B・番号の丸・
  切り抜きは文字の行の途中で切らない・横は CSS 820px まで・横に長い部品は幅 1024 で撮る・400KB を超えたら色数を減らす
- 時刻は 2026-12-05 10:00（日本時間）に止める（前の絵と同じ日付を出すため）
- 表示は @demo_account・紫の「D」・本文は「【デモ】」の見本だけ

使い方:
  uv run --no-project --with playwright==1.64.1 --with pillow python shoot_manual_topic.py --base http://localhost:3021 --out <dir>
  （--only a,b で一部だけ）
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import re
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import quote, urlparse

PREVIEW_PATH = "/zz-topic-tag-preview"
RED = "#F2416B"
VIEWPORT = {"width": 1280, "height": 900}
NARROW = 1024
DPR = 2
MAX_BYTES = 400_000
MAX_CSS_W = 820
JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 5, 10, 0, tzinfo=JST)

AVATAR_SVG = "data:image/svg+xml;charset=utf-8," + quote(
    '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">'
    '<rect width="96" height="96" rx="48" fill="#7c3aed"/>'
    '<text x="48" y="62" font-family="Segoe UI,Arial,sans-serif" font-size="44" font-weight="700" fill="#fff" '
    'text-anchor="middle">D</text></svg>')
ACC_ID = "00000000-0000-4000-8000-00000000a001"
ACCOUNT = {"id": ACC_ID, "threads_username": "demo_account", "profile_image_url": AVATAR_SVG,
           "supports_thread_replies": True}

QUEUE_TEXTS = [
    "【デモ】朝5時に起きて、白湯を1杯。それだけで1日が静かに始まります☕",
    "【デモ】今週読んだ本から一言。「小さく始めて、毎日続ける」📚",
    "【デモ】カフェで30分だけ作業。場所を変えると、手が止まりにくくなります",
    "【デモ】朝活のコツは、前の晩に「明日やること」を1つだけ決めておくこと",
]
DIALOG_TEXT = "【デモ】読書メモは3行まで。続けるための自分ルールです📝"
SCHED_DIALOG_TEXT = "【デモ】週末は近所のパン屋さんへ。焼きたての香りで朝から元気が出ます🥐"
SCHED_ROWS = [  # (本文, 予約日時 UTC)
    ("【デモ】おはようございます。今日は朝活3日目、早起きが少し楽になってきました☀️", "2026-12-07T22:30:00.000Z"),
    ("【デモ】お昼の10分読書。今日は「習慣の続け方」の章を読みます📖", "2026-12-09T03:00:00.000Z"),
    ("【デモ】1週間のふり返り。できたことを3つ書き出すと、来週の元気が出ます✍️", "2026-12-10T11:00:00.000Z"),
]
IMPORT_TEXT = "\n".join([
    "【デモ】朝5時に起きて、白湯を1杯。\tdemo_01.png",
    "【デモ】今週読んだ本から一言。「小さく始めて、毎日続ける」📚",
    "【デモ】Threadsを続けるための3つのコツ🧵\tdemo_02.png\t【デモ】① まずは1日1投稿から\t【デモ】② 投稿する時間を決めておく",
    "【デモ】カフェで30分だけ作業。\tcafe.png",
])

# AI（形は src/app/api/ai/drafts/route.ts・文は scripts/e2e/shoot_ai_drafts.py と同じ見本）
FREE_STATUS = {"enabled": True, "plan": "free", "buzzAllowed": False, "opusLimit": 3, "opusRemaining": 3}
PAID_STATUS = {"enabled": True, "plan": "paid", "buzzAllowed": True, "opusLimit": 50, "opusRemaining": 50}
THEME = "朝活"
DRAFTS = [
    "【デモ】朝5時起きを3週間。変わったのは…\n時間が増えたことより、夜に焦らなくなったこと。\n朝のうちに1つ終わらせるだけで、1日が軽くなる。",
    "【デモ】朝の30分で、1日の気分が決まる。\nスマホを見る前に、白湯を1杯とノートに3行。\nそれだけで、午前中の集中が続くようになった。",
    "【デモ】白湯を1杯。小さく始める朝活\nいきなり5時起きを目指すと続かない。\nまずは10分早く起きて、白湯を飲むところから。",
]
BUZZ_REF = "【デモ】副業が続かないのは、なぜ？\n・やる時間を決めていない\n・最初から完璧を目指している\n・成果をすぐに求めている\n続く人は、才能より仕組みで動いている。"
PATTERN = "問いかけ → 理由 3 つ → 一言で締める"
BUZZ_DRAFTS = [
    "【デモ】朝活が3日で終わるのは、なぜ？\n・起きる時間しか決めていない\n・朝やることが決まっていない\n・夜ふかしをやめていない\n朝活は、前の晩から始まっている。",
    "【デモ】5時に起きても、何も変わらない？\n・やることを前の晩に決めていない\n・スマホから1日を始めている\n・できた日を数えていない\n大事なのは、最初の10分の使い方。",
    "【デモ】朝活、何から始めればいい？\n・白湯を1杯飲む\n・今日やることをノートに3行\n・窓を開けて外の光を浴びる\n小さく始めた人ほど、長く続く。",
]
AI_SAMPLE = "【デモ】朝活を始めて3週間。\n早起きより、夜に焦らなくなったのが大きい。\n朝のうちに1つ終わらせると、1日が軽くなる。\n小さく始めたのが続いた理由だと思う。"


def ok_drafts(drafts, *, quality="high", remaining=2, limit=3, plan="free", pattern=None):
    return {"drafts": drafts, "patternName": pattern, "quality": quality, "opusRemaining": remaining,
            "opusLimit": limit, "plan": plan}


def fid(i: int) -> str:
    return f"00000000-0000-4000-8000-{i + 1:012d}"


def queue_rows(kind: str, topics: dict[int, str] | None = None) -> list[dict]:
    topics = topics or {}
    rows = []
    for i, text in enumerate(QUEUE_TEXTS):
        row = {"id": fid(i if kind == "regular" else 200 + i), "content": text, "status": "queued", "order_index": i,
               "threads_account_id": ACC_ID, "threads_accounts": ACCOUNT, "thread_items": [], "thread": None,
               "topic_tag": topics.get(i)}
        if kind == "regular":
            row["regular_post_images"] = []
        else:
            row.update({"random_post_images": [], "post_count": 0, "last_posted_at": None})
        rows.append(row)
    return rows


def sched_rows(topics: dict[int, str] | None = None) -> list[dict]:
    topics = topics or {}
    return [{"id": fid(300 + i), "content": c, "status": "scheduled", "scheduledAt": at, "publishedAt": None,
             "errorMessage": None, "threadsAccountId": ACC_ID,
             "threads_accounts": {"id": ACC_ID, "username": "demo_account", "threads_user_id": "1234567890123456"},
             "post_images": [], "thread_items": [], "thread": None, "topic_tag": topics.get(i)}
            for i, (c, at) in enumerate(SCHED_ROWS)]


POOL_COLORS = ["#a78bfa", "#f9a8d4", "#93c5fd", "#86efac", "#fcd34d", "#fdba74"]


def demo_image(i: int) -> str:
    c = POOL_COLORS[i % len(POOL_COLORS)]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="240" height="240" viewBox="0 0 240 240">'
           f'<rect width="240" height="240" fill="{c}"/>'
           f'<circle cx="170" cy="70" r="34" fill="#ffffff" fill-opacity="0.75"/>'
           f'<path d="M0 200 L70 120 L130 180 L170 140 L240 210 L240 240 L0 240 Z" fill="#ffffff" fill-opacity="0.55"/>'
           f'<text x="24" y="52" font-family="Segoe UI,Arial,sans-serif" font-size="26" font-weight="700" '
           f'fill="#ffffff">DEMO {i + 1}</text></svg>')
    return "data:image/svg+xml;charset=utf-8," + quote(svg)


POOL = {"images": [{"id": fid(100 + i), "url": demo_image(i), "storagePath": demo_image(i),
                    "storage_path": demo_image(i), "fileName": f"demo_{i + 1:02d}.png",
                    "file_name": f"demo_{i + 1:02d}.png"} for i in range(6)]}
SCHEDULE = {"schedule": {"is_active": False, "interval_minutes": 60, "jitter_minutes": 0,
                         "posting_windows": [{"start": "08:00", "end": "22:00"}], "schedule_mode": "interval",
                         "posting_times": [], "last_posted_at": None, "schedule_anchor_at": None,
                         "image_mode": "original", "pool_image_count": "1"},
            "capabilities": {"supportsAdvancedSchedule": True}}
RANDOM_SETTINGS = {"settings": {"interval_minutes": 120, "variance_minutes": 15, "start_hour": 8, "end_hour": 22,
                                "cooldown_hours": 24, "image_mode": "original", "pool_image_count": "random",
                                "is_active": False, "current_status": "stopped", "next_run": None, "last_run": None,
                                "last_error": None}}


# ---------------------------------------------------------------- 描く・切り抜く（shots.py ver3.3 と同じ）
MARK_JS = r"""
([rects, color]) => {
  document.querySelectorAll('[id^="tut-"]').forEach(e => e.remove());
  const root = document.createElement('div');
  root.id = 'tut-root';
  root.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483647;';
  for (const r of rects) {
    const box = document.createElement('div');
    box.id = 'tut-box-' + r.n;
    box.style.cssText = `position:fixed;left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px;`
      + `border:3px solid ${color};border-radius:10px;box-sizing:border-box;`;
    const badge = document.createElement('div');
    badge.id = 'tut-num-' + r.n;
    badge.textContent = String(r.n);
    const bx = (r.pos === 'tr') ? r.x + r.w - 13 : r.x - 13;
    const by = (r.pos === 'bl') ? r.y + r.h - 13 : r.y - 13;
    badge.style.cssText = `position:fixed;left:${bx}px;top:${by}px;width:26px;height:26px;`
      + `border-radius:13px;background:${color};color:#fff;font:700 16px/26px "Segoe UI",Arial,sans-serif;`
      + 'text-align:center;box-shadow:0 1px 3px rgba(0,0,0,.25);';
    root.appendChild(box);
    root.appendChild(badge);
  }
  document.body.appendChild(root);
}
"""

LINES_JS = r"""
(root) => {
  const out = [];
  const tw = document.createTreeWalker(root || document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = tw.nextNode())) {
    if (!n.nodeValue || !n.nodeValue.trim()) continue;
    const p = n.parentElement;
    if (!p || p.closest('script,style,noscript,template,[id^="tut-"]')) continue;
    const cs = getComputedStyle(p);
    if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) continue;
    const r = document.createRange();
    r.selectNodeContents(n);
    for (const b of r.getClientRects()) {
      if (b.width < 1 || b.height < 4) continue;
      if (b.width <= 2 && b.height <= 2) continue;
      out.push([b.left, b.top, b.right, b.bottom]);
    }
  }
  return out;
}
"""

# 見えている文字に、本物らしい値が無いか（見本の文・UI の文以外を数える目安）
LEAK_JS = r"""
() => {
  const txt = document.body.innerText || '';
  const ats = [...txt.matchAll(/(?<![A-Za-z0-9._%+-])@[A-Za-z0-9_.]{2,}/g)].map(m => m[0]).filter(v => v !== '@demo_account');
  const mails = [...txt.matchAll(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g)].map(m => m[0]).filter(v => v !== 'demo@example.com');
  return { ats, mails };
}
"""

Getter = Callable[["object"], "object"]


@dataclass
class Shot:
    name: str
    view: str
    marks: list
    props: dict = field(default_factory=dict)
    ai_get: dict | None = None
    ai_post: dict | None = None
    prepare: Callable | None = None
    context: list = field(default_factory=list)
    forbid: list = field(default_factory=list)
    pad: int = 28
    min_w: int = 640
    vh: int | None = None
    vw: int | None = None
    mark_pad: int = 6
    lines_in: Getter | None = None
    fit_dialog: bool = False   # ダイアログの中身が全部見える高さまで画面を縦に伸ばす


def union(boxes: list[dict]) -> dict:
    x0 = min(b["x"] for b in boxes)
    y0 = min(b["y"] for b in boxes)
    x1 = max(b["x"] + b["width"] for b in boxes)
    y1 = max(b["y"] + b["height"] for b in boxes)
    return {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}


def fit_lines(lines, x0, y0, x1, y1, grow: bool):
    for _ in range(8):
        moved = False
        for (l, t, r, b) in lines:
            hx = l < x1 and r > x0
            vy = t < y1 and b > y0
            if hx and t < y0 < b:
                y0 = (t - 4) if grow else (b + 2)
                moved = True
            if hx and t < y1 < b:
                y1 = (b + 4) if grow else (t - 2)
                moved = True
            if vy and l < x0 < r:
                x0 = (l - 4) if grow else (r + 2)
                moved = True
            if vy and l < x1 < r:
                x1 = (r + 4) if grow else (l - 2)
                moved = True
        if not moved:
            break
    return x0, y0, x1, y1


def as_list(v):
    return v if isinstance(v, (list, tuple)) else [v]


def bbox_of(page, getter) -> dict:
    locs = as_list(getter(page))
    boxes = []
    for loc in locs:
        loc.wait_for(state="visible", timeout=15000)
        boxes.append(loc.bounding_box())
    return union([b for b in boxes if b])


def take(page, shot: Shot, out_dir: Path, log: dict) -> dict:
    vw, vh = page.viewport_size["width"], page.viewport_size["height"]
    poss = [m[2] if len(m) > 2 else "tl" for m in shot.marks]
    first = [bbox_of(page, m[1]) for m in shot.marks]
    ctx_boxes = []
    for g in shot.context:
        for loc in as_list(g(page)):
            if loc.count():
                ctx_boxes.append(loc.bounding_box())
    u = union(first + [b for b in ctx_boxes if b])
    page.evaluate("dy => window.scrollBy(0, dy)", u["y"] - max(shot.pad + 20, (vh - u["height"]) / 2))
    page.wait_for_timeout(400)
    page.evaluate("() => document.activeElement && document.activeElement.blur && document.activeElement.blur()")
    page.mouse.move(2, 2)
    page.wait_for_timeout(250)
    mb = [(m[0], bbox_of(page, m[1])) for m in shot.marks]
    cb = []
    for g in shot.context:
        for loc in as_list(g(page)):
            if loc.count():
                cb.append(loc.bounding_box())
    mp = shot.mark_pad
    rects = [{"n": n, "x": b["x"] - mp, "y": b["y"] - mp, "w": b["width"] + mp * 2, "h": b["height"] + mp * 2,
              "pos": pos} for (n, b), pos in zip(mb, poss)]
    root = shot.lines_in(page).element_handle() if shot.lines_in else None
    lines = page.evaluate(LINES_JS, root)
    page.evaluate(MARK_JS, [rects, RED])
    leak = page.evaluate(LEAK_JS)
    log["leak"][shot.name] = leak
    if leak["ats"] or leak["mails"]:
        raise RuntimeError(f"unexpected names on the page in {shot.name}: {leak}")
    allb = [{"x": r["x"] - 14, "y": r["y"] - 14, "width": r["w"] + 28, "height": r["h"] + 28} for r in rects] + \
           [b for b in cb if b]
    u = union(allb)
    core = union([{"x": r["x"], "y": r["y"], "width": r["w"], "height": r["h"]} for r in rects] +
                 [{"x": (r["x"] + r["w"] - 13 if r["pos"] == "tr" else r["x"] - 13) - 1,
                   "y": (r["y"] + r["h"] - 13 if r["pos"] == "bl" else r["y"] - 13) - 1, "width": 28, "height": 28}
                  for r in rects])
    x0, y0 = u["x"] - shot.pad, u["y"] - shot.pad
    x1, y1 = u["x"] + u["width"] + shot.pad, u["y"] + u["height"] + shot.pad
    if x1 - x0 < shot.min_w:
        extra = (shot.min_w - (x1 - x0)) / 2
        x0, x1 = x0 - extra, x1 + extra
    x0, y0, x1, y1 = fit_lines(lines, x0, y0, x1, y1, grow=True)
    cut_top, cut_bottom = 0.0, float(vh)
    for g in shot.forbid:
        loc = g(page)
        for i in range(loc.count()):
            fb = loc.nth(i).bounding_box()
            if not fb:
                continue
            if fb["y"] + fb["height"] <= core["y"]:
                cut_top = max(cut_top, fb["y"] + fb["height"] + 2)
            elif fb["y"] >= core["y"] + core["height"]:
                cut_bottom = min(cut_bottom, fb["y"] - 2)
            else:
                raise RuntimeError(f"forbidden element overlaps the marks in {shot.name}")
    y0, y1 = max(y0, cut_top), min(y1, cut_bottom)
    left_min = 0.0
    side = page.locator("aside").first
    if side.count() and side.is_visible():
        sb = side.bounding_box()
        if sb and sb["x"] + sb["width"] <= core["x"]:
            left_min = sb["x"] + sb["width"] + 1
    x0, x1 = max(left_min, x0), min(vw, x1)
    y0, y1 = max(0, y0), min(vh, y1)
    x0, y0, x1, y1 = fit_lines(lines, x0, y0, x1, y1, grow=False)
    if y0 > core["y"] or y1 < core["y"] + core["height"] or x0 > core["x"] or x1 < core["x"] + core["width"]:
        raise RuntimeError(f"crop cuts the marks in {shot.name} (make vh larger or reduce context)")
    clip = {"x": round(x0), "y": round(y0), "width": round(x1 - x0), "height": round(y1 - y0)}
    if clip["width"] > MAX_CSS_W:
        raise RuntimeError(f"crop is {clip['width']}px wide in {shot.name} (max {MAX_CSS_W})")
    png = page.screenshot(clip=clip, animations="disabled", caret="hide")
    page.evaluate("() => document.querySelectorAll('[id^=\"tut-\"]').forEach(e => e.remove())")
    out = out_dir / f"{shot.name}.png"
    quant = False
    if len(png) > MAX_BYTES:
        from PIL import Image
        im = Image.open(io.BytesIO(png)).convert("RGB").quantize(colors=128, method=Image.Quantize.MEDIANCUT)
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        png, quant = buf.getvalue(), True
    out.write_bytes(png)
    info = {"file": str(out), "px": [clip["width"] * DPR, clip["height"] * DPR], "bytes": len(png),
            "quantized": quant, "clip_css": clip, "viewport": [vw, vh]}
    print(f"[shot] {info}", flush=True)
    return info


# ---------------------------------------------------------------- 画面の部品
def dlg(page):
    return page.get_by_role("dialog").last


def add_dialog(page):
    return page.locator('[role="dialog"]').filter(has_text="投稿をキューに追加")


def sched_dialog(page):
    return page.locator('[role="dialog"]').filter(has_text="予約投稿を作成")


def edit_dialog(page):
    return page.get_by_role("dialog", name="投稿を編集")


def add_btn(page):
    return page.get_by_role("button", name="キューに追加", exact=True).first


def settle(page, ms: int = 600) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(ms)


def select_account(page, label: str) -> None:
    tab = page.get_by_role("tablist", name=label).get_by_role("tab", name="@demo_account", exact=True)
    if tab.count():
        tab.wait_for(state="visible", timeout=15000)
        if tab.get_attribute("aria-selected") != "true":
            tab.click()


def prep_queue(page, view: str) -> None:
    add_btn(page).wait_for(state="visible", timeout=30000)
    select_account(page, "定期投稿のアカウント" if view == "regular" else "ランダム投稿のアカウント")
    page.wait_for_function(
        "() => [...document.querySelectorAll('button')].some(b => b.textContent.trim() === 'キューに追加' && !b.disabled)",
        timeout=30000)
    page.get_by_text(QUEUE_TEXTS[0], exact=False).first.wait_for(state="visible", timeout=20000)
    settle(page, 600)
    page.evaluate("() => window.scrollTo(0, 0)")


def open_add(page, view: str, text: str | None):
    prep_queue(page, view)
    add_btn(page).click()
    d = add_dialog(page)
    d.wait_for(state="visible", timeout=15000)
    if text is not None:
        d.get_by_role("textbox", name="投稿内容を入力", exact=True).fill(text)
    page.wait_for_timeout(500)
    return d


def wait_ai(page, name: str) -> None:
    add_dialog(page).get_by_role("button", name=name, exact=True).wait_for(state="visible", timeout=15000)
    page.wait_for_timeout(300)


def prep_add_dialog(view: str, text: str | None = DIALOG_TEXT, ai: str | None = None):
    def fn(page):
        open_add(page, view, text)
        if ai:
            wait_ai(page, ai)
        else:
            page.wait_for_timeout(600)
    return fn


TOPIC_ADD_TEXT = "【デモ】朝5時に起きて、白湯を1杯。\nそれだけで1日が静かに始まります☕"


def prep_topic_add(page):
    open_add(page, "regular", TOPIC_ADD_TEXT)
    wait_ai(page, "AIで文章を改善する")
    topic = page.locator("#queue-composer-topic")
    topic.fill("朝活")
    topic.evaluate("el => el.blur()")
    add_dialog(page).get_by_role("group", name="Threads での出方").wait_for(state="visible", timeout=5000)
    page.wait_for_timeout(300)


def prep_ai_drafts(page):
    open_add(page, "regular", None)
    wait_ai(page, "AIで案を作る")
    add_dialog(page).get_by_role("button", name="AIで案を作る", exact=True).click()
    page.get_by_role("textbox", name="テーマ").fill(THEME)
    add_dialog(page).get_by_role("button", name="案を作る", exact=True).click()
    page.locator('ol[aria-label="AIの案"]').wait_for(state="visible", timeout=10000)
    page.wait_for_timeout(500)


def prep_ai_buzz(page):
    open_add(page, "regular", None)
    wait_ai(page, "AIで案を作る")
    add_dialog(page).get_by_role("button", name="AIで案を作る", exact=True).click()
    page.get_by_role("textbox", name="テーマ").fill(THEME)
    page.get_by_role("button", name="バズの型を使う", exact=True).click()
    page.get_by_role("textbox", name="伸びている投稿").fill(BUZZ_REF)
    add_dialog(page).get_by_role("button", name="案を作る", exact=True).click()
    page.locator('ol[aria-label="AIの案"]').wait_for(state="visible", timeout=10000)
    page.wait_for_timeout(500)


def first_use_btn(page):
    return page.locator('ol[aria-label="AIの案"] li').first.get_by_role("button", name="この案を使う")


def prep_edit(page):
    prep_queue(page, "regular")
    page.get_by_role("button", name=f"{QUEUE_TEXTS[0]}の操作").first.click()
    page.get_by_role("button", name="編集", exact=True).first.click()
    d = edit_dialog(page)
    d.wait_for(state="visible", timeout=10000)
    d.get_by_role("group", name="Threads での出方").wait_for(state="visible", timeout=5000)
    page.wait_for_timeout(500)


def topic_label_and_input(dialog_getter, input_id: str):
    def fn(page):
        inp = page.locator(f"#{input_id}")
        label = dialog_getter(page).locator(f'label[for="{input_id}"]').locator("xpath=..")
        return [label, inp]
    return fn


def preview_inner(dialog_getter):
    def fn(page):
        g = dialog_getter(page).get_by_role("group", name="Threads での出方")
        return [g.locator(":scope > span").first, g.locator(":scope > p").first]
    return fn


# --- 予約投稿
def s_rows(page):
    return page.get_by_role("list", name="リスト表示の予約投稿一覧").get_by_role("listitem")


def prep_sched(page) -> None:
    s_rows(page).first.wait_for(state="visible", timeout=30000)
    settle(page, 800)
    n = s_rows(page).count()
    if n != len(SCHED_ROWS):
        raise RuntimeError(f"scheduled rows: {n}")
    page.evaluate("() => window.scrollTo(0, 0)")


def prep_sched_dialog(page) -> None:
    prep_sched(page)
    page.get_by_role("button", name="新規予約投稿", exact=True).click()
    d = sched_dialog(page)
    d.wait_for(state="visible", timeout=15000)
    d.locator("#scheduled-composer-datetime").fill("2026-12-12T08:30")
    d.get_by_role("textbox", name="投稿内容を入力", exact=True).fill(SCHED_DIALOG_TEXT)
    page.wait_for_timeout(700)


# --- 一括取り込み
def menu_tab(page, name: str):
    return page.get_by_role("tablist", name="定期投稿メニュー").get_by_role("tab", name=name, exact=True)


def import_box(page):
    return page.locator("#import-text")


def stats_card(page):
    return page.get_by_text("稼働状況", exact=True).locator(
        "xpath=ancestor::*[.//*[normalize-space(text())='次回投稿']][1]")


def import_format(page):
    return page.get_by_role("region", name="一括取り込みの入力形式")


def prep_import(parse: bool):
    def fn(page):
        prep_queue(page, "regular")
        menu_tab(page, "一括取り込み").click()
        import_box(page).wait_for(state="visible", timeout=15000)
        settle(page, 600)
        import_box(page).fill(IMPORT_TEXT)
        page.wait_for_timeout(300)
        if parse:
            page.get_by_role("button", name="解析", exact=True).click()
            page.get_by_text(re.compile(r"^\d+件検出 / \d+件選択中$")).wait_for(state="visible", timeout=15000)
            settle(page, 800)
    return fn


# ---------------------------------------------------------------- 撮る物
PAID = {"accounts": [ACCOUNT], "plan": "paid", "threadPostsEnabled": True, "topicTagsEnabled": True}
FREE_NO_TREE = {"accounts": [ACCOUNT], "plan": "free", "threadPostsEnabled": False, "topicTagsEnabled": True}
REG = {**PAID, "fixedTimesEnabled": True}
SCHED = {**PAID, "posts": sched_rows(), "selectedAccountId": ""}
SCHED_TOPIC = {**PAID, "posts": sched_rows({0: "朝活"}), "selectedAccountId": ""}
DIALOG_CROP = dict(context=[lambda p: dlg(p)], lines_in=dlg, pad=4, min_w=0, fit_dialog=True)


def sched_row0(p):
    return s_rows(p).first


SHOTS: list[Shot] = [
    # ---- 新しい 3 枚
    Shot("topic-add", "regular", props=REG, ai_get=FREE_STATUS, prepare=prep_topic_add, fit_dialog=True,
         marks=[(1, topic_label_and_input(add_dialog, "queue-composer-topic")),
                (2, preview_inner(add_dialog), "bl")],
         context=[lambda p: add_dialog(p).get_by_role("heading", name="投稿をキューに追加"),
                  lambda p: add_dialog(p).get_by_role("textbox", name="投稿内容を入力", exact=True)],
         lines_in=add_dialog, pad=28, min_w=0),
    Shot("topic-edit", "regular", props={**REG, "_topics": {0: "朝活"}}, ai_get=FREE_STATUS, prepare=prep_edit,
         marks=[(1, topic_label_and_input(edit_dialog, "queue-editor-topic")),
                (2, lambda p: edit_dialog(p).get_by_role("button", name="変更を保存", exact=True))],
         **DIALOG_CROP),
    Shot("topic-scheduled", "scheduled", props=SCHED_TOPIC, prepare=prep_sched, vw=NARROW, vh=1300,
         marks=[(1, lambda p: s_rows(p).nth(0).locator('button[title="トピックを直す"]'), "tr"),
                (2, lambda p: s_rows(p).nth(1).get_by_role("button", name="トピックを追加", exact=True), "tr")],
         context=[lambda p: s_rows(p).nth(0).get_by_text("@demo_account", exact=True),
                  lambda p: s_rows(p).nth(1).get_by_role("button", name=SCHED_ROWS[1][0] + "を編集", exact=True)],
         forbid=[lambda p: s_rows(p).nth(1).get_by_text("投稿日時", exact=True)]),
    # ---- 撮り直し（印の番号は前のまま）
    Shot("queue-add-dialog", "regular", props=REG, ai_get=FREE_STATUS, prepare=prep_add_dialog("regular"),
         marks=[(1, lambda p: add_dialog(p).get_by_role("button", name=re.compile(r"^追加")))], **DIALOG_CROP),
    Shot("random-add-dialog", "random", props=PAID, ai_get=FREE_STATUS, prepare=prep_add_dialog("random"),
         marks=[(1, lambda p: add_dialog(p).get_by_role("button", name=re.compile(r"^追加")))], **DIALOG_CROP),
    Shot("scheduled-new", "scheduled", props=SCHED, ai_get=FREE_STATUS, prepare=prep_sched_dialog,
         marks=[(1, lambda p: sched_dialog(p).locator("#scheduled-composer-account").locator("xpath=..")),
                (2, lambda p: sched_dialog(p).locator("#scheduled-composer-datetime").locator("xpath=..")),
                (3, lambda p: sched_dialog(p).get_by_role("textbox", name="投稿内容を入力", exact=True)),
                (4, lambda p: sched_dialog(p).get_by_role("button", name=re.compile(r"^予約する")))],
         context=[sched_dialog], lines_in=sched_dialog, pad=4, min_w=0, fit_dialog=True),
    Shot("scheduled-list", "scheduled", props=SCHED, prepare=prep_sched, vw=NARROW, vh=1300,
         marks=[(1, lambda p: p.get_by_role("button", name="新規予約投稿", exact=True))],
         context=[sched_row0], forbid=[lambda p: s_rows(p).nth(1)]),
    Shot("scheduled-row", "scheduled", props=SCHED, prepare=prep_sched, vw=NARROW,
         marks=[(1, lambda p: sched_row0(p).get_by_role("button", name=SCHED_ROWS[0][0] + "を編集", exact=True), "tr"),
                (2, lambda p: sched_row0(p).get_by_role("button", name="画像を追加", exact=True), "bl"),
                (3, lambda p: sched_row0(p).locator('input[aria-label="投稿日時"]').locator("xpath=.."), "tr"),
                (4, lambda p: sched_row0(p).get_by_role("button", name=re.compile("のツリーを編集$"))),
                (5, lambda p: sched_row0(p).get_by_role("button", name="削除", exact=True), "tr")],
         context=[sched_row0], forbid=[lambda p: s_rows(p).nth(1)]),
    Shot("bulk-import-tab", "regular", props=REG, vw=NARROW, vh=1100, prepare=prep_import(parse=False),
         marks=[(1, lambda p: menu_tab(p, "一括取り込み")), (2, import_box, "tr"),
                (3, lambda p: p.get_by_role("button", name="解析", exact=True))],
         context=[import_format],
         forbid=[stats_card, lambda p: p.get_by_role("tablist", name="定期投稿のアカウント")]),
    Shot("bulk-import-preview", "regular", props=REG, vw=NARROW, vh=1400, prepare=prep_import(parse=True),
         marks=[(1, lambda p: p.get_by_text(re.compile(r"^\d+件検出 / \d+件選択中$")), "bl"),
                (2, lambda p: p.get_by_text("紐付けOK", exact=True).first.locator("xpath=../..")),
                (3, lambda p: p.get_by_role("alert").filter(has_text="画像プールに見つかりません"), "tr"),
                (4, lambda p: p.get_by_role("button", name=re.compile(r"^選択した\d+件を取り込む$")), "bl")],
         forbid=[import_format]),
    Shot("ai-button", "regular", props=FREE_NO_TREE, ai_get=FREE_STATUS,
         prepare=prep_add_dialog("regular", text=None, ai="AIで案を作る"),
         marks=[(1, lambda p: add_dialog(p).get_by_role("button", name="AIで案を作る", exact=True))], **DIALOG_CROP),
    Shot("ai-improve", "regular", props=FREE_NO_TREE, ai_get=FREE_STATUS,
         prepare=prep_add_dialog("regular", text=AI_SAMPLE, ai="AIで文章を改善する"),
         marks=[(1, lambda p: add_dialog(p).get_by_role("button", name="AIで文章を改善する", exact=True))],
         **DIALOG_CROP),
    Shot("ai-drafts", "regular", props=FREE_NO_TREE, ai_get=FREE_STATUS, ai_post=ok_drafts(DRAFTS),
         prepare=prep_ai_drafts,
         marks=[(1, lambda p: p.get_by_role("textbox", name="テーマ")),
                (2, lambda p: add_dialog(p).get_by_role("button", name="案を作る", exact=True)),
                (3, first_use_btn)], **DIALOG_CROP),
    Shot("ai-buzz", "regular", props={**FREE_NO_TREE, "plan": "paid"}, ai_get=PAID_STATUS,
         ai_post=ok_drafts(BUZZ_DRAFTS, remaining=48, limit=50, plan="paid", pattern=PATTERN),
         prepare=prep_ai_buzz,
         marks=[(1, lambda p: p.get_by_role("button", name="バズの型を使う", exact=True)),
                (2, lambda p: p.get_by_role("textbox", name="伸びている投稿")),
                (3, first_use_btn)], **DIALOG_CROP),
]


def page_url(base: str, view: str, props: dict) -> str:
    clean = {k: v for k, v in props.items() if not k.startswith("_")}
    raw = json.dumps({"view": view, "props": clean}, ensure_ascii=False).encode("utf-8")
    return f"{base}{PREVIEW_PATH}?d={base64.urlsafe_b64encode(raw).decode().rstrip('=')}"


def install_guard(ctx, host: str, shot: Shot, log: dict) -> None:
    topics = shot.props.get("_topics") or {}

    def api_get(path: str):
        if path == "/api/regular-posts":
            return {"posts": queue_rows("regular", topics)}
        if path == "/api/random-posts":
            return {"posts": queue_rows("random", topics)}
        if path == "/api/regular-posts/schedule":
            return SCHEDULE
        if path == "/api/random-posts/settings":
            return RANDOM_SETTINGS
        if path == "/api/random-posts/history":
            return {"history": []}
        if path == "/api/image-pool":
            return POOL
        if path == "/api/ai/drafts":
            return shot.ai_get or FREE_STATUS
        return None

    def handler(route, request):
        u = urlparse(request.url)
        if u.hostname != host:
            log["blocked"].append(f"{request.method} {u.hostname}{u.path} (外部)")
            return route.abort()
        if u.path == "/api/ai/drafts" and request.method == "POST":
            if shot.ai_post is None:
                log["blocked"].append(f"POST {u.path} (no fake)")
                return route.abort()
            log["ai_posts"].append(shot.name)
            return route.fulfill(status=200, json=shot.ai_post)
        if request.method not in ("GET", "HEAD"):
            log["blocked"].append(f"{request.method} {u.path}")
            return route.abort()
        if u.path.startswith("/api/"):
            body = api_get(u.path)
            if body is None:
                log["unknown_api"].append(f"{request.method} {u.path}")
                return route.fulfill(status=404, json={"error": "not faked"})
            log["faked"][u.path] = log["faked"].get(u.path, 0) + 1
            return route.fulfill(status=200, json=body)
        if u.path == PREVIEW_PATH or u.path.startswith("/_next/") or u.path in ("/icon.png", "/favicon.ico"):
            log["passed"][f"{request.method} {u.path if u.path != PREVIEW_PATH else PREVIEW_PATH}"] = \
                log["passed"].get(f"{request.method} {u.path}", 0) + 1
            return route.continue_()
        log["prefetch"].append(f"GET {u.path}")
        return route.fulfill(status=204, body="")

    ctx.route("**/*", handler)


def main(argv=None) -> int:
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = a.base.rstrip("/")
    host = urlparse(base).hostname
    only = {s for s in a.only.split(",") if s}
    log: dict = {"blocked": [], "passed": {}, "faked": {}, "unknown_api": [], "prefetch": [], "ai_posts": [],
                 "console": {}, "leak": {}, "shots": [], "errors": []}
    rc = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="chrome", args=["--lang=ja-JP"])
        try:
            for shot in SHOTS:
                if only and shot.name not in only:
                    continue
                vw, vh = shot.vw or VIEWPORT["width"], shot.vh or VIEWPORT["height"]
                ctx = browser.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=DPR,
                                          locale="ja-JP", timezone_id="Asia/Tokyo", color_scheme="light")
                install_guard(ctx, host, shot, log)
                page = ctx.new_page()
                page.clock.set_fixed_time(NOW)
                errs: list[str] = []
                page.on("console", lambda m, errs=errs: errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e, errs=errs: errs.append(f"pageerror: {e}"))
                page.on("dialog", lambda d: d.dismiss())
                try:
                    page.goto(page_url(base, shot.view, shot.props), wait_until="domcontentloaded", timeout=60000)
                    settle(page, 800)
                    if shot.prepare:
                        shot.prepare(page)
                    if shot.fit_dialog:
                        h = page.evaluate("() => { const d = [...document.querySelectorAll('[role=dialog]')].pop();"
                                          " return d ? d.scrollHeight : 0 }")
                        need = int((h + 4) / 0.9) + 40
                        if need > vh:
                            page.set_viewport_size({"width": vw, "height": need})
                            page.wait_for_timeout(500)
                    log["shots"].append(take(page, shot, out, log))
                except Exception as exc:  # noqa: BLE001
                    rc = 1
                    log["errors"].append({"shot": shot.name, "error": repr(exc)[:400]})
                    print(f"[error] {shot.name}: {exc!r}"[:500], flush=True)
                    traceback.print_exc(limit=3)
                    try:
                        page.screenshot(path=str(out / f"_err-{shot.name}.png"))
                    except Exception:  # noqa: BLE001
                        pass
                finally:
                    log["console"][shot.name] = errs
                    ctx.close()
        finally:
            browser.close()
    log["write_methods_blocked"] = len(log["blocked"])
    (out / f"_log_{time.strftime('%H%M%S')}.json").write_text(json.dumps(log, ensure_ascii=False, indent=1),
                                                              encoding="utf-8")
    print(json.dumps({k: log[k] for k in ("faked", "blocked", "unknown_api", "ai_posts", "errors")},
                     ensure_ascii=False))
    print("console errors:", {k: v for k, v in log["console"].items() if v})
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
