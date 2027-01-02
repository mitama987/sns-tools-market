# VERSION_HISTORY_ARCHIVE — sns-tools-market

## 2027-01-02 トップに「発信セット」の札（branch: `feature/set-card`・見本はゆうさん OK・まだ本番に出していない）
- `components-amazon.jsx` ver3.23: X の棚の Spike の次に 1 つ（16 個・販売中 9）。横長の絵のために `thumbFit`・`thumbBg`（マスは右側・札は絵の全体・地は #23252B）。ほかの 15 個はマスもカードも HTML が前と同じ（X運用かんたん診断だけ、1 枚で 3 段めに移り、ボタン 1 つ分の高さになる）
- `thumbs/set.webp`（640×335）・`index.html` ver3.24（noscript・JSON-LD 11 個め・`?v=20270102a`）・`tests/top/` の数・幅 360 を追加・`links_check.py` に購入 URL
- 確かめ（手元）: `products.test.js` 15 件・`browser_check.py` 360／390／768／1024／1280／moves すべて OK。`links_check.py` は本番の商品ができて push したあとに回す
- 出す順: 本番の Stripe の商品 → `/set/`（`feature/set-page`）→ この札。フッターと棚の説明は変えていない

## 2027-01-02 発信セット（Spike＋AIショート動画スキル・13,000 円）の販売ページ `/set/`（branch: `feature/set-page`・見本はゆうさん OK・まだ本番に出していない）
- 新規 `set/index.html`・`set/img/set.webp`・`set/img/og.jpg`・`.docs/tests/check_set_lp.py`。文と並びは見本（10_ClaudeCompany `outputs/99_ops/2027-01-01_market-set/mock.html` の見本 3）のまま。`lp.css` と Spike のページの型・共通フッター・`ref.js`。`coupon.js` は読まない
- 見本と違う所: 一番下は 1 行の仮のフッター → 共通フッター。幅 360 で 1〜2 字だけ落ちる 3 か所に折り返しの印（字は同じ）
- 購入ボタンの行き先 `/api/buy/hasshin_set_base` は、本番の商品ができてから使える。**それより前に push しない・開かない**（404 が 10 分残る）
- 確かめ（手元）: `check_set_lp.py` 幅 360・1280 とも OK（はみ出し 0・1〜2 字落ち 0・エラー 0・購入ボタン 3 つ・JSON-LD 13000 JPY）。見本と文字が全部同じ・各段の高さも同じ

## 2027-01-01 /xtp3/: AI 連携パックの終わったクーポンの案内を外す（commit `1e984bf`）

- 0 円クーポンが 2026-12-31 23:59 で終わったため、販売ページの「¥0 になります（2026年12月31日まで）」を外した。値段（¥5,000・買い切り）は変えていない

## 2027-01-01 /xtp3/: 購入のメールアドレスの案内を料金カードの上に 1 行（branch: `feature/xtp3-purchase-email-note`・ゆうさん OK）
- 「ご購入のメールアドレスは、アプリにログインする Google アカウントのものをお使いください。」＋理由は i の中（ver3.15）。別のメールで買って、ログインで止まったお客さんがいたため
- 同じ日に、AI 連携パックの 0 円クーポンの 1 行を外した（ver3.14・コードは 2026-12-31 で終了）
- 確かめ: 1280／390／360px で横のはみ出し 0・i の開け閉め

## 2027-01-01 Facebook・アメブロ・Bluesky の販売をお休み・Yay! は販売終了（branch: `feature/pause-sns-tools`・ゆうさん OK）
- 製品ページ 4 つ: 購入ボタン 2 か所を押せない表示に・理由の 1 行・JSON-LD の `availability`。ページと使い方は残す（買った人が見るため）
- トップ: 3 つは「販売お休み中」（`comingSoon: true, paused: true`）、Yay! は一覧・棚・フッター・FAQ・JSON-LD から外した（15 個・販売中 8）。絞り込みは、買える物がある SNS だけ出る
- 理由: Facebook・アメブロ＝exe に入っている鍵を外すまで／Bluesky＝定期実行が動かない見込み／Yay!＝売るのをやめる
- 戻し方: 製品ページは前の版の購入ボタンに戻す。トップは `comingSoon`・`paused` の行を消して bullets を戻す。`/api/buy/…` の入口（12）は止めていない

## 2026-12-31 お年玉値引き・クーポンスロットのスイッチを on に（branch: `feature/market-campaign-on`・ゆうさん 12/26 OK）
- `assets/market-campaign.json` の一番上の `on` だけ false → true。期間は変えていない（2027-01-01 0:00 に自動で始まる。それまで画面は前と同じ）
- on の前の確かめ: `slot.test.js` 107 件・本番の `selftest`・本番の Stripe の読み取り（クーポン 4 つ・違い 0・使われた 0）どれも OK
- 戻し方: 一番上の `on` を false にして push（約 1 分）

## 2026-12-30 シフト表（カフェ版）の抽選の締切を 1/31 に（branch: `fix/shift-lottery-deadline`・ゆうさん決定）
- `components-amazon.jsx` ver3.21（`NEW_YEAR` → `SHIFT_LOT_END`＝2027-02-01 0:00 に札と行が消える）・`index.html` ver3.22（`?v=20261230a`）・`tests/top/` の期待する日付

## 2026-12-27 1/1 の「確変中」の札を金に（branch: `feature/slot-kakuhen-gold`・ゆうさんが 3 案から B を選んだ）
- `index.html` ver3.21（`.nav-gold`・`.nav-gold-tag`・まわりが 2.4 秒でゆっくり光る・動きを減らす設定では止める）・`components-amazon.jsx` ver3.20（`?v=20261227c`）・`tests/coupon/browser_check.py` ver1.4。1/2 からは前の「お年玉」の札

## 2026-12-27 1/1 の下の帯を「確変中」＋「クーポンスロット」だけに（branch: `feature/slot-nav-label`・ゆうさん指示）
- `components-amazon.jsx` ver3.19・`index.html` ver3.20（`?v=20261227b`）・`tests/coupon/browser_check.py` ver1.3。「（1/1 だけ 当たる確率アップ）」と、スマホの短い文を外した。スロットのページの中の文は変えていない

## 2026-12-27 クーポンスロット（抽選・1/1 だけ確変・紹介動画 10 本）を main に（スイッチは off のまま・ゆうさん 12/26 OK）
- 下の「main に入れていない」と書いた 6 つの節は、これで全部 main に入った。Irodori のアイコン（12/26）と合わせ、トップの部品は `?v=20261227a`

## 2026-12-26 紹介動画を 10 本に・1 人ずつ順番に（branch: `feature/slot-daily-kakuhen`・main に入れていない）
- `slot/index.html` ver2.2: `VIDEOS` の上から 1 日 1 本。見た物はブラウザが覚え、全部見るまで同じ物は出ない（覚えられない端末は日替わり）。30 秒より長い物は 30 秒で回せて、回すまで続きが流れる
- `assets/video/slot-*.mp4`・`.jpg`: 9 本を足した（1280x720・計 27 MB。元のファイルと切った所は 10_ClaudeCompany `outputs/99_ops/2026-12-26_slot-videos/src.txt`）
- `tests/slot/browser_check.py` ver2.2: 部品 `order`・`tail`・`.docs/slot-design.md` ver1.9

## 2026-12-26 `/slot/` の見せる前のレビュー（Fable）の直し 8 つ（branch: `feature/slot-daily-kakuhen`・main に入れていない）
- `slot/index.html` ver2.1: 3等・¥2,000 の券に使える額の 2 行／お年玉の行に製品名／見る前の「30秒の紹介動画のあと…」を消した／賞の一覧の説明は 2 行（430px 以下は絵の下に置く）／前の札の行に期限・¥2,000 の札も（1等か 2等が出たとき）／「1/1だけ」の決まりは API の `boost` の日だけ／抽選しない日の決まりと賞の一覧。`coupon.js` は変えていないので `?v=` はそのまま
- `tests/slot/browser_check.py` ver2.1（行を分ける所まで見る）・`.docs/slot-design.md`

## 2026-12-26 `/slot/` を前の年末スロットの画面で作り直し（branch: `feature/slot-daily-kakuhen`・main に入れていない）
- 計画は 10_ClaudeCompany `.docs/market-slot-lottery-plan.md` の L2。一番上のスイッチは off のまま（off・期間の外・始まる前・設定が読めないとき、トップ・/xtp3/・/spike/ は main と 1 画素も変わらない）
- `slot/index.html` ver2.0: `xtp3/slot/index.html` ver1.4 が土台（CSS・機械・リーチ・音・券は同じ）。30 秒の動画は機械の中・1/1 の確変中・¥2,000 のはんこ・賞の一覧に確率と 4 行目・持っている札のままの文・抽選しない日・お休み中
- `assets/js/coupon.js` ver1.4（4 ページ `?v=20261226a`）: 「（先に回した順の 1等）」→「（1等）」・`kakuhen()` は確率アップ中で残りがあるときだけ
- `components-amazon.jsx` ver3.17: 1/1 の下の帯「クーポンスロット（1/1 だけ 当たる確率アップ）」・640px 未満「スロット・1/1 は確率アップ」
- `vercel.json`: `/xtp3/slot/` → `/slot/`（年末の URL から来た人のため）
- テスト: `tests/slot/browser_check.py` ver2.0（作り直し・16 部品）・`tests/coupon/browser_check.py` ver1.2・`same_check.py` ver1.2

## 2026-12-26 クーポンスロットを「先に回した順」から抽選に（API・設定・道具）（branch: `feature/slot-daily-kakuhen`・main に入れていない）
- 計画は 10_ClaudeCompany `.docs/market-slot-lottery-plan.md` の L1。**画面（L2）はまだ**＝この枝の `/slot/` は、新しい API とは合わない。一番上のスイッチは off のまま・年末スロットは変えていない
- `api/_lib/slot.js` ver1.4: 1/1〜1/31 に 1等 1/100・2等 1/30・3等 1/10（1/1 は 1/10・1/5・1/3）を `crypto.randomInt` で抽選・1 月の合計 3・5・30・無ければ下の等・当たらなくても ¥2,000・持っている札の方が大きいか同じ等なら `kept`・返りに `tiers`（残りと確率）と `boost`
- 消した物: 先に回した順（`firstCome`）・`expect`／`changed`・`now`・`ipHeld`・1 回線 1 枚の印・`holding`
- `slot/config/market.json`: `firstCome` → `lottery`・1 回線 1 日 5 → 3 回。`assets/market-campaign.json`: `slot.lottery: true`
- `scripts/slot/stripe-setup.js` ver1.3（3等の上限 30・期限 2/4 0:00）・`probe.js` ver1.1（確率と確変が日付どおりか）・`tests/slot/dev_server.js` ver1.6（スロット B でも `seq:`・`/__dev/left`）・`api/slot.js` ver1.3 は頭のコメントだけ
- テスト: `slot.test.js` 107 件（年末 45 はそのまま）・`lua_check.py` 74 項目

## 2026-12-25 クーポンスロットの画面を毎日回せる形に・1/1 だけ「確変中」（branch: `feature/slot-daily-kakuhen`・main に入れていない）
- 計画の K3。スイッチは off のまま（off・期間の外・始まる前・設定が読めないときは、main と 1 画素も変わらない。/slot/ も比べた）
- `slot/index.html` ver1.2: 今日の分を回す・今日は回した・先着の表・いま回すと・`changed`・等の札・決まり 6 行（1/1 は 10 行）・20 秒ごとの読み直し・開きっぱなしの人の読み直し・`expect`
- `assets/js/coupon.js` ver1.2（4 ページ `?v=20261225a`）: 額・等・使える商品を覚える。「引きが入ります」は、決済で本当に入る商品だけ・開いている間に始まる物も出す・`kakuhen()`
- `xtp3/index.html` ver3.11: フルとセットの下の 1 行（1等・2等を持つ人）・セットの文と最後の CTA の額を、その人の決済の額に。`components-amazon.jsx` ver3.15・`index.html` ver3.17: 先着が残る間だけ、下の帯が「確変中」。`spike/index.html` ver1.5 は `?v=` だけ
- 見せる前のレビュー（Fable）の直し 9 か所: slot ver1.3・coupon.js ver1.3・components-amazon.jsx ver3.16・xtp3（4 ページ `?v=20261225b`）。文は計画 5 章の追記が正
- `tests/slot/dev_server.js` ver1.5: `ny`（2027/1/1 にする）・`pre`（始まる前）・`/__dev/fc`・`/__dev/reset`
- テスト: slot の画面 12 部品・coupon の画面 8 部品・画素の比べ（4 ページ × 3 幅）・node 100・Lua 69

## 2026-12-25 クーポンスロットを毎日回せるように・1/1 だけ先着（API・Stripe の道具・見張り）（branch: `feature/slot-daily-kakuhen`・main に入れていない）
- 計画は 10_ClaudeCompany `.docs/market-slot-kakuhen-plan.md` の K2。画面（K3）はまだ。スイッチは off のまま・年末スロットの動きは変えない
- `api/_lib/slot.js` ver1.3: 持っていても 1 日 1 回（`holding` は、持っている額の方が大きいときだけ）・先着の日だけ回した順に 1等 3 名 → 2等 5 名 → 3等 22 名 → ¥2,000（乱数は使わない）・1 回線 1 枚・`expect` と違えば `changed`・返りに `now`／`tiers`／額・`selftest`
- `slot/config/market.json` に `firstCome`・`assets/market-campaign.json` の `slot` に `special` と `xtp3_full`・`api/slot.js` は頭のコメントだけ
- `scripts/slot/stripe-setup.js` ver1.2: 先着のクーポン 3 つ（上限・期限・フルだけ）と `--tier`・新 `scripts/slot/probe.js`（夜の見張り）
- テスト: `slot.test.js` 100 件（年末 45 はそのまま）・`lua_check.py` 69 項目

## 2026-12-27 使わなくなった Irodori の画面のスクショを削除（branch: `feature/irodori-shots-cleanup`・ゆうさん OK）
- `thumbs/irodori-shots.webp` と、それを撮る `scripts/shoot_irodori.py` を消した（12/26 にカードの絵をアイコンに替えてから、どこからも読まれていない）。戻すときは git の `d3e3666` から
- 札「先行登録 受付中」がアイコンの左上の角に少し重なるのは、このまま（ゆうさん OK）

## 2026-12-26 棚の Irodori のカードの絵をアイコンに（branch: `feature/irodori-card-icon`・ゆうさん OK）
- `components-amazon.jsx` ver3.15・`index.html` ver3.17: カードの絵を画面のスクショ（`thumbs/irodori-shots.webp`）→ アイコン（`thumbs/irodori.webp`）に。絵を押すと先行登録の LP へ行く動き・札・値札・ボタンはそのまま
- `thumbs/irodori-shots.webp` と `scripts/shoot_irodori.py` は残してある（トップからは読まない）
- `tests/top/products.test.js`: Irodori に `shot` が無いことを見る

## 2026-12-25 プライバシーポリシーに公式LINE の 1 行（branch: `feature/privacy-line`・ゆうさん 12/24 OK）
- `privacy/index.html` ver1.3: 公式LINE で記録する物（表示名・プロフィール画像・友だち追加の日時・メニューの操作）。受け口は 13_xtools-docs-auth の functions-line

## 2026-12-24 始める日を 1/1 に・「お年玉値引き」の札（branch: `feature/coupon-otoshidama`・ゆうさん 12/25 OK）
- ゆうさん「1/1にスイッチいれたいな。お年玉　て感じで」。スイッチは off のまま（off・期間の外では、main と 1 画素も変わらない）
- `assets/market-campaign.json`: 始まり 1/4 → 1/1（段・スロットとも）。段の終わりは 4 週間（28 日）の 1/28（木）23:59（ゆうさん 12/25 OK）
- `components-amazon.jsx` ver3.14・`index.html` ver3.16・`xtp3/index.html` ver3.10・`slot/index.html` ver1.1: 「お年玉値引き」「お年玉」の札 5 か所とポチ袋 1 つ。今ある額・条件・期限の文は変えていない。段の期間が終わると自動で消える
- テスト: coupon の画面 5 部品・slot の画面 8 部品・node 84・off の画素の比べ（360／390／1280）すべて OK

## 2026-12-24 セットの説明・値引きの対象の 1 行と、本物の紹介動画（branch: `feature/market-coupon`・main に入れていない）
- `xtp3/index.html`: セットのカードに「バズ追撃パックが何か」の 1 行（`.set-what`）、フルの値引きの下の 1 行に「マーケットの購入ボタンから・アプリの中からは対象外」（文は Fable）
- `assets/video/slot-intro.mp4`・`.jpg`: 仮の動画 → 本物（30.0 秒・1280x720・2,899,112 B。元は 20_XTP3 の `Promo2026-Slot30`）

## 2026-12-24 トップと販売ページにクーポン・期間の値引き・セットの表示（branch: `feature/market-coupon`・main に入れていない・ゆうさんの before/after の OK 待ち）
- 計画の B3。スイッチは off のまま（off・期間の外・設定が読めないときは、main と 1 画素も変わらない）
- `assets/js/coupon.js` ver1.1: 表示の出し入れ（`data-mc-show`・`data-mc`・(i)）・段の期間・額の表（`LIST`・`TIERS`・`SLOT_OFF`）・遅れて届いても画面をずらさない・GA4 `promo_link_click`
- `xtp3/index.html` ver3.9: フルのカード（値引き・クーポンコードの道）・ベースのボタンの下・セットのカード・最後の CTA・`#plans`
- `spike/index.html` ver1.4: 主の購入ボタンの下の 1 行
- `components-amazon.jsx` ver3.13・`index.html` ver3.15: 下の帯の「クーポンスロット」・段の 1 行。「/#products」などへ直に来たときに、その場所まで動く（スイッチに関係なく効く）
- `tests/coupon/browser_check.py`・`same_check.py`（新）・`tests/slot/browser_check.py` ver1.1・`tests/slot/dev_server.js` ver1.4（on の期限はファイルの日付・demo）
- くわしくは `.docs/slot-design.md` の 7

## 2026-12-24 クーポンスロットのページ `/slot/` と coupon.js（branch: `feature/market-coupon`・main に入れていない・ゆうさんの見本 OK 待ち）
- 計画の B2。スイッチは off のまま・既存のページは変えていない（入口と販売ページの表示は B3）
- `slot/index.html`（新・ver1.0）: 試作のスロットの面を 1 ページに。noindex・共通の帯とフッター。動画 → 回す → 札／お持ち／使ったあと／期限切れ／お休み中／つながらない／動画が読めない
- `assets/js/coupon.js`（新・ver1.0）: スイッチを読む・コードを覚える・購入ボタンに `slot=` を足す
- `assets/video/slot-intro.mp4`・`.jpg`（新）: 仮の 30 秒（「仮の動画」）。本物は同じ名前で差し替える
- `tests/slot/browser_check.py`（新・ver1.0・部品 8 つ）・`tests/slot/dev_server.js` ver1.3（動画の途中から返す）
- くわしくは `.docs/slot-design.md` の 7

## 2026-12-24 クーポンスロット B（キャンペーン market）の API（branch: `feature/market-coupon`・まだ main に入れていない）
- 計画: 10_ClaudeCompany `.docs/market-coupon-plan.md` の B1。ページはまだ無い・スイッチは off・本番の Stripe と Upstash には触っていない
- `assets/market-campaign.json`（新）: 入・切と期間（一番上の `on` は false）。`slot/config/market.json`（新）: かならず ¥2,000・1 日 1 回・IP 5 回・3 日後 23:59:59・¥10,000 以上
- `api/slot.js` ver1.1: `campaign` で選ぶ（許可リスト・書かなければ年末のまま）。`api/_lib/slot.js` ver1.2: `makeSureService`（start → spin・holding・使ったかの確かめ）・`SURE_LUA`・スイッチの読み取り。コードを作って保存する所は `issueCode` に分けて年末と共用（年末の返りの形は同じ）
- `vercel.json`: `api/slot.js` の `includeFiles` を `{slot/config/**,assets/market-campaign.json}` に（`@vercel/build-utils` の glob で 3 ファイルが当たるのを確かめた）
- `scripts/slot/stripe-setup.js` ver1.1: `--campaign market`・`--e2e-code`（テストモードだけ）。実際の Stripe には走らせていない（偽の Stripe のテストだけ）
- テスト: `slot.test.js` 45 → 71・`lua_check.py` 34 → 48・ほかの node テスト 50 はそのまま。`dev_server.js` ver1.2（on／off／out・/__dev/use・/__dev/skip）
- くわしくは `.docs/slot-design.md` の 7

## 2026-12-23 戻る帯の件数をトップとそろえた・7 つ追加を本番へ（7 つ追加の merge は e3bfd73・帯は 2b5e283）
- `feature/top-add-7-tools` を main に入れて本番へ（ゆうさん OK。Spike のサムネは今の絵のまま）。本番で browser_check 5 分割・links_check すべて OK
- LP・手順書・投票ページの戻る帯（21 ファイル）の「SNS Tools · 9 items」→「Tools · 12 items」（トップのヘッダーと同じ字）。販売中の数が変わったら、この帯も一緒に直す

## 2026-12-22 XTP3 LP: プラン比較の「ランダム投稿」の行を事実に合わせて訂正（branch: `fix/xtp3-compare-random-post`）
- `xtp3/index.html` ver3.7: プラン比較のランダム投稿の行: 買い切り＋アドオンの列を「○」→「AI 生成パックで ○」（ランダム投稿は AI 生成パックの機能のため）。無料の「—」とフル買切りの「○」・ほかの文は変えていない

## 2026-12-20 XTP3 LP: 「AI 連携パック」のクーポンの期限を 2026年12月31日に訂正（branch: `fix/xtp3-ailink-coupon-date-1231`）
- `xtp3/index.html` ver3.6: `.ailink-coupon` の `<span class="nw">（2027年1月31日まで）</span>` → `（2026年12月31日まで）`。ゆうさんの意図（今年の 12/31）と違っていたため（ゆうさん OK「全部 12/31 にそろえる」）。ほかの文は変えていない。ver3.3 の履歴の「2027年1月31日まで」は当時の記録なのでそのまま

## 2026-12-20 XTP3 LP: 「AI 連携パック（¥5,000）」のブロックを本番へ（merge a23f6ad・Vercel status success・18:02 JST）
- `feature/xtp3-ai-link-block`（94a4453・182d392・149760a）を main に --no-ff で入れて push。下の 3 件（ver3.3〜3.5・ailink.js ver1.1）がこの時点で本番に出た。マージ前に `node --test tests/slot/slot.test.js tests/vote/vote.test.js` 81 件通過
- 本番の確かめ（https://market.youpapatools.com/xtp3/#ai-link）: 本番の HTML は repo の xtp3/index.html と一致・ailink.js?v=20261220b が 200。¥5,000・クーポンの 1 行（2027年1月31日まで・コードの文字は無し）・フル買切りのカード「全5アドオン同梱」・よくある質問の 1 文あり。「Meta 公認」「公式連携」は 0 件
- 購入ボタン `/api/buy/xtp3_addon_ai_link` は `?test=1` 付きで 303 → checkout.stripe.com（cs_test）。`?test=1` なしの本番の URL は開いていない
- Playwright（headless・1280／390／360px）: 横スクロールなし・コンソールのエラー 0・4xx/5xx 0。動く見本は画面に入って 1 回だけ（離れて戻っても動き直さない）→ 5 件＋「5 件」の札・「もう一度見る」で繰り返す。トップ（/）と /xtp3/ の先頭は 200・横はみ出し 0・トップの HTML は前と同じ
- 気づいたこと（直していない）: 読み込みと同時に #ai-link へ飛ぶと、390／360px では着地が 88px（scroll-padding-top）より 121／72px 上になる（smooth スクロール中に上の画像などで高さが伸びるため。ブロックの見出しは見えている）。読み込み後にアンカーを押し直すと 88px にぴったり着く

## 2026-12-20 XTP3 LP: 「AI 連携パック」のブロックの仕上げ 2 つ（branch: `feature/xtp3-ai-link-block`・main には未反映・未配備）
- `xtp3/index.html` ver3.5: 文字は変えていない。リードの文を句の固まり（`.ib` 4 つ）で折る（360px で「…入り／ます。」と落ちていた）。400px 以下で流れの 3 つを 1 行に収める（`@media (max-width:400px)` で `.ailink-flow` の間隔 4px・文字 12px・余白 4px 6px。360px で「ストックへ」だけ 2 行目に回っていた）
- 確かめ（Playwright）: 14 幅（1440〜320）で横スクロールなし・1〜2 字の行 0・はみ出し 0・textContent は前と同じ・動きを切った端末は入り終わった状態・コンソールのエラー 0。流れは 430／414／400／390／375／360px で 1 行（320px は 2 行のまま）

## 2026-12-20 XTP3 LP: 「AI 連携パック」のブロックの 1〜2 字だけ落ちる行を直した（branch: `feature/xtp3-ai-link-block`・main には未反映・未配備）
- `xtp3/index.html` ver3.4: 文字は変えず、折れる所だけを変えた（方針は Fable）。できること 2 行（「（定期・予約・ランダム）」「（間隔・稼働時間帯・」「止める／始める）」）・AI の返事（「5 件を XTP3 に」「送りました。」）・見本の下の注記・`.ailink-fine`・`.ailink-coupon`（「クーポンコードをお持ちの方は、」「決済画面で入れると ¥0 になります」）を既存の `.ib` の固まりに。注記の「頼んでから」と「1 分」の間の空白は固まりの外に残した（textContent を変えないため）
- ストックの見出し: `p.ailink-label.demo-head`（`display:flex;align-items:baseline`）＋文は `span.demo-head-text` の中で「XTP3 の」「定期投稿ストック」の固まり、件数の札 `.demo-count` に `white-space:nowrap;flex-shrink:0`。札だけが次の行に落ちない。1280／390／360px では札の位置・見出しの高さが前と同じ（差はアンチエイリアスだけ）
- 打たれる頼む文: CSS `[data-demo-ask]{word-break:keep-all;overflow-wrap:anywhere}`。`xtp3/assets/js/ailink.js` ver1.1（`?v=20261220b`）: `ASK` の「5」と「件」の間を NBSP に。折れるのは「メイン垢の定期投稿に、」「朝向けの文面を」「5 件入れて」の切れ目だけ
- 確かめ（Playwright・できることを開いて・見本が入り終わった状態）: 1440／1280／1180／1100／1024／900／870／820／768／430／414／390／360／320px で横スクロールなし・1〜2 字の行 0・はみ出し 0。打っている途中も 360／320px で吹き出しからはみ出さない。`#ai-link` の textContent は NBSP 1 つ以外は前と同じ。動きを切った端末では入り終わった状態のまま動かない・コンソールのエラー 0

## 2026-12-20 XTP3 LP: 別売りの「AI 連携パック」のブロック（branch: `feature/xtp3-ai-link-block`・main には未反映・未配備）
- `xtp3/index.html` ver3.3: アドオンの節のいちばん下（`addon-cta-list` の下・線で区切る）に `div.ailink#ai-link`（案 B＝カード＋動く見本・ゆうさん決定）。文と見た目は Fable の見本（ClaudeCompany `outputs/20_xtp3/2026-12-20_ai_link_addon_launch/market_block.md`・`market_block_mock.html`）をそのまま写し、見本だけの物（`only-after`・`only-a`・`only-b`・`is-new`・案 A の中身と CSS・`data-mock-buy`・帯・トースト）は外した。購入ボタンは `/api/buy/xtp3_addon_ai_link`、クーポンの受け取り方・使い方の動画（Gg6d0okDNMs）へのリンク
- CSS はページ内の `<style>`（style.css は触っていない）。見本の土台との差 2 つをこのブロックの中だけで埋めた: `ol` の初期化（style.css は `ul` だけ）・`button.btn` の `font-family:inherit`（無いと Arial）。埋めたあとの見本との差は 0（73 要素 × 31 項目の計算済みスタイル・1280／390px）
- `xtp3/assets/js/ailink.js` ver1.0（新規・`?v=20261220`・defer）: 動く見本（画面に入ったら 1 回だけ・「もう一度見る」・`prefers-reduced-motion: reduce` では入り終わった状態）
- フル買切りのカード「全機能＋全5アドオン同梱」→「全5アドオン同梱」。よくある質問「アドオンパックは後から追加購入できますか？」の答えの最後に「AI 連携パック（¥5,000）は別売りで、フル買切りには含まれません。」
- 確かめ: 1280／390／360px で横スクロールなし・コンソールのエラー 0・動きは 1 回だけで 5 件＋「5 件」の札で終わる・「もう一度見る」で繰り返す・動きを切った端末では動かない。1〜2 字だけ落ちる行は 1280px に 1 つ（「できること」の 1 行目の「ム）」・見本と同じ＝見本側の課題として Fable に戻す）

## 2026-12-19 メルカリ再出品: ストアの版が 0.1.2 の間の案内を消した（branch: `fix/relist-remove-012-note`）
- ストアが 0.2.0「メルカリ再出品」に替わった（12/19 確認・消すのはゆうさん決定）ので、12/16 に入れた案内を消した。ほかの文は変えていない
- `relist/index.html` ver1.2: 「買ってから使うまで」の下の `<p class="ver-note on-sale">` と前後の印のコメント（▼／▲）・使わなくなった CSS `.ver-note` を消した。`.on-sale` の出し分けの CSS はほかの要素で使うのでそのまま
- `relist/manual/index.html` ver1.2: 頭の `<p class="card">`（0.1.2 の間の案内）と前後の印のコメントを消した
- 12/16 の「3 か所とも消す」のうち、購入完了ページ（13）はこのリポの外なので、この回では触っていない

## 2026-12-18 TTP2 手順書: 一括取り込みの操作動画を撮り直した（branch: `fix/ttp2-bulk-import-video`）
- `ttp2/video/bulk-import.mp4`（2,477,489 → 3,006,463 B・約 31 → 約 36 秒・1280x800・無音）と止め絵 `bulk-import.jpg`（79,554 → 85,989 B・1280x800）を差し替え。L 列のトピックまで入った行を貼り、入力形式の表の「L列 トピック」と行のトピックの札（朝活・読書）が写る。元は ClaudeCompany `outputs/91_videos/2026-12-18_ttp2-manual-bulk-import/deliverables/`（レビュー済み）
- `scripts/ttp2_manual/pages/bulk-import.json` ver1.5: 動画の alt だけ新しい流れに合わせた（本文・静止画は前のまま）。HTML の差分は `ttp2/bulk-import/index.html` の `<video>` の aria-label 1 か所だけ
- テスト `.docs/tests/ttp2_manual`: 64 件通過（`--release`・画面の検査つき）

## 2026-12-18 XTP3 の古い値段のキービジュアル 2 種を作り直した（branch: `fix/keyvisual-price-2026-12`）
- `xtp3/assets/images/addons_keyvisual.png／.webp`（1536×1024・どのページからも参照されていない）: アドオンの値段を ¥6,000／¥6,000／¥7,000／¥6,000／¥8,000 に（gpt-image-2.6-sunburst の編集で文字だけ。PNG 1,355,484 → 1,345,934 B・webp 82,788 → 85,484 B）
- `xtp3/assets/images/pricing_keyvisual.png／.webp`（1536×1024・同じく参照なし）: 真ん中 ¥2,980〜 → ¥10,000〜・「アドオン1つ同梱」→「アドオン1つプレゼント」、右 ¥19,800 → ¥30,000・「単品計¥23,000相当」→「個別にそろえると¥35,000〜」・「¥3,200お得」→「¥5,000〜¥7,000お得」（PNG 1,426,802 → 1,395,040 B・webp 91,312 → 95,044 B）
- 27_xtp3-lp・14_youpapa-school の同じ名前の絵と同じバイト。作った道具は ClaudeCompany の `scripts/blog_assets/gen_xtp3_keyvisual_price_up_gpt.py`。ページの見た目は変わらない

## 2026-12-18 TTP2 手順書: 「トピックを付ける」の絵（branch: `feature/ttp2-topic-manual`・2026-12-18 に main へ入れて公開）
- 文章は `e874ec5`（`scripts/ttp2_manual/pages/topic.json` ver1.0 ほか）。この回は絵とテストだけ（文章は変えていない）
- `ttp2/shots/` に新しい絵 3 枚: `topic-add.png`（作成の画面・①「トピック」の欄＝朝活 ②Threads での見え方「demo_account › 朝活」）／`topic-edit.png`（「投稿を編集」・①「トピック」の欄 ②「変更を保存」）／`topic-scheduled.png`（予約一覧・①札「朝活」②「トピックを追加」）
- トピックの欄が増えて古くなった絵 10 枚を撮り直し（印の番号・alt は前のまま）: `queue-add-dialog`・`random-add-dialog`・`scheduled-new`・`scheduled-row`・`scheduled-list`（行に「トピックを追加」）・`bulk-import-tab`（入力形式の表に L 列）・`ai-button`・`ai-improve`・`ai-drafts`・`ai-buzz`（ダイアログの本文の下にトピックの欄）。`bulk-import-preview`・`tree-add` ほかは欄が写らないので前のまま
- 撮り方: TTP2 `feature/topic-tag`（`236face`）の手元の本番ビルド（環境変数はダミーだけ・DB は存在しない 127.0.0.1:1）に撮影専用の仮のページ `/zz-topic-tag-preview`（commit していない・撮り終わって消した）を足し、本物の部品を偽のデータ（`@demo_account`・紫の「D」・「【デモ】」の文）で出した。`/api/*` はブラウザの中で偽の返事・書き込みは全部止めた（止めた通信 0・コンソールのエラー 0）。見た目は 12/05 の道具（DPR 2・ライト・赤枠 3px #F2416B・番号の丸・横は CSS 820px まで・行の途中で切らない）にそろえた。時刻は 2026-12-05 10:00 に止めた（前の絵と同じ日付）
- テスト `.docs/tests/ttp2_manual/test_build.py`: 左メニューの並びに `/ttp2/topic/`、一括取り込みの列の図に「L 列」、トピックのページの絵 3 枚と「次へ」（アカウント・プロキシ）を足した。64 件通過（`--release`・画面の検査つき）

## 2026-12-16 XTP3 の新アドオン投票: 締切を 12/31 に（branch: `feature/vote-xtp3-deadline`）
- `vote/config/xtp3.json`・`xtp3paid.json`: 締切 2026-12-20 → 2026-12-31 23:59:59 JST（告知が 12/21 になったため・票は 0）。XTP6 は 12/20 のまま

## 2026-12-16 メルカリ再出品の販売ページを公開（branch: `feature/relist-lp`）
- `relist/index.html` ver1.1: 色は柿色・販売中（ゆうさん決定）・見本だけの帯を消した。手引き `relist/manual/`・プライバシーポリシー改定も一緒に公開
- ストアの版が 0.1.2（キーの欄なし・回数の制限なし・名前「再出品」）の間の案内を、販売ページ（`.ver-note`）・手引きの頭・購入完了ページ（13）に入れた。**0.2.0 がストアに出たら 3 か所とも消す**

## 2026-12-14 プライバシーポリシー: XTP3 の AI 連携（β）の節（branch: `feature/privacy-xtp3-ai-link`）
- `privacy/index.html` ver1.2: 「ご購入・お問い合わせについて」の前に h2「XToolsPro3 の AI 連携（β）でお預かりする情報」を足した（3 行）。文面は XTP3 に届けて結果が出るまで中継（Google Firebase）に置き、結果が出たら消す・受け取られなかった文面も期限の 1〜2 日後に自動で消える／垢の表示名・@名・件数は最新の状態だけ（つながるたびに置き換え）・消したいときはお問い合わせ／X のパスワード・Cookie は送らない・AI 用の鍵は XTP3 から取り消せる。事実は 13_xtools-docs-auth `functions-muse/README.md` ver1.4（TTL＝期限＋1 日）で確かめた。改定日 2026-11-14 → 2026-12-14

## 2026-12-14 XTP3 LP: よくあるつまずきを「よくある質問」へ移した（branch: `feature/xtp3-trouble-to-faq`）
- `xtp3/index.html` ver3.1: 「導入サポート」の節の `#trouble`（5 つの表）を外し、「よくある質問」の 8 つの下に小見出し `h3.faq-sub#trouble`「使い始めの、よくあるつまずき」＋開け閉めする `details.qa` 5 つにした。答える人と手順書へのリンク（`.trouble-who`）はその下・文は同じ。使わなくなった `.trouble` の箱の CSS を外した。ゆうさん「よくある躓きはQAの方でいいんじゃない？」

## 2026-12-14 XTP3 LP: 最初にやる 3 つ・よくあるつまずきと答える人（branch: `feature/xtp3-first3-trouble`）
- `xtp3/index.html` ver3.0: 「主要機能」と「実績ハイライト」の間に新しい節 `#first`「最初にやるのは、この3つだけ。」（① exe を専用のフォルダに置いて起動 ② X アカウントを 1 つ登録 ③ 投稿を 1 件予約して出るか見る・下に「ランダム投稿・AI の投稿づくり・自動フォロー・複数アカウントとプロキシは、慣れてから」）。ゆうさんが案 A／B から B を選んだ
- 「導入サポート」の節の「ご用意いただくもの」の下に `#trouble`「よくあるつまずきと、解き方」5 つ（exe が起動しない／データが消えた／X のログインが通らない／Chrome を起動できなかった／鍵マークが付いたまま）。Obsidian の FAQ 32 件で件数の多い話題から・解き方は手順書のトラブルシューティングと同じ言い方。答える人は「ツールを作った Youパパ本人」・手順書 `#troubleshooting` へのリンク
- CSS はページ内の `<style>` に `.first`・`.first-list`・`.trouble` などを足した（style.css は触っていない）。導入特典の時間・値段の文は変えていない
- 確かめ: 1280px・390px で横スクロールなし・1〜2 字だけ落ちる行なし（Range で行を数えた）・ページのエラー 0

## 2026-12-13 XTP3 LP: ツールのカードも導入サポートと同じ枠線（branch: `fix/xtp3-pair-border`）
- `xtp3/index.html` ver2.9: `.pair-card` の枠を 1px の薄い線 → 2px の濃い緑（`var(--deep)`）。`.pair-card.sup` の枠の指定は同じになったので消した（札の色は今のまま＝ツールは黒・サポートは緑）

## 2026-12-13 機能投票 XTP6 を開いた（branch: `feature/vote-xtp6`）
- `vote/config/xtp6.json`（新規）: 「XTP6 に欲しい機能」11 件（x01〜x11・連番 1〜11）・3 票・締切 2026-12-20 23:59:59 JST・絵は `/vote/img/xtp6/<id>.webp`
- `vote/xtp6/index.html` ver1.0（新規）: `vote/ttp2/index.html` の写し。data-product・設定の先読み・題・説明・OGP（og:image は既にある `/thumbs/xtp6.webp`）だけ直した。noindex
- `scripts/vote_screens/xtp6/base.css`＋`x01.html`〜`x11.html`（新規）: XTP6 の見た目（iOS 風・ui.css の --ui-* の値・あたたかい 1 色・iOS のスイッチ）の実画面モック → `vote/img/xtp6/x01〜x11.webp`（1280x720・19〜37KB）
- `scripts/vote_screens/render.py` ver1.3: `--product`（既定 ttp2・元は ttp2 だけ直下、ほかは `vote_screens/<製品>/`・出力は `vote/img/<製品>/`）。Playwright の Chromium が無いときは入っている Chrome（channel=chrome）で描く。ttp2 の絵は描き直していない
- `tests/vote/vote.test.js`: xtp6 の設定・xtp6 の絵のテストを 2 本足した（ttp2 のテストは変えていない・35 件）
- `tests/vote/live_check.py` ver2.1: `--once <製品>`（`--ttp2-once` と同じ動きを製品の名前で・中身は共通の `once()`）
- `.docs/vote-design.md` ver2.3

## 2026-12-12 クーポンスロットのページ ver1.4: 残りの表記を「1位 残り3本」だけに（branch: `feature/slot-left-label`）
- `xtp3/slot/index.html` ver1.4: 回すボタンの下の 1 行と賞の一覧の 1 位は「残り3本」の固定（`SHOW_LEFT`・当たっても減らさない）。本当の在庫（API の `stock`・1 位は 10 本まで）が 0 になったときだけ「なくなりました」／「残り0本」に替える。2 位の残りの数字は出さない（賞の一覧は「本数限定」）。サーバー・設定・在庫の数は変えていない（ゆうさん 2026-12-12 指示）

## 2026-12-12 クーポンスロット ver1.1: 12/14 まで延長・1 位 1/3・通算 6 回目は 1 位（branch: `feature/slot-extend-1214`・main には未反映・未配備）
- `slot/config/nenmatsu.json`: `end` → 2026-12-14T23:59:59+09:00／1 位 `prob` 0.3333・`stock` 10／2 位 `stock` 9（延長前の残りを引き継ぐ）／3 位はそのまま／`stockEpoch: 2`・`guarantee: {spin: 6, rank: 1}` を追加
- `api/_lib/slot.js` ver1.1: `normalizeConfig` が `stockEpoch`（既定 1・正の整数）と `guarantee`（無ければ無効・spin は正の整数・rank は実在する等。おかしければ設定ごと null）を読む。在庫の鍵は epoch 2 以上で `slot:<c>:stock:<epoch>`（古い `slot:nenmatsu:stock` の 1 位 2 本は読まない・消さない）。通算の鍵 `slot:<c>:total:<player>`（終わり＋7 日）。`SPIN_LUA`: 通算を INCR（busy／limit／ip_limit では数えない）・通算 6 以上なら 1 位より下の等を 1 位にしてから在庫切れの落とし方に通す・best の `expiresAt` が今以下なら持っていない扱い。`REFUND_LUA`: 通算も 1 戻す。`spin()`: 前のコードが期限切れなら `replaced: null`・Stripe の無効化を呼ばない。API の返りの形は変えない
- `xtp3/slot/index.html` ver1.3: 日付の 3 か所だけ 12/10（木）→ 12/14（月）（「6 回目で確定」は書かない）
- テスト: `tests/slot/slot.test.js` ver1.1（45 件・ROLL の代表値を設定の bp から作る・在庫 3 前提のテストは `withStock(3, 10)` に）・`tests/slot/fakes.js` ver1.1（Lua の JS 版を追従）・`tests/slot/lua_check.py` ver1.1（本物の Lua・34 項目）。設計は `.docs/slot-design.md` ver1.1

## 2026-12-07 クーポンスロット ver1.0: サーバー側（branch: `feature/xtp3-slot`・main には未反映・未配備）
- `api/slot.js`・`api/_lib/slot.js` ver1.0（新規）: `/api/slot`（GET 状態／POST spin）。抽選はサーバー（crypto.randomInt）・1 人 1 日 3 回・IP 9 回・在庫（1 位 3／2 位 10／3 位 無制限・切れたら下の等）・いちばん良い 1 つだけ持つ（良い等で新しいコード＋古いコードを無効に・同じ／下は kept）。回数と在庫は Lua（SPIN_LUA／REFUND_LUA）で 1 度に。Stripe は fetch だけ（API の版を固定）で 1 回限り・72 時間のプロモーションコード。失敗は回数と在庫を戻して try_again
- `slot/config/nenmatsu.json`（新規・正本）: 期間 12/07〜12/10・回数・在庫・確率・クーポン ID。`vercel.json` で関数に同梱し、`/slot/config/*` は redirect で配らない
- `scripts/slot/stripe-setup.js` ver1.0（新規）: クーポン slot_nenmatsu_1〜3（フル買切り限定・once）を冪等に作る。商品は Price の lookup_key `xtp3_full` で探す。本番キーは `--live` が要る。まだ流していない（テストモードのキーが手元に無い）
- テスト `tests/slot/slot.test.js` 34 件・`lua_check.py`（本物の Lua）18 項目・`dev_server.js`（偽の Redis と Stripe）。設計は `.docs/slot-design.md`

## 2026-12-07 機能投票: 機能の絵の見本（branch: `feature/vote-images`・main には未反映・未配備）
- `vote/mock-img/index.html` ver1.0（新規・見本だけ・本番の vote.js／vote.css／ttp2 は無変更）: #1 投稿の分析・#3 投稿の自動削除に絵を入れ、下の帯（または `?m=sunburst|flare&l=a|b`）で絵のモデル（gpt-image-2.6-sunburst／flare）× 置き方（A カードの上に全幅 16:9・角丸／B 名前の左に 88px 角）を切り替え。票数は仮（`/api/vote` を見本の中で差し替え・本物の API に送らない）
- `vote/mock-img/img/` 8 枚（WebP・640x360 が 8〜13KB、176 角が 2〜4KB）。`loading="lazy"`・width／height あり。176 角は真四角に切ると目・ハート・時計が切れるので 4:3 に詰めて正方形に収めた
- 絵の生成は ClaudeCompany `scripts/blog_assets/gen_ttp2_vote_feature_imgs.py`（4 枚・$0.14）。元の PNG とスクショは ClaudeCompany `outputs/99_ops/2026-12-07_ttp2-vote/img_samples/`

## 2026-12-07 機能投票 ver2.0: GAS → Vercel Functions＋Upstash Redis・連番（branch: `feature/vote-vercel`）
- 理由: 一覧が GAS（1 回 2.3〜3.2 秒・302 転送＋シート読み込み）を待っていた。ゆうさん「GAS なしで作り直し・機能の頭に連番」
- `api/vote.js`・`api/_lib/vote.js` ver2.0（新規）: 同じオリジンの `/api/vote`（GET 状態／POST vote・idea・エラー名は前と同じ・`Cache-Control: no-store`）。Upstash の REST に fetch だけ（依存なし）。3 票の上限と案の 1 日 5 件は Lua（EVAL）で判定と書き込みを 1 度に。鍵は `vote:<製品>:…`
- `vote/config/ttp2.json`（新規・正本）: 10 件に連番 1〜10（ID は前のまま f01〜f15 の 10 件）・締切 2026-12-13 23:59:59 JST・3 票。確かめ用 `test.json`・`test-closed.json`
- `vercel.json`（新規）: 関数を hnd1・`vote/config/**` を同梱。`.vercelignore` に `tests/`
- `vote/vote.js` ver2.0: GAS の呼び出しを全部やめた。設定を読んですぐ番号つきの一覧を出し、数は届くまで仮の印。受付中は番号の順・締切後は票の多い順（「N位」＋番号）
- `vote/vote.css` ver2.0: `.v-no`（連番）・`.v-place`（順位）・`.v-count-wait`、Google Fonts をやめて端末の文字に
- `vote/ttp2/index.html` ver2.0: Web フォントの読み込みをやめ、設定を preload。`?v=20261207c`
- テスト `tests/vote/vote.test.js` 32 件（FakeRedis・同時押し含む）・`lua_check.py`（本物の Lua を lupa で）10 項目・`live_check.py`・`browser_check.py`・`dev_server.js`
- `scripts/vote_ideas.py`（新規）: 追加の案を Redis から読む（env ファイルはリポジトリの外）
- `gas/vote/README.md`・`.docs/vote-design.md` ver2.0: GAS は引退（デプロイとシートは消していない）
- `tests/vote/browser_check.py` ver2.1: 「一覧が数より先」の判定を「数より後にならない」に（本物の API は設定の JSON より先に返ることがあり同じ描画になる）。`--delay-api MS` を足した
- 本番へ（merge 81180de・Vercel status success）。確かめの結果は `.docs/vote-design.md` ver2.1 の「確かめた結果」

## 2026-12-07 TTP2 手順書: 「今月の投稿数」の絵を撮り直し
- `ttp2/shots/usage-free.png` を差し替え（TTP2 main `210fe34` で設定の一言の「す。」だけ次の行に落ちるのを直したあとの画面）。無料版のテスト用ユーザー・GET だけ（書き込みの通過 0・遮断 0）・撮影後の状態は停止のまま。テスト 64 件通過

## 2026-12-07 TTP2 手順書: プラン・お支払いに無料版の画面の絵 2 枚（branch: `docs/ttp2-free-shots`）
- `ttp2/shots/billing-free.png`（「契約・お支払い」の「現在のプラン 無料版」と①「有料プランにする」）・`usage-free.png`（「設定」の「ユーザー情報」の①「今月の投稿数 0 / 500 件」）を足した。無料版のテスト用ユーザーで本番を撮影・GET だけ（書き込みの通過 0・遮断 0）・表示は架空の名前とメールに差し替え（残り 0）・撮る前と後で DB の状態は同じ
- `scripts/ttp2_manual/pages/billing.json` ver1.2: 有料版にする＝紹介ページの流れ図はそのまま、アプリの「有料プランにする」のステップ（billing-free）を足した／今月の投稿数＝流れ図を絵（usage-free）に。5 ステップ・絵 3 枚・図 3 つ
- テスト `POST_PAGES` の billing の絵を 3 枚に。64 件通過

## 2026-12-07 機能投票のページ（段 2/3・見本・branch: `feature/vote`・main には未反映・未配備）
- `vote/vote.css`・`vote/vote.js` ver1.0（新規・製品に依らない共通部品）: 見出し・締切（日本時間・あと N日 N時間）・残りの票（上に残る・3 つの丸）・候補の行（票の多い順に読み込み時だけ並べる・押しても動かない・「欲しい／選択中」・3 票で他を押せなくして「どれかを外すと選び直せます」）・ⓘ「作る順番について」・追加の案（200 字・文字数・「受け取りました！」・公開されない旨）・締切後（順位と票数のみ）・読み込み中・読み込めない→もう一度・失敗のお知らせ。押した時点で数を変え、返事で合わせる（順番に送る・失敗は戻す）。投票者 ID は localStorage `vote_voter_id`
- `vote/ttp2/index.html` ver1.0（新規・product ttp2・noindex）
- `vote/mock/index.html` ver1.0（新規・見本・product test／?product=test-closed）: 上の帯で色の案 3 つ（グレー／テラコッタ／藍）と画面（受付中／締切後）を切り替え

## 2026-12-06 機能投票の GAS バックエンド（段 1/3・branch: `feature/vote`・main には未反映）
- `gas/vote/` ver1.0（新規）: `Code.js`（doGet state／doPost vote・idea・ensureSheets_ で 4 タブと SEED・スクリプトロック）・`logic.js`（UUID v4・締切・表示と並び・上限・冪等・追加の案 1〜200 字／1 日 5 件・数式エスケープ）・`appsscript.json`（Asia/Tokyo・V8・匿名アクセス／自分で実行）・`.claspignore`（テストと README は送らない）・README
- スプレッドシート「機能投票」にバインドしたスクリプトを clasp で作成・push・デプロイ（ID は `gas/vote/README.md`）
- テスト `gas/vote/tests/vote.test.js`（node:vm＋インメモリのスタブ）31 件通過。本番確認用 `live_check.py`・`browser_check.py`
- `.vercelignore` に `gas/` を追加
- 本番の確かめは持ち主の初回承認（OAuth）待ち。承認前の /exec は 403

## 2026-12-06 TTP2 手順書: 期限切れ・要更新もカードの「再連携」で（branch: `docs/ttp2-reconnect`）
- アプリ（TTP2 main `3d7ac3b`）で要更新・期限切れのカードに「再連携」が出て、無料版で 1 つつないでいてもつなぎ直せるようになったのに合わせた → main `3e3082a`
- `scripts/ttp2_manual/pages/accounts.json` ver1.2: 分かれ道の図を「どちらもカードの「再連携」」に／期限切れのステップから「お問い合わせへ」を外し、無料版でも直せる・別のアカウントだと上限で止まる、に／流れ図を「カードの「再連携」」に／「残るもの」の別アカウントの行に無料版の注
- テスト `test_accounts_branches_reconnect_and_warns_on_disconnect` に「reconnect の節にお問い合わせが無い・図の 2 つとも「再連携」・無料版で 1 つ」を足した。64 件通過
- 確かめ: 本番 `/ttp2/accounts/` 200・新しい文が出ている・「期限が切れたら…お問い合わせ」0 件
## 2026-12-02 XTP3 のアドオンを一律 +2,000 円（branch: `feature/addon-price-plus-2000`・main へは配る日まで出さない）
- ゆうさん決定: AI生成パック・エンゲージメントパック・コミュニティパック 6,000 円／マルチアカウントパック 7,000 円／Amazon在庫復活パック 8,000 円（旧 4,000・4,000・4,000・5,000・6,000 円）。ベース 10,000 円・フル買切り 30,000 円は変更なし。手順の正本: `10_ClaudeCompany/.docs/xtp3-addon-price-up.md` の A4
- `xtp3/index.html` ver2.8: アドオンのカードの alt 5 つ・購入リンクの文字 5 つを新しい値段に。フル買切りのカードの項目の先頭に「個別にそろえるより ¥5,000〜¥7,000 お得」（`plan-feats` の li の中を `<b>`・`<br>` で 2 行に固定。新しいクラスと色は足していない）
- 画像: `xtp3/assets/images/items/addons_01_ai`〜`addons_05_amazon` の png（1024×1024・A3a で値段の数字だけ書き換えた物）を上書きし、webp を作り直し（Pillow・RGB・1024×1024・quality 85・method 4＝今の webp の大きさと容量から合わせた）。`xtp3/amazon/assets/images/addons_05_amazon.webp` は items の 05 と同じ物だったので同じ webp で上書き
- 確かめ: 手元のサーバーで 1280・390 幅の before/after（`10_ClaudeCompany/outputs/20_xtp3/20261202_addon_price_up/a4/`）・横スクロールなし・フルのカードの 1 行は 2 行で 1 文字だけ落ちる所なし
- 2026-12-18: origin/main（cf6b206）の上に rebase（衝突なし・main は 12/15 以降 `xtp3/` に触れていない）。`xtp3/index.html` の中の Version History では ver3.2（main の最新は ver3.1）。確かめ: アドオンの旧値段の残り 0（履歴のコメントを除く）・購入リンク 5 本は `/api/buy/xtp3_addon_<名前>`・画像 6 枚が参照どおりにある・1280／390 幅で横スクロールなし・フルのカードの 1 行は 2 行・node のテスト（vote 36・slot 45・gas/vote 1）と TTP2 手順書の pytest（46 通過・1 スキップ）が通過

## 2026-11-29 XTP3 の英語ページの紹介動画を作り直した版に差し替え（branch: `fix/en-xtp3-video-v4`）
- `en/xtp3/index.html` ver1.5: 埋め込みを `RY8p1YD9Prg`（5 場面目の文を No subscription にした版）へ。ファイルの中の変更メモの言い回しも直した
- 確かめ: 本番で 200・埋め込みの ID・再生

## 2026-11-29 XTP3 の英語ページから「API 不要」の明言を外す（branch: `fix/en-xtp3-no-api-claim`）
- ゆうさん「API 不要であることは明言しないでね」→ `en/xtp3/index.html` ver1.4: description・og・ヒーローの「No X API bill」→「No subscription」／手順 1 の「no API keys」を削除／危険の説明は残して API の語だけ外す／よくある質問「Do I need X API keys?」を削除
- 確かめ: コメントの外に「API」の語 0 件／`check_page.py`（1440・900・400 幅）

## 2026-11-29 XTP3 の英語ページを検索に載せる（branch: `feature/en-xtp3-index`）
- `en/xtp3/index.html` ver1.3: head の `noindex` の 1 行を外した（ゆうさんの最終確認「ページOK」のあと）。サイトマップと robots.txt はこのリポに無いので、足していない

## 2026-11-29 XTP3 の英語ページに紹介動画を埋め込み（branch: `feature/en-xtp3-video`）
- `en/xtp3/index.html` ver1.2: 「What it does」の上に、紹介動画（YouTube 限定公開 `KuvodsmVn68`・44.8 秒・英語の声と BGM）の枠を足した（youtube-nocookie・16:9・最大幅 960px・遅延読み込み）
- 確かめ: page-kit の `check_page.py`（1440・900・400 幅）で外れ 0／本番で 200 と埋め込みの再生
- 動画を上げ直したら、`VIDEO:` の印の下の ID を替える

## 2026-11-29 XTP3 の英語の事前登録ページ `en/xtp3/`（branch: `feature/en-xtp3-page`）
- 見本 `mock-en-xtp3/`（ゆうさん OK 済み）を本番の形にした `en/xtp3/index.html`（ver1.0）を新規。見本は同じ commit で削除
- スタイルは B（walnut）だけ。黄色い切り替えの帯・`data-style`／`data-price` を削除し、値段は「Founding price / from $49」に固定。字は Fraunces・Schibsted Grotesk・Martian Mono だけ
- 名前を「XToolsPro3」（アプリの画面の表記）に、機能名「Buzz follow-up」→「Viral follow-up」（登録後の 3 問の選択肢も）
- アプリの絵を実画面（英語・見本データ。`10_ClaudeCompany/outputs/20_xtp3/20261129_en_screens/`）の WebP に: `en/xtp3/img/`（ヒーロー 800／1600・カード 3 枚 960・og.jpg 1200x630・合計約 264KB）。ヒーローは「Preview · English version in development」の札つき
- 事前登録を Google フォームへ送る（`formResponse` に no-cors の POST・離れるときは sendBeacon）。1 回目＝Email と Source `s1;<流入元>`、2 回目＝3 問の答えと `s2;<流入元>`（1 人 1 回）。流入元は utm_source → 参照元のホスト名 → direct。見えない入力欄が埋まっていたら送らない
- GA4（G-ZKGY7RFRGX・`mkt_notrack` を見る）: `waitlist_signup`（source）・`waitlist_answers`（role・feature・os）。メールアドレスは送らない
- `noindex` のまま（ゆうさんの最終確認のあとで外す・head に印）。ほかのページからはリンクしない。紹介動画の入れ場所は「What it does」の上にコメントの印だけ
- 確かめ: page-kit `check_page.py`（1440・900・400 幅）外れ 0／本番の E2E `.docs/tests/e2e_en_waitlist_live.py`（登録 → 3 問 → フォームの回答 2 行）

## 2026-11-28 XTP3 の海外展開・段 0 の見本（branch: `feature/en-xtp3-waitlist`）
- ゆうさん決定: 海外に売れるかを、英語の紹介ページ＋事前登録で 4 週間だけ確かめる（丸ごとの英語化・Fiverr などへの出品は後）。計画の正本は `~/.claude/plans/xtp3-expressive-tower-of-7cceaff2-1c52-4553-937b-f94d24f4c18e.md`、経緯は `10_ClaudeCompany/.company/secretary/notes/2026-11-28-decisions.md`
- 新規 `mock-en-xtp3/index.html`（ver0.1・noindex・英語）: 見出し → アプリの見本（英語版は開発中の札つき）→ 事実 3 つ → 機能 3 つ → 仕組み → 値段 → 正直な注意書き → 事前登録 → よくある質問。画面の下の黄色い帯で、スタイル 3 案（A 白黒／B 茶＝マーケットと同じ色／C 紺）と値段の見せ方（$49 あり／なし）を切り替える
- 入力欄は何も送らない（登録後の 3 問＝立場・欲しい機能・Windows か Mac か、の動きだけ）。本番ページ `en/xtp3/` と Google フォームへの送信は、見本の OK のあと
- 確かめ: page-kit の `check_page.py`（1440・900・400 幅）で外れ 0／3 スタイル × 2 幅で横スクロール 0／入力欄の動き（まちがったメール → 注意・正しいメール → 3 問 → 3 つ答えて完了の文）

## 2026-11-15 XTP3 の価格から端数をやめる（branch: `feature/round-price`）
- ゆうさん決定: ベースプラン ¥9,800 → ¥10,000・フル買切り ¥29,800 → ¥30,000（アドオンは変更なし）。XTP3 v4.27 の配布と Stripe の価格の切り替え（`12_stripe-webhook` の `stripe-setup.js --reprice`）と同じ日に公開
- `xtp3/index.html`（構造化データの price・ボタン 3 つ・プランのカード・プレゼントの説明・比較表・Q&A）／`xtp-compare/index.html`（料金の行）／`index.html`（構造化データ・一覧）／`components-amazon.jsx`（XTP3 の price・priceNote・比較の表）／`xtp3/amazon/index.html`（構造化データ・価格の注記・Q&A）
- 版履歴のコメント（過去の記録）と `mock-dark/` は触っていない
- 手順の正本: `10_ClaudeCompany/.docs/xtp3-round-price.md`

## 流入元を購入ボタンに付ける（2026-11-14・全ページ・見た目は変更なし）
- きっかけ: 11/13 の XToolsPro3 フル買切り ¥29,800 が「どこ経由か」を、売上通知メールだけでは分からなかった（Functions のログと GA4 を手で突き合わせて、Google → トップ → /xtp3/ → /xtp-compare/ → /xtp3/（11/14 訂正: 比較ページは検索からではなく LP から開いていた） と推定）。
  調べると **/xtp3/ にだけ GA4 のタグが無かった**
- `assets/js/ref.js` ver1.1: 流入元を localStorage `mkt_attr`（90 日）に覚え、`a[href*="/api/buy/"]` に `a_src`（utm_source/medium → 参照元 → direct。再訪問は direct 以外だけ上書き）・`a_lp`（最初に見たページ）・`a_first`（初回訪問日）を付ける。
  読み込み時＋押す直前（pointerdown／touchstart／click ほか＝React で後から描くボタン・長押し対策）。クリックで GA4 に `begin_checkout`（sku・items）。`window.MKT_ATTR` で確認できる
- 受け側: 12_stripe-webhook `billing/attribution.js`（/api/buy → Stripe metadata `attr_*` → マスターの備考・売上通知メール「■流入元」ほか）
- `xtp3/index.html` ver2.7: GA4 タグを追加・インラインの紹介コード処理を ref.js に置き換え
- ref.js を読むページを追加: トップ（ver3.13）・`xtp-compare/`（ver1.2）・`xtp4/`（ver1.9）・`ttp2/`（ver1.19）・`privacy/`（ver1.1）。ツール LP 5 つと `scripts/build_tool_lps.py` は `?v=20261114` に
- `privacy/index.html` ver1.1: 購入時に流入元を決済の記録に付けることを追記
- テスト: `.docs/tests/e2e_ref_attribution.py`（新規・Playwright・手元のファイルでも `--base` で本番でも）20/20

## index.html（トップ）

### ver3.12 (2026-11-03) — Microsoft Clarity を追加（見た目は変更なし）
- プロジェクト z7lx4t6frq（Clarity アカウントの作成はゆうさん・設定は Claude）。マスクはバランス、IP 59.147.206.244 をブロック
- index.html の head に公式タグ。本番ホスト（market.youpapatools.com）だけ・localStorage mkt_notrack（?notrack=1）の端末は読まない・`clarity('set','ui_variant', …)`。モックは build_mock_dark.py ver1.4 で外す
- GA4 管理画面: SA 閲覧者・保持 14 か月・拡張計測のスクロール OFF・カスタムディメンション 8・cta_click をキーイベント・内部トラフィック（owner・有効）

### ver3.11 (2026-11-01) — 計測（A/B テストのフェーズ 1）・見た目は変更なし
- ゆうさん「今の LP でクリック率・維持率（どの画面を見てたか・離脱率）を計測 → その後ダーク版でテスト」。方式は計測 2 週間 → 50:50 の同時振り分け、道具は GA4＋Clarity（計画は SDK の Fable がレビュー）
- index.html: head で ui_variant（light）・?notrack・?_dbg、assets/js/market-track.js（新規）を読む。components-amazon.jsx と mock の shelf_card.jsx に data-pid・data-cta（tile／card_image／free／paid／product_page／compare）
- privacy/（新規）と共通フッター（market-footer.js ver1.3）にリンク。mock-dark は計測しない（build_mock_dark.py ver1.3）
- 確認: ローカルで ?track=1 のとき 7 種のイベントが期待のパラメータで dataLayer に入る・localhost で ?track なしは 0 件・?notrack=1／0 の切替・エラー 0・モックとのリンク一致
- 仕様と残りの管理画面の作業: .docs/market-tracking.md

### mock-dark ver1.2 (2026-11-01) — ツール一覧のマスを暗く（本番トップは未変更）
- ゆうさん「ツール一覧がちょっと明るすぎる」→ 淡いサムネをそのまま出すのをやめ、IndexTile（暗いマス＋サムネのアイコン部分だけを切り抜き＋製品ごとの淡い色の光）に。焼き込みの製品名も出ない
- 切り抜きは 640px サムネの x 165〜475・y 135〜445（10 枚の実測でアイコンはほぼ x 160〜480・y 135〜452）。ずれる製品は CARD_META に crop を足す。アイコンはマスの 64%（スマホは 80%）
- 確認: 1280／390 でエラー 0・4xx 0・壊れた画像 0・横はみ出し 0・棚カードのリンクが本番と一致・アイコンの角に淡い地なし（目視）

### mock-dark ver1.1 (2026-11-01) — 紺〜黒＋棚カードを参考デザインに（本番トップは未変更）
- ゆうさん: 参考サイト（chatgpt.site）のカードが「カッコよいので使用したい」。モックだけ直す・ボタン 2 つは残す・色も参考どおり紺〜黒＋淡い光（計画は SDK の Fable）
- 棚のカード: scripts/mock_dark/shelf_card.jsx（CARD_META＝製品ごとの等幅ラベル・光の色・チップ 3 つ）。build_mock_dark.py が本番の ShelfCard 関数を 1 か所だけ差し替え、CARD_META と PRODUCTS の id がずれたら止まる
- 並び: 円弧＋色の光＋少し傾いたサムネのタイル → 等幅ラベル＋枠の札（FREE TO START／ONE TIME／MONTHLY）→ セリフの製品名（1 行・文字数とカード幅で 18〜32px）→ キャッチ → チップ → STARTING AT＋価格／補足を見る (i) → ボタン 2 つ。「詳細を見る →」は足さない（同じ LP へのリンクが並ぶだけ）
- 配色: 地 #0B0F1A／パネル #0F1626／タイル #161F33／リンク #7DD3FC。金はバッジ・英字の小見出し・ロゴ・比較表の推奨ボタンだけ
- 確認: 1280／390 でエラー 0・4xx 0・壊れた画像 0・横はみ出し 0・製品名のはみ出し 0・棚カードのリンク（URL・文言・本数）が本番と完全一致

### mock-dark ver1.0 (2026-11-01) — ダーク版モック（/mock-dark/・本番トップは未変更）
- ゆうさん「明るい色ベースより暗い色ベースで高級感・風格のある版のモックを。今のは修正せず」。骨格・中身・リンクは本番 ver3.10 のまま、配色と見出しの書体だけ変更
- 配色: 地 #0E0C0A／面 #17140F／罫線 #3A3128・金 20〜30%／アクセント シャンパンゴールド #C9A96E（ボタンは金地に黒字・2 つ目は金の細枠）／リンク #D8C08A／本文 cream #F2EDE3。影は使わず罫線で区切る。○△× は暗地用に明るく
- 書体: h1〜h3 を Fraunces＋Noto Serif JP（明朝）。各セクション見出しの上に英字の小見出し（The Collection／Compare／How it works／Need to know）
- 生成: scripts/build_mock_dark.py（本番の index.html・components-amazon.jsx を読んで mock-dark/ に書き出す。本番ファイルは書き換えない）。noindex・canonical/og/JSON-LD/gtag なし
- 確認: 1280／390 でコンソールエラー 0・HTTP 4xx 0・壊れた画像 0・共通フッター表示

### thumbs（2026-10-31）— XTP3・XTP4・XTP6 のサムネを淡い背景に
- ゆうさん「XTP 系の黒背景が統一感をなくしてる」→ scripts/gen_thumbs.py の 3 件を DARK_BG＋白文字から、他の製品と同じ淡いグラデーション＋濃い文字に（xtp6 コーラル／xtp4 ペールブルー／xtp3 ラベンダー）。gpt-image-2 で 3 枚再生成 → 640px WebP。旧版は thumbs/_old/
- 本番トップ・og:image も同じファイルを使うが、ブランチ feature/market-v3-mock のため本番化まで反映されない

### ver3.0-mock2 (2026-10-31) — モック第 2 版（ゆうさん「情報量多い・最初にツールを並べる・XTP6→XTP3 やおすすめは劣後」）
- 並びを「何があるか → 詳しく → おすすめ」に: ヒーロー（1 文・ボタン 1 つ）→ ツール一覧（10 マスの早見表・PC は 1 行 10 個／スマホはアイコン＋名前＋価格の 2 列）→ SNS 別の棚 → XTP6→XTP3（棚の下で小さく）→ 比較表・流れ・FAQ
- 削除: 4 枚タイルの行・棚の「店主のひとこと」・スマホ下部固定バー・ヒーローの浮きカードと説明 2 文。カードの箇条書きは 2 行、無料版の行は値札の中へ、サムネは 4:3
- 確認: 1280／390 でエラー 0・はみ出し 0・href="#" 0・カード 10・早見表 10

### ver3.0-mock (2026-10-31) — v3 のモック（/mock-v3/・本番は未変更・ブランチ feature/market-v3-mock）
- 協業相手の提案（XTP6 無料 → XTP3 強化版へのアップセル・全ツールを一目で比べられる棚）を受けて作成。見た目は ver2.1 の Amazon 風を維持（ゆうさん決定）
- 追加: ステップアップ帯（STEP 1 XTP6 無料版 ¥0 → STEP 2 XTP3 買い切り ¥9,800〜・「XTP6 ベース月払いの約 3 か月分」・Windows PC 必要の注記）、SNS 別の棚 4 つ（X／Threads・Bluesky・Yay!／Facebook・Instagram／アメブロ・note）、棚の空き枠に「店主のひとこと」、スマホの下部固定バー
- 製品: XTP3・XTP6・XTP4・TTP2 に BskyToolsPro2・YayToolsPro・FacebookToolsPro・AmebloToolsPro・noteToolsPro（各 ¥3,000 買い切り・10/24 決定）を足して 9 つ＋InstagramToolsPro（準備中・購入ボタンなし）
- 直したデータ: XTP6 を「10 アカウント・月¥1,000」→ 27_XTP6 limits.ts の値（無料 1 垢・1 日 10 件／ベース 20 垢・月¥3,000・年払い月¥1,000／プレミアム 100 垢）
- 新ツールのリンク先（fb-like/・ameblo-like/・note-bot/・yay/・bluesky/）はまだ無い（LP はこのあと作る）
- 確認: 1280px／390px でコンソールエラー 0・横はみ出し 0・href="#" 0・カード 10・棚 4。スクショは ClaudeCompany outputs/99_ops/market-v3-mock/

### ver2.1 (2026-10-24) — 見た目を 5 月の Amazon 風デザインに戻し、中身だけ実物に
- ゆうさん「デザインは圧倒的に旧（Amazon 風）が好み」→ ver2.0 の静的レイアウトを取り下げ、`components-amazon.jsx` を復元して書き換え
- 残したもの: 黒い 2 段ナビ・検索・ヒーローバナー・4 枚タイル・左フィルタ＋商品カード・比較表・3 ステップ・FAQ・暗いフッターの構成と配色（walnut／persimmon／cream）
- 変えたもの: 製品は実在の 4 つ（XTP3／XTP6／XTP4／TTP2）と実価格・実リンクのみ。架空のレビュー数・星・在庫・参考価格・タイムセール・カート・オールインワン月額・お届け先・ログイン・注文履歴・ダミーのフッター列を撤去。検索はページ内のツールへスクロール、フィルタ（対応 SNS／料金の形／使う場所）は実際に絞り込む。「どれを選べばいい？」タイルと「無料で試す ¥0」タイルを追加。FAQ は実情に合わせた 6 問
- React は本番ビルド（production.min）に。Tweaks パネル削除。noscript のフォールバック一覧と JSON-LD（WebSite＋ItemList）
- 画像: XTP6・TTP2 の製品サムネとタイルアイコン 3 枚・FAQ「スマホで使える？」の線画を gpt-image-2 で追加（`scripts/gen_thumbs.py` に定義）。thumbs は全部 640px WebP に（19.9MB → 0.24MB）。使わない sale/ は削除
- canonical／og:url は引き続き `https://sns-tools-market.vercel.app/`

### ver2.0 (2026-10-24) — モックから実物のハブへ
- 2026-05 のデザインモック（React 開発ビルド＋Babel・`components-amazon.jsx`・`tweaks-panel.jsx`・架空の製品 7 点／価格／レビュー 1,842 件／タイムセール／カート／全部入り月額）を撤去し、静的 HTML 1 枚に
- サイト名を「Youパパツールマーケット」に（登録 GAS・メール署名と同じ）。載せるのは今買える／使える製品だけ: XToolsPro3（/xtp3/・買い切り ¥9,800〜）、XToolsPro6（xtp6.youpapatools.com・無料〜月 ¥1,000）、XToolsPro4（/xtp4/・無料〜月 ¥1,000）、ThreadsToolsPro2（docs＋theapps 購入登録・月 ¥1,000）。比較表 /xtp-compare/ への導線、購入後の流れ 3 ステップ、フッターに特商法・お問い合わせ・手順書・note・RAIJIN
- 「X自動投稿ツール」の名乗りは置かず、「API 不要」は料金の後ろに添える（第一想起の方針）
- JSON-LD（WebSite＋ItemList/SoftwareApplication）。GA `G-ZKGY7RFRGX` は維持。`href="#"` 0 件
- `Market-notion.html`・`components.jsx`（.vercelignore 済みだった）も削除
- canonical／og:url は当面 `https://sns-tools-market.vercel.app/`（独自ドメイン `market.youpapatools.com` が付いたら差し替え）

## xtp3/amazon/index.html

### ver1.1 (2026-10-24) — canonical を本番 URL に
- `https://mitama987.github.io/youpapa-school/xtp3/amazon/` → `https://sns-tools-market.vercel.app/xtp3/amazon/`

## xtp3/index.html

### ver1.9 (2026-10-17) — 決済を Stripe 直販に（main `2c6a9f1`）
- 決済リンク 9 箇所（ベース・フル・アドオン 5・最下部 CTA）を theapps の `page.theapps.jp/charge/join/<code>` から Stripe Payment Links（`buy.stripe.com/…`・lookup_key=sku）に差し替え
- `spf.js` と `apps-af`（Apps アフィリ計測）を撤去。`?ref=<ID>` を localStorage に保存し、`buy.stripe.com` のリンクに `client_reference_id` として付ける計測スクリプトを追加（半角英数と `-` `_` のみ）
- 無料メール登録（theapps `advance/join/F8hv…`）→ 無料版の Google フォーム。フッターに特定商取引法のリンク（docs サイト `tokushoho.html`）

### ver1.4 (2026-08-02) — アドオン5種の単品購入リンク追加（Apps公開検証対応・最終解）
Chrome実機での再現・APIバイセクトにより、公開時検証の仕様を特定:
**「アフィリエイトリンクを設置するランディングページ」内に、キャンペーンで選択した成果発生用プラン
“全て”の決済リンク（page.theapps.jp/charge/join/<code>）が必要**。
（LP掲載済みの2プランだけに絞ったAPIテストで result:0000 を確認 → 仕様確定）

- **addonsセクション**: item-grid直下に既存の未使用スタイル `.addon-cta-list` を使った購入リンクリストを追加:
  - AI生成パック ¥4,000 → charge/join/F8hv3G40M25k43j5
  - エンゲージメントパック ¥4,000 → charge/join/G8hv3G40M25k43j6
  - マルチアカウントパック ¥5,000 → charge/join/U8hv3G40M25k43n1
  - コミュニティパック ¥4,000 → charge/join/U8hv3G40M25k43i2
  - Amazonパック ¥6,000 → charge/join/D8hv3G40M25k43r0
  - 全リンク `apps-af` クラス付き
- 旧XToolsPro3（29,800円・U8hv3G40M25l11n2）はLPの価格体系（¥2,980/¥19,800）に存在しないため
  リンク追加せず、キャンペーンの成果発生用プランから除外する方針（7プラン構成）

### ver1.3 (2026-08-02) — 登録ページトラッキング型キャンペーン対応（登録フォームURLリンク追加）
キャンペーン「XToolsPro3（マルチトラッキング）」（登録ページトラッキング型・af_873584）の公開時検証
「紹介リンクのランディングページ:ランディングページ内にAppsの決済リンクが見つかりませんでした」への対応。
この型の検証は決済リンク（charge/join）ではなく**情報登録用プランの登録フォームURL**を探していると特定。

- **FINAL CTA**: `final-note`（¥0で始める→の直後）に1行追加:
  `<a class="apps-af" href="https://page.theapps.jp/advance/join/F8hv3G40M25l35v5">無料メール登録（Youパパツールマーケット）はこちら →</a>`
- 既存の決済CTA・note.comリンクは変更なし

### ver1.2 (2026-08-02) — Appsアフィリエイト計測タグ導入
アフィリエイト広告導入Appのキャンペーン登録・トラッキング計測のため、Apps公式マニュアルの埋め込みコードを設置。

- **head (L45-47)**: `</head>` 直前に `<!-- Apps Affiliate Tracking -->` ＋ `<script src="https://admin.theapps.jp/htdocs/js/spf.js"></script>` を追加
- **決済リンク5箇所** (L76, L230, L244, L447, L448): `page.theapps.jp/charge/join/` へのaタグのclass先頭に `apps-af` を追加（既存class維持）
  - hero「¥2,980から始める」/ pricing「このプランを購入」「フル装備で買う」/ final-cta「¥2,980から始める」「フル装備で買う ¥19,800」
- note.com・forms.gle等の非決済リンクには付与しない
- 既存パターン踏襲: `31_xtools-docs-auth/public/upgrade_lp_v2.html`、`30_XTP2_POST_r5/templates/lp/upgrade_premium.html`

### ver1.1 (2026-07-30) — FVコピー④案差し替え
外部フィードバック「LP全体は現行（③）が良い。FVタイトル文は④が1番刺さる」を反映。

- **hero (L70-72)**
  - eyebrow: `上場企業のAI自動化担当が開発` → `プログラミング知識不要！`
  - h1: `X自動投稿を、企業品質で。` → `完全放置で反応率アップ！初学者でもラクに運用できる最強のX自動化ツール`（`完全放置で反応率アップ！`にアクセント色、`h1-long`クラス追加）
  - lede: `API不要。全プラン買い切り。無料版あり。…` → `のべ100人以上のリアルな声を踏まえ、本当に必要な機能だけを開発。シンプルなデザインで、悩まずに直感操作が可能。情報発信やアフィリエイトなど、Xを使用している全ての方にオススメ！`
- **head メタ整合**
  - `<title>` / `meta description` / `og:title` / `og:description` を新FV文言に更新
  - `canonical` / `og:url` / `og:image` を `https://mitama987.github.io/youpapa-school/xtp3/` → `https://sns-tools-market.vercel.app/xtp3/` に修正（旧GitHub Pages残骸の解消）
- JSON-LD・CTA・hero-metaは変更なし

## xtp3/assets/css/style.css

### ver1.1 (2026-07-30) — 長文h1用クラス追加
- `.hero-copy h1.h1-long { font-size: clamp(26px, 3.4vw, 38px); line-height: 1.45; }` を追加（デスクトップ。46pxでは1行目が途中改行したため38pxに調整）
- SPメディアクエリ（max-width:640px）に `.hero-copy h1.h1-long { font-size: clamp(24px, 6.5vw, 30px); }` を追加
- 既存 `.hero-copy h1` ルールは xtp3/amazon/ サブLPと共有のため変更せず、クラス限定で上書き

## xtp-compare/index.html

### ver1.0 (2026-10-19) — 新規: XTP3・XTP4・XTP6 機能比較ページ
- スマホ幅（360〜430px）でズームせずに読める縦長の比較表。ジャンル分け（基本／投稿／AI・分析／安全・交流／その他）・○は中央・補足は下
- 下に「XTP6 を無料で始める」ボタン（短縮リンク x6-cmp-lp → XTP6 LP・utm_source=youpapatools&utm_medium=compare）
- LINE（XTP3 オプチャ／XTP4 グループ／XTP6 オプチャ）の告知から短縮リンク x6-cmp-x3／x4／oc で流入。元は ClaudeCompany `.company/marketing/content-plan/xtp-compare-page.html`

### ver1.1 (2026-10-20) — 見出しを固定
- 下にスクロールしても見出し（機能・XTP3・XTP4・XTP6）が画面の上に残るように（`position:sticky`）。sticky を効かせるため表の `overflow:hidden` をやめ、角丸は四隅のマスに付けた

## 2026-10-31 独自ドメイン market.youpapatools.com
- sns-tools-market.vercel.app → https://market.youpapatools.com に差し替え（Vercel に domain 追加・Value Domain に A market 76.76.21.21）。旧 URL も Vercel で開ける

## 2026-10-31 トップ v3 本番化＋簡易 LP 5 枚
- トップ ver3.0: mock-v3 を components-amazon.jsx に（ツール一覧の早見表 10 マス・SNS 別の棚・XTP6→XTP3 は棚の下・XTP 系サムネは淡色）。index.html の title／description／JSON-LD（9 製品）／noscript を更新。mock-v3/ は削除
- 簡易 LP 5 枚（fb-like/ ameblo-like/ note-bot/ yay/ bluesky/）を scripts/build_tool_lps.py で生成。共通 assets/css/lp.css・assets/js/ref.js（?ref= を /api/buy に引き継ぐ）。購入ボタンは /api/buy/<sku>（¥3,000 買い切り）。#howto は購入メールの手順と同じ文
- thumbs/ameblo.webp を gpt-image-2 で追加（gen_thumbs.py に ameblo）
- 確認: ローカルで 6 ページ × 1280／390 のエラー 0・はみ出し 0・href="#" 0・画像切れ 0・購入ボタンに ref が付く

## 2026-11-01 トップ v3.1（協業相手のフィードバック 6 点）＋XTP ページに戻る帯
- モック mock-v4（ブランチ feature/market-v31-mock）で before/after を見せて、ゆうさんの OK をもらってから本番化。mock-v4/ は削除
- components-amazon.jsx ver3.1
  - ツール一覧: SNS 名を削除・名前 14px／価格 15px（名前は ToolsPro の前で折り返す）
  - 値札: 札（無料から・買い切り・月額）13px。補足（使う場所・料金の注記・無料版・箇条書き）は名前の横の (i) に移し、押すとカードの上に重ねて表示（× と Esc で閉じる）
  - 棚: 説明は札の (i) へ。パンくず・値札の色の凡例を削除。名前 18px・ボタン 15px／高さ 44px。ロゴ（ヘッダー・フッター）を大きく
  - 「X は、無料で試してから強化版へ」カード（StepUp）を削除。比較表の上に選び方の 2 行（スマホで無料・ライトに XTP6 → PC でがっつり複数アカウント XTP3／公式 API は XTP4）
  - 比較表: ○△×（同じ記号は同じ色）＋記号の下に小さく補足。項目名は ○＝良い向きに（PC つけっぱなし不要・X の API キー不要・無料で試せる・複数アカウント）。縦横の罫線・ヘッダーと左端列に薄い色・左端は右揃え・スマホでも 3 列が 1 画面（スマホのボタンは「始める」「詳しく」）
  - 購入後の流れ: 本文 1 行ずつ＋01▶02▶03（スマホは ▼）
  - FAQ: 最初は全部閉じる・1 列・1 問ずつ枠・開くと ⌄ が回転
  - XTP6・TTP2 のリンクも同じタブで開く（新しいタブだと「戻る」が効かない）
- xtp3/index.html ver2.2・xtp4（index.html／app.jsx）ver1.2・xtp-compare/index.html ver1.2: 先頭にマーケットへ戻る帯（Youパパツールマーケット／← ツール一覧）。XTP4 はヘッダーが fixed なのでヘッダーの中に置いた

## 2026-11-01 トップ v3.2・戻る帯をロゴに
- components-amazon.jsx ver3.2: ツール一覧のマスの行き先を棚のカード（#p-…）→ 各ツールの製品ページ（p.href）に。準備中の Instagram だけ棚のカードへ。ヒーローの「ツール一覧を見る」ボタンを削除
- xtp3 ver2.3・xtp4 ver1.3・xtp-compare ver1.3: 戻る帯をマーケットのヘッダー左上と同じロゴ（M.＋Youパパツールマーケット＋SNS TOOLS · 9 ITEMS）にして左上へ。「← ツール一覧」は外した
- components-amazon.jsx ver3.3: 比較表の ○△× を SVG（線の太さ 3）で描いてそろえた（文字の ○△ が × より細く見えた）

## 2026-11-01 TTP2 の手順書を /ttp2/ へ
- 40_ThreadsToolsPro2 の public/docs（index.html・styles.css・script.js・screenshots）を ttp2/ にコピー。読み込みパスを相対に・canonical 追加・左上にマーケットのロゴ帯（fixed 48px・サイドバー／メニューボタン／本文／アンカー位置を 48px 下げ・script.js の headerOffset 32→80）。正本は今後こちら
- 旧 https://threadtoolspro2.vercel.app/docs は TTP2 側の next.config で /ttp2/ へ転送（一時・307）
- components-amazon.jsx ver3.4・index.html: TTP2 のリンク（棚・一覧・フッター・JSON-LD・noscript）を /ttp2/ に
- 2026-11-01: ロゴ帯を右寄せに（xtp3 ver2.4・xtp4 ver1.4・xtp-compare ver1.4・ttp2 ver1.17）

## 2026-11-01 共通フッター（assets/js/market-footer.js）
- トップのフッター（4 列のリンク＋ロゴ＋一言＋©）を共通部品に。トップ（components ver3.5・React が window.MarketFooter.html() を描く）・xtp3 ver2.5・xtp4 ver1.5・xtp-compare ver1.5・ttp2 ver1.18・単機能 LP 5 枚（build_tool_lps.py ver1.1 で再生成）が読み込む
- xtp3 の元フッターからかぶるリンク（お問い合わせ・手順書・特商法）を削除。xtp4 のフッターの中身の無いリンク（href="#" 4 つ）を削除。単機能 LP の元フッターは共通フッターに置き換え
- TTP2 のカード・一覧・JSON-LD・noscript・フッターは LP（threadtoolspro2.vercel.app/）へ（手順書は /ttp2/）
- xtp4: マーケットの帯はスクロールした分だけ上に隠れる（XTP3 と同じ見え方）
- 2026-11-01: xtp3 ver2.6・xtp4 ver1.6: 自前のフッターを消してマーケット共通フッターだけに（2 重フッターをやめた）
- 2026-11-01 components ver3.6: XTP6・XTP4・TTP2 のカードを「無料で始める」と「有料版を購入する」に分けた（XTP6＝/login と /plan/checkout?period=month・XTP4＝sign-up と theapps・TTP2＝登録フォームと Stripe）
- 2026-11-01 components ver3.7・market-footer ver1.1: TTP2 の LP を新住所 https://ttp2.youpapatools.com/ に（LP だけ・アプリとログインは threadtoolspro2.vercel.app のまま。旧住所の未ログインのトップは新住所へ 307）
- 2026-11-01 components ver3.8: XTP3 も「無料で始める」（登録フォーム forms.gle/hyrb2QmFnnoU96VR6）と「有料版を購入する」（/xtp3/）に。TTP2 の有料は Stripe 直行 → LP（ttp2.youpapatools.com）へ
- 2026-11-01 components ver3.9: XTP6・XTP4 の「有料版を購入する」も LP の最初へ（XTP6＝xtp6.youpapatools.com・XTP4＝/xtp4/）。4 つとも「無料＝登録／有料＝LP の最初」
- 2026-11-01 market-footer ver1.2・xtp4 ver1.7: 共通フッターは本体（#root）が描き終わってから出す（data-mk-footer-wait）。XTP4 の LP で読み込み中にフッターだけが一瞬見えていた
- 2026-11-01 xtp4 app.jsx ver1.7: 料金表の「Pro を始める」を Stripe 直販（/api/buy/xtp4_premium_monthly）に。components ver3.10: FAQ の支払い方法を更新

## 2026-12-05 TTP2 の手順書を 9 ページに作り直す（P1a: 土台＋トップ 1 枚・ブランチ feature/ttp2-manual-v2・main には未反映）
- scripts/ttp2_manual/ ver1.0（新規）: site.json（9 ページの並び・古い目印の送り先）・pages/*.json（ページごとの中身）・template.html（型 1 つ）・build.py（`uv run --no-project python scripts/ttp2_manual/build.py`・`--release` で絵が足りなければ止める）・screens.py（1280/375 の全体を撮る）
- ttp2/manual.css・manual.js ver1.0（新規）: 旧 styles.css の色（暗い地＋インディゴ→紫）・帯・ⓘ を引き継ぎ。左メニューは最初から固定（狭い幅は「メニュー」で開く）・ステップ・タブ・図・スクショの枠／仮の箱・動画・注意の箱・くわしく・次へ・絵の拡大
- ttp2/index.html ver2.0: 「はじめての 4 ステップ」（全体の流れ → ① 申し込み・登録＝無料版／有料（Stripe）／有料（theapps）のタブ ② ログイン ③ Threads をつなぐ＝3-1 テスター招待の承認（#tester-approval）・3-2 連携 ④ 最初の投稿を入れて開始 → 次へ: 定期投稿）。古い目印（#regular-posts・#thread-posts・#proxy・#support など 11 個）は新しいページへ送る
- ttp2/{regular-posts,random-posts,scheduled-posts,tree,bulk-import,accounts,billing,help}/index.html: 仮（題＋「このページは準備中です」・noindex）
- ttp2/shots/tester-approval.png: 旧 screenshots/13-tester-approval.png の写し。ほかの絵 8 枚は撮影中（今は仮の箱）
- テスト .docs/tests/ttp2_manual/（35 件）: 9 ページ・内部リンク切れ 0・1 ステップ＝絵 1 つ＋見出し 24 字＋説明 70 字・注意の箱 2 つまで・※ なし・古い目印の表・画面（375/1280 のはみ出し・1 字落ち・メニュー・タブ・ⓘ・送り先）
- 旧 styles.css・script.js・screenshots/ は消さずに残した（新しいページは読まない。片付けは G2 の後）
- ttp2/shots/ に絵 9 枚（login-free-form・login-google・accounts-connect・queue-add・queue-add-dialog・schedule-settings・schedule-fixed-times・queue-start・threads-permission）。今の本番の画面・赤枠と番号つき・本番への書き込み 0 件で撮った。トップの絵がそろった
- scripts/ttp2_manual/screens.py ver1.1: 全体を撮る前に loading="lazy" の絵を全部読ませる
- ttp2/manual.css ver1.1: ステップの中の絵・図・動画・「くわしく」の左端を、説明の文と同じ位置（番号の右・38px）にそろえた（ゆうさん指示「画像のインデントを合わせて。縮小してよい」）。640px 以下は文も絵も左端から。テストを 3 件足した（375・800・1280px で左端がそろう・右へはみ出さない）＝ 38 件
- ttp2/index.html ver2.1・scripts/ttp2_manual/build.py ver1.1・ttp2/manual.css ver1.2: 申し込み・登録のタブを「無料版／有料版」の 2 つに（theapps での申し込みの案内を消した・ゆうさん「もう消していい」）。タブで切り替わる範囲を色のついた 1 つの枠（.m-tabs-frame）で囲み、枠の最後に「切り替わるのは、この枠の中だけです。② ログインから先は、無料版も有料版も同じです。」の 1 行（tabs の end）。タブの目印は reg-free・reg-paid。テスト 42 件（枠がタブの並びと手順を囲む・② ログインは枠の外・theapps の字が無い）
- ttp2/shots/ に定期・ランダム・予約の絵 13 枚（regular-tabs・queue-row-menu・queue-running・image-pool・image-pool-mode・queue-status・random-overview・random-add-dialog・random-settings・random-start・scheduled-list・scheduled-new・scheduled-row）を足した。横に長かった 5 枚（accounts-connect・queue-add・schedule-settings・schedule-fixed-times・queue-start）は横 1534px 以下で撮り直し（本文の幅に縮んでも字が読める）。全部 GET だけ・本番への書き込み 0 件（撮影ログ 13 回分で確認）・表示は @demo_account と【デモ】の行だけ
- ttp2/shots/ にツリー・一括取り込み・プロキシ・問い合わせの絵 8 枚（tree-add・tree-list・tree-resume・tree-unsupported・bulk-import-tab・bulk-import-preview・proxy-tab・support-page）を足した。全部 GET だけ・本番への書き込み 0 件・撮る前と後で DB の状態は同じ。accounts-card（連携日と期限が本物）と billing-plan（theapps の解約案内の画面）は取り込みを保留
- （P3a）scripts/ttp2_manual/pages/regular-posts.json・random-posts.json・scheduled-posts.json ver1.1: 投稿の 3 ページに中身を入れた（仮を外した）。定期投稿 12 ステップ（3 つの投稿方法のちがい・タブ・投稿を入れる・間隔で投稿／時刻を指定のタブ・開始と停止・状態と「…」メニュー・画像プール）／ランダム投稿 5 ステップ（抽選とクールダウンの図・投稿を入れる・ランダム実行設定・開始と停止）／予約投稿 3 ステップ（新規予約投稿・一覧の行でその場で直す）。数字はアプリの origin/main のソースで確かめた物だけ
- （P3a）scripts/ttp2_manual/build.py ver1.2・ttp2/manual.css ver1.3: 並べて比べる図（media の compare・.m-compare・矢印なし・このページの箱に印・640px 以下は 1 列）を追加。既存の部品の見た目は変えない。テスト 5 件を足した（3 ページが仮でない・使う絵・次へ・並べ替えの字が無い・比べる図とタイミングのタブ・クールダウンの図・compare の部品）＝ 47 件
- （P3b）scripts/ttp2_manual/pages/tree.json ver1.1: ツリー投稿のページに中身を入れた（仮を外した）。5 ステップ（ツリーの形の図・作る・一覧で見る・途中で失敗したら再開・ツリー未対応のときの再連携）・絵 4 枚・注意の箱 1 つ（有料プランだけ）。数字（最大 10 件・1 件 500 文字・画像 10 枚）はアプリの origin/main の src/lib/threadPosts.ts で確かめた。テスト 1 件を足した ＝ 48 件
- （P3b）scripts/ttp2_manual/pages/bulk-import.json ver1.1: 一括取り込みのページに中身を入れた（仮を外した）。3 ステップ（列の並び＝並べて比べる図で A 列・B 列・C〜K 列／貼り付けて「解析」／下見して「選択した3件を取り込む」）・絵 2 枚・注意の箱 1 つ（画像は先に画像プールへ）。数字（1 回 200 件・500 文字・C〜K＝2〜10 件目）は origin/main の src/components/SpreadsheetImportTab.tsx・src/lib/spreadsheetParser.ts で確かめた。build.py・manual.css は変えていない。テスト 1 件を足した ＝ 49 件
- ttp2/shots/ に accounts-card（連携日と期限を見本の日付にして撮り直し・GET だけ）と billing-plan（Apps で契約中の人に出る解約の案内。ゆうさん決定「解約の案内だけ残す」）を足した
- （P3c）scripts/ttp2_manual/pages/accounts.json ver1.1: アカウント・プロキシのページに中身を入れた（仮を外した）。8 ステップ（アカウントを足す 2／連携し直す 3＝札で見分ける並べて比べる図・ツリー未対応の「再連携」・期限切れは「新しいアカウントを連携」でつなぎ直す流れ図／連携を解除する 1／プロキシ 2）・絵 6 枚・図 2 つ・注意の箱 1 つ（解除するとそのアカウントのキュー・設定・画像プール・プロキシが消える＝origin/main の schema.ts の onDelete cascade で確かめた）。古い目印の送り先 #reconnect・#proxy。ttp2/manual.css ver1.4: 並べて比べる図の箱が 2 つのときは 2 列（641px 以上）。テスト 2 件を足した（送り先の id が仮でないページにある・アカウントの分かれ道と解除の注意）＝ 51 件
- （P3c）scripts/ttp2_manual/pages/billing.json ver1.1: プラン・お支払いのページに中身を入れた（仮を外した）。4 ステップ（無料版と有料版のちがい＝並べて比べる図／有料版にする＝紹介ページの「有料プランを申し込む」の流れ図／解約・カード変更・領収書＝決済画面で申し込んだ方（「契約の管理（解約・カード変更・領収書）」の流れ図・絵なし）と Apps で申し込んだ方（billing-plan の絵）のタブ／今月の投稿数＝設定の流れ図・絵なし）・絵 1 枚・図 4 つ・注意の箱 0。数字（無料 1 アカウント・月 500 件・有料 月 1,000 円・上限なし）は origin/main の user-plan.ts・post-quota.ts・billing/BillingContent.tsx・landing-content.ts で確かめた。「Stripe」の字は使わない。テスト 1 件を足した ＝ 52 件
- （P3c）scripts/ttp2_manual/pages/help.json ver1.1: 困ったとき・お問い合わせのページに中身を入れた（仮を外した）。8 ステップ（ログインできない／連携できない＝テスター招待・Instagram に飛ぶ／投稿されない＝よくある 3 つの原因の並べて比べる図／ツリー投稿＝#faq-thread-permission・#faq-thread-failed／お問い合わせ＝有料版（support-page の絵）と無料版（LINE オープンチャットの流れ図）のタブ）＋安全のしくみ（たたんだ項）・絵 5 枚・図 3 つ・注意の箱 0。古い目印の送り先 #support・#faq-thread-permission・#faq-thread-failed。中身は旧 ttp2/index.html の「トラブルシューティング」「お問い合わせ」「セキュリティ」と origin/main のソースから
- （P3c）scripts/ttp2_manual/build.py ver1.3: section の中に、ステップに付かない「くわしく」（blocks の more・id を付けられる）を置けるように（安全のしくみ用）
- （P3c）ほかのページのリンクに行き先の目印を付けた（行き先だけ）: top.json の「お問い合わせ」→ help/#support、tree.json の「理由ごとの直し方」→ help/#faq-thread-failed と「アカウント・プロキシ」→ accounts/#reconnect、regular-posts.json の「プロキシ」→ accounts/#proxy、accounts.json → help/#connect-trouble・help/#support。9 ページすべて仮でなくなった。テスト 3 件を足した ＝ 55 件
- （P4）操作動画 1 本目: ttp2/video/regular-start.mp4（定期投稿の開始・無音・1280x800・約 25 秒）と止め絵 regular-start.jpg。regular-posts.json ver1.2 の「開始と停止」の頭に動画のステップ。scripts/ttp2_manual/build.py ver1.4: 動画に止め絵の大きさ（width/height）・動画と止め絵が無ければ足りない絵に数える。テスト .docs/tests/ttp2_manual/test_videos.py（ページの <video>・3MB 以下・音声なし・H.264・止め絵 200KB 以下・横長）＝ 58 件。撮影は本番の画面で書き込み 0 件（POST/PUT は手元で見本の応答・GET は見本に差し替え）
- （P4）操作動画 2 本目: ttp2/video/bulk-import.mp4（一括取り込み: 貼り付け→解析→下見→取り込み→投稿キューに 3 件・無音・1280x800・約 31 秒）と止め絵 bulk-import.jpg（下見の画面）。bulk-import.json ver1.2 の「貼り付けて解析」の頭に動画のステップ。テストの動画のページに bulk-import を足した
- （P4）操作動画 3 本目: ttp2/video/tree-create.mp4（ツリーを作る: 1 件目→「ツリーに投稿を追加」→ 2 件目→「追加（2件）」→ 一覧で「ツリー 2件」を開く・無音・1280x800・約 26 秒）と止め絵 tree-create.jpg。tree.json ver1.2 の「作る」の頭に動画のステップ。テストの動画のページに tree を足した ＝ 64 件
- （P5 の直し）操作動画の止め絵 3 枚（ttp2/video/regular-start.jpg・bulk-import.jpg・tree-create.jpg）を、各動画の最初のコマに差し替えた（寄せた途中のコマは右端が切れて見えたため。1280x800・70〜80KB）
- 2026-12-06: TTP2 手順書の作り直し（feature/ttp2-manual-v2・fc522a8）を main に入れて本番へ。本番の確かめ: 9 ページ 200／絵 33・動画 3・止め絵 3 が 200 で手元とサイズ一致／アプリの /docs#tester-approval から /ttp2/#tester-approval に着く／古い目印 15 個が表どおり（#dashboard・#overview は /ttp2/ の先頭のまま）／375px の横はみ出し 0
- 2026-12-06: TTP2 の旧手順書の残り（ttp2/styles.css・script.js・screenshots/ の 8 枚）を消した。新しい 9 ページは manual.css・manual.js・shots/ を使い、どこからも参照されていないのを grep で確かめた（ゆうさん OK）
## 2026-12-07 機能投票ページ（vote/）を本番へ・色はテラコッタに決定
- vote/vote.css ver1.1: 既定の色（:root）をテラコッタに（地 #fbf6ef・強い色 #b4472f・票の棒 砂色 #c9ae93・カードは影なしで縁 #ecdfd0）。本番のページは切り替えなしでこの色
- vote/ttp2/index.html ver1.1: テラコッタ（vote.css の既定）。vote.css / vote.js の読み込みを ?v=20261207b に
- vote/mock/index.html ver1.1: グレーの値を見本の中に移した（切り替えはそのまま動く）。.vercelignore に vote/mock/ を足し、見本は本番に出さない
- .docs/vote-design.md ver1.0（新規）: 何か・URL・シート・候補の足し方（候補タブに 1 行）・ほかの製品で開く手順（設定 1 行＋候補の行＋vote/ttp2/index.html を写して data-product）
## 2026-12-07 機能投票: 候補のカードの上に実画面モックの絵（feature/vote-images・main には未マージ）
- scripts/vote_screens/ ver1.0（新規）: 10 枚の元の HTML（base.css・f01〜f15）と render.py（640x360 WebP・はみ出し／文字の切れ／「イメージ」との重なりの検査・2 列の一覧）。f01・f03 は見本（vote/mock-img/screens/）から作り直し、物を減らして文字を大きく
- vote/img/ttp2/<id>.webp: 10 枚（10〜22KB）
- vote/config/ttp2.json: 候補ごとに img
- vote/vote.js ver2.1・vote/vote.css ver2.1・vote/ttp2/index.html ver2.1（?v=20261207d）: 絵をカードの上に（.v-fig・16:9・縁の 2px 手前まで・最初の 2 枚 eager）
- tests/vote/vote.test.js ver2.1: 絵 10 件の大きさと重さ・確かめ用の設定には絵が無い（32 → 33 件）
- .vercelignore: vote/mock-img/（見本）を本番に出さない
- .docs/vote-design.md ver2.2: 候補の絵の節

## 2026-12-07 投票ページ ver2.2 — 絵の解像度と候補の区切り（本番 922b794）
- ゆうさん「解像度が荒い」「機能ごとの区切りがもっとわかるように」
- scripts/vote_screens/render.py ver1.1: 2 倍で描いて 1280x720 WebP（q90・25〜53KB・120KB 未満）
- vote/vote.js・vote/vote.css・vote/ttp2/index.html ver2.2（?v=20261207e）: 名前 → 絵 → 票の順・絵のある行に .has-fig（候補の間 26px・縁を濃く＋薄い影・名前 17px）
- tests/vote/vote.test.js ver2.2: 絵は 1280x720・120KB 未満（33 件）
- 本番の確かめ: API 10 回 61／245／469ms（最小／中央／最大）・360px で一覧 142〜146ms・票数 152〜156ms・1 枚目の絵 154〜157ms（配備直後の 1 回目だけ 3.4 秒＝キャッシュが空）・10 件とも絵つき・横はみ出し 0・ttp2 に 1 票付けて外して全部 0

## 2026-12-07 投票ページ ver2.3〜2.5 — 枠・ボタン・断り書き（本番 8c5057d）
- ゆうさん「まだ区切りわかりづらい。1個1個枠をかこんで」「欲しいボタンが目立たなくなった」「イメージの表示はなしで（札だけ）」「最初のほうに全部イメージです、と書いて」
- vote/vote.css ver2.3〜2.5: 絵のある候補は 2px #8a6d55・角 14px・影・間 32px／「欲しい」は塗りのテラコッタ（112x48・16px・影）、選んだ後は薄い地＋チェック／.v-imgnote
- vote/vote.js ver2.5: 絵のある製品は見出しの下に「※ 画像はすべてイメージです（実際の画面とは変わることがあります）」
- scripts/vote_screens ver1.2: 絵の中の「イメージ」の札をやめた（10 枚を描き直し）
- vote/ttp2/index.html ver2.5: ?v=20261207h
- 本番の確かめ: 10 件とも枠 2px・ボタンは rgb(180,71,47)・断り書きあり・はみ出し 0。360px で一覧 0.13〜0.16 秒・票数 0.14〜0.17 秒（配備直後の 1 回目だけ 3.4 秒）。ttp2 に 1 票付けて外して全部 0

## 2026-12-10 Chrome 拡張「Spike」の手引きとプライバシーポリシー（feature/spike-manual-privacy）
- spike/privacy/index.html ver1.0（新規）: Spike（予約だけの版）のプライバシーポリシー。relist/privacy/ と同じ部品（lp.css・.policy・card・market-footer.js）・販売者「Youパパツールマーケット」・連絡先はお問い合わせフォームと特商法表記へのリンク。制定 2026-12-10。noindex
- spike/manual/index.html ver1.0（新規）: Spike の使い方（もくじ＋10 節・番号つきの手順・画面の文の表）。スクショなしの文だけの版。購入ページは「準備中」。noindex
- どちらもほかのページからはリンクしない（URL を知っている人だけ）。元の文は 29_xsched-ext の .docs/store/privacy-draft.md・manual-draft.md

## 2026-12-11 Chrome 拡張「Spike」の販売ページの見本（feature/spike-lp・main には未マージ＝本番に出していない）
- spike/index.html ver1.0（新規）: 単機能ツールの簡易 LP（fb-like/ など・lp.css）の型。ヒーロー（得の一言・値段・ボタン・動画の置き場＝img/shot-02.webp）→ 01 できること 4 つ＋画面 2 枚 → 02 使い方 3 手＋CSV の見本 → 03 値段と体験版＋買ってから使うまで → 04 気をつける事（STORE_LISTING の文のまま）→ 05 よくある質問 8 → 06 くわしく（手引き・プライバシー・特商法・問い合わせ）→ 最後の購入の枠
- 販売前／販売中は `<html data-sale="before|open">` の 1 か所で切り替え（.pre-sale／.on-sale を CSS で出し分け）。いまは before（購入ボタンは押せない・「Chrome ウェブストアの審査が通りしだい、販売を始めます」・体験版も「公開をお待ちください」）
- noindex。ほかのページ（トップ・一覧）からはリンクしない。共通の lp.css・ref.js・market-footer.js は変えていない（足りない見た目はページの <style> の中）
- spike/img/（新規）: shot-01〜03.webp（29_xsched-ext のストアのスクショ 01〜03 を WebP に）・icon-128.png
- .docs/tests/check_spike_lp.py ver1.0（新規）: 販売前・販売中 × 幅 1280・390 の撮影と、はみ出し・1〜2 字落ち・購入ボタンの出し分けの確かめ。結果とスクショは .docs/spike-lp/

## 2026-12-12 Spike の販売ページを「販売中」の状態に仕上げ（feature/spike-lp・main には未マージ＝本番に出していない）
- spike/index.html ver1.2: `data-sale="open"`（購入ボタン＝/api/buy/spike_base・「まず無料の体験版」＝Chrome ウェブストア）。noindex を外した。og:*（og:image＝spike/img/og.jpg 1200×630）・twitter:card summary_large_image・JSON-LD（SoftwareApplication・価格 10000 JPY・評価やレビューは入れない）。canonical／og:url は https://market.youpapatools.com/spike/
- spike/manual/index.html ver1.1: 「7. ライセンスキー」の「販売ページは準備中」→ 販売ページ（../）へのリンクの文。「8. うまくいかない時」の「確かめる・取り消すとき」に、絵文字を含む行で「見つかりません」と出る件を 1 行
- spike/img/og.jpg（新規・86KB）: .docs/spike-lp/og.html（hero-panel.webp・icon-128.png・見出し）を .docs/tests/make_spike_og.py（Playwright・page-kit の環境）で撮った物
- .docs/tests/check_spike_lp.py ver1.1: 状態の差し替えをどちら向きにも効くように（ファイルが open になったため）。頭の確かめ（noindex なし・canonical／og:url・og:image が手元で 200・JSON-LD の価格と評価なし）を足した
- サイトマップはリポに無い（足していない）

## 2026-12-13 XTP3 の販売ページに「ツール＋導入サポート」（feature/xtp3-support）
- xtp3/index.html ver2.8: ファーストビューにツールと導入サポートを同じ大きさのカードで並べる（＋でつなぐ）・小見出し「ツール ＋ 導入サポート」・ヘッダーの目次に「導入サポート」。動画の前に「導入サポート」の節（手順 3 つ・通話でやること・用意する物・ココナラの口コミ 1 件・通話で直せないときはチャットで続ける注記）。有料プラン 2 つの 1 行目「導入サポート（ビデオ通話 60分）」・無料版に「導入サポートなし」・比較表のサポート行を「導入サポート（ビデオ通話）60分」と「チャットの質問 無期限」の 2 行に・FAQ の先頭に「パソコンが苦手でも使えますか？」（開いた状態）・最後の CTA の下に一言。ヒーローの「サポート 無期限」は「チャットの質問 無期限」に
- 中身はゆうさん決定: ビデオ通話 60分×1 回・有料プランに込み（値上げなし）・期限なし。クロキさんの受け持ちは未定
- 見本と当てたスクリプトは ClaudeCompany の outputs/20_xtp3/2026-12-13_tool_support_ab/（build.py・apply_market.py）

## 2026-12-16 Spike の手引きと販売ページを、ストアの公開版 0.9.2 の画面に合わせた（feature/spike-092・main には未マージ）
- 正しさの元: 29_xsched-ext の commit 0965542（＝ストアの 0.9.2）の entrypoints/sidepanel/index.html・src/sidepanel/reserve-tab.ts／reserve-view.ts／license-box.ts・src/core/csv.ts／media.ts／queue.ts／schedule-list.ts・.docs/store/STORE_LISTING.md・.docs/store/shots・panel・.docs/panel-092-compare の after
- spike/manual/index.html ver1.2: 入口を［フォルダを選ぶ］（落としても入る・CSV が 2 つ以上なら一覧・「CSV だけ選ぶ」）・下見はカード・［X に予約する（N 件）］・進みは「入れています」「2 / 5」と棒・1 件以上の数だけ・状態の札に「一覧に無し」・ボタンは場面で出し分け（表）・［列を消す］／［次を入れる］・［一覧で確かめる］と取り消しは「終わりました」のあと・確かめの結果の 1 行と札「確かめ済み」・［すべて取り消す］・窓が隠れた時の文・体験版の帯「体験版・今日はあと N 行」と下見の一言・有効の 1 行はいちばん下・CSV の画像の列は「画像」を主に（「素材」も読める）。うまくいかない時に 0.9.2 の文（フォルダを選んだ時 4 つ・「画像が無いので入りません」・入れ先・画像を写す時・「一覧に無いので、取り消す物はありません」）を足した。絵文字の行は「直した版を準備中」を外し「0.9.2 で見つけやすくしました。それでも出たときは…」に。手順の中の小さな箇条書きが手順の番号に数えられていたのを直した（ol.steps の中の ul）・語の途中と最後の 1〜2 字で折らない（word-break: auto-phrase・text-wrap: pretty）
- spike/index.html ver1.3: できることの下見・画像の列（「素材」→「画像」）・使い方の 2 手目（［フォルダを選ぶ］）・CSV の見本の列名・買ってから使うまでの 4 手目・絵の alt を 0.9.2 に。履歴の「いまは before」の古い書き方を直した。レイアウト・見出し・値段・色は変えていない
- spike/img/: hero-panel.webp（760×868・.docs/store/panel/light-1-preview.png の y=104〜972・下 70px を白へぼかす）・shot-01.webp／shot-03.webp（1280×800・.docs/store/shots/01・03.png）・og.jpg（1200×630・.docs/spike-lp/og.html を make_spike_og.py で撮り直し）。src と og:image・JSON-LD の image に ?v=092
- .docs/spike-lp/: check_spike_lp.py の結果（OK）と販売ページの撮り直し 4 枚・手引きの 1280／390 の撮影（spike-manual_1280.jpg・spike-manual_390.jpg）

## 2026-12-16 メルカリ再出品の販売ページ・手引き・プライバシーポリシーの見本（feature/relist-lp・main には未マージ・未 push）
- relist/index.html ver1.0（新規）: 個人の不用品を出品する人向け。ファーストビュー（一言・3 つの安心材料・¥3,000（税込）買い切り・PC 3 台まで・購入）→ 01 何が楽になるか（手でやる時との比較表）→ 02 3 段の流れ（控え・入力・確かめて削除の実画面＋動画は押した時だけ youtube-nocookie を読む）→ 03 できない事と注意（個人の不用品向け・事業者（個人事業主を含む）は使えない／利用制限などは保証できない／いいね・コメントは引き継げない／運営会社とは関係ない／「出品する」と古い商品の削除はご自身）→ 04 値段と買い方 → 05 よくある質問 → 06 くわしく。購入ボタンはファーストビューと値段の 2 か所だけ
- 販売の状態は `<html data-sale="before">`（準備中・押せない・ストアへのリンクも出さない）→ `open`（購入 relist_base とストア）の 1 か所で替える。色は `data-tone="gray|navy|kaki"`。見本だけの帯（#mock-css・#mock-bar・#mock-js の 3 か所・?tone=&sale= も読む）は公開の前に消す
- relist/manual/index.html ver1.0（新規）: 追加 → 出し直す → お試し（3 回）→ ライセンスキーを入れる（パネルの文と同じ）→ PC を替えた時 → うまくいかない時（断りの文ごと・幅の狭い画面では表を縦に積む）→ 問い合わせ。購入メール（12_stripe-webhook の products/relist.js）の 3 手と同じ順
- relist/privacy/index.html ver1.2: 製品名を「メルカリ再出品」に。版 0.1.2 までは外へ何も送らない・0.2.0 からはキーを入れた時と約 7 日ごとにキー・端末番号・拡張の版だけを販売者のサーバー（Firebase）へ・お試しの間は送らない・商品の情報は送らない、を書いた（60_furima-relist の src/background/license.ts と 12_stripe-webhook の /api/relist/license/verify で確かめた）。改定日 2026-12-16（公開の日に合わせて直す）
- relist/img/: パネルの絵 10 枚（WebP）は 60_furima-relist の本物の描画コード（renderPanel・BASE_CSS・PANEL_CSS）から .docs/relist-lp/make_imgs.mjs → shoot_imgs.py で撮った。キーは例（RLS-A00123-…）
- .docs/relist-lp/check_relist_pages.py: 色 3 × 状態 2 × 幅 3（360・390・1280）・手引き・ポリシー・購入完了（13 の public）を確かめて撮る。結果 OK（32 画面・はみ出し 0・1〜2 字の行 0・エラー 0・入れない語 0・リンク切れ 0・未公開 2 件は手元のファイルで確認）。スクショは ClaudeCompany の outputs/99_ops/2026-12-16_relist-lp/
- 枝の push で Vercel のプレビューが作られるため push していない

## 2026-12-23 トップに 7 つ足した（feature/top-add-7-tools・計画 Fable／実装 Opus）
- ゆうさん「マーケットに 楽天再出品（＝メルカリ再出品）、Spike、シフト表作成、ほかにもあれば追加して」
- components-amazon.jsx ver3.12: 10 個 → 16 個（販売中 12・無料 3・準備中 1）。Spike ¥10,000／Affilia（お試し版 先着 30 名）／X運用かんたん診断（無料）／Irodori（Instagram の準備中の枠と入れ替え）／メルカリ再出品 ¥3,000／シフト表作成（カフェ版・夜勤版の見本。抽選の札はカフェ版だけで 2027-01-01 00:00 JST に自動で消える）／AIショート動画スキル（ココナラへ）。棚「メルカリ・シフト表・動画」を新設・一覧のマスは 8 個 × 2 段・1 行の説明と (i) は文節で折り返す
- index.html ver3.14・assets/js/market-footer.js ver1.4・assets/js/market-track.js ver1.1・.docs/market-tracking.md ver1.3
- scripts/gen_thumbs.py ver2.0: gpt-image-2.6-flare・日本語の名前は Pillow で描く・--redraw。サムネ 7 枚（thumbs/*.webp・16〜22KB）
- tests/top/（新規）: products.test.js 12 件・browser_check.py（390／768／1024／1280）・links_check.py（リンク 34 本と決済 2 つ）
- ロゴの直し（ゆうさん「Affilia のロゴ違くない？」）: Affilia・Irodori・X運用かんたん診断・メルカリ再出品のサムネを、実物のマークで組み直した（scripts/compose_thumbs.py 新規・AI に描かせない）
- Irodori: 準備中のまま、画面のスクショ（scripts/shoot_irodori.py・公開ずみの LP の見本画面）と「先行登録する」（data-cta=waitlist → irodori.youpapatools.com）を付けた。本番の先行登録は 12/23 に 1 件送って 0 → 1 件を確認
- フッターの写し（XTP6 の MarketFooter.tsx と LandingPage.tsx の「9 items」・TTP2 の MarketParts.tsx）はそれぞれの次の配備で直す
