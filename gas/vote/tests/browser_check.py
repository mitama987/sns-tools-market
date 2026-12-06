"""Browser-style call check: a page on http://localhost:<free port> calls the web app with fetch().

Run (from the repo root):  uv run --no-project --with playwright python gas/vote/tests/browser_check.py
Uses an already installed Chromium headless shell. Do NOT run `playwright install` (it removes other projects' builds).

Checks:
  A) GET  ?action=state&product=test                         -> JSON readable from the page (CORS ok)
  B) POST text/plain  {action:'vote', on:false, ...}          -> JSON readable (no preflight; 302 followed as GET)
  C) POST application/json (for comparison)                   -> expected to fail (preflight is not answered by GAS)
B uses on:false for a fresh voter, so nothing is written to the sheet.
"""
import http.server
import json
import socket
import sys
import threading
import uuid

from playwright.sync_api import sync_playwright

EXEC_URL = 'https://script.google.com/macros/s/AKfycbxCZoNrBLHdfDWeXmSATeQPfXzLwYHEthB2yPlH83xMSDuRV9sWeHaCvzdj7kZ-Bj6qrg/exec'
PAGE = b'<!doctype html><meta charset="utf-8"><title>vote check</title><p>vote check</p>'


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *a):
        pass


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


JS = """async ([url, voter]) => {
  const out = {};
  async function run(name, p) {
    try {
      const r = await p;
      const t = await r.text();
      out[name] = { status: r.status, redirected: r.redirected, finalUrlHost: new URL(r.url).host,
                    contentType: r.headers.get('content-type'), body: t.slice(0, 300) };
    } catch (e) { out[name] = { error: String(e) }; }
  }
  await run('A_get_state', fetch(url + '?action=state&product=test'));
  await run('B_post_text_plain', fetch(url, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' },
    body: JSON.stringify({ action: 'vote', product: 'test', voter, option: 't01', on: false }) }));
  await run('C_post_application_json', fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'vote', product: 'test', voter, option: 't01', on: false }) }));
  return out;
}"""


def main():
    port = free_port()
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    origin = f'http://localhost:{port}'
    print('page origin', origin)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            page = b.new_page()
            page.goto(origin + '/')
            res = page.evaluate(JS, [EXEC_URL, str(uuid.uuid4())])
            b.close()
    finally:
        srv.shutdown()
    print(json.dumps(res, ensure_ascii=False, indent=1))
    a, bb = res['A_get_state'], res['B_post_text_plain']
    # body is cut to 300 chars in JS, so check the head instead of parsing it
    ok = (a.get('status') == 200 and a.get('body', '').startswith('{"ok":true') and
          bb.get('status') == 200 and bb.get('body', '').startswith('{"ok":true'))
    print('\nRESULT:', 'GET and text/plain POST readable from a page' if ok else 'FAILED')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()

# Version History
# ver1.0 2026-12-06 新規: localhost のページから fetch で GET と text/plain の POST が読めるかを確かめる（application/json は比較用）
