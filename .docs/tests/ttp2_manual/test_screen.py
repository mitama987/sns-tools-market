"""TTP2 手順書: 画面で確かめる（Playwright・窓なし）。

- 375px と 1280px で横にはみ出さない
- 1〜2 字だけ次の行に落ちる行・行の頭が「、。」を」などで始まる短い文が無い（タブを 1 つずつ開いて、くわしくも開いて測る）
- 左メニュー: 1280px は最初から出ている／375px は「メニュー」で開いて、Esc で閉じる
- タブ: 押した分だけ出る・#reg-paid で開くとそのタブ・切り替わる範囲を枠が囲む
- 古い目印: #thread-posts → tree/、#support → help/#support、#tester-approval はトップのまま
- ⓘ: 押すと開き、Esc で閉じる
- コンソールのエラー 0

実行（`playwright install` は実行しない。1.64.1 の Chromium は入っている）:
    uv run --no-project --with pytest --with playwright==1.64.1 pytest .docs/tests/ttp2_manual
"""
from __future__ import annotations

import functools
import http.server
import threading

import pytest

from conftest import REPO

sync_api = pytest.importorskip("playwright.sync_api")

URLS = [
    "/ttp2/", "/ttp2/regular-posts/", "/ttp2/random-posts/", "/ttp2/scheduled-posts/", "/ttp2/tree/",
    "/ttp2/bulk-import/", "/ttp2/accounts/", "/ttp2/billing/", "/ttp2/help/",
]
WIDTHS = [(375, 812), (1280, 900)]

# 文字を 1 字ずつ測って、行ごとの字数と行の頭を出す
LINES_JS = r"""
() => {
  const SEL = 'main h1, main h2, main h3, main h4, main p, main li, main summary, main figcaption, main .m-next, main [role=tab], .m-nav a, .m-topbar-title';
  const BAD_HEAD = /^[、。，．,.」』）\)】〕をぁぃぅぇぉっゃゅょゎァィゥェォッャュョー]/;
  const out = [];
  for (const el of document.querySelectorAll(SEL)) {
    if (!el.getClientRects().length) continue;
    if (el.closest('.info-pop, [data-lines=off], [data-mk-footer]')) continue;  // 共通フッターは market-footer.js の持ち物
    // 子に同じ種類の箱（li の中の p など）があるときは子で測る
    const chars = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => {
        const p = n.parentElement;
        if (!p || p.closest('.info-pop, .info, script, style')) return NodeFilter.FILTER_REJECT;
        if (p !== el && p.closest(SEL) !== el) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    let n;
    while ((n = walker.nextNode())) {
      const t = n.textContent;
      for (let i = 0; i < t.length; i++) {
        if (/\s/.test(t[i])) continue;
        const r = document.createRange();
        r.setStart(n, i); r.setEnd(n, i + 1);
        const rect = r.getClientRects()[0];
        if (!rect || !rect.width) continue;
        chars.push({ c: t[i], top: rect.top + rect.height / 2 });
      }
    }
    if (chars.length < 2) continue;
    const lines = [];
    for (const ch of chars) {
      const last = lines[lines.length - 1];
      if (last && Math.abs(last.top - ch.top) < 6) last.s += ch.c;
      else lines.push({ top: ch.top, s: ch.c });
    }
    if (lines.length < 2) continue;
    const text = lines.map((l) => l.s).join('');
    const lastLine = lines[lines.length - 1].s;
    if (lastLine.length <= 2) out.push({ kind: 'drop', text, last: lastLine });
    const short = /^H[1-4]$/.test(el.tagName) || text.length <= 48;
    if (short) {
      for (let i = 1; i < lines.length; i++) {
        if (BAD_HEAD.test(lines[i].s)) out.push({ kind: 'head', text, line: lines[i].s });
      }
    }
  }
  return out;
}
"""


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def server(built):
    handler = functools.partial(_Quiet, directory=str(REPO))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)  # 空きのポートを OS が選ぶ
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()


def _open(browser, base, url, w, h, errors):
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1,
                              has_touch=(w < 600), is_mobile=(w < 600))
    page = ctx.new_page()

    def route(r):
        u = r.request.url
        if u.startswith(base) or "fonts.googleapis.com" in u or "fonts.gstatic.com" in u:
            return r.continue_()
        return r.abort()

    page.route("**/*", route)
    page.on("console", lambda m: m.type == "error" and errors.append(f"{url}@{w}: {m.text}"))
    page.on("pageerror", lambda e: errors.append(f"{url}@{w}: {e}"))
    page.goto(base + url, wait_until="load")
    page.evaluate("document.fonts.ready")
    return ctx, page


def _no_overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.parametrize("w,h", WIDTHS)
def test_no_horizontal_overflow_and_no_dropped_chars(server, browser, w, h):
    errors, problems = [], []
    for url in URLS:
        ctx, page = _open(browser, server, url, w, h, errors)
        page.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = true)")
        states = [None]
        tabs = page.locator("[role=tab]")
        if tabs.count():
            states = list(range(tabs.count()))
        for s in states:
            if s is not None:
                tabs.nth(s).click()
            if not _no_overflow(page):
                sw = page.evaluate("document.documentElement.scrollWidth")
                problems.append(f"{url}@{w} タブ{s}: 横にはみ出す（scrollWidth {sw}）")
            for p in page.evaluate(LINES_JS):
                problems.append(f"{url}@{w} タブ{s}: {p}")
        ctx.close()
    problems = sorted(set(problems))
    assert not problems, "\n".join(problems)
    assert not errors, "\n".join(errors)


INDENT_JS = """
() => [...document.querySelectorAll('.m-step')].filter(s => s.offsetParent).flatMap(s => {
  const text = s.querySelector(':scope > .m-step-text');
  if (!text) return [];
  const want = Math.round(text.getBoundingClientRect().left);
  const edge = Math.round(s.getBoundingClientRect().right);
  const name = s.querySelector('.m-step-title').textContent.trim().slice(0, 16);
  return [...s.querySelectorAll(':scope > .m-media, :scope > .m-more')].flatMap(e => {
    const r = e.getBoundingClientRect();
    const out = [];
    if (Math.round(r.left) !== want) out.push(`「${name}」の ${e.className}: 左端 ${Math.round(r.left)}（文は ${want}）`);
    if (Math.round(r.right) > edge) out.push(`「${name}」の ${e.className}: 右へはみ出す`);
    return out;
  });
})
"""


@pytest.mark.parametrize("w,h", [(375, 812), (800, 900), (1280, 900)])
def test_step_media_starts_where_the_text_starts(server, browser, w, h):
    """ステップの絵・図・動画・「くわしく」の左端は、説明の文の左端とそろう（番号の下に食い込まない）。"""
    errors, problems = [], []
    for url in URLS:
        ctx, page = _open(browser, server, url, w, h, errors)
        states = [None]
        tabs = page.locator("[role=tab]")
        if tabs.count():
            states = list(range(tabs.count()))
        for s in states:
            if s is not None:
                tabs.nth(s).click()
            problems += [f"{url}@{w} タブ{s}: {p}" for p in page.evaluate(INDENT_JS)]
        ctx.close()
    assert not problems, "\n".join(sorted(set(problems)))


def test_side_menu_desktop_visible_mobile_toggles(server, browser):
    errors = []
    ctx, page = _open(browser, server, "/ttp2/", 1280, 900, errors)
    assert page.locator("#m-side").is_visible()
    box = page.locator("#m-side").bounding_box()
    assert box["x"] >= 0 and box["y"] >= 48
    assert not page.locator(".m-menu-btn").is_visible()
    # スクロールしても左メニューは同じ場所（最初から固定）
    page.mouse.wheel(0, 2000)
    page.wait_for_timeout(300)
    assert page.locator("#m-side").bounding_box()["y"] == box["y"]
    ctx.close()

    ctx, page = _open(browser, server, "/ttp2/", 375, 812, errors)
    btn = page.locator(".m-menu-btn")
    assert btn.is_visible()
    side = page.locator("#m-side")
    assert side.bounding_box()["x"] + side.bounding_box()["width"] <= 0
    btn.click()
    page.wait_for_timeout(350)
    assert btn.get_attribute("aria-expanded") == "true"
    assert side.bounding_box()["x"] >= -1
    page.keyboard.press("Escape")
    page.wait_for_timeout(350)
    assert btn.get_attribute("aria-expanded") == "false"
    assert side.bounding_box()["x"] + side.bounding_box()["width"] <= 0
    # メニューのリンクを押すと閉じて、その場所へ
    btn.click()
    page.wait_for_timeout(350)
    page.locator("#m-side a[href='#login']").click()
    page.wait_for_timeout(500)
    assert btn.get_attribute("aria-expanded") == "false"
    assert page.url.endswith("#login")
    ctx.close()
    assert not errors, errors


def test_tabs_show_only_selected(server, browser):
    errors = []
    ctx, page = _open(browser, server, "/ttp2/", 1280, 900, errors)
    panels = ["reg-free", "reg-paid"]
    assert page.locator("[role=tab]").count() == len(panels)
    for i, pid in enumerate(panels):
        page.locator("[role=tab]").nth(i).click()
        for other in panels:
            assert page.locator(f"#{other}").is_visible() == (other == pid)
        assert page.locator("[role=tab]").nth(i).get_attribute("aria-selected") == "true"
    # 矢印キーで次のタブへ
    page.locator("[role=tab]").nth(0).click()
    page.keyboard.press("ArrowRight")
    assert page.locator("#reg-paid").is_visible()
    ctx.close()
    ctx, page = _open(browser, server, "/ttp2/#reg-paid", 1280, 900, errors)
    assert page.locator("#reg-paid").is_visible()
    assert not page.locator("#reg-free").is_visible()
    ctx.close()
    assert not errors, errors


FRAME_JS = """
() => {
  const f = document.querySelector('#registration .m-tabs-frame');
  if (!f) return { missing: true };
  const box = e => { const r = e.getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top + scrollY, b: r.bottom + scrollY, h: r.height }; };
  const cs = getComputedStyle(f);
  const panel = [...f.querySelectorAll('[role=tabpanel]')].find(p => !p.hidden);
  const alpha = c => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return 0; const p = m[1].split(',').map(Number); return p.length < 4 ? 1 : p[3]; };
  return {
    frame: box(f), panel: box(panel), list: box(f.querySelector('[role=tablist]')), end: box(f.querySelector('.m-tabs-end')),
    login: box(document.querySelector('#login')),
    border: Math.min(...['Top', 'Right', 'Bottom', 'Left'].map(s => parseFloat(cs['border' + s + 'Width']))),
    borderAlpha: alpha(cs.borderTopColor), bgAlpha: alpha(cs.backgroundColor),
  };
}
"""


@pytest.mark.parametrize("w,h", [(375, 812), (1280, 900)])
def test_tab_frame_encloses_what_switches(server, browser, w, h):
    """タブで切り替わる範囲が目で分かる: 色のついた枠がタブの並びと選んだ分の手順を囲み、枠の下（② ログイン）は外にある。"""
    errors = []
    ctx, page = _open(browser, server, "/ttp2/", w, h, errors)
    heights = []
    for i in range(page.locator("[role=tab]").count()):
        page.locator("[role=tab]").nth(i).click()
        m = page.evaluate(FRAME_JS)
        assert not m.get("missing"), "切り替わる範囲の枠（.m-tabs-frame）が無い"
        f = m["frame"]
        assert m["border"] >= 1 and m["borderAlpha"] >= 0.4, f"枠の線が見えない: {m['border']}px・濃さ {m['borderAlpha']}"
        assert m["bgAlpha"] > 0, "枠の中に地の色が無い（まわりと区別がつかない）"
        for name in ("list", "panel", "end"):
            b = m[name]
            assert b["h"] > 0, f"{name} が出ていない"
            assert f["l"] <= b["l"] and b["r"] <= f["r"] and f["t"] <= b["t"] and b["b"] <= f["b"], f"{name} が枠の外"
        assert m["list"]["b"] <= m["panel"]["t"] and m["panel"]["b"] <= m["end"]["t"], "並びが タブ → 手順 → ここまで になっていない"
        assert m["login"]["t"] >= f["b"], "② ログインが枠の中に入っている"
        heights.append(round(f["h"]))
    assert len(set(heights)) > 1, "タブを替えても枠の大きさが変わらない（中身が替わっていない）"
    ctx.close()
    assert not errors, errors


@pytest.mark.parametrize("old,expect", [
    ("thread-posts", "/ttp2/tree/"),
    ("support", "/ttp2/help/#support"),
    ("proxy", "/ttp2/accounts/#proxy"),
    ("settings", "/ttp2/billing/"),
    ("tester-approval", "/ttp2/#tester-approval"),
    ("registration", "/ttp2/#registration"),
    ("dashboard", "/ttp2/#dashboard"),
])
def test_legacy_hash_redirects(server, browser, old, expect):
    errors = []
    ctx, page = _open(browser, server, f"/ttp2/#{old}", 1280, 900, errors)
    page.wait_for_load_state("load")
    assert page.url == server + expect
    ctx.close()


def test_tester_approval_anchor_is_visible_below_band(server, browser):
    errors = []
    for w, h in WIDTHS:
        ctx, page = _open(browser, server, "/ttp2/#tester-approval", w, h, errors)
        page.wait_for_timeout(300)
        top = page.evaluate("document.getElementById('tester-approval').getBoundingClientRect().top")
        band = 48 + (56 if w < 961 else 0)
        assert band <= top < h / 2, (w, top)
        ctx.close()
    assert not errors, errors


def test_info_opens_and_closes(server, browser):
    errors = []
    ctx, page = _open(browser, server, "/ttp2/", 375, 812, errors)
    info = page.locator("#reg-paid").locator(".info-btn")
    page.locator("[role=tab]").nth(1).click()
    assert info.count() >= 1
    btn = info.first
    btn.click()
    assert btn.get_attribute("aria-expanded") == "true"
    pop = page.locator(".info.open .info-pop")
    assert pop.is_visible()
    b = pop.bounding_box()
    assert b["x"] >= 0 and b["x"] + b["width"] <= 375
    page.keyboard.press("Escape")
    assert btn.get_attribute("aria-expanded") == "false"
    ctx.close()
    assert not errors, errors
