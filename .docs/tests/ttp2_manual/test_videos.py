"""TTP2 手順書の操作動画（P4）: ttp2/video/ の mp4 と止め絵、ページの <video>。

- 動画のページ（VIDEO_PAGES）に <video> があり、ファイル・止め絵がそろっている
- 動画は H.264 の mp4・3MB 以下・音声トラックなし（hdlr に soun が無い）・映像トラックあり
- 止め絵は 200KB 以下・横 1280px 以下・16:9 か 16:10（縦長にしない）
- <video> は muted・playsinline・controls・preload="none"・poster・width/height（止め絵の大きさ）
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest
from conftest import SITE

REPO = SITE.parent
PAGES_DIR = REPO / "scripts" / "ttp2_manual" / "pages"
VIDEO_DIR = SITE / "video"
MAX_VIDEO = 3 * 1024 * 1024
MAX_POSTER = 200_000

# ページ → そのページに入れた動画（P4 で 1 本ずつ足す）
VIDEO_PAGES = {
    "regular-posts": "regular-start.mp4",
    "bulk-import": "bulk-import.mp4",
    "tree": "tree-create.mp4",
}


def _media(obj):
    if isinstance(obj, dict):
        if "video" in obj:
            yield obj
        for v in obj.values():
            yield from _media(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _media(v)


def page_videos(slug: str) -> list[dict]:
    return list(_media(json.loads((PAGES_DIR / f"{slug}.json").read_text(encoding="utf-8"))))


def all_videos() -> list[dict]:
    out = []
    for p in sorted(PAGES_DIR.glob("*.json")):
        out.extend(_media(json.loads(p.read_text(encoding="utf-8"))))
    return out


def handlers(data: bytes) -> list[bytes]:
    """mp4 の各トラックの種類（hdlr の handler_type: vide / soun など）"""
    out, i = [], data.find(b"hdlr")
    while i >= 0:
        out.append(data[i + 12:i + 16])
        i = data.find(b"hdlr", i + 4)
    return out


def image_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    assert data[:2] == b"\xff\xd8", f"JPEG でも PNG でもない: {path.name}"
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    raise AssertionError(f"JPEG の大きさが読めない: {path.name}")


@pytest.mark.parametrize("slug,name", sorted(VIDEO_PAGES.items()))
def test_page_has_its_video(built, pages, slug, name):
    vids = [m["video"] for m in page_videos(slug)]
    assert name in vids, f"{slug}.json に {name} が無い"
    page = pages[f"/ttp2/{slug}/"]
    videos = page.root.by_tag("video")
    assert videos, f"{slug} に <video> が無い"
    v = videos[0]
    for a in ("muted", "playsinline", "controls"):
        assert a in v.attrs, a
    assert v.attrs.get("preload") == "none"
    assert v.attrs.get("poster", "").endswith(".jpg") or v.attrs.get("poster", "").endswith(".png")
    assert v.attrs.get("width") and v.attrs.get("height"), "止め絵の大きさ（width/height）が無い"


@pytest.mark.parametrize("media", all_videos(), ids=lambda m: m["video"])
def test_video_file_is_small_silent_h264(media):
    path = VIDEO_DIR / media["video"]
    assert path.exists(), f"動画が無い: {path.name}"
    data = path.read_bytes()
    assert len(data) <= MAX_VIDEO, f"{path.name} は {len(data):,} B（3MB まで）"
    assert data[4:8] == b"ftyp", "mp4 ではない"
    assert b"avc1" in data, "H.264（avc1）ではない"
    hs = handlers(data)
    assert b"vide" in hs, "映像トラックが無い"
    assert b"soun" not in hs, "音声トラックがある（無音の動画にする）"


@pytest.mark.parametrize("media", all_videos(), ids=lambda m: m["video"])
def test_video_poster_is_small_landscape(media):
    assert media.get("poster"), f"{media['video']} に止め絵が無い"
    path = VIDEO_DIR / media["poster"]
    assert path.exists(), f"止め絵が無い: {path.name}"
    assert path.stat().st_size <= MAX_POSTER, f"{path.name} は {path.stat().st_size:,} B（200KB まで）"
    w, h = image_size(path)
    assert w <= 1280
    assert round(w / h, 2) in (1.6, 1.78), f"{path.name} は {w}x{h}（16:9 か 16:10）"
    assert media.get("alt"), "alt が無い"


# Version History
# ver1.0 (2026-12-05): 操作動画（P4）のテスト。ページの <video>・ファイル・3MB 以下・音声なし・止め絵 200KB 以下・横長
