# クーポンスロットのサーバー側（年末大感謝祭・スロット B）

1〜6 は年末（キャンペーン `nenmatsu`・2026-12-14 に終了）。スロット B（キャンペーン `market`・抽選で 1等〜3等・当たらなくても ¥2,000 引き）は 7。API と土台は同じで、`campaign` で選ぶ（書かなければ年末）。

XTP3 の LINE オプチャ向け「年末大感謝祭 クーポンスロット」。ページ `xtp3/slot/index.html` が `/api/slot` を呼ぶ。抽選はサーバーだけ。

## 1. 決まり（正本は `slot/config/nenmatsu.json`）
- 期間: 2026-12-07 00:00 〜 2026-12-14 23:59:59（日本時間）。`end` の 1 行で延ばせる（2026-12-12 に 12/10 → 12/14 へ延長・再開）
- 1 人 1 日 3 回（日本時間 0 時に戻る）・1 IP 1 日 9 回
- 1 回ごとの確率: 1 位 33.33%・2 位 8%・3 位 30%・はずれ 28.67%（1 万分の 1 刻み・`crypto.randomInt`。延長前は 1 位 2%・はずれ 60%）
- 在庫: 1 位 10・2 位 9・3 位 無制限（延長の再開時の残り。延長前は 1 位 3・2 位 10 で始めて 1 位 2・2 位 9 が残った）。引いた等が切れていたら下の等へ（3 位の下は はずれ）
- 在庫の鍵の版 `stockEpoch`（2）: 在庫を数え直すときに上げる。1 なら `slot:<c>:stock`、2 以上なら `slot:<c>:stock:<epoch>`。新しい鍵は `HSETNX` で設定の数から始まり、古い鍵は読まない・消さない（本番の Redis を手で触らずに、配備と同時に切り替わる）
- 通算 6 回目は 1 位（`guarantee: {spin: 6, rank: 1}`・ページには書かない裏の仕様）: その人の通算の回数（延長の再開後から数える）が 6 以上なら、引いた等が 1 位より下（はずれ含む）でも 1 位にしてから、在庫切れの落とし方（1 位 → 2 位 → 3 位）に通す。1 位を期限内で持っている人は今までどおり `kept`。busy／limit／ip_limit は数えない。Stripe の失敗で戻すときは通算も 1 戻す（次の 1 回がまた 6 回目になる）
- 1 人が持つのはいちばん良い 1 つだけ。良い等が出たら新しいコードを作り、古いコードは Stripe で無効に。同じ等・下の等は `kept`（コードも在庫も使わない）
- 期限（`expiresAt`）が今の時刻以下のコードは「持っていない」扱い: 同じ等・下の等でも新しいコード（`kept` にしない）・`replaced: null`・古いコードの無効化は呼ばない（orphans にも積まない）。延長前に当てた人のコードは全部 12/10 23:59:59 で切れているため
- コード `NENMATSU-<等>-<6 文字>`（0 O 1 I なし）。Stripe のプロモーションコード・1 回限り・期限は 72 時間とキャンペーンの終わりの早いほう
- 値引き: フル買切り（¥30,000）だけに効くクーポン `slot_nenmatsu_1/2/3`（¥20,000／¥10,000／¥5,000 OFF・once）

## 2. API（ページはこの形で書いている・変えない）
- `GET /api/slot?player=<uuid v4>` → `{ok, closed, start, end, daily, left, stock:{"1":n,"2":n}, best:null|{rank, code, expiresAt(ms)}}`
- `POST /api/slot {action:"spin", player}` → `{ok, rank:0〜3, left, stock, best, replaced:null|{rank, code}, kept}`
- 失敗 `{ok:false, error}`: `bad_player`/`bad_request` 400・`closed` 403・`limit` 409・`ip_limit` 429・`try_again` 503（Stripe の失敗＝回数と在庫は戻す／同じ人の前の 1 回がまだコードを作っている途中）・`server_error` 500
- 確率・クーポン ID・プロモーションコードの ID・通算の回数・guarantee はページに出さない（返りの形は延長前と同じ）。`/slot/config/*` は `vercel.json` の redirect で配らない（関数には `includeFiles` で同梱）

## 3. 保存（Upstash Redis・vote と同じ DB）
| 鍵 | 中身 |
|---|---|
| `slot:nenmatsu:spins:<日本の日付>:<player>` | その日の回数（2 日で消える） |
| `slot:nenmatsu:ipspins:<日本の日付>:<IP>` | IP のその日の回数（2 日で消える） |
| `slot:nenmatsu:stock` | HASH 等 → 残り（stockEpoch 1 のときの鍵。延長前の 1 位 2・2 位 9 が残っている・今は読まない・消さない） |
| `slot:nenmatsu:stock:2` | HASH 等 → 残り（stockEpoch 2・今の在庫。無ければ設定から入れる・HSETNX） |
| `slot:nenmatsu:total:<player>` | その人の通算の回数（guarantee の判定用・終わり＋7 日で消える） |
| `slot:nenmatsu:best:<player>` | HASH rank・code・promo（Stripe の ID）・expiresAt・at（終わり＋7 日で消える） |
| `slot:nenmatsu:lock:<player>` | コードを作っている間だけ（20 秒） |
| `slot:nenmatsu:orphans` | LIST 無効にできなかった古いコード（手で無効にする） |

- 回数の判定と加算・通算の加算と guarantee・在庫の判定と減算・持っている等との比べ（期限切れは持っていない扱い）は `SPIN_LUA` の 1 回の EVAL で（同時押しでも超えない）。戻しは `REFUND_LUA`（回数・IP の回数・通算・在庫・ロック）
- `SPIN_LUA` の KEYS は 回数・IP の回数・在庫・best・ロック・通算、ARGV は 1 日の回数・IP の 1 日の回数・回数の寿命・引いた等・ロックの寿命・いちばん下の等・今の時刻（ms）・通算の寿命・guarantee の回数（0=無し）・guarantee の等・在庫の組（11 番目から）。並びを変えたら `slot.js`・`tests/slot/fakes.js`・`tests/slot/lua_check.py` の 3 か所をそろえる
- best は JSON ではなく HASH（Lua の中で rank を読むため。Upstash の cjson に頼らない）
- 当たりの順番: コードを作る → best を保存 → 古いコードを無効に。作るのに失敗 → 戻して try_again。保存に失敗 → 新しいコードを無効にして戻す。古いコードの無効化だけ失敗 → 新しいコードは渡し、古いコードを orphans に

## 4. 環境変数（Vercel）
- `KV_REST_API_URL` / `KV_REST_API_TOKEN`（vote と同じ）
- `STRIPE_SECRET_KEY`: 制限つきキー（Promotion Codes の書き込みだけ）。無ければ全部 `server_error`
- Stripe の API の版は `2025-09-30.clover` に固定（`promotion[type]=coupon&promotion[coupon]=…` の形）

## 5. 始める前にやること
1. クーポンを作る（クーポンの書き込み＋Price の読み取りができるキーで）: `node scripts/slot/stripe-setup.js --dry-run` → `node scripts/slot/stripe-setup.js`（本番は `--live`）。商品は Price の lookup_key `xtp3_full` で探す（本番 `prod_VSJW8A0aMlNfOx`）
2. 制限つきキー（Promotion Codes: Write）を作って Vercel の `STRIPE_SECRET_KEY` に入れる（Production と Preview）
3. Preview で 1 回当てて、Stripe のダッシュボードにコードができ、フル買切りの決済で値引きされるのを確かめる

## 6. 確かめ方
- `node --test tests/slot/slot.test.js`（偽の Redis と偽の Stripe・107 件＝年末 45＋スロット B 62。本物の乱数で 30 万回引いて、割合が設定の ±5σ に入るかも見る）
- `uv run --no-project --with playwright python tests/coupon/browser_check.py --out <フォルダ>`（トップ・/xtp3/・/spike/ の表示。`--part 360／390／1280／ny360／ny390／ny1280／moves／shift`。ny＝1/1: 決済の表と画面の額が同じか）
- `git archive main | tar -x -C <フォルダ>` → `uv run --no-project --with playwright --with pillow python tests/coupon/same_check.py --base <そのフォルダ> --out <フォルダ>`（トップ・/xtp3/・/spike/ が、スイッチ off・期間の外・始まる前・設定が読めない とき、main と 1 画素も変わらないか。`--width`・`--page` で分けられる）
- `uv run --no-project --with playwright python tests/slot/browser_check.py --out <フォルダ>`（スロット B のページと coupon.js・実際の Chrome・16 の部品を `--part` で同時に走らせられる・外への通信は書体のほか全部止める）
- `uv run --no-project --with lupa python tests/slot/lua_check.py`（本物の Lua・74 項目＝年末 34＋スロット B 40）
- `node tests/slot/dev_server.js 5610 [0〜3|seq:1,0,3,2|rand] [遅れ ms] [今の時刻]` → `http://127.0.0.1:5610/xtp3/slot/`（偽物だけ・Stripe には行かない）。スロット B は 6 つ目に `on`／`off`／`out`／`pre`（on だが、あした始まる）／`ny`（2027/1/1 にする。サーバーとページの時計を、日付だけずらす）（例 `node tests/slot/dev_server.js 5610 rand 0 "" on`）。`/__dev/use?code=`（決済で使ったことにする）・`/__dev/skip?ms=`（API の時計だけ進める）
- 1/1 の見本: `node tests/slot/dev_server.js 5610 seq:1,0,3,2 0 "" ny demo`（引く等をこの順に。0＝¥2,000）。残りを変える `/__dev/left?n=0,5,30`・回数と在庫と時計をはじめから `/__dev/reset`（seq は続きから＝次の等が見られる）・ふだんの確率の 1/2 にする `/__dev/skip?ms=86400000`（どれも、したあとページを読み直す）。1 日 1 回・1 回線 3 回・在庫・持っている札の決まりは本物どおり
- 見本を人に見せるとき: `node tests/slot/dev_server.js 5610 rand 0 "" on demo`（購入ボタンは本番の決済に行かない・計測のタグを外す）→ `/`・`/xtp3/#plans`・`/spike/`・`/slot/`

## 7. スロット B（キャンペーン `market`・2026-12-24）
計画の正本は 10_ClaudeCompany `.docs/market-coupon-plan.md`（3-3〜3-6・4-4）と、抽選は `.docs/market-slot-lottery-plan.md`（2026-12-25。先に回した順だった `market-slot-kakuhen-plan.md` は、頭の注記の所だけ生きている）。

### 決まり（`slot/config/market.json`）
- はずれなし: 抽選の期間（下）は 1等〜3等を引き、当たらなければ ¥2,000。ほかの日は全員 ¥2,000（`prizes` は「100%・在庫なし」の 1 つだけ。ほかの形は設定ごと読めない扱い）
- 1 人 1 日 1 回（日本時間 0 時に戻る）・1 IP 1 日 3 回・30 秒の動画を見てから。**持っていても毎日回せる**: 新しいコード（新しい期限）が届き、前のコードは無効にしない（その期限まで使える）。サーバーとブラウザが覚えるのは 1 枚
- 持っている札（期限内・未使用）の方が大きい、または同じ等を引いたら `kept`: 回数だけ数え、在庫とコードはそのまま（Stripe は呼ばない）。¥2,000 どうしは新しい 1 枚
- コード `SLOT-<8 文字>`・1 回限り・¥10,000 以上（`restrictions: {minimum_amount, minimum_amount_currency: "jpy"}`・通貨も必須）・期限は回した日（日本時間）の 3 日後 23:59:59
- クーポン `MARKET_SLOT_2000`（商品の限定なし）

### 抽選（`market.json` の `lottery`・2027/1/1〜1/31・1/1 だけ「確変中」）
| | 値引き | ふだん（`prob`） | 1/1（`boost`） | 期間の合計（`stock`） | 使える商品 |
|---|---|---|---|---|---|
| 1等 | ¥20,000 | 1/100（100） | 1/10（1000） | 3 | `xtp3_full` だけ（コードの最低金額 ¥30,000） |
| 2等 | ¥10,000 | 1/30（334） | 1/5（2000） | 5 | 同じ |
| 3等 | ¥5,000 | 1/10（1000） | 1/3（3334） | 30 | ¥10,000 以上 |
| それ以外の全員 | ¥2,000 | 残り（8566） | 残り（3666） | なし | ¥10,000 以上 |

- 確率は文字（`"1/100"`）が正本。サーバーは 1 万分の 1 刻みに**切り上げる**（かっこの中）＝表示より不利にしない。`crypto.randomInt` で 0〜9999 を引き、1等から順に区切る（`rankFromRoll`）
- 抽選する条件: スイッチの `slot.lottery` が `true` で、日本時間の今日が `from`〜`to`。確変は、さらに `boostDay` ＝ スイッチの `slot.special` ＝ 今日。`special` を消せばふだんの確率に、`lottery` を false にすれば全員 ¥2,000 に（配った札は期限まで使える）
- 確率は、購入の有無・回した回数・回線・持っている札で変えない
- 境目は spin がサーバーに届いた時刻: 1/1 23:59:59.999 は確変・1/2 0:00 からはふだん・2/1 0:00 からは在庫があっても全員 ¥2,000
- 引いた等の在庫が 0 なら、下の等へ（1等 → 2等 → 3等 → ¥2,000。上の等には上がらない）。在庫は期間の合計（1/1 に出た分は 1/2 からも減ったまま）
- 発行か保存に失敗したら、回数と在庫を戻して `try_again`（もう一度回すと引き直し）。戻しは `REFUND_LUA`・通信が落ちたらもう 1 回だけ呼ぶ・印（`undo`）を消せた 1 回だけ戻すので、2 回呼んでも増えすぎない
- 形の確かめ（違えば設定ごと null＝閉じる側）: 日付は本当にある日で `from` ≦ `boostDay` ≦ `to`・`tier` は 1 からの連番・`stock` は正の整数・確率は `"1/n"`（n は 10000 まで）で確変の方が高く、確変の合計が 1 まで・額は大きい順でふだんより大きく最低金額より小さい（¥0 にしない）・クーポンの ID は重ならない・`redeemBy` は最後の日のコードの期限より後
- 別の月に続けるとき: `from`・`to`・`boostDay`（確変をしなくても期間の中の日が要る。`special` が無ければ確変にならない）・`redeemBy` と、Stripe のクーポン 3 つを替える。在庫の鍵は `from` ごとなので、数え直しになる
- Stripe のクーポンにも同じ人数の上限（`max_redemptions`）と期限（`redeem_by`・2/4 0:00）を付ける＝出しすぎても、使える数はそこで止まる

### 入・切（`assets/market-campaign.json`）
- 一番上の `on` と `slot.on` の両方が true で、`slot.start`〜`slot.end`（null は期限なし）の間だけ `start`・`spin` が通る。ほかは `closed`（Redis も Stripe も呼ばない）。日時がおかしいときも `closed`
- ファイルが読めない・形が違う → `server_error`（配備の間違いに気づけるように。コードは作らない）
- 切っても、配ったコードは GET で見える（Stripe の上でも期限まで生きている）
- ページと 12_stripe-webhook も同じファイルを読む。関数には `vercel.json` の `includeFiles` で同梱（`/assets/` は配る・`/slot/config/` は配らない）

### API
- `GET /api/slot?campaign=market&player=<uuid v4>` → `{ok, closed, start, end:null可, daily:1, left:0|1, stock:{}, best, gone:null|{reason:"used"|"expired", expiresAt(ms), amountOff}, nextAt(ms・次の 0 時), amountOff:2000, minAmount:10000, videoSec:30, tiers, boost}`
  - `best`: null か `{rank:1, code, expiresAt(ms), amountOff, tier:0〜3, only:null|"xtp3_full"}`（`tier` 0＝ふだん）。期限内で未使用のコードだけ（年末と違い、切れたら null）。`gone` は前のコードがなぜ無いか（期限のあと 7 日まで）
  - `tiers`: `[{tier, amountOff, total, left, prob, usual}]`（抽選の期間だけ・ほかの日は `[]`）。`left` は Redis の本物の数・`prob` は今日の確率・`usual` はふだんの確率（どちらも設定の文字のまま）
  - `boost`: 確変中か（1/1 だけ `true`）
  - 一番外の `amountOff`・`minAmount` は、いつもふだんの額。届いた額は `best.amountOff`
- `POST {campaign:"market", action:"start", player}`（再生を始めたとき・見直すと数え直し）→ `{ok, videoSec, waitMs:27000}`
- `POST {campaign:"market", action:"spin", player}` → `{ok, rank:1, left:0, stock:{}, best, replaced:null, kept, nextAt, amountOff, minAmount, tier, tiers, boost}`
  - `tier`: 今回出た等（下の等へ落とした後・0＝¥2,000）。`kept` が `true` なら `best` は前から持っている札のまま（`tier` と `best.tier` が違うことがある）。`tiers` は回した後の残り
- `POST {campaign:"market", action:"selftest"}` → `{ok:true}`: 本番の鍵で発行できるかの試し。ふだんのクーポンと、抽選の期間が終わるまでは残りのある等のクーポンで、`SLOTTEST-<8 文字>`・120 秒のコードを作って、すぐ無効にする。60 秒に 1 回（ほかは `too_soon` 429）・在庫も回数も変えない・スイッチが off でも動く。失敗は `server_error` と `failed`（だめだった等・0＝ふだん）
- 失敗 `{ok:false, error}`: 年末の物に加えて `too_early` 409（`waitMs` つき・見始めていない／1 時間たったら null）。`start` でも `closed`・`limit`・`ip_limit` を返す（見る前に知らせる）。許可リストに無い `campaign` は `bad_request`
- `try_again`（発行の失敗）は回数を戻し、動画の開始時刻は残す＝見直さずにもう一度回せる

### ページ（`slot/index.html` ver2.0・公開の住所は `/slot/`・noindex・2026-12-26 に作り直し）
- **年末のスロット（`xtp3/slot/index.html` ver1.4）の画面が土台**: CSS・機械・レバー・図柄・`makePlan`・リーチの段・音と音楽・紙吹雪・はんこ・券は同じコード。足した CSS は `<style>` の最後にまとめてある。文の正本は計画 `market-slot-lottery-plan.md` の 4-2
- 場面（`#slot[data-view]`）: `loading`／`failed`（読めない）／`locked`（動画を見る前）／`watching`／`ready`（回せる）／`spinning`／`over`（今日は終わり）／`ip`（回線の上限）／`closed`（お休み中）。券（`#ticket`）は場面と別で、持っていればいつも出す
- **数字は API の返りだけ**: 見出し・一言・残り・賞の一覧は `tiers`（残りと確率）・`boost`・額から作る。残っている一番上の等で文を作り、全部なくなったら「全員 2,000円引き」。返るまでは見出しを隠して場所だけ空ける。`closed` と `failed` では値引きのことを何も出さない
  - 確変の札・`NEW YEAR 2027`・確率の比べは、`boost` で、1等〜3等がまだ残っているときだけ
  - 「決まり」の確率と人数は HTML に書いてある（`browser_check.py` が設定と同じかを見る）。抽選しない日（`tiers` が空）は `data-lot` の行を隠し、`data-flat` の行を出す。「1/1だけ…」と「確率は、スロットを回したときの日付で…」（`data-boost`）は、API の `boost` が true の日（1/1）だけ
- **動画**: 紹介動画 10 本（`assets/video/slot-<名前>.mp4` と最初のコマ `.jpg`・1280x720・音は -16 LUFS）を、機械の黒い面（`.screen`・電球と名札の下）に映す。機械の高さは変わらない
  - **順番**: ページの `VIDEOS` の上から、1 人ずつ 1 日 1 本。30 秒見た物をブラウザが覚え（`mkt_slot_videos`・古い順）、まだ見ていない物を上から出す。全部見たら、いちばん前に見た物から。途中でやめた人は、次も同じ物。覚えられない端末は日替わり（日本時間）。別の端末・別のブラウザは、はじめから
  - **足し方**: mp4 と jpg を置いて `VIDEOS` に名前を 1 つ足す（全部見た人には、まずそれが出る）。名前は変えない（見た記録が切れる）
  - **長さ**: 30 秒より長い物は `videoSec`（30 秒）で回せるようになり、回すまで続きが流れる（`data-tail`・文は「もう回せます。動画の続きも見られます」）。31 秒までの物は最後まで見る
  - 中身: intro＝XTP3（30 秒）／xtp6／spike（もとから音なし）／ttp2／relist＝メルカリ再出品／reply＝XTP3 の自動リプライ／affilia／buzz＝TTP2 のバズの型／hikaku＝XTP3・4・6 の違い／aian＝TTP2 の AI の案。ttp2・affilia は「概要欄のリンクから」、relist は「先着 5 名に無料で」の終わりの場面を切ってある
  - 先送り・早回しは戻す・別タブにしたら止めて、戻ったら続きから・外から止められたら再生のボタン（`#vplay`）
  - 読めない／8 秒進まない → 文を出し、押してから `videoSec` 秒で回せる
  - 「回す」が押せるのは、見終わっていて、`start` の `waitMs` もたったあと。見終わった印は 55 分覚える（読み直しても見直さない）
- **回す**: 返ったら先に coupon.js に覚えさせ（途中で閉じても残る）、残りの数はリールが止まってから替える（数で結果がもれないように）
  - 1等〜3等は、年末の 1位〜3位の演出のまま。¥2,000 は当たらない絵で止まる（4 割はリーチ → 「おしい…」）→ 0.9 秒 → はんこ・短い 2 音・紙吹雪 30 粒 → 券。光・揺れ・コインの雨は出さない
  - リーチの図柄は、まだ残っている等だけ。全部なくなった日・抽選しない日はリーチしない（もう出ない物に「おしい」と言わない・年末と違う所）
  - `kept` なら、はんこは今日出た等・券は前のまま・わけを 1 行。1等〜3等の札を持っていて、より大きい札が出たら「前の◯等（コード）も、／1/4 23:59 まで使えます」（前のコードは API が返さないので、回す前の `best` をページで覚える。開き直すと消える。前が ¥2,000 のときは「前の2,000円引き（コード）も、」で、1等か 2等が出たときだけ）
- **開きっぱなしの人**: 次の 0 時（お休み中は始まりの時刻）の 0.5〜2 秒後に自分で読み直す。端末の時計が進んでいる・読めないときは、10 分まで 20 秒ごと。動画と回転は止めない
- レバーでも、動画の開始と回すができる。押せない間は `disabled` でなく `aria-disabled`（キーボードの今いる場所を失わないため）。読み上げは `#live` と `#msg`。`prefers-reduced-motion` では、リール・暗転・光・紙吹雪なし
- 音のボタンは動画と効果音で 1 つ（`mkt_slot_sound`・最初からオン）
- GA4: `slot_open`・`slot_video_start`・`slot_video_end`（最後まで見たときだけ・読めなくて待った人は数えない）・`slot_spin`（クーポンができたとき）。どれも `campaign: 'market'`。タグは本番ホストだけ読む
- 前の URL: `vercel.json` で `/xtp3/slot`・`/xtp3/slot/`・`/xtp3/slot/index.html` → `/slot/`（307）。`:path*` は末尾の `/` に合わない（`@vercel/routing-utils` で確かめた）ので `{/}?` で書く。ファイルは演出の元・年末のテスト用に残す（`dev_server.js` は転送しない）

### `assets/js/coupon.js`（`/slot/`・トップ・`/xtp3/`・`/spike/` が読む。直したら 4 ページの `?v=` をそろえる）
- `assets/market-campaign.json` を読み、クーポン（localStorage `mkt_slot`＝`{code, expiresAt, amountOff, tier, only}`・額の無い古い記録は ¥2,000・端末の番号 `mkt_slot_player`）を持っていれば、購入ボタン（`/api/buy/`）に `slot=<コード>` を足す。ref.js と同じく、読み込み時と押す直前
- 足さない・外す: 期限切れ／使用済み／一番上の `on` が false／`promo=1`。設定が読めないときは足す（値引きを決めるのは 12 のサーバーなので害がない）
- 足す先は `/api/buy/` の全部。`slot.skus` は `MarketCoupon.shows(sku)`＝クーポンスロットの行を出すボタンの見分けだけに使う（対象外の商品は 12 が無視する）
- `kakuhen()`: `slot.special` の日で、API が `boost`（確率アップ中）と答え、1等〜3等が残っている間だけ `{day}`（呼んだページだけ GET を 1 回・持っている人の確かめと同じ通信を使う）。トップの下の帯の「確変中」に使う
- 使ったかの確かめは、持っている人が開いたときだけ `GET /api/slot`（1 回）。読めなければ生きている扱い

### トップと販売ページの表示（2026-12-24・文の正本は計画の 4-1〜4-3）
- 出し入れは coupon.js が 1 か所で決める。HTML には `hidden` で書いておき、`data-mc-show="bulk"`（段の期間）・`"slot-get:<sku>"`（回せて、持っていない）・`"slot-in:<sku>"`（持っているクーポンが、その商品で本当に入る＝使える商品で、段より大きい。同額は段）・`"slot-other:<sku>"`（別の商品だけのクーポンを持っている）が合ったときだけ出す。トップ（React）は `MarketCoupon.slotOpen()`・`bulkOpen()`・`text()` を使う
- **直す所は 1 か所ずつ**: 期間＝`assets/market-campaign.json` の `bulk.end`（「1/31（日）23:59」「1/31」はここから作る）／額＝coupon.js の頭の `LIST`（定価）・`TIERS`（段）・`SLOT_OFF`。セットの値段・「＋¥5,000 で」・帯の文も、全部ここから計算する。値引きを決めるのは 12_stripe-webhook の `billing/campaign.js` なので、額を変えるときは両方
- 1等・2等を持つ人の `/xtp3/`: フルのボタンの下に「クーポンスロット（1等）の ¥20,000 引きが入ります → ¥10,000」、セットの下に「セットには入りません」。セットの「フル（いま …）に ＋…」と最後の CTA は、文はそのまま、額と日付だけその人の決済の額にする（`bestprice:`・`bestdiff:`・`bestday:`）。決済の表（計画 4-3）と同じかは tests/coupon の ny で見る
- `bulk.end` が null のときは段を出さない（文が「〜まで」のため）。12 は null を「区切りなし」と読んで値引きするので、期限なしにするなら文から直す
- 出ないとき（off・期間の外・設定が読めない）は今の画面のまま。開いている間に期間やクーポンの期限が来たら、その時刻に消す。開いている間に始まったときも、その時刻に出す
- 画面をずらさない: `/xtp3/`・`/spike/` は head で coupon.js を読み（`data-hold`）、設定が決まるまで長くて 1 秒、動く所（`data-mc-hold`）だけ見せない。1 秒を過ぎて届いたら、もう見えている所には足さない。トップは描く前に設定を待つ（長くて 1 秒・間に合わなければこの回は出さない）
- セットのカードは、内訳の足し算 → 値引きの順。「定価 → 値引き後」だけを見せない・「別々に買うより ¥10,000 安い」と書かない（計画 3-11）
- トップの「/#products」など: 棚を後から描くので、ブラウザは行き先を見つけられず一番上に残っていた → 描いたあとに動かす（`goToHash`。3 秒まで合わせ直す・自分で動かし始めたら触らない）。`/#tools`・`/#faq` にも効く

### 使ったかの確かめ
- `GET` と `start` で、期限内のコードを持っている人だけ `GET /v1/promotion_codes/<id>` を 1 回。`active: false` か、使われた回数が上限なら best に `used`（Stripe の ID）を書き、次からは聞かない。読めなければ「生きている」扱い
- Vercel の制限つきキー（Promotion Codes: Write）で読める（Stripe の公式の文）: 「書き込み権限には読み取り権限が含まれます」 https://docs.stripe.com/keys/restricted-api-keys ／`GET /v1/promotion_codes/{id}` の権限は `promotion_code_read` https://docs.stripe.com/keys/permissions-reference 。入っている鍵が本当にその権限かは未確認（鍵は見ていない）。違っていても「生きている」扱いになるだけで、発行は止まらない

### 保存（年末と同じ DB・鍵は `slot:market:…`）
- `spins`・`ipspins`・`best`・`lock` は年末と同じ形（`best` は期限＋7 日で消える）。`stock`・`total`・`orphans` は使わない
- `slot:market:start:<player>`: 動画を見始めた時刻（1 時間。発行できたら消す）
- `slot:market:days`: HASH 日本の日付 → 発行できた数（消えない。週ごとに回した数を見る用。`spins` は 2 日で消えるため）
- `slot:market:lot:<from>`: HASH 等 → 抽選の残り（消えない・無ければ設定の数から）／`slot:market:undo:<player>`: 発行に失敗したら戻す印（20 秒）／`slot:market:selftest`: 60 秒の印
- `best` に `off`（額）・`tier`・`only` を足した。`off` が無い記録は、ふだんの額として扱う
- 判定と加算は `DRAW_LUA` の 1 回の EVAL（busy → limit → ip_limit → too_early〔ここまで何も書かない〕→ 在庫が無ければ下の等 → 持っている札と比べて kept → win）。同時に押されても在庫を超えない。戻しは `REFUND_LUA` を共用（`KEYS[6]` の印はスロット B だけ渡す）。並びを変えたら `slot.js`・`fakes.js`・`lua_check.py` をそろえる

### 始める前にやること
- `node scripts/slot/stripe-setup.js --campaign market --dry-run` → `--dry-run` なし（本番は `--live`）
  - ふだんの 1 つと、1等〜3等の 3 つ（`MARKET_SLOT_NY27_20000`・`_10000`・`_5000`。上限 3・5・30 回・期限 2/4 0:00・1等と 2等はフルだけ）。既にあれば、額・商品の限定・上限・期限を確かめるだけ
- 通し E2E 用のコード: `node scripts/slot/stripe-setup.js --e2e-code`（1等〜3等は `--tier 1|2|3`。テストモードのキーだけ。本番キーは `--live` でも拒否）
- 発行の試し: `node scripts/slot/probe.js --selftest`（スイッチが off でも使える）
- 1/1 の夜の見張り: `node scripts/slot/probe.js`（スイッチ・GET の残りと確率・確変が日付どおりか・selftest。終了コード 0＝全部 OK・1＝NG）。回す・見始めは送らないので、在庫は減らない

---
Version History
- ver1.9 (2026-12-26): 動画の節を、10 本を 1 人ずつ順番に・30 秒より長い物は続きが流れる形に
- ver1.8 (2026-12-26): ページの節を、年末の画面で作り直した形に・coupon.js の kakuhen()・前の URL の転送・6 の検査の部品
- ver1.7 (2026-12-26): 7 のサーバーの節を抽選に（決まり・抽選の表・API の tiers／boost／kept・鍵・DRAW_LUA）・6 の件数と見本の seq／left。ページの節は L2 で
- ver1.6 (2026-12-25): ページの節を、毎日回せる形と 1/1 の先着に・coupon.js の額／等／使える商品・見本の ny／pre・検査の部品
- ver1.5 (2026-12-25): 7 を、毎日回せる形と先着の日（1/1 の確変中）・API の now／tiers／expect／changed／selftest・見張り probe.js に。6 の件数（ページの節は、画面を直すときに）
- ver1.4 (2026-12-24): 7 に「トップと販売ページの表示」・6 に tests/coupon と見本の出し方
- ver1.3 (2026-12-24): 7 にページ（/slot/）と coupon.js・6 に browser_check
- ver1.2 (2026-12-24): 7 スロット B（キャンペーン market）を追加・テストの件数
- ver1.1 (2026-12-12): 12/14 まで延長・1 位 33.33%・在庫 1 位 10／2 位 9（在庫の鍵 stock:2）・通算 6 回目は 1 位（guarantee）・期限切れのコードは持っていない扱い・鍵の表に stock:2 と total・SPIN_LUA の並び・テストの件数
- ver1.0 (2026-12-07): 新規
