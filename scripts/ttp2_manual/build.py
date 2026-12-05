#!/usr/bin/env python3
"""ThreadsToolsPro2 手順書（market.youpapatools.com/ttp2/）を組み立てる。

ページごとの中身（pages/*.json）＋ 型 1 つ（template.html）＋ 並び（site.json）から、
ttp2/**/index.html を書き出す。見た目は ttp2/manual.css・動きは ttp2/manual.js（手で書く・ここでは書き出さない）。

    uv run --no-project python scripts/ttp2_manual/build.py            # 書き出す（足りない絵は仮の箱で出して一覧を出す）
    uv run --no-project python scripts/ttp2_manual/build.py --release  # 絵が 1 枚でも足りなければ終了コード 1

中身の JSON の書き方（1 ステップ＝絵 1 つ＋見出し 24 字まで＋説明 1 行 70 字まで）:
    page   : slug・title・lead・description・draft・actions[{label, href}]・blocks[]
    blocks : overview{caption, items[{label, href}]} / section{id, no, title, blocks[]} / next{href, label}
    section の blocks : steps{steps[]} / tabs{label, end, tabs[{id, label, steps[]}]} / group{id, no, title, steps[]} / note{title, text}
                       / more{id, summary, items[]}（ステップに付かない、たたんだ項。絵の要らない短い補足だけに使う）
    step   : title・text・media・info{label, lines[]}（ⓘ）・more{summary, items[]}（くわしく）・id
    media  : {shot, alt, ratio} スクショ（ttp2/shots/）／{flow[], variant: steps|path, label} 図／{video, poster, alt} 動画（ttp2/video/）
             ／{compare[{title, text, href, here}], label} 並べて比べる図（矢印なし・here＝このページの箱に印）
    文の中 : [文字](行き先) リンク（行き先は ttp2/ から見た相対・https://…・@app＝アプリのログイン）／**太字**／ | で区切ると、そのまとまりの途中で折り返さない
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SITE_DIR = REPO / "ttp2"
SHOTS = "shots"
VIDEO = "video"

DRAFT_TEXT = "このページは準備中です"


def esc(s) -> str:
    return html.escape(str(s), quote=True)


@dataclass
class Ctx:
    slug: str
    base: str                      # このページから ttp2/ への相対（"" か "../"）
    app: str = "https://threadtoolspro2.vercel.app/login"
    missing: list = field(default_factory=list)
    n_info: int = 0

    def href(self, href: str) -> str:
        if href == "@app":
            return self.app
        if re.match(r"^(https?:|mailto:|#)", href):
            return href
        return self.base + href


# ---------- 文の中の小さな書き方 ----------
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def inline(text: str, ctx: Ctx) -> str:
    """escape してから [リンク](先)・**太字**・| の折り返さないまとまり を HTML に。"""
    def one(chunk: str) -> str:
        out = esc(chunk)

        def link(m):
            href = ctx.href(html.unescape(m.group(2)))
            ext = href.startswith(("http://", "https://"))
            extra = ' target="_blank" rel="noopener"' if ext else ""
            return f'<a href="{esc(href)}"{extra}>{m.group(1)}</a>'

        out = _LINK.sub(link, out)
        return _BOLD.sub(r"<b>\1</b>", out)

    if "|" not in text:
        return one(text)
    return "".join(f'<span class="nw">{one(c)}</span>' for c in text.split("|"))


def plain(text: str) -> str:
    """aria-label などに使う、書き方の印を外した文。"""
    text = _LINK.sub(r"\1", text)
    return _BOLD.sub(r"\1", text).replace("|", "")


# ---------- 絵の大きさ（PNG の頭だけ読む） ----------
def png_size(path: Path):
    with path.open("rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def jpeg_size(path: Path):
    """JPEG の幅と高さ（SOF の印を探す）。JPEG でなければ None"""
    data = path.read_bytes()
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return None


# ---------- 部品 ----------
def render_info(info: dict, ctx: Ctx) -> str:
    ctx.n_info += 1
    pid = f"info-{ctx.n_info}"
    lines = "".join(f'<span class="info-line">{inline(t, ctx)}</span>' for t in info["lines"])
    return (f'<span class="info info--start"><button type="button" class="info-btn" aria-label="{esc(info["label"])}" '
            f'aria-expanded="false" aria-controls="{pid}"><span aria-hidden="true">i</span></button>'
            f'<span class="info-pop" id="{pid}" role="note">{lines}</span></span>')


def render_more(more: dict, ctx: Ctx) -> str:
    items = "".join(f"<li>{inline(t, ctx)}</li>" for t in more["items"])
    mid = f' id="{esc(more["id"])}"' if more.get("id") else ""
    return (f'<details class="m-more"{mid}><summary><span class="m-more-b"><span class="m-more-k">くわしく</span>'
            f'<span class="m-more-t">{inline(more["summary"], ctx)}</span></span></summary><ul>{items}</ul></details>')


def render_flow(media: dict, ctx: Ctx) -> str:
    variant = media.get("variant", "steps")
    items = media["flow"]
    lis = []
    for i, label in enumerate(items, 1):
        cls = ' class="is-goal"' if i == len(items) else ""
        no = f'<span class="m-flow-no">{i}</span>' if variant == "path" else ""
        lis.append(f'<li{cls}>{no}<span class="m-flow-label">{inline(label, ctx)}</span></li>')
    label = esc(media.get("label", "流れ"))
    return (f'<figure class="m-diagram m-diagram--{variant}" role="img" aria-label="{label}">'
            f'<ol class="m-flow m-flow--{variant}">{"".join(lis)}</ol></figure>')


def render_compare(media: dict, ctx: Ctx) -> str:
    """並べて比べる図（矢印なし）。here＝このページの箱に印・href があれば題をリンクに。"""
    lis = []
    for it in media["compare"]:
        title = inline(it["title"], ctx)
        if it.get("href"):
            title = f'<a href="{esc(ctx.href(it["href"]))}">{title}</a>'
        here = '<span class="m-cmp-here">このページ</span>' if it.get("here") else ""
        cls = ' class="is-here"' if it.get("here") else ""
        lis.append(f'<li{cls}><span class="m-cmp-head"><span class="m-cmp-title">{title}</span>{here}</span>'
                   f'<span class="m-cmp-text">{inline(it["text"], ctx)}</span></li>')
    label = esc(media.get("label", "比べる"))
    return (f'<figure class="m-diagram m-diagram--compare" aria-label="{label}">'
            f'<ul class="m-compare">{"".join(lis)}</ul></figure>')


def render_shot(media: dict, ctx: Ctx) -> str:
    name = media["shot"]
    rel = f"{SHOTS}/{name}"
    path = SITE_DIR / SHOTS / name
    alt = esc(media.get("alt", ""))
    if path.exists():
        size = png_size(path)
        wh = f' width="{size[0]}" height="{size[1]}"' if size else ""
        return (f'<figure class="m-shot" data-shot="{esc(rel)}"><img src="{esc(ctx.base + rel)}" alt="{alt}"{wh} '
                f'loading="lazy" decoding="async"></figure>')
    ctx.missing.append({"file": f"ttp2/{rel}", "page": "/ttp2/" + (ctx.slug + "/" if ctx.slug else "")})
    ratio = esc(media.get("ratio", "16/10"))
    return (f'<figure class="m-shot m-shot--todo" data-shot="{esc(rel)}" style="aspect-ratio:{ratio}" '
            f'role="img" aria-label="{alt}"><b>絵を準備中</b><code>{esc(name)}</code></figure>')


def render_video(media: dict, ctx: Ctx) -> str:
    """無音の動画。止め絵（poster）の大きさを width/height に入れて、読み込む前から枠の高さを決める。
    動画か止め絵のファイルが無ければ「足りない絵」に数える（--release で止まる）。"""
    src = ctx.base + f"{VIDEO}/{media['video']}"
    poster = ctx.base + f"{VIDEO}/{media['poster']}" if media.get("poster") else ""
    p = f' poster="{esc(poster)}"' if poster else ""
    for name in (media["video"], media.get("poster")):
        if name and not (SITE_DIR / VIDEO / name).exists():
            ctx.missing.append({"file": f"ttp2/{VIDEO}/{name}", "page": "/ttp2/" + (ctx.slug + "/" if ctx.slug else "")})
    wh = ""
    ppath = SITE_DIR / VIDEO / media["poster"] if media.get("poster") else None
    if ppath and ppath.exists():
        size = png_size(ppath) or jpeg_size(ppath)
        wh = f' width="{size[0]}" height="{size[1]}"' if size else ""
    return (f'<figure class="m-video"><video muted playsinline controls preload="none"{p}{wh} '
            f'aria-label="{esc(media.get("alt", ""))}"><source src="{esc(src)}" type="video/mp4"></video></figure>')


def render_media(media: dict, ctx: Ctx) -> str:
    if "shot" in media:
        inner = render_shot(media, ctx)
    elif "flow" in media:
        inner = render_flow(media, ctx)
    elif "compare" in media:
        inner = render_compare(media, ctx)
    elif "video" in media:
        inner = render_video(media, ctx)
    else:
        raise ValueError(f"絵・図・動画のどれでもない: {media}")
    return f'<div class="m-media">{inner}</div>'


def render_step(step: dict, n: int, ctx: Ctx, level: int) -> str:
    sid = f' id="{esc(step["id"])}"' if step.get("id") else ""
    info = render_info(step["info"], ctx) if step.get("info") else ""
    more = render_more(step["more"], ctx) if step.get("more") else ""
    h = f"h{level}"
    return (f'<article class="m-step"{sid}>'
            f'<div class="m-step-head"><span class="m-step-no">{n}</span>'
            f'<{h} class="m-step-title">{inline(step["title"], ctx)}</{h}>{info}</div>'
            f'<p class="m-step-text">{inline(step["text"], ctx)}</p>'
            f'{render_media(step["media"], ctx)}{more}</article>')


def render_steps(steps: list, ctx: Ctx, level: int) -> str:
    return "".join(render_step(s, i, ctx, level) for i, s in enumerate(steps, 1))


def render_tabs(block: dict, ctx: Ctx) -> str:
    tabs = block["tabs"]
    lid = f'{tabs[0]["id"]}-label'
    buttons, panels = [], []
    for i, t in enumerate(tabs):
        sel = i == 0
        buttons.append(
            f'<button type="button" class="m-tab" role="tab" id="tab-{esc(t["id"])}" aria-controls="{esc(t["id"])}" '
            f'aria-selected="{"true" if sel else "false"}" tabindex="{0 if sel else -1}">{esc(t["label"])}</button>')
        hidden = "" if sel else " hidden"
        panels.append(f'<div class="m-tabpanel" role="tabpanel" id="{esc(t["id"])}" aria-labelledby="tab-{esc(t["id"])}"'
                      f' tabindex="0"{hidden}>{render_steps(t["steps"], ctx, 3)}</div>')
    # 切り替わる範囲を 1 つの枠（m-tabs-frame）で囲む: タブの並び → 選んだ分の手順 → 「ここまで」の 1 行（end・どちらを選んでも出る）
    end = f'<p class="m-tabs-end">{inline(block["end"], ctx)}</p>' if block.get("end") else ""
    return (f'<div class="m-tabs" data-tabs><p class="m-tabs-label" id="{lid}">{esc(block["label"])}</p>'
            f'<div class="m-tabs-frame">'
            f'<div class="m-tablist" role="tablist" aria-labelledby="{lid}">{"".join(buttons)}</div>'
            f'{"".join(panels)}{end}</div></div>')


def render_group(block: dict, ctx: Ctx) -> str:
    no = f'<span class="m-group-no">{esc(block["no"])}</span>' if block.get("no") else ""
    return (f'<div class="m-group" id="{esc(block["id"])}"><h3 class="m-group-title">{no}{inline(block["title"], ctx)}</h3>'
            f'{render_steps(block["steps"], ctx, 4)}</div>')


def render_note(block: dict, ctx: Ctx) -> str:
    return (f'<aside class="m-note" role="note"><p class="m-note-title">{inline(block["title"], ctx)}</p>'
            f'<p class="m-note-text">{inline(block["text"], ctx)}</p></aside>')


def render_section(block: dict, ctx: Ctx) -> str:
    parts = []
    for b in block["blocks"]:
        kind = b["type"]
        if kind == "steps":
            parts.append(render_steps(b["steps"], ctx, 3))
        elif kind == "tabs":
            parts.append(render_tabs(b, ctx))
        elif kind == "group":
            parts.append(render_group(b, ctx))
        elif kind == "note":
            parts.append(render_note(b, ctx))
        elif kind == "more":
            parts.append(render_more(b, ctx))
        else:
            raise ValueError(f"section の中に置けない: {kind}")
    sid = esc(block["id"])
    return (f'<section class="m-sec" id="{sid}" aria-labelledby="{sid}-h">'
            f'<div class="m-sec-head"><span class="m-sec-no">{esc(block["no"])}</span>'
            f'<h2 id="{sid}-h">{inline(block["title"], ctx)}</h2></div>{"".join(parts)}</section>')


def render_overview(block: dict, ctx: Ctx) -> str:
    lis = "".join(
        f'<li><a href="{esc(ctx.href(it["href"]))}"><span class="m-ov-no">{i}</span>'
        f'<span class="m-ov-label">{inline(it["label"], ctx)}</span></a></li>'
        for i, it in enumerate(block["items"], 1))
    return (f'<figure class="m-figure m-overview"><figcaption>{esc(block["caption"])}</figcaption>'
            f'<ol>{lis}</ol></figure>')


def render_next(block: dict, ctx: Ctx) -> str:
    return (f'<a class="m-next" href="{esc(ctx.href(block["href"]))}"><span class="m-next-k">次へ</span>'
            f'<span class="m-next-t">{esc(block["label"])}</span><span class="m-next-arrow" aria-hidden="true">→</span></a>')


def render_blocks(blocks: list, ctx: Ctx) -> str:
    out = []
    for b in blocks:
        kind = b["type"]
        if kind == "section":
            out.append(render_section(b, ctx))
        elif kind == "overview":
            out.append(render_overview(b, ctx))
        elif kind == "next":
            out.append(render_next(b, ctx))
        else:
            raise ValueError(f"ページに置けない: {kind}")
    return "".join(out)


def render_head(page: dict, ctx: Ctx) -> str:
    lead = DRAFT_TEXT if page.get("draft") else page["lead"]
    links = []
    for a in page.get("actions", []):
        href = ctx.href(a["href"])
        ext = href.startswith("http")
        extra = ' target="_blank" rel="noopener"' if ext else ""
        arrow = '<span aria-hidden="true">↗</span>' if ext else ""
        links.append(f'<a class="m-btn" href="{esc(href)}"{extra}>{esc(a["label"])}{arrow}</a>')
    acts = "".join(links)
    acts = f'<div class="m-head-actions">{acts}</div>' if acts else ""
    return (f'<header class="m-head"><h1>{inline(page["title"], ctx)}</h1>'
            f'<p class="m-lead">{inline(lead, ctx)}</p>{acts}</header>')


def render_nav(site: dict, page: dict, ctx: Ctx) -> str:
    groups: list[tuple[str, list]] = []
    for item in site["nav"]:
        if not groups or groups[-1][0] != item["group"]:
            groups.append((item["group"], []))
        groups[-1][1].append(item)
    out = []
    for gname, items in groups:
        lis = []
        for it in items:
            href = ctx.base + (it["slug"] + "/" if it["slug"] else "")
            if href == "":
                href = "./"
            cur = it["slug"] == page["slug"]
            aria = ' aria-current="page"' if cur else ""
            sub = ""
            if cur:
                secs = [b for b in page.get("blocks", []) if b["type"] == "section"]
                if secs:
                    sub = "<ol class=\"m-nav-sub\">" + "".join(
                        f'<li><a href="#{esc(s["id"])}"><span class="m-nav-n">{esc(s["no"])}</span>'
                        f'{inline(s["title"], ctx)}</a></li>' for s in secs) + "</ol>"
            lis.append(f'<li><a class="m-nav-page" href="{esc(href)}"{aria}>{esc(it["title"])}</a>{sub}</li>')
        out.append(f'<div class="m-nav-group"><p class="m-nav-title">{esc(gname)}</p><ol>{"".join(lis)}</ol></div>')
    top_href = ctx.base or "./"
    return (f'<nav class="m-side" id="m-side" aria-label="手順書のページ">'
            f'<a class="m-brand" href="{esc(top_href)}"><span class="m-brand-icon" aria-hidden="true">@</span>'
            f'<span class="m-brand-t">{esc(site["brand"])}<small>{esc(site["brand_sub"])}</small></span></a>'
            f'<div class="m-nav">{"".join(out)}</div>'
            f'<a class="m-side-app" href="{esc(ctx.app)}" target="_blank" rel="noopener">アプリを開く'
            f'<span aria-hidden="true">↗</span></a></nav>')


def legacy_script(site: dict) -> str:
    data = json.dumps(site["legacy_hash"], ensure_ascii=False, separators=(",", ":"))
    js = ("(function(){var h=decodeURIComponent(location.hash.slice(1));if(!h)return;var m;"
          "try{m=JSON.parse(document.getElementById('legacy-hash').textContent)}catch(e){return}"
          "if(!Object.prototype.hasOwnProperty.call(m,h)||!m[h])return;"
          "var p=location.pathname;if(/index\\.html$/.test(p))p=p.replace(/index\\.html$/,'');"
          "else if(!/\\/$/.test(p))p+='/';location.replace(p+m[h]);})();")
    return (f'<script type="application/json" id="legacy-hash">{data}</script>\n'
            f'<script>/* 古い目印（#regular-posts など）を新しいページへ送る */{js}</script>')


def file_version(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:8]


def render_page(site: dict, page: dict, template: Template) -> tuple[str, Ctx]:
    slug = page["slug"]
    ctx = Ctx(slug=slug, base="../" if slug else "", app=site["app_login"])
    nav_title = next(it["title"] for it in site["nav"] if it["slug"] == slug)
    content = render_head(page, ctx)
    if not page.get("draft"):
        content += render_blocks(page["blocks"], ctx)
    head_extra = legacy_script(site) if slug == "" else ""
    robots = '<meta name="robots" content="noindex">' if page.get("draft") else ""
    title = f'{plain(page["title"])} | {site["brand"]} の使い方'
    out = template.substitute(
        title=esc(title),
        description=esc(page["description"]),
        canonical=esc(site["canonical_base"] + (slug + "/" if slug else "")),
        robots=robots,
        head_extra=head_extra,
        base=ctx.base,
        root=ctx.base + "../",
        css_v=file_version(SITE_DIR / "manual.css"),
        js_v=file_version(SITE_DIR / "manual.js"),
        topbar_title=esc(nav_title),
        nav=render_nav(site, page, ctx),
        content=content,
    )
    return out, ctx


def load_pages() -> list[dict]:
    pages = {}
    for f in sorted((HERE / "pages").glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        pages[data["slug"]] = data
    return pages


def build(release: bool = False) -> dict:
    site = json.loads((HERE / "site.json").read_text(encoding="utf-8"))
    template = Template((HERE / "template.html").read_text(encoding="utf-8"))
    pages = load_pages()
    slugs = [it["slug"] for it in site["nav"]]
    if sorted(slugs) != sorted(pages):
        raise SystemExit(f"site.json の並びと pages/ が合わない: {sorted(slugs)} / {sorted(pages)}")
    result = {"pages": [], "missing": []}
    for slug in slugs:
        page = pages[slug]
        text, ctx = render_page(site, page, template)
        out = SITE_DIR / slug / "index.html" if slug else SITE_DIR / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        result["pages"].append({"url": "/ttp2/" + (slug + "/" if slug else ""), "file": str(out), "data": page})
        result["missing"].extend(ctx.missing)
    if release and result["missing"]:
        names = "\n".join(f"  {m['file']}  （{m['page']}）" for m in result["missing"])
        raise SystemExit(f"足りない絵 {len(result['missing'])} 枚:\n{names}")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="TTP2 手順書を組み立てる")
    ap.add_argument("--release", action="store_true", help="絵が 1 枚でも足りなければ終了コード 1")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        res = build(release=args.release)
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 1
    print(f"書き出し {len(res['pages'])} ページ（ttp2/）")
    if res["missing"]:
        print(f"足りない絵 {len(res['missing'])} 枚（仮の箱で出した）:")
        for m in res["missing"]:
            print(f"  {m['file']}  （{m['page']}）")
    else:
        print("絵はそろっている")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Version History
# ver1.0 (2026-12-05): 初版（P1a）。site.json・pages/*.json・template.html から ttp2/**/index.html を書き出す。
#   部品: 左メニュー・ページの頭・ステップ・タブ・図（流れ／タップの道すじ）・スクショ（無ければ仮の箱）・動画・注意の箱・ⓘ・くわしく・次へ。
#   トップには古い目印（#regular-posts など）を新しいページへ送るスクリプト。--release で足りない絵があれば止める
# ver1.1 (2026-12-05): タブで切り替わる範囲を 1 つの枠（m-tabs-frame）で囲み、枠の最後に「ここまで」の 1 行（tabs の end）を出す
# ver1.2 (2026-12-05): 並べて比べる図（media の compare・矢印なし・このページの箱に印）を追加（P3a 定期投稿の「3 つの投稿方法のちがい」）
# ver1.3 (2026-12-05): section の中に、ステップに付かない「くわしく」（blocks の more・id を付けられる）を置けるように（P3c 困ったときの「安全のしくみ」）
# ver1.4 (2026-12-05): 動画の部品に止め絵の大きさ（width/height）を入れる（読み込む前から枠の高さが決まる）。動画・止め絵の
#   ファイルが無ければ「足りない絵」に数える（--release で止まる）。JPEG の大きさを読む jpeg_size を足した（P4 操作動画）
