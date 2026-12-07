# クーポンスロット（年末大感謝祭）のサーバー側

XTP3 の LINE オプチャ向け「年末大感謝祭 クーポンスロット」。ページ `xtp3/slot/index.html` が `/api/slot` を呼ぶ。抽選はサーバーだけ。

## 1. 決まり（正本は `slot/config/nenmatsu.json`）
- 期間: 2026-12-07 00:00 〜 2026-12-10 23:59:59（日本時間）。`end` の 1 行で延ばせる
- 1 人 1 日 3 回（日本時間 0 時に戻る）・1 IP 1 日 9 回
- 1 回ごとの確率: 1 位 2%・2 位 8%・3 位 30%・はずれ 60%（1 万分の 1 刻み・`crypto.randomInt`）
- 在庫: 1 位 3・2 位 10・3 位 無制限。引いた等が切れていたら下の等へ（3 位の下は はずれ）
- 1 人が持つのはいちばん良い 1 つだけ。良い等が出たら新しいコードを作り、古いコードは Stripe で無効に。同じ等・下の等は `kept`（コードも在庫も使わない）
- コード `NENMATSU-<等>-<6 文字>`（0 O 1 I なし）。Stripe のプロモーションコード・1 回限り・期限は 72 時間とキャンペーンの終わりの早いほう
- 値引き: フル買切り（¥30,000）だけに効くクーポン `slot_nenmatsu_1/2/3`（¥20,000／¥10,000／¥5,000 OFF・once）

## 2. API（ページはこの形で書いている・変えない）
- `GET /api/slot?player=<uuid v4>` → `{ok, closed, start, end, daily, left, stock:{"1":n,"2":n}, best:null|{rank, code, expiresAt(ms)}}`
- `POST /api/slot {action:"spin", player}` → `{ok, rank:0〜3, left, stock, best, replaced:null|{rank, code}, kept}`
- 失敗 `{ok:false, error}`: `bad_player`/`bad_request` 400・`closed` 403・`limit` 409・`ip_limit` 429・`try_again` 503（Stripe の失敗＝回数と在庫は戻す／同じ人の前の 1 回がまだコードを作っている途中）・`server_error` 500
- 確率・クーポン ID・プロモーションコードの ID はページに出さない。`/slot/config/*` は `vercel.json` の redirect で配らない（関数には `includeFiles` で同梱）

## 3. 保存（Upstash Redis・vote と同じ DB）
| 鍵 | 中身 |
|---|---|
| `slot:nenmatsu:spins:<日本の日付>:<player>` | その日の回数（2 日で消える） |
| `slot:nenmatsu:ipspins:<日本の日付>:<IP>` | IP のその日の回数（2 日で消える） |
| `slot:nenmatsu:stock` | HASH 等 → 残り（無ければ設定から入れる・HSETNX） |
| `slot:nenmatsu:best:<player>` | HASH rank・code・promo（Stripe の ID）・expiresAt・at（終わり＋7 日で消える） |
| `slot:nenmatsu:lock:<player>` | コードを作っている間だけ（20 秒） |
| `slot:nenmatsu:orphans` | LIST 無効にできなかった古いコード（手で無効にする） |

- 回数の判定と加算・在庫の判定と減算・持っている等との比べは `SPIN_LUA` の 1 回の EVAL で（同時押しでも超えない）。戻しは `REFUND_LUA`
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
- `node --test tests/slot/slot.test.js`（偽の Redis と偽の Stripe・34 件）
- `uv run --no-project --with lupa python tests/slot/lua_check.py`（本物の Lua・18 項目）
- `node tests/slot/dev_server.js 5610 [0〜3|rand] [遅れ ms] [今の時刻]` → `http://127.0.0.1:5610/xtp3/slot/`（偽物だけ・Stripe には行かない）

---
Version History
- ver1.0 (2026-12-07): 新規
