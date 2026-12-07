"""Browser check of the vote page at 360x780 (Playwright, headless).

  uv run --no-project --with playwright python tests/vote/browser_check.py <base URL> [options]
    --as test|test-closed|ttp2   product to show (test* rewrites data-product of /vote/ttp2/ in the browser only; nothing is linked)
    --interact                   (test) tap / untap / 3-vote limit, then untap everything
    --seed-closed                (test-closed) put counts into Redis first (needs --env), delete them afterwards
    --mock-closed                (test-closed, local) answer GET /api/vote with fixed counts in the browser instead
    --shot FILE                  full-page screenshot
    --delay-api MS               hold every /api/vote answer MS ms in the browser (shows the list does not wait for counts
                                 even when the API is fast in reality)
    --env FILE / --bypass SECRET as in live_check.py
Uses an already installed Chromium. Do NOT run `playwright install` (it removes other projects' builds).
"""
import argparse
import json
import os
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(__file__))

ap = argparse.ArgumentParser()
ap.add_argument('base')
ap.add_argument('--as', dest='product', default='ttp2')
ap.add_argument('--interact', action='store_true')
ap.add_argument('--seed-closed', action='store_true')
ap.add_argument('--mock-closed', action='store_true')
ap.add_argument('--shot')
ap.add_argument('--env')
ap.add_argument('--bypass', default=os.environ.get('VERCEL_BYPASS'))
ap.add_argument('--delay-api', type=int, default=0)
a = ap.parse_args()
BASE = a.base.rstrip('/')
fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (('  ' + extra) if extra else ''))
    if not cond:
        fails.append(name)


SEED = {'t03': 5, 't01': 2, 't04': 2}  # t02 = 0 -> expected 3.(1位) 1.(2位) 4.(2位) 2.(4位)
redis = None
if a.seed_closed:
    from redis_env import Redis, load_env
    redis = Redis(load_env(a.env))
    redis.cmd('DEL', 'vote:test-closed:counts')
    for k, v in SEED.items():
        redis.cmd('HSET', 'vote:test-closed:counts', k, v)

TIMING = """
window.__t = {};
new MutationObserver(function () {
  if (!__t.list && document.querySelector('.v-no')) __t.list = performance.now();
  if (!__t.counts && document.querySelector('.v-count .v-num')) __t.counts = performance.now();
}).observe(document, { subtree: true, childList: true });
"""
DELAY = """
(function (ms) {
  var f = window.fetch;
  window.fetch = function (u, o) {
    var p = f.apply(this, arguments);
    if (String(u).indexOf('/api/vote') < 0) return p;
    return p.then(function (r) { return new Promise(function (ok) { setTimeout(function () { ok(r); }, ms); }); });
  };
})(%d);
"""

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={'width': 360, 'height': 780}, device_scale_factor=2, locale='ja-JP',
                        extra_http_headers={'x-vercel-protection-bypass': a.bypass} if a.bypass else {})
    page = ctx.new_page()
    page.add_init_script(TIMING)
    if a.delay_api:
        page.add_init_script(DELAY % a.delay_api)
    reqs = []
    page.on('request', lambda r: reqs.append(r.url))
    inflight = {'n': 0}

    def _start(r):
        if '/api/vote' in r.url:
            inflight['n'] += 1

    def _end(r):
        if '/api/vote' in r.url:
            inflight['n'] -= 1
    page.on('request', _start)
    page.on('requestfinished', _end)
    page.on('requestfailed', _end)

    def settle():
        # wait until every /api/vote call has answered (and stays quiet for 400 ms)
        quiet = 0
        for _ in range(200):
            page.wait_for_timeout(100)
            quiet = quiet + 1 if inflight['n'] == 0 else 0
            if quiet >= 4:
                return

    if a.product != 'ttp2':
        def rewrite(route):
            resp = route.fetch()
            html = resp.text().replace('data-product="ttp2"', 'data-product="%s"' % a.product) \
                .replace('/vote/config/ttp2.json', '/vote/config/%s.json' % a.product)
            route.fulfill(response=resp, body=html)
        page.route(BASE + '/vote/ttp2/', rewrite)
    if a.mock_closed:
        def fake(route):
            if route.request.method == 'GET':
                counts = {'t01': 0, 't02': 0, 't03': 0, 't04': 0}
                counts.update(SEED)
                route.fulfill(status=200, content_type='application/json',
                              body=json.dumps({'ok': True, 'product': 'test-closed', 'closed': True, 'maxVotes': 3, 'counts': counts, 'mine': []}))
            else:
                route.continue_()
        page.route('**/api/vote*', fake)

    page.goto(BASE + '/vote/ttp2/', wait_until='load')
    page.wait_for_function('window.__t && __t.counts', timeout=20000)
    page.wait_for_timeout(300)
    t = page.evaluate('window.__t')
    nav = page.evaluate("(() => { const n = performance.getEntriesByType('navigation')[0]; return {ttfb: n.responseStart, dcl: n.domContentLoadedEventEnd}; })()")
    api = page.evaluate("(() => { const e = performance.getEntriesByType('resource').filter(r => r.name.includes('/api/vote'))[0]; return e ? {start: e.startTime, end: e.responseEnd} : null; })()")
    print('timing ms: ttfb %.0f / numbered list %.0f / counts %.0f / api %s' % (
        nav['ttfb'], t['list'], t['counts'], ('%.0f→%.0f' % (api['start'], api['end'])) if api else '-'))
    # The list never waits for counts. When the real API answers before the config (it is that fast),
    # both appear in the same frame; --delay-api makes the order visible.
    check('numbered list not later than counts', t['list'] <= t['counts'])
    if a.delay_api:
        check('with the API held %d ms: list shown first' % a.delay_api, t['counts'] - t['list'] >= a.delay_api * 0.5,
              'gap %.0f ms' % (t['counts'] - t['list']))
    elif api and api['end'] < t['list']:
        print('note  API answered (%.0f) before the list was drawn (%.0f): same frame' % (api['end'], t['list']))
    check('no Google Fonts / GAS requests', not any(('fonts.g' in u) or ('script.google' in u) for u in reqs))

    nos = page.eval_on_selector_all('.v-no', 'els => els.map(e => e.textContent)')
    names = page.eval_on_selector_all('.v-name', 'els => els.map(e => e.textContent)')
    places = page.eval_on_selector_all('.v-place', 'els => els.map(e => e.textContent)')
    overflow = page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
    check('horizontal overflow 0', overflow == 0, str(overflow))
    print('rows:', names)

    if a.product in ('ttp2', 'test'):
        n = len(nos)
        check('numbers 1..N in order while open', nos == ['%d.' % i for i in range(1, n + 1)], ' '.join(nos))
        if a.product == 'ttp2':
            check('ttp2: 10 rows, 1. 投稿の分析 … 10. インスタ', n == 10 and names[0].startswith('1.投稿の分析') and names[9].startswith('10.インスタ'))
        check('no ranks while open', places == [])

    if a.interact:
        btn = lambda i: page.locator('.v-toggle').nth(i)  # noqa: E731
        cnt = lambda i: page.locator('.v-count').nth(i).inner_text()  # noqa: E731
        before = cnt(0)
        base_counts = page.eval_on_selector_all('.v-count', 'els => els.map(e => e.innerText)')
        btn(0).click()
        check('tap -> pressed at once (optimistic)', btn(0).get_attribute('aria-pressed') == 'true' and btn(0).inner_text().strip() == '選択中')
        settle()
        check('tap -> count +1 after the API', int(cnt(0)[:-1]) == int(before[:-1]) + 1, before + ' -> ' + cnt(0))
        btn(0).click()
        settle()
        check('untap -> count back', cnt(0) == before and btn(0).get_attribute('aria-pressed') == 'false')
        for i in (0, 1, 2):
            btn(i).click()
        settle()
        check('3 votes -> 4th button disabled, あと0票', btn(3).is_disabled() and page.locator('.v-left-main .v-num').inner_text() == '0')
        if a.shot:
            page.screenshot(path=a.shot, full_page=True)
            print('shot:', a.shot)
        page.reload(wait_until='load')
        page.wait_for_function('window.__t && __t.counts', timeout=20000)
        settle()
        pressed = page.eval_on_selector_all('.v-toggle[aria-pressed="true"]', 'els => els.length')
        check('after reload the 3 votes are still mine', pressed == 3, str(pressed))
        for i in (0, 1, 2):
            btn(i).click()
        settle()
        counts = page.eval_on_selector_all('.v-count', 'els => els.map(e => e.innerText)')
        check('untap all -> counts back to where they started', counts == base_counts, ' '.join(base_counts) + ' -> ' + ' '.join(counts))
    elif a.shot:
        page.screenshot(path=a.shot, full_page=True)
        print('shot:', a.shot)

    if a.product == 'test-closed':
        check('closed: sorted by votes, numbers kept', nos == ['3.', '1.', '4.', '2.'], ' '.join(nos))
        check('closed: ranks 1位 2位 2位 4位', places == ['1位', '2位', '2位', '4位'], ' '.join(places))
        check('closed: no vote buttons', page.locator('.v-toggle').count() == 0)
    b.close()

if redis:
    redis.cmd('DEL', 'vote:test-closed:counts')
    check('seeded test-closed keys deleted', redis.scan_all('vote:test-closed:*') == [])

print('\n%d failed' % len(fails) if fails else '\nall ok')
sys.exit(1 if fails else 0)

# Version History
# ver2.1 (2026-12-07): 「一覧が数より先」の判定を「数より後にならない」に（本物の API は設定より先に返ることがある）。--delay-api を足した
# ver2.0 (2026-12-07): 新規。360px で番号つき一覧が数より先に出る・押す／外す・3 票・締切後の並び・横はみ出し・Web フォントと GAS を読まない
