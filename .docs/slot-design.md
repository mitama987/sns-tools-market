# クーポンスロット（年末大感謝祭）のサーバー側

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
- `node --test tests/slot/slot.test.js`（偽の Redis と偽の Stripe・45 件）
- `uv run --no-project --with lupa python tests/slot/lua_check.py`（本物の Lua・34 項目）
- `node tests/slot/dev_server.js 5610 [0〜3|rand] [遅れ ms] [今の時刻]` → `http://127.0.0.1:5610/xtp3/slot/`（偽物だけ・Stripe には行かない）

---
Version History
- ver1.1 (2026-12-12): 12/14 まで延長・1 位 33.33%・在庫 1 位 10／2 位 9（在庫の鍵 stock:2）・通算 6 回目は 1 位（guarantee）・期限切れのコードは持っていない扱い・鍵の表に stock:2 と total・SPIN_LUA の並び・テストの件数
- ver1.0 (2026-12-07): 新規
