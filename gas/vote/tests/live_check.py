"""Live check of the 機能投票 web app against the real deployment + sheet, then clean up.

Run (from the repo root):  uv run --no-project python gas/vote/tests/live_check.py [--keep]

Steps (product "test", a fresh random UUID voter):
  state -> vote t01 on -> t02, t03 on -> t04 on (limit) -> t01 off -> idea "テスト" -> idea "=1+1"
  -> test-closed vote (closed) -> read the sheet (gws) -> cleanup (votes off via API, idea rows deleted via gws)
  -> final row counts of 票 / 追加の案.
POST is sent like a browser fetch with Content-Type text/plain: GAS answers 302 and the
redirect is re-issued as GET on Location (what browsers do for 302 after POST).
Sheet access uses the gws CLI (Google Workspace CLI, logged in as the sheet owner).
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

EXEC_URL = 'https://script.google.com/macros/s/AKfycbxCZoNrBLHdfDWeXmSATeQPfXzLwYHEthB2yPlH83xMSDuRV9sWeHaCvzdj7kZ-Bj6qrg/exec'
SHEET_ID = '103STGDMtyWyHQgWq35y2JjRnQRNt7BiW7JFU7KVGiww'
GWS_JS = os.path.join(os.environ.get('APPDATA', ''), 'npm', 'node_modules', '@googleworkspace', 'cli', 'run.js')

fails = []


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read().decode('utf-8'))


def http_post(body):
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(EXEC_URL, data=json.dumps(body, ensure_ascii=False).encode('utf-8'), method='POST',
                                 headers={'Content-Type': 'text/plain;charset=utf-8'})
    try:
        with opener.open(req, timeout=60) as r:
            status, headers, text = r.status, r.headers, r.read().decode('utf-8')
    except urllib.error.HTTPError as e:
        status, headers, text = e.code, e.headers, e.read().decode('utf-8', 'replace')
    if status in (301, 302, 303):
        return http_get(headers['Location'])
    if status != 200:
        raise RuntimeError(f'POST status {status}: {text[:200]}')
    return json.loads(text)


def state(product, voter=None):
    q = {'action': 'state', 'product': product}
    if voter:
        q['voter'] = voter
    return http_get(EXEC_URL + '?' + urllib.parse.urlencode(q))


def vote(product, voter, option, on):
    return http_post({'action': 'vote', 'product': product, 'voter': voter, 'option': option, 'on': on})


def idea(product, voter, text):
    return http_post({'action': 'idea', 'product': product, 'voter': voter, 'text': text})


def gws(*args):
    r = subprocess.run(['node', GWS_JS, *args], capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-500:])
    out = r.stdout
    return json.loads(out[out.index('{'):])


def sheet_cells(title):
    """[(rowIndex0, [(userEnteredValue dict, formattedValue)...])...] including header."""
    d = gws('sheets', 'spreadsheets', 'get', '--params', json.dumps({
        'spreadsheetId': SHEET_ID, 'ranges': [f"'{title}'!A1:F2000"], 'includeGridData': True,
        'fields': 'sheets(properties(sheetId,title),data(rowData(values(userEnteredValue,formattedValue))))'}))
    sh = d['sheets'][0]
    rows = []
    for i, rd in enumerate(sh['data'][0].get('rowData', [])):
        vals = [(v.get('userEnteredValue', {}), v.get('formattedValue', '')) for v in rd.get('values', [])]
        if any(fv for _, fv in vals):
            rows.append((i, vals))
    return sh['properties']['sheetId'], rows


def check(label, cond, shown):
    print(('OK  ' if cond else 'NG  ') + label + ' -> ' + shown)
    if not cond:
        fails.append(label)


def brief(s):
    if not s.get('ok'):
        return json.dumps(s, ensure_ascii=False)
    counts = {o['id']: o['count'] for o in s['options']}
    return json.dumps({'closed': s['closed'], 'maxVotes': s['maxVotes'], 'counts': counts, 'mine': s['mine']}, ensure_ascii=False)


def main():
    keep = '--keep' in sys.argv
    voter = str(uuid.uuid4())
    print('voter', voter)
    s0 = state('test', voter)
    check('1 state', s0.get('ok') and s0['mine'] == [], brief(s0))
    base = {o['id']: o['count'] for o in s0['options']}

    s = vote('test', voter, 't01', True)
    check('2 vote t01 on', s.get('ok') and s['mine'] == ['t01'] and s['options'][0]['count'] == base['t01'] + 1, brief(s))
    s = state('test', voter)
    check('3 state after t01', s['mine'] == ['t01'] and s['options'][0]['count'] == base['t01'] + 1, brief(s))
    s2 = vote('test', voter, 't02', True)
    s3 = vote('test', voter, 't03', True)
    check('4 vote t02, t03 on', s2.get('ok') and s3.get('ok') and s3['mine'] == ['t01', 't02', 't03'], brief(s3))
    s = vote('test', voter, 't04', True)
    check('5 vote t04 on (4th)', s == {'ok': False, 'error': 'limit'}, json.dumps(s))
    s = vote('test', voter, 't01', False)
    check('6 vote t01 off', s.get('ok') and s['mine'] == ['t02', 't03'] and s['options'][0]['count'] == base['t01'], brief(s))
    s = idea('test', voter, 'テスト')
    check('7 idea テスト', s == {'ok': True}, json.dumps(s, ensure_ascii=False))
    s = idea('test', voter, '=1+1')
    check('8 idea =1+1', s == {'ok': True}, json.dumps(s))
    s = vote('test-closed', voter, 'c01', True)
    check('9 test-closed vote', s == {'ok': False, 'error': 'closed'}, json.dumps(s))

    # real end state in the sheet
    _, vrows = sheet_cells('票')
    mine_rows = [[fv for _, fv in vals] for _, vals in vrows if len(vals) > 1 and vals[1][1] == voter]
    check('10 sheet 票 rows for voter', sorted(r[2] for r in mine_rows) == ['t02', 't03'], json.dumps(mine_rows, ensure_ascii=False))
    ideas_id, irows = sheet_cells('追加の案')
    mine_ideas = [(i, vals) for i, vals in irows if len(vals) > 2 and vals[2][1] == voter]
    shown = [{'row': i + 1, 'text': vals[3][1], 'userEnteredValue': vals[3][0]} for i, vals in mine_ideas]
    texts = [vals[3][0] for _, vals in mine_ideas]
    check('11 sheet 追加の案 rows stored as plain strings', texts == [{'stringValue': 'テスト'}, {'stringValue': '=1+1'}],
          json.dumps(shown, ensure_ascii=False))

    if keep:
        print('--keep: test rows left in place')
        return
    # cleanup
    for o in ('t02', 't03'):
        vote('test', voter, o, False)
    reqs = [{'deleteDimension': {'range': {'sheetId': ideas_id, 'dimension': 'ROWS', 'startIndex': i, 'endIndex': i + 1}}}
            for i, _ in sorted(mine_ideas, reverse=True)]
    if reqs:
        gws('sheets', 'spreadsheets', 'batchUpdate', '--params', json.dumps({'spreadsheetId': SHEET_ID}),
            '--json', json.dumps({'requests': reqs}))
    s = state('test', voter)
    check('12 cleanup: state mine empty, counts back to start', s['mine'] == [] and {o['id']: o['count'] for o in s['options']} == base, brief(s))
    _, vrows = sheet_cells('票')
    _, irows = sheet_cells('追加の案')
    check('13 final 票 data rows', len(vrows) - 1 == 0, str(len(vrows) - 1))
    check('14 final 追加の案 data rows', len(irows) - 1 == 0, str(len(irows) - 1))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
    print('\nRESULT:', 'ALL OK' if not fails else 'FAILED: ' + ', '.join(fails))
    sys.exit(1 if fails else 0)

# Version History
# ver1.0 2026-12-06 新規: 本番のデプロイとシートで投票・上限・取り消し・追加の案・締切を確かめ、後片付けまでする
