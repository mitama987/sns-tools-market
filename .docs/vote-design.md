# 機能投票ページ（vote/）

## 何か

ツールの使い手に「次に欲しい機能」を投票してもらうページ。1 人 3 票（設定で変えられる）・締切まで受け付け、票の多いものから作る。追加の案（200 字まで・1 人 1 日 5 件・公開しない）も受け取る。
ページは静的（Vercel）、票は同じ Vercel プロジェクトの関数 `/api/vote` が Upstash Redis にためる（2026-12-07 に GAS から移した・ver2.0）。ログインなし・投票者はブラウザの localStorage の ID（`vote_voter_id`・UUID v4）で見分ける。

色はテラコッタ（マーケットの色）: 地 クリーム `#fbf6ef`・ボタンと「あと N 票」と連番 `#b4472f`・票の棒 砂色 `#c9ae93`。`vote/vote.css` の `:root` が既定で、切り替えはない（2026-12-07 ゆうさん決定）。文字は端末の文字（Web フォントは読まない）。

## なぜ GAS をやめたか（ver2.0）

GAS の Web アプリは 1 回 2.3〜3.2 秒（302 の転送＋シートの読み込み）かかり、ページ（0.1 秒）が出ても一覧がそれを待っていた。
いまは、候補を静的な `vote/config/<製品>.json` から先に描き（数を待たない）、票の数と「自分の票」だけを同じオリジンの `/api/vote` に聞く。

## 見え方

- 候補の頭に連番（`1.`〜`10.`・設定の `no`）。受付中は番号の順のまま（「3 番が欲しい」と言えるように並べ替えない）
- 締切後だけ票の多い順に並べ替え、頭に「N位」、番号はそのまま（同じ票数は同じ順位・番号の順）
- 票の数は API の返事が来るまで控えめな仮の印（`.v-count-wait`）。押したらすぐ画面を変え、返事で合わせる

## 候補の絵（カードの上の実画面モック・ver2.2）

- 設定の候補に `"img": "/vote/img/<製品>/<id>.webp"` があれば、`vote.js` がカードの上に `<img>` を出す（置き方 A・縁の 2px 手前まで広げる・16:9 の場所を先に取る＝行がずれない・最初の 2 枚は eager・残りは lazy）。`img` が無い候補（test・test-closed）は今までどおり。`/vote/img/` の下でなければ出さない
- 絵は AI の絵でなく、TTP2 の見た目（slate＋violet・Noto Sans JP）で作った「実画面モック」。@demo_account・【デモ】・右下に「イメージ」（まだ無い機能だと分かるように）・本物のロゴは使わない
- 元: TTP2 は `scripts/vote_screens/<id>.html`、ほかの製品は `scripts/vote_screens/<製品>/<id>.html`（1280x720・共通はそれぞれの `base.css`・本番に出さない）。スマホでは幅 322px ほど（1/4）に縮むので、主な文字 46px 以上・補いの文字 32px 以上・1 枚に置く物は少なく
- XTP6 の絵（`scripts/vote_screens/xtp6/`）は XTP6 の見た目: iOS 風のインセットのカード・あたたかい 1 色（テラコッタ `#d07a5a`）・ON は緑の iOS のスイッチ。色は `25_XTP6/src/styles/ui.css` の `--ui-*`（あたたかい・明）の値を写した
- 描き直し: `uv run --no-project --with playwright --with pillow python scripts/vote_screens/render.py [--product <製品>] [写しのフォルダ]`（`--product` の既定は ttp2）→ `vote/img/<製品>/<id>.webp`（1280x720・120KB 未満）。はみ出し・文字の切れがあれば止まる。写しのフォルダには PNG と 2 列の一覧（contact_sheet.png）。`playwright install` はしない（Playwright の Chromium が無いときは入っている Chrome で描く）
- 候補を足すときは、絵も足す（元の HTML を 1 枚写して直す → render.py）。テストが製品ごとに絵（1280x720・120KB 未満・元の HTML がある）を見ている

## URL

| 物 | 場所 |
|---|---|
| 本番のページ（TTP2） | https://market.youpapatools.com/vote/ttp2/ （noindex・締切 2026-12-13） |
| 本番のページ（XTP6） | https://market.youpapatools.com/vote/xtp6/ （noindex・11 件・締切 2026-12-20 23:59:59 JST・設定 `vote/config/xtp6.json`） |
| 本番のページ（XTP3） | https://market.youpapatools.com/vote/xtp3/ （オプチャ XTP3_Free 用）と https://market.youpapatools.com/vote/xtp3paid/ （Slack＝有料の人用）。候補は同じ 6 件・2 票・締切 2026-12-31 23:59:59 JST・絵は 2 つで共用（`vote/img/xtp3/`・元は `scripts/vote_screens/xtp3/`）・票は別々に数える（設定 `vote/config/xtp3.json`・`xtp3paid.json`） |
| API | https://market.youpapatools.com/api/vote （`api/vote.js`・`Cache-Control: no-store`・東京 hnd1） |
| 設定（候補・締切・票数） | `vote/config/ttp2.json`（ページも API も同じ物を読む）。`test.json`・`test-closed.json` は確かめ用（どこからもリンクしない） |
| 見本（色の案 3 つ・product test） | `vote/mock/index.html`。手元だけ（`.vercelignore` で本番に出さない） |
| 保存先 | Upstash Redis（Vercel の Marketplace でこのプロジェクトにつないだ無料枠）。URL と鍵は Vercel の環境変数 `KV_REST_API_URL`・`KV_REST_API_TOKEN`（値はリポジトリに書かない） |

## ファイル

- `vote/vote.css` — 見た目（製品に依らない）
- `vote/vote.js` — 動き（製品は `<body data-product="…">` で決まる・設定を読んで描き、数は `/api/vote`）
- `vote/<製品>/index.html` — 製品ごとのページ（題・説明・OGP・data-product・設定の先読みだけが違う）
- `vote/config/<製品>.json` — `{product, title, deadline, maxVotes, options:[{no, id, title}]}`
- `api/vote.js` — Vercel Function（入口）。中身は `api/_lib/vote.js`（決まり・Lua・Upstash の REST）
- `vercel.json` — 関数の場所（hnd1）と、関数に `vote/config/**` を同梱する設定
- `tests/vote/` — テスト（本番に出さない）
- `scripts/vote_ideas.py` — 追加の案を読む
- `gas/vote/` — 引退した GAS（消さずに残す・本番に出さない）

## API

- `GET /api/vote?product=ttp2&voter=<uuid>` → `{ok, product, closed, maxVotes, counts:{id:n}, mine:[id]}`（voter は省略可）
- `POST /api/vote`（JSON）
  - `{action:'vote', product, voter, option, on:true|false}` → 同じ形
  - `{action:'idea', product, voter, text}` → `{ok:true}`
- 失敗は `{ok:false, error}`: `bad_product`・`bad_voter`・`bad_option`・`bad_text`・`bad_request`（400）／`closed`（403）／`limit`（409）／`too_many_ideas`（429）／`server_error`（500）
- 同じ票の追加・無い票の取り消しはエラーにしない（そのまま ok）。設定から消した候補の票は数えない

## Redis の鍵（製品ごと）

- `vote:<製品>:counts` — HASH 候補ID → 票数
- `vote:<製品>:mine:<投票者ID>` — SET その人が今入れている候補ID
- `vote:<製品>:ideas` — LIST 追加の案（`{at, voter, text}` の JSON・古い順）
- `vote:<製品>:ideas:day:<日本時間の日付>:<投票者ID>` — その日の案の数（2 日で消える）

3 票の上限は Lua（EVAL）の中で「数える→入れる」を 1 度にやる（2 つ同時に押しても 4 票にならない）。案の 1 日 5 件も同じ。

## 候補を足す・直す

`vote/config/ttp2.json` の `options` に 1 行足して（ほかと重ならない `id`・次の `no`・`title`）、main に push するだけ（Vercel が自動で出す）。
- `id` は一度出したら変えない（票は `id` に付く）。消すと、その候補の票は数えなくなる（Redis には残る）
- 締切・票数も同じファイル（`deadline` は `2026-12-13T23:59:59+09:00` の形）
- 直したら `node --test tests/vote/vote.test.js`（ttp2 の 10 件と番号の並びを見ているので、変えたらテストも合わせる）

## 追加の案を読む（レイナ）

```
vercel env pull C:\Users\mitam\.secrets\market-vote.env --environment=production   # 初回だけ（リポジトリの外）
uv run --no-project python scripts/vote_ideas.py ttp2
```

## ほかの製品で新しい投票を開く

1. `vote/config/<製品>.json` を作る（product はファイル名と同じ・英小文字と数字とハイフン）
2. `vote/ttp2/index.html` を `vote/<製品>/index.html` に写し、`data-product`・設定の先読み（preload の href）・`<title>`・description・OGP を直す
3. 絵を付けるなら `scripts/vote_screens/<製品>/` に base.css と `<id>.html` を作り、`render.py --product <製品>`
4. `tests/vote/vote.test.js` に設定と絵のテストを足す（xtp6 の 2 本が見本）
5. main に push → `https://market.youpapatools.com/vote/<製品>/` が 200・番号つきの候補が出るのを確かめる・`live_check.py <URL> --once <製品>`

## テストと確かめ

- `node --test tests/vote/vote.test.js` — 決まり（FakeRedis・同時押し・締切・入力・案・REST のつなぎ）
- `uv run --no-project --with lupa python tests/vote/lua_check.py` — 本物の Lua を動かす
- `node tests/vote/dev_server.js 5602 800` — 手元で静的ファイル＋API（メモリ）を出す（数を 0.8 秒遅らせて「一覧が先」を見る）
- `uv run --no-project python tests/vote/live_check.py <URL>` — 実物の API（product test／test-closed だけ・後片付けまで）。`--ttp2-once` で本番 ttp2 に 1 票入れて外す。`--once <製品>` はどの製品でも同じ（設定の 1 件目に 1 票 → 外す → 数が前と同じ・投票者の鍵が残らない・数が全部 0 なら counts の鍵も消す）
- `uv run --no-project --with playwright python tests/vote/browser_check.py <URL> --as test --interact` — 360px の画面（`playwright install` は実行しない）

## 本番で確かめること

- `/vote/ttp2/` が 200・番号つきの 10 件が数より後に出ない・横はみ出し 0／`/vote/mock/` と `/gas/vote/Code.js` と `/tests/vote/vote.test.js` は 404
- `live_check.py --ttp2-once`: 新しい投票者で 1 票入れて外し、数が前と同じに戻る（ttp2 に余計な鍵が残らない）
- 本物の API は速いので、一覧と数が同じ描画になることがある。数を待たないことは `browser_check.py --delay-api 800` で見る
- Preview は保護されている。`vercel curl` が使う既存の保護よけ（プロジェクト設定にある）を `x-vercel-protection-bypass`（`--bypass`）に渡す。環境変数を足した後は `vercel redeploy <preview URL>` で作り直す（前の Preview には入っていない）

## 確かめた結果（2026-12-07・ver2.0 の本番入り）

- Upstash は Development／Preview／Production で同じ DB（`market-vote`・Tokyo）
- Preview（redeploy した物）: live_check 全部 OK（3 票・4 票目 409・5 つ同時押し → 3 ok／2 limit・外す・案を入れて `vote_ideas.py test` で読めた・test-closed は 403・入力の誤り 4 種）。GET 10 回 39／46／72 ms（最小／中央／最大）
- Preview の画面（360px）: 押す／外す・3 票で 4 つ目が押せない・読み直しても自分の票が残る・締切後は「3. 1. 4. 2.」に「1位 2位 2位 4位」・横はみ出し 0。`--delay-api 800` で一覧が数より 856 ms 先
- 本番 `/vote/ttp2/`（360px・3 回）: 番号つきの一覧 280／76／92 ms・数 360／129／105 ms。script.google.com と Web フォントは読まない
- 本番 API: GET 10 回 50／63／149 ms。ttp2 に新しい投票者で 1 票 → 外す: 前後とも 10 件すべて 0、ttp2 の鍵は残っていない
- 確かめの後、`vote:*` の鍵は 0 件

---
Version History
- ver1.0 (2026-12-07): 新規。何か・URL・ファイル・シート・候補の足し方・ほかの製品で開く手順・本番の確かめ方
- ver1.1 (2026-12-07): テラコッタに決定（vote.css の既定）・見本は本番に出さない
- ver2.0 (2026-12-07): GAS → Vercel Functions＋Upstash Redis・連番。設定は vote/config/<製品>.json（候補の足し方＝JSON を直して push）、一覧は数を待たずに出す、受付中は番号の順・締切後は票の多い順、案は scripts/vote_ideas.py で読む。GAS とシートは引退（消していない）
- ver2.1 (2026-12-07): 本番入りの確かめた結果・Preview の保護よけと redeploy・「一覧が数より後にならない」の判定（--delay-api）
- ver2.2 (2026-12-07): 候補の絵（設定の img・カードの上の実画面モック 10 枚・scripts/vote_screens/ で描き直す）。feature/vote-images（main には未マージ）
- ver2.3 (2026-12-13): XTP6 の投票を開いた（URL の表に XTP6・11 件・締切 12/20）。render.py の --product と絵の元の場所（scripts/vote_screens/<製品>/）・XTP6 の絵の見た目・live_check.py の --once <製品>・新しい製品を開く手順に絵とテストを足した
- ver2.4 (2026-12-14): XTP3 の新アドオン投票を開いた（xtp3＝オプチャ用・xtp3paid＝Slack の有料の人用・6 件・2 票・締切 12/20・絵なし）。URL の表に XTP3
- ver2.5 (2026-12-14): XTP3 の投票に絵 6 枚（ゆうさん「TTPのときみたいにイメージモックをいれて」）。XTP3 の見た目＝紺のサイドバー・白いカード・青（20_XTP3 の styles.css の :root）。xtp3paid も同じ絵を使う
- ver2.6 (2026-12-16): XTP3 の 2 ページの締切を 12/20 → 12/31 に（告知が 12/21 になったため・票はまだ 0）
