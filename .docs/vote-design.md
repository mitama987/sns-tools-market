# 機能投票ページ（vote/）

## 何か

ツールの使い手に「次に欲しい機能」を投票してもらうページ。1 人 3 票（設定で変えられる）・締切まで受け付け、票の多いものから作る。追加の案（200 字まで）も受け取る。
ページは静的（Vercel）、票は GAS の Web アプリ経由で Google スプレッドシートにためる。ログインなし・投票者はブラウザの localStorage の ID（`vote_voter_id`）で見分ける。

色はテラコッタ（マーケットの色）: 地 クリーム `#fbf6ef`・ボタンと「あと N 票」 `#b4472f`・票の棒 砂色 `#c9ae93`。`vote/vote.css` の `:root` が既定で、切り替えはない（2026-12-07 ゆうさん決定）。

## URL

| 物 | 場所 |
|---|---|
| 本番のページ（TTP2） | https://market.youpapatools.com/vote/ttp2/ （noindex） |
| 見本（色の案 3 つ・product test） | `vote/mock/index.html`。手元だけ（`.vercelignore` で本番に出さない） |
| API（GAS /exec） | https://script.google.com/macros/s/AKfycbxCZoNrBLHdfDWeXmSATeQPfXzLwYHEthB2yPlH83xMSDuRV9sWeHaCvzdj7kZ-Bj6qrg/exec |
| シート | https://docs.google.com/spreadsheets/d/103STGDMtyWyHQgWq35y2JjRnQRNt7BiW7JFU7KVGiww/edit |

API の形・エラー・出し直し・テストは `gas/vote/README.md`（`gas/` は本番に出さない）。

## ファイル

- `vote/vote.css` — 見た目（製品に依らない）
- `vote/vote.js` — 動き（製品は `<body data-product="…">` で決まる）
- `vote/<製品>/index.html` — 製品ごとのページ（題・説明・OGP・data-product だけが違う）
- `gas/vote/` — GAS（Code.js・logic.js・テスト）

## シート（タブ・列の順番は変えない）

- `設定`: 製品 | 題名 | 締切（`2026-12-13T23:59:59+09:00` の形） | 1人の票数
- `候補`: 製品 | ID | 機能名 | 補足 | 並び順 | 表示（TRUE/FALSE）
- `票`: 製品 | 投票者ID | 候補ID | 日時（取り消すと行が消える）
- `追加の案`: 日時 | 製品 | 投票者ID | 本文

## 候補を足す

`候補` タブに 1 行足すだけ（製品・ほかと重ならない ID・機能名・補足・並び順・TRUE）。再デプロイもページの直しも要らない（毎回シートを読む）。隠すときは 表示 を FALSE。

## ほかの製品で新しい投票を開く

1. `設定` に 1 行（製品の名前・題名・締切・票数）
2. `候補` にその製品の行（1 行 = 1 候補）
3. `vote/ttp2/index.html` を `vote/<製品>/index.html` に写し、`data-product`・`<title>`・description・OGP（og:url・og:image）を直す
4. main に push（Vercel が自動で出す）→ `https://market.youpapatools.com/vote/<製品>/` が 200・候補が出るのを確かめる

## 本番で確かめること（2026-12-07 の初回と同じ）

- `/vote/ttp2/` が 200・`data-product="ttp2"` と noindex を含む／`/vote/mock/` と `/gas/vote/Code.js` は 404
- 360px で候補が全部出る・横はみ出し 0・「あと N 票」の色が rgb(180, 71, 47)
- 本番で 1 票入れてすぐ取り消し、GET の票数が前と同じに戻る

---
Version History
- ver1.0 (2026-12-07): 新規。何か・URL・ファイル・シート・候補の足し方・ほかの製品で開く手順・本番の確かめ方
- ver1.1 (2026-12-07): テラコッタに決定（vote.css の既定）・見本は本番に出さない
