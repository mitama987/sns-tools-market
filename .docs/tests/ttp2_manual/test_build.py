"""TTP2 手順書: ビルドの出力（ttp2/**/index.html）を文字から確かめる。

見張る決まり（計画 1-2・1-3）:
- 9 ページが出る・左メニューに 9 ページが同じ順で並ぶ・今いるページに印
- 内部リンク（a・img・script・link・video）が切れていない（# の先の id も）
- 1 ステップ＝絵（スクショ・図・動画）1 つ＋見出し 24 字まで＋説明 1 行 70 字まで
- 目立つ注意の箱は 1 ページ 2 つまで・本文に注釈（※）を並べない
- 古い目印（#regular-posts など）の送り先の表が、ページのスクリプトの表と合う
- 外からリンクされている id（#registration・#login・#accounts・#tester-approval）がトップにある
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from conftest import REPO, SITE

NAV_ORDER = [
    "/ttp2/",
    "/ttp2/regular-posts/",
    "/ttp2/random-posts/",
    "/ttp2/scheduled-posts/",
    "/ttp2/tree/",
    "/ttp2/bulk-import/",
    "/ttp2/ai/",
    "/ttp2/topic/",
    "/ttp2/accounts/",
    "/ttp2/billing/",
    "/ttp2/help/",
]

# 古い目印 → 新しい行き先（/ttp2/ から見た相対）。"" はトップのまま（送らない）
LEGACY = {
    "regular-posts": "regular-posts/",
    "thread-posts": "tree/",
    "bulk-import": "bulk-import/",
    "proxy": "accounts/#proxy",
    "billing": "billing/",
    "reconnect": "accounts/#reconnect",
    "troubleshooting": "help/",
    "support": "help/#support",
    "faq-thread-permission": "help/#faq-thread-permission",
    "faq-thread-failed": "help/#faq-thread-failed",
    "settings": "billing/",
    "dashboard": "",
    "overview": "",
}

TOP_IDS = ["registration", "login", "accounts", "tester-approval"]

TITLE_MAX = 24
TEXT_MAX = 70
NOTES_MAX = 2


def test_all_pages_are_built(pages):
    assert sorted(pages) == sorted(NAV_ORDER)
    for url, page in pages.items():
        assert page.file.exists(), url
        assert page.file == SITE / url[len("/ttp2/"):] / "index.html"


def test_side_menu_lists_all_pages_in_order_and_marks_current(pages):
    for url, page in pages.items():
        nav = page.root.by_class("m-nav")
        assert len(nav) == 1, url
        top_links = [a for a in nav[0].by_tag("a") if "m-nav-page" in a.classes]
        resolved = [_resolve_url(url, a.attrs["href"]) for a in top_links]
        assert resolved == NAV_ORDER, url
        current = [a for a in top_links if a.attrs.get("aria-current") == "page"]
        assert len(current) == 1, url
        assert _resolve_url(url, current[0].attrs["href"]) == url


def test_menu_button_has_text_and_controls_side(pages):
    for url, page in pages.items():
        btns = page.root.by_class("m-menu-btn")
        assert len(btns) == 1, url
        assert btns[0].text() == "メニュー", url
        assert btns[0].attrs.get("aria-controls") == "m-side"
        assert page.root.by_id("m-side") is not None


def test_market_band_footer_and_ref_js(pages):
    for url, page in pages.items():
        assert page.root.by_class("mk-back"), url
        assert any("data-mk-footer" in n.attrs for n in page.root.walk()), url
        srcs = [s.attrs.get("src", "") for s in page.root.by_tag("script")]
        assert any(s.split("?")[0].endswith("assets/js/market-footer.js") for s in srcs), url
        assert any(s.split("?")[0].endswith("assets/js/ref.js") for s in srcs), url


def _resolve_url(page_url: str, href: str) -> str:
    """ページの住所から見た href を、サイトの絶対の住所（# と ? を外す）に。"""
    path = urlsplit(href).path
    if not path:
        return page_url
    parts = page_url.rstrip("/").split("/")[1:] if page_url != "/" else []
    stack = list(parts)
    for seg in path.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if stack:
                stack.pop()
        else:
            stack.append(seg)
    out = "/" + "/".join(stack)
    if path.endswith("/") and not out.endswith("/"):
        out += "/"
    return out


def _file_of(url: str) -> Path:
    p = REPO / url.lstrip("/")
    if url.endswith("/"):
        p = p / "index.html"
    return p


def _refs(page):
    for n in page.root.walk():
        for attr in ("href", "src", "poster"):
            v = n.attrs.get(attr)
            if v is None or n.tag == "#root":
                continue
            if n.tag == "link" and n.attrs.get("rel") in ("canonical", "preconnect"):
                continue
            yield n, attr, v


def test_internal_links_are_not_broken(pages):
    broken = []
    for url, page in pages.items():
        for node, attr, v in _refs(page):
            if re.match(r"^(https?:|mailto:|tel:|data:)", v) or v.startswith("//"):
                continue
            parts = urlsplit(v)
            target_url = _resolve_url(url, v)
            f = _file_of(target_url)
            if parts.path and not f.exists():
                broken.append(f"{url}: {node.tag}[{attr}]={v} → {f} が無い")
                continue
            if parts.fragment:
                target = pages.get(target_url)
                if target is None:
                    broken.append(f"{url}: {v} の先は手順書の外（# を確かめられない）")
                elif target.root.by_id(parts.fragment) is None:
                    broken.append(f"{url}: {v} → id='{parts.fragment}' が無い")
    assert not broken, "\n".join(broken)


def test_ids_are_unique(pages):
    for url, page in pages.items():
        ids = [n.attrs["id"] for n in page.root.walk() if "id" in n.attrs]
        dup = {i for i in ids if ids.count(i) > 1}
        assert not dup, f"{url}: id が重複 {dup}"


def _steps(page):
    return page.main.by_class("m-step")


def test_top_has_steps(top):
    assert len(_steps(top)) >= 10


def test_every_step_has_exactly_one_picture(pages):
    bad = []
    for url, page in pages.items():
        for i, step in enumerate(_steps(page), 1):
            media = [c for c in step.children if not isinstance(c, str) and "m-media" in c.classes]
            if len(media) != 1:
                bad.append(f"{url} ステップ{i}: m-media が {len(media)} 個")
                continue
            m = media[0]
            kinds = (m.by_class("m-shot") + m.by_class("m-diagram") + m.by_class("m-video"))
            if len(kinds) != 1:
                bad.append(f"{url} ステップ{i}: 絵・図・動画が {len(kinds)} 個")
    assert not bad, "\n".join(bad)


def test_step_title_and_one_line_text_limits(pages):
    bad = []
    for url, page in pages.items():
        for step in _steps(page):
            titles = step.by_class("m-step-title")
            texts = step.by_class("m-step-text")
            if len(titles) != 1 or len(texts) != 1:
                bad.append(f"{url}: 見出し {len(titles)}・説明 {len(texts)}（どちらも 1 つ）")
                continue
            t = titles[0].text()
            d = texts[0].text(skip_classes=("info",))
            if not t or len(t) > TITLE_MAX:
                bad.append(f"{url}: 見出し {len(t)} 字（{TITLE_MAX} まで）: {t}")
            if not d or len(d) > TEXT_MAX:
                bad.append(f"{url}: 説明 {len(d)} 字（{TEXT_MAX} まで）: {d}")
            if texts[0].by_tag("br"):
                bad.append(f"{url}: 説明に改行がある: {d}")
    assert not bad, "\n".join(bad)


def test_notes_at_most_two_per_page(pages):
    for url, page in pages.items():
        n = len(page.main.by_class("m-note"))
        assert n <= NOTES_MAX, f"{url}: 注意の箱が {n} 個（{NOTES_MAX} まで）"


def test_no_kome_notes_in_body(pages):
    for url, page in pages.items():
        assert "※" not in page.main.text(), f"{url}: 本文に ※ がある"


def test_legacy_hash_map_matches_table(top, pages):
    node = top.root.by_id("legacy-hash")
    assert node is not None and node.tag == "script"
    assert node.attrs.get("type") == "application/json"
    data = json.loads(node.raw_text())
    assert data == LEGACY
    for old, new in data.items():
        assert top.root.by_id(old) is None or new == "", f"#{old} はトップに実在するのに送り先がある"
        if not new:
            continue
        target_url = _resolve_url("/ttp2/", new)
        assert target_url in pages, f"#{old} → {new} のページが無い"
    # 送るスクリプトは JSON より後・同じ head の中
    head = top.root.by_tag("head")[0]
    scripts = head.by_tag("script")
    idx = [s.attrs.get("id") for s in scripts].index("legacy-hash")
    assert any("legacy-hash" in s.raw_text() and "location.replace" in s.raw_text() for s in scripts[idx + 1:])


def test_required_ids_on_top(top):
    for i in TOP_IDS:
        assert top.root.by_id(i) is not None, f"#{i} がトップに無い"
    for old in LEGACY:
        if LEGACY[old]:
            assert top.root.by_id(old) is None, f"#{old} はトップに残さない（送る）"


def test_top_does_not_mention_theapps(top):
    """theapps（Apps）での申し込みの案内は載せない（2026-12-05 ゆうさん「もう消していい」）。"""
    assert "theapps" not in top.file.read_text(encoding="utf-8").lower()


def test_tabs_frame_shows_the_range_that_switches(top):
    """切り替わる範囲を 1 つの枠で囲む: 枠の中にタブの並び・全部のパネル・「ここまで」の 1 行がある。"""
    sec = top.root.by_id("registration")
    frames = sec.by_class("m-tabs-frame")
    assert len(frames) == 1
    frame = frames[0]
    assert [n for n in frame.walk() if n.attrs.get("role") == "tablist"], "タブの並びが枠の外"
    in_frame = [n for n in frame.walk() if n.attrs.get("role") == "tabpanel"]
    assert len(in_frame) == len([n for n in sec.walk() if n.attrs.get("role") == "tabpanel"]), "枠の外にパネルがある"
    end = frame.by_class("m-tabs-end")
    assert len(end) == 1
    assert "この枠の中だけ" in end[0].text() and "同じ" in end[0].text()
    # 「ここまで」の 1 行は、どのパネルにも入れない（どちらを選んでも出る）
    assert not [p for p in in_frame if p.by_class("m-tabs-end")]


def test_registration_has_two_tabs_free_and_paid(top):
    sec = top.root.by_id("registration")
    tabs = [n for n in sec.walk() if n.attrs.get("role") == "tab"]
    assert [t.text() for t in tabs] == ["無料版", "有料版"]
    panels = [n for n in sec.walk() if n.attrs.get("role") == "tabpanel"]
    assert [p.attrs["id"] for p in panels] == ["reg-free", "reg-paid"]
    shown = [p for p in panels if "hidden" not in p.attrs]
    assert len(shown) == 1
    for t in tabs:
        assert sec.by_id(t.attrs["aria-controls"]) is not None
    for p in panels:
        assert p.by_class("m-step"), "タブの中にステップが無い"
        assert p.by_class("m-flow"), "タブの中に流れ図が無い"


def test_top_page_shots_are_referenced(top):
    names = {Path(n.attrs.get("data-shot", "")).name for n in top.main.by_class("m-shot")}
    for need in ["login-free-form.png", "login-google.png", "tester-approval.png", "accounts-connect.png",
                 "threads-permission.png", "queue-add.png", "queue-add-dialog.png",
                 "schedule-settings.png", "queue-start.png"]:
        assert need in names, f"{need} を使っていない"


def test_overview_diagram_links_to_four_sections(top):
    ov = top.main.by_class("m-overview")
    assert len(ov) == 1
    hrefs = [a.attrs["href"] for a in ov[0].by_tag("a")]
    assert len(hrefs) == 4
    for h in hrefs:
        assert h.startswith("#") and top.root.by_id(h[1:]) is not None


def test_next_link_on_top(top):
    nxt = top.main.by_class("m-next")
    assert len(nxt) == 1
    assert _resolve_url("/ttp2/", nxt[0].attrs["href"]) == "/ttp2/regular-posts/"


def test_draft_pages(pages):
    for url, page in pages.items():
        if page.data.get("draft"):
            assert "このページは準備中です" in page.main.text(), url
            assert not _steps(page), url
            assert any(m.attrs.get("name") == "robots" for m in page.root.by_tag("meta")), url
        else:
            assert not any(m.attrs.get("name") == "robots" for m in page.root.by_tag("meta")), url


# P3a: 投稿の 3 ページは仮でなくなった（ページ → 使う絵・次へ の行き先）
POST_PAGES = {
    "/ttp2/regular-posts/": (["regular-tabs.png", "queue-add.png", "queue-add-dialog.png", "schedule-settings.png",
                              "schedule-fixed-times.png", "queue-start.png", "queue-running.png", "queue-status.png",
                              "queue-row-menu.png", "image-pool.png", "image-pool-mode.png"], "/ttp2/random-posts/"),
    "/ttp2/random-posts/": (["random-overview.png", "random-add-dialog.png", "random-settings.png",
                             "random-start.png"], "/ttp2/scheduled-posts/"),
    "/ttp2/scheduled-posts/": (["scheduled-list.png", "scheduled-new.png", "scheduled-row.png"], "/ttp2/tree/"),
}


# P3b: ツリー投稿・一括取り込みも仮でなくなった
POST_PAGES.update({
    "/ttp2/tree/": (["tree-add.png", "tree-list.png", "tree-resume.png", "tree-unsupported.png"],
                    "/ttp2/bulk-import/"),
    "/ttp2/bulk-import/": (["bulk-import-tab.png", "bulk-import-preview.png"], "/ttp2/ai/"),
})


# P3c: アカウント・プロキシも仮でなくなった
POST_PAGES.update({
    "/ttp2/accounts/": (["accounts-connect.png", "threads-permission.png", "tree-unsupported.png",
                         "accounts-card.png", "regular-tabs.png", "proxy-tab.png"], "/ttp2/billing/"),
})


POST_PAGES.update({
    "/ttp2/billing/": (["billing-free.png", "billing-plan.png", "usage-free.png"], "/ttp2/help/"),
})


# 2026-12-18: トピックを付ける（AIで文章を作るの次・アカウント・プロキシの前）
POST_PAGES.update({
    "/ttp2/topic/": (["topic-add.png", "topic-edit.png", "topic-scheduled.png"], "/ttp2/accounts/"),
})


def test_billing_compares_two_plans_and_has_cancel_tabs(pages):
    page = pages["/ttp2/billing/"]
    for sid in ("plans", "upgrade", "cancel", "usage"):
        assert page.root.by_id(sid) is not None, sid
    cmp_ = page.main.by_class("m-compare")
    assert len(cmp_) == 1
    assert [i.by_class("m-cmp-title")[0].text() for i in cmp_[0].by_tag("li")] == ["無料版", "有料版"]
    sec = page.root.by_id("cancel")
    panels = [n.attrs["id"] for n in sec.walk() if n.attrs.get("role") == "tabpanel"]
    assert panels == ["cancel-card", "cancel-apps"]
    text = page.main.text()
    for words in ("「有料プランを申し込む」", "「契約の管理（解約・カード変更・領収書）」", "500 件", "1,000 円"):
        assert words in text, words
    # 「Stripe」は書かない（有料版と書く・2026-12-05 ゆうさん決定）
    assert "stripe" not in text.lower()


POST_PAGES.update({
    "/ttp2/help/": (["login-google.png", "tester-approval.png", "tree-unsupported.png", "tree-resume.png",
                     "support-page.png"], "/ttp2/"),
})


def test_no_page_is_draft_anymore(pages):
    """P3c で 9 ページすべてに中身が入った。"""
    for url, page in pages.items():
        assert not page.data.get("draft"), url
        assert "このページは準備中です" not in page.main.text(), url


def test_help_has_symptoms_support_tabs_and_security(pages):
    page = pages["/ttp2/help/"]
    for sid in ("login-trouble", "connect-trouble", "not-posted", "tree-trouble", "support", "security",
                "faq-thread-permission", "faq-thread-failed"):
        assert page.root.by_id(sid) is not None, sid
    sec = page.root.by_id("support")
    tabs = [n for n in sec.walk() if n.attrs.get("role") == "tab"]
    assert [t.text() for t in tabs] == ["有料版", "無料版"]
    hrefs = [a.attrs["href"] for a in page.main.by_tag("a")]
    assert any(h.startswith("https://line.me/") for h in hrefs), "無料版の窓口（オープンチャット）へのリンクが無い"
    text = page.main.text()
    for words in ("「Slackの #03_質問 を開く」", "「再開（3件目から）」", "「ツリー未対応」", "Instagram"):
        assert words in text, words
    # 安全のしくみは、ステップでなく、たたんだ項 1 つ
    security = page.root.by_id("security")
    assert not security.by_class("m-step")
    assert len(security.by_class("m-more")) == 1 and security.by_tag("details")


def test_section_level_more_part(build_mod):
    ctx = build_mod.Ctx(slug="help", base="../")
    html = build_mod.render_section({"id": "s", "no": "1", "title": "題", "blocks": [
        {"type": "more", "id": "m1", "summary": "まとめ", "items": ["一つ目", "[先](billing/)"]}]}, ctx)
    from conftest import parse_html
    root = parse_html(html)
    d = root.by_tag("details")
    assert len(d) == 1 and d[0].attrs.get("id") == "m1" and "m-more" in d[0].classes
    assert root.by_tag("a")[0].attrs["href"] == "../billing/"


def test_legacy_hash_targets_exist_on_filled_pages(pages):
    """古い目印の送り先（accounts/#proxy など）の id が、仮でないページに実在する。"""
    for old, new in LEGACY.items():
        if "#" not in new:
            continue
        path, frag = new.split("#", 1)
        target = pages[_resolve_url("/ttp2/", path)]
        if target.data.get("draft"):
            continue
        assert target.root.by_id(frag) is not None, f"#{old} → {new}: id='{frag}' が無い"


def test_accounts_branches_reconnect_and_warns_on_disconnect(pages):
    page = pages["/ttp2/accounts/"]
    for sid in ("add", "reconnect", "disconnect", "proxy"):
        assert page.root.by_id(sid) is not None, sid
    sec = page.root.by_id("reconnect")
    cmp_ = sec.by_class("m-compare")
    assert len(cmp_) == 1
    titles = [i.by_class("m-cmp-title")[0].text() for i in cmp_[0].by_tag("li")]
    assert len(titles) == 2 and "ツリー未対応" in titles[0] and "期限切れ" in titles[1]
    notes = page.main.by_class("m-note")
    assert len(notes) == 1 and "消え" in notes[0].text(), "解除で投稿が消えることの注意が無い"
    text = page.main.text()
    for words in ("「新しいアカウントを連携」", "「再連携」", "「アカウント連携を解除」", "「接続テスト」", "「保存」"):
        assert words in text, words
    # 期限切れもカードの「再連携」で直る（アプリ 2026-12-06〜・無料版で 1 つでも）。お問い合わせへ逃がさない
    rec = sec.text()
    assert "お問い合わせ" not in rec, "期限切れをお問い合わせへ回している"
    cmp_texts = [i.by_class("m-cmp-text")[0].text() for i in cmp_[0].by_tag("li")]
    assert all("「再連携」" in t for t in cmp_texts), cmp_texts
    assert "無料版" in rec and "1 つ" in rec, "無料版で 1 つでもつなぎ直せることが書いていない"


def test_bulk_import_shows_columns_and_links_image_pool(pages):
    page = pages["/ttp2/bulk-import/"]
    cmp_ = page.main.by_class("m-compare")
    assert len(cmp_) == 1
    titles = [i.by_class("m-cmp-title")[0].text() for i in cmp_[0].by_tag("li")]
    assert titles == ["A 列", "B 列", "C〜K 列", "L 列"]
    assert not cmp_[0].by_class("m-cmp-here"), "列の図に「このページ」の印は付けない"
    hrefs = [a.attrs["href"] for a in page.main.by_tag("a")]
    assert any(_resolve_url("/ttp2/bulk-import/", h) == "/ttp2/regular-posts/" and h.endswith("#image-pool")
               for h in hrefs), "画像プールへのリンクが無い"
    text = page.main.text()
    for words in ("「解析」", "「選択した3件を取り込む」", "「紐付けOK」", "200 件"):
        assert words in text, words


def test_tree_shows_shape_paid_note_and_resume(pages):
    page = pages["/ttp2/tree/"]
    flows = page.main.by_class("m-flow")
    assert len(flows) == 1 and "10 件目" in flows[0].text()
    notes = page.main.by_class("m-note")
    assert len(notes) == 1 and "有料プラン" in notes[0].text()
    for sid in ("shape", "make", "list", "resume", "unsupported"):
        assert page.root.by_id(sid) is not None, sid
    text = page.main.text()
    for words in ("「ツリーに投稿を追加」", "「追加（3件）」", "「再開（3件目から）」", "「再連携」"):
        assert words in text, words
    hrefs = [_resolve_url("/ttp2/tree/", a.attrs["href"]) for a in page.main.by_tag("a")]
    assert "/ttp2/accounts/" in hrefs, "再連携のくわしい手順へのリンクが無い"


def test_post_pages_are_filled_not_draft(pages):
    for url, (shots, nxt) in POST_PAGES.items():
        page = pages[url]
        assert not page.data.get("draft"), url
        assert "このページは準備中です" not in page.main.text(), url
        assert len(_steps(page)) >= 3, url
        names = {Path(n.attrs.get("data-shot", "")).name for n in page.main.by_class("m-shot")}
        for need in shots:
            assert need in names, f"{url}: {need} を使っていない"
        links = page.main.by_class("m-next")
        assert len(links) == 1 and _resolve_url(url, links[0].attrs["href"]) == nxt, url
        assert page.main.by_class("m-sec"), f"{url}: 章が無い"


def test_post_pages_do_not_say_drag_to_reorder(pages):
    """行の左のつまみは飾り（並びは変わらない）。「ドラッグで並べ替え」と書かない。"""
    for url in POST_PAGES:
        text = pages[url].main.text()
        assert "並べ替え" not in text and "並び替え" not in text, url
        assert "theapps" not in pages[url].file.read_text(encoding="utf-8").lower(), url


def test_regular_posts_compares_three_ways_and_has_two_timing_tabs(pages):
    page = pages["/ttp2/regular-posts/"]
    cmp_ = page.main.by_class("m-compare")
    assert len(cmp_) == 1
    items = cmp_[0].by_tag("li")
    assert [i.by_class("m-cmp-title")[0].text() for i in items] == ["定期投稿", "ランダム投稿", "予約投稿"]
    here = [i for i in items if "is-here" in i.classes]
    assert len(here) == 1 and here[0].by_class("m-cmp-title")[0].text() == "定期投稿"
    sec = page.root.by_id("timing")
    tabs = [n for n in sec.walk() if n.attrs.get("role") == "tab"]
    assert [t.text() for t in tabs] == ["間隔で投稿", "時刻を指定"]


def test_random_posts_has_cooldown_flow(pages):
    page = pages["/ttp2/random-posts/"]
    flows = page.main.by_class("m-flow")
    assert len(flows) == 1
    assert "クールダウン" in flows[0].text()


def test_compare_part_renders_links_and_here(build_mod):
    ctx = build_mod.Ctx(slug="regular-posts", base="../")
    html = build_mod.render_media({"compare": [
        {"title": "A", "text": "a", "here": True},
        {"title": "B", "text": "b|c", "href": "random-posts/"},
    ], "label": "見本"}, ctx)
    from conftest import parse_html
    root = parse_html(html)
    fig = root.by_class("m-diagram")[0]
    assert fig.attrs.get("aria-label") == "見本" and "role" not in fig.attrs  # 中にリンクがあるので img にしない
    lis = root.by_tag("li")
    assert "is-here" in lis[0].classes and lis[0].by_class("m-cmp-here")
    assert not lis[1].by_class("m-cmp-here")
    assert lis[1].by_tag("a")[0].attrs["href"] == "../random-posts/"
    assert lis[1].by_class("nw"), "| の折り返さないまとまりが効いていない"


def test_missing_shot_renders_placeholder_with_name(top):
    for shot in top.main.by_class("m-shot"):
        name = Path(shot.attrs["data-shot"]).name
        has_img = bool(shot.by_tag("img"))
        exists = (SITE / "shots" / name).exists()
        assert has_img == exists, name
        if not exists:
            assert name in shot.text(), f"仮の箱にファイル名が無い: {name}"
            assert "m-shot--todo" in shot.classes


def test_video_part_renders_required_attrs(build_mod):
    ctx = build_mod.Ctx(slug="", base="")
    html = build_mod.render_media({"video": "demo.mp4", "poster": "demo.jpg", "alt": "見本"}, ctx)
    from conftest import parse_html
    v = parse_html(html).by_tag("video")[0]
    for a in ("muted", "playsinline", "controls"):
        assert a in v.attrs
    assert v.attrs["preload"] == "none"
    assert v.attrs["poster"].endswith("video/demo.jpg")


def test_output_is_stable(build_mod, pages):
    """2 回組み立てても同じ（commit した HTML がビルドと食い違わない）。"""
    before = {u: p.html for u, p in pages.items()}
    build_mod.build(release=False)
    for u, p in pages.items():
        assert p.file.read_text(encoding="utf-8") == before[u], u
