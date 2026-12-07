# 機能投票 API（GAS）— 引退

> **引退（2026-12-07）**: 投票は Vercel Functions＋Upstash Redis（`api/vote.js`・`.docs/vote-design.md`）に移した。遅かったため（1 回 2.3〜3.2 秒）。
> このフォルダ・GAS のデプロイ・スプレッドシートは消さずに残している（ページからはもう呼ばない）。消すかは持ち主が決める。

「ThreadsToolsPro2（TTP2）に次に入れる機能」の投票を受ける Google Apps Script の Web アプリと、票をためるスプレッドシート。
ページ（`https://market.youpapatools.com/vote/ttp2/`）は別に作る。このフォルダは Vercel に配信しない（ルートの `.vercelignore` に `gas/`）。

| 項目 | 値 |
|---|---|
| シート | https://docs.google.com/spreadsheets/d/103STGDMtyWyHQgWq35y2JjRnQRNt7BiW7JFU7KVGiww/edit |
| スクリプト ID | `1WTy3lhdARmoMGqOgFhkwBM4odroC9_Be29M9o8285A4g1OTuNRvFtvEm`（シートにバインド） |
| デプロイ ID | `AKfycbxCZoNrBLHdfDWeXmSATeQPfXzLwYHEthB2yPlH83xMSDuRV9sWeHaCvzdj7kZ-Bj6qrg` |
| /exec | https://script.google.com/macros/s/AKfycbxCZoNrBLHdfDWeXmSATeQPfXzLwYHEthB2yPlH83xMSDuRV9sWeHaCvzdj7kZ-Bj6qrg/exec |

実行は「自分（mitama987）」・アクセスは「全員（匿名）」。権限はこのシートだけ（`@OnlyCurrentDoc`）。

## 最初に 1 回だけ: 持ち主の承認

承認するまで /exec は 403（アクセスが拒否されました）を返す。持ち主のブラウザで /exec を開く →「REVIEW PERMISSIONS」→ mitama987 を選ぶ →「詳細」→「機能投票（安全ではないページ）に移動」→「許可」。
権限の中身は「このアプリが入っているスプレッドシートの表示と管理」だけ。

## タブ（列の順番は変えない）

- `設定`: 製品 | 題名 | 締切（`2026-12-13T23:59:59+09:00` の形・文字のまま） | 1人の票数
- `候補`: 製品 | ID | 機能名 | 補足 | 並び順 | 表示（TRUE/FALSE）
- `票`: 製品 | 投票者ID | 候補ID | 日時（今入っている票だけ。取り消すと行が消える）
- `追加の案`: 日時 | 製品 | 投票者ID | 本文

タブが無い・空のときは、次のリクエストで作り直す（設定と候補は `Code.js` の `SEED` を入れる）。

**候補を足す**: `候補` に 1 行足すだけ（製品・ほかと重ならない ID・機能名・補足・並び順・TRUE）。再デプロイは要らない（毎回シートを読む）。隠すときは 表示 を FALSE。
**締切・票数を変える**: `設定` の行を直す。

## API

- `GET ?action=state&product=ttp2&voter=<uuid>` → `{ok, product, title, deadline, closed, maxVotes, options:[{id,title,note,count}], mine:[id]}`（voter は省略可）
- `POST`（本文は JSON・`Content-Type: text/plain`）
  - `{action:'vote', product, voter, option, on:true|false}` → state と同じ形
  - `{action:'idea', product, voter, text}` → `{ok:true}`
- 失敗は `{ok:false, error}`: `bad_product`・`bad_voter`（UUID v4 でない）・`bad_option`（無い／表示 FALSE）・`closed`・`limit`（1人の票数を超える）・`bad_text`（1〜200 字）・`too_many_ideas`（1 人 1 日 5 件・日本時間）・`bad_request`・`bad_action`・`busy`・`server_error`
- 同じ票の追加・無い票の取り消しはエラーにしない（そのまま ok）。シートに書く文字は数式にならないよう先頭に `'` を付ける（本文は常に文字として保存）。

## ページからの呼び方

- GET はふつうの `fetch(url + '?action=state&product=ttp2&voter=' + id)`。
- POST は `fetch(url, {method:'POST', headers:{'Content-Type':'text/plain;charset=utf-8'}, body: JSON.stringify({...})})`。`application/json` やほかのヘッダーを付けると事前確認（preflight）が走り、GAS は答えないので失敗する。
- GAS は 302 で `script.googleusercontent.com` に飛ばす。fetch は既定（`redirect:'follow'`）のままでよい。
- 実測は `tests/browser_check.py`（下）。

## 直したら（URL を変えずに出し直す）

```
cd gas/vote
node tests/vote.test.js
clasp push --force
clasp deploy -i AKfycbxCZoNrBLHdfDWeXmSATeQPfXzLwYHEthB2yPlH83xMSDuRV9sWeHaCvzdj7kZ-Bj6qrg -d "説明"
```

`--force` は appsscript.json を上書きするため（無いと「Skipping push.」で止まる）。

## テスト

- `node gas/vote/tests/vote.test.js` — ロジックとシートの読み書き（node:vm＋インメモリのスタブ・31 件）
- `uv run --no-project python gas/vote/tests/live_check.py` — 本番の /exec とシートで確かめて後片付けまで（product `test`）
- `uv run --no-project --with playwright python gas/vote/tests/browser_check.py` — localhost のページから fetch（`playwright install` は実行しない）

`tests/` と README は clasp で送らない（`.claspignore`）。

---
Version History
- ver1.0 (2026-12-06): 新規。シート・スクリプト・デプロイの ID、初回の承認、タブ、API、ページからの呼び方、出し直しとテストの手順
- ver2.0 (2026-12-07): 引退の印（Vercel＋Upstash に移した・消していない）
