// Market v3.1（2026-11-01 本番）
// ver2.1（Amazon 風・walnut + persimmon + cream）の骨格と配色はそのまま。
// 足したもの: ① ステップアップ帯（無料の XTP6 → 強化版 XTP3）② SNS 別の棚（全ツールを値札つきで並べる）
//             ③ スマホの下部固定バー ④ XTP6 の料金・上限を一次ソース（27_XTP6 src/server/plan/limits.ts）に合わせる
// 架空のレビュー数・星・在庫・セール・カートは置かない。準備中は購入ボタンなし。
// サイト内のパスは B() を通す（モック時代は ../ を付けていた名残。本番は '' ）。

const BASE = '';
const B = (p) => BASE + p;

const DOCS = 'https://xtools-docs-auth.web.app/';
const TOKUSHOHO = 'https://xtools-docs-auth.web.app/tokushoho.html';
const CONTACT = 'https://forms.gle/sDG46hdxTo9E4p4CA';
const NOTE = 'https://note.com/youpapalife';
const RAIJIN = 'https://raijin.youpapatools.com/';
const XTP6_URL = 'https://xtp6.youpapatools.com/?utm_source=market&utm_medium=hub';
const TTP2_DOCS = B('ttp2/'); // 2026-11-01 手順書を threadtoolspro2.vercel.app/docs → マーケットの /ttp2/ へ
const TTP2_LP = 'https://ttp2.youpapatools.com/'; // LP（2026-11-01 から新住所・アプリは threadtoolspro2.vercel.app のまま）
const XTP3_FREE = 'https://forms.gle/hyrb2QmFnnoU96VR6'; // XTP3 無料版のユーザー登録（Google フォーム・xtp3/ の LP と同じ）
const TTP2_FREE = 'https://docs.google.com/forms/d/e/1FAIpQLSc-kOUGYYU_PncqI7ncs_2FnGgj0pLuXrYtFnxnG-NScJSDKg/viewform'; // 無料版の登録フォーム（TTP2 の LP と同じ）
// 2026-11-01 ゆうさん: XTP6・XTP4・XTP3・TTP2 は「無料で始める」（登録）と「有料版を購入する」（LP の最初＝プランを選んでから買う）に分ける
const XTP6_FREE = 'https://xtp6.youpapatools.com/login?utm_source=market&utm_medium=hub'; // Google でログイン＝登録
const XTP4_FREE = 'https://xtoolspro4.vercel.app/sign-up';
// 2026-12-23 に足した 7 つの行き先
const SPIKE_STORE = 'https://chromewebstore.google.com/detail/jppbndbdebddhbchokbpipjpimjccdhf'; // 体験版（1 日 5 行）
const RELIST_STORE = 'https://chromewebstore.google.com/detail/abldlgoickchbmpalalamfjmmpdlcdei'; // お試し（通算 3 回）
const AFFILIA_NOTE = 'https://note.com/youpapalife/n/n9fa72ec234e2'; // お試し版の案内と申し込みフォーム（先着 30 名）
const IRODORI_URL = 'https://irodori.youpapatools.com/?utm_source=market&utm_medium=hub';   // 上と下に先行登録の欄がある LP
const XDIAG_URL = 'https://x-operation-diagnosis.web.app/?utm_source=market&utm_medium=hub';
const SHIFT_CAFE = 'https://shift-cafe.pages.dev/?utm_source=market&utm_medium=hub';
const SHIFT_YAKIN = 'https://shift-kumiawase.pages.dev/?utm_source=market&utm_medium=hub';
const SHORTS_COCONALA = 'https://coconala.com/services/4346113';
const SHIFT_LOT_END = '2027-02-01T00:00:00+09:00'; // シフト表（カフェ版）の抽選の札を消す時刻

// 価格の一次情報: XTP3＝xtp3/index.html（¥10,000〜・フル ¥30,000）、XTP6＝27_XTP6 limits.ts（無料 1 垢・1 日 10 件／ベース 月¥3,000・年¥12,000・20 垢／プレミアム 100 垢）、
// XTP4＝xtp-compare、TTP2＝theapps、単機能ツール＝10/24 決定の ¥3,000 税込・買い切り（.docs/market-other-tools-lp-stripe.md）
// kind: free＝無料から（有料あり）／buy＝買い切り／monthly＝月額／gift＝無料で使える物（売り物ではない）
// 任意の項目: tag＝値札の札の字・priceText＝値札の大きい字・tileLabel＝一覧のマスの字・ctaType／secondary.ctaType＝計測の data-cta
// thumbFit（tile＝一覧のマス・card＝棚のカード）・thumbBg＝横長の絵の収め方と地の色（無ければ object-cover）
// badges・bullets は文字のほかに { t, until } も書ける（until の時刻を過ぎると出ない）
const PRODUCTS = [
  // ── X の棚 ──
  {
    id: 'xtp6', shelf: 'x', sns: 'X',
    name: 'XToolsPro6 — スマホのブラウザで予約投稿・分析・AI 投稿案',
    short: 'XToolsPro6',
    env: 'Web（最初の X アカウント登録だけ PC）',
    bullets: ['予約投稿・オート投稿・伸びた投稿の分析・AI の投稿案', 'PC つけっぱなし不要。X の API 不要', 'ベースは X アカウント 20 個（プレミアム 100）'],
    kind: 'free', price: 0, priceNote: 'ベース 月¥3,000（年払いは月¥1,000）',
    free: '無料版: 1 アカウント・1 日 10 件',
    badges: ['まずはここから'],
    href: XTP6_URL, cta: '無料で始める', ctaHref: XTP6_FREE,
    secondary: { label: '有料版を購入する', href: XTP6_URL }, // 2026-11-01: 有料は 4 つとも LP の最初へ（ゆうさん「同じ動きで」）
    mobile: true, noPc: true, noApi: true,
  },
  {
    id: 'xtp4', shelf: 'x', sns: 'X',
    name: 'XToolsPro4 — X 公式 API で動く、AI 下書き対応の Web アプリ',
    short: 'XToolsPro4',
    env: 'Web（スマホ可）',
    bullets: ['画像・動画つき予約投稿・コミュニティ投稿', '勝ちパターン分析と AI 下書き', 'X 公式 API（有料版は自分の API キー）'],
    kind: 'free', price: 0, priceNote: '有料は月¥1,000',
    free: '無料版: 1 日 1 件',
    badges: [],
    href: B('xtp4/'), cta: '無料で始める', ctaHref: XTP4_FREE,
    secondary: { label: '有料版を購入する', href: B('xtp4/') }, // 有料は LP の最初へ
    mobile: true, noPc: true,
  },
  {
    id: 'xtp3', shelf: 'x', sns: 'X',
    name: 'XToolsPro3 — X 運用の強化版・買い切り（Windows）',
    short: 'XToolsPro3',
    env: 'Windows PC（つけっぱなし）',
    bullets: ['複数アカウント・全基本機能が無制限', 'アカウント分析・シャドウバンチェック', 'AI 1,000pt＋お好きなアドオン 1 つつき'],
    kind: 'buy', price: 10000, priceNote: '月額なし。フルパック ¥30,000',
    free: '無料版あり（定期投稿・1 アカウント）',
    badges: ['強化版', 'ベストセラー'],
    href: B('xtp3/'), cta: '無料で始める', ctaHref: XTP3_FREE,
    secondary: { label: '有料版を購入する', href: B('xtp3/') }, // 有料は LP の最初へ（プラン・アドオンを選んでから買う）
    win: true, noApi: true,
  },
  {
    id: 'spike', shelf: 'x', sns: 'X',
    name: 'Spike — 1 週間ぶんの予約投稿を、CSV からまとめて（Chrome 拡張）',
    short: 'Spike',
    env: 'PC の Chrome（拡張機能）',
    bullets: ['CSV の行を、X の「予約投稿」に上から順に入れます', '入れた予約は一覧で確かめて、取り消せます', 'X の運営会社とは関係のない拡張です'],
    kind: 'buy', price: 10000, priceNote: '買い切り・PC 3 台まで',
    free: '無料版: キーなしの体験版・1 日 5 行まで',
    badges: ['新登場'],
    href: B('spike/'), cta: '無料で試す', ctaHref: SPIKE_STORE,
    secondary: { label: '有料版を購入する', href: B('spike/') },
  },
  {
    id: 'set', shelf: 'x', sns: 'X',
    name: '発信セット — Spike ＋ AIショート動画スキル',
    short: '発信セット',
    env: 'PC の Chrome・Claude Code（Windows／Mac）',
    bullets: ['Spike のライセンスキーと、AIショート動画スキル一式', '2 つは別々の道具です。作った動画を、Spike で X に予約することはできません', 'スキルはレクチャーなしの版です。Claude Pro 以上の契約（月 約3,000円）が別に要ります', 'Spike は X の運営会社とは関係のない拡張です'],
    kind: 'buy', price: 13000, priceNote: '買い切り。単品の合計より ¥4,000 安い',
    badges: ['合計より ¥4,000 安い'],
    thumbBg: '#23252B', thumbFit: { tile: 'object-cover object-right', card: 'object-contain' },
    href: B('set/'), cta: '製品ページを見る',
  },
  {
    id: 'affilia', shelf: 'x', sns: 'X',
    name: 'Affilia — アフィリエイト向けの X 運用を自動化（Windows）',
    short: 'Affilia',
    env: 'Windows PC',
    bullets: ['お試し版を、先着 30 名に無料でお配りしています', '申し込みは、note の案内ページのフォームから', 'アカウントの凍結などの責任は、使う方ご自身にあります'],
    kind: 'gift', price: 0, priceNote: 'お試し版は無料（先着 30 名）',
    tag: 'お試し版', tileLabel: 'お試し無料',
    free: null,
    badges: ['先着 30 名'],
    href: AFFILIA_NOTE, cta: 'お試し版を申し込む', ctaHref: AFFILIA_NOTE,
    win: true,
  },
  {
    id: 'xdiag', shelf: 'x', sns: 'X',
    name: 'X運用かんたん診断 — 3 つの質問に答えるだけ。約 1 分・登録なし',
    short: 'X運用かんたん診断',
    env: 'ブラウザ（スマホ可）',
    bullets: ['質問は 3 つ。約 1 分で終わります', '登録なしで使えます'],
    kind: 'gift', price: 0, priceNote: '無料',
    free: null,
    badges: [],
    href: XDIAG_URL, cta: '無料で診断する', ctaHref: XDIAG_URL,
    mobile: true, noPc: true,
  },
  // ── Threads・Bluesky の棚 ──
  {
    id: 'ttp2', shelf: 'text', sns: 'Threads',
    name: 'ThreadsToolsPro2 — Threads 公式 API で予約・定期・ランダム投稿',
    short: 'ThreadsToolsPro2',
    env: 'Web（24 時間稼働・PC 不要）',
    bullets: ['定期（キュー周回）・予約・ランダム投稿', '複数アカウント・アカウント単位のプロキシ', 'スプレッドシート・CSV の一括取込'],
    kind: 'monthly', price: 1000, priceNote: '月額（税込）',
    free: null,
    badges: [],
    href: TTP2_LP, cta: '無料で始める', ctaHref: TTP2_FREE,
    secondary: { label: '有料版を購入する', href: TTP2_LP }, // 2026-11-01 ゆうさん: 有料は決済へ直行せず LP の最初へ（XTP3 と同じ形）
    mobile: true, noPc: true,
  },
  {
    id: 'bsky', shelf: 'text', sns: 'Bluesky',
    name: 'BskyToolsPro2 — Bluesky の予約・定期投稿（スプレッドシート）',
    short: 'BskyToolsPro2',
    env: 'Google スプレッドシート（PC 不要）',
    bullets: ['定期投稿の動きを直しています', '直ったら、販売を再開します', 'ご購入済みの方のご質問は、お問い合わせフォームへ'],
    comingSoon: true, paused: true, // 2027-01-01 販売お休み中（戻すときは、この行を消して bullets を前の版に）
    kind: 'buy', price: 3000, priceNote: '買い切り（税込）',
    free: null,
    badges: [],
    href: B('bluesky/'), cta: '製品ページを見る',
    noPc: true,
  },
  // ── Facebook・Instagram の棚 ──
  {
    id: 'fb', shelf: 'meta', sns: 'Facebook',
    name: 'FacebookToolsPro — Facebook の交流づくりを時短（Windows）',
    short: 'FacebookToolsPro',
    env: 'Windows PC',
    bullets: ['ログインのしくみを直しています', '直ったら、販売を再開します', 'ご購入済みの方のご質問は、お問い合わせフォームへ'],
    comingSoon: true, paused: true, // 2027-01-01 販売お休み中（戻すときは、この行を消して bullets を前の版に）
    kind: 'buy', price: 3000, priceNote: '買い切り（税込）',
    free: null,
    badges: [],
    href: B('fb-like/'), cta: '製品ページを見る',
    win: true,
  },
  {
    // 製品名・id に Insta・Gram・IG を入れない（Meta のブランドの決まり）
    id: 'irodori', shelf: 'meta', sns: 'Instagram',
    name: 'Irodori — Instagram の予約投稿ができる Web アプリ',
    short: 'Irodori',
    env: 'ブラウザ（スマホ可）',
    bullets: ['写真と文章を入れて、出す時刻を決めるだけ', '写真と一言から、縦の動画も作れます', 'いまは Meta の審査待ち。使えるようになったら、先行登録の方へメールでお知らせします'],
    comingSoon: true,
    priceNote: '無料プランと、月額 1,000 円（税込）のプラン',
    priceText: '無料プランあり', tileLabel: '先行登録',
    badges: ['先行登録 受付中'],
    ctaHref: IRODORI_URL, cta: '先行登録する', ctaType: 'waitlist',
  },
  // ── ブログの棚 ──
  {
    id: 'ameblo', shelf: 'blog', sns: 'アメブロ',
    name: 'AmebloToolsPro — アメブロの読者さんとの交流を時短（Windows）',
    short: 'AmebloToolsPro',
    env: 'Windows PC（最初に Ameba へログイン）',
    bullets: ['ログインのしくみを直しています', '直ったら、販売を再開します', 'ご購入済みの方のご質問は、お問い合わせフォームへ'],
    comingSoon: true, paused: true, // 2027-01-01 販売お休み中（戻すときは、この行を消して bullets を前の版に）
    kind: 'buy', price: 3000, priceNote: '買い切り（税込）',
    free: null,
    badges: [],
    href: B('ameblo-like/'), cta: '製品ページを見る',
    win: true,
  },
  {
    id: 'note', shelf: 'blog', sns: 'note',
    name: 'noteToolsPro — note のスキ・交流を時短（Windows）',
    short: 'noteToolsPro',
    env: 'Windows PC',
    bullets: ['note の記事へのスキを自動化', '件数と間隔は自分で設定', '初期設定の手順書・Q&A つき'],
    kind: 'buy', price: 3000, priceNote: '買い切り（税込）',
    free: null,
    badges: [],
    href: B('note-bot/'), cta: '製品ページを見る',
    win: true,
  },
  // ── メルカリ・シフト表・動画の棚（SNS 以外） ──
  {
    id: 'relist', shelf: 'other', sns: 'メルカリ',
    name: 'メルカリ再出品 — 出品の出し直しを、打ち直さずに（Chrome 拡張）',
    short: 'メルカリ再出品',
    env: 'PC の Chrome（拡張機能）',
    bullets: ['写真・商品名・説明・価格などを、新しい出品の画面にそのまま入れます', '「出品する」は、ご自身で押します', '個人の不用品向けです。事業者の方は使えません', 'メルカリの運営会社とは関係のないツールです'],
    kind: 'buy', price: 3000, priceNote: '買い切り（税込）・PC 3 台まで',
    free: '無料版: お試しは通算 3 回まで',
    badges: ['新登場'],
    href: B('relist/'), cta: '無料で試す', ctaHref: RELIST_STORE,
    secondary: { label: '有料版を購入する', href: B('relist/') },
  },
  {
    // href なし＝一覧のマスは棚のカードへ（カフェ版・夜勤版をボタンで選ぶ）。抽選はカフェ版だけ
    id: 'shift', shelf: 'other', sns: 'シフト表',
    name: 'シフト表作成 — 夜勤版とカフェ版の見本を、無料で触れます',
    short: 'シフト表作成',
    env: 'ブラウザ（見本のページ）',
    bullets: [
      'カフェ版と夜勤版の見本を、ブラウザでそのまま触れます',
      { t: 'カフェ版: 抽選で 1 店舗に無料でプレゼント（登録は 1/31 まで）', until: SHIFT_LOT_END },
      '夜勤版: 希望の方が 1 名でもいれば、無料でお配りします',
      '登録は、それぞれの見本のページのフォームから',
    ],
    kind: 'gift', price: 0, priceNote: '売り物ではありません（見本は無料）',
    tag: '見本', priceText: '無料で触れる', tileLabel: '見本',
    free: null,
    badges: [{ t: 'カフェ版 抽選中', until: SHIFT_LOT_END }],
    cta: 'カフェ版の見本を触る', ctaHref: SHIFT_CAFE, ctaType: 'sample',
    secondary: { label: '夜勤版の見本を触る', href: SHIFT_YAKIN, ctaType: 'sample' },
  },
  {
    // 値段はココナラのページが正（1 件売れたら ¥12,000 の予定 → price と priceNote を直す）
    id: 'shorts', shelf: 'other', sns: 'ショート動画',
    name: 'AIショート動画スキル — ショート動画を AI に任せて量産する方法（Claude Code のスキル）',
    short: 'AIショート動画スキル',
    env: 'PC（Claude Code を使います）',
    bullets: ['Claude Code のスキル一式・手順書・個別レクチャーのセット', '申し込みとお支払いは、ココナラのサービスページから'],
    kind: 'buy', price: 10000, priceNote: '先着 1 名まで ¥10,000。そのあとは ¥12,000 の予定（最新はココナラのページで）',
    tag: 'ココナラで販売',
    free: null,
    badges: [],
    href: SHORTS_COCONALA, cta: 'ココナラで見る', ctaHref: SHORTS_COCONALA, ctaType: 'external',
  },
];

const SHELVES = [
  { id: 'x', title: 'X（旧 Twitter）の棚', pop: '無料の XTP6 で始めて、本格的に回すなら強化版の XTP3。公式 API 派は XTP4。CSV から予約をまとめて入れるなら Spike。', wide: true, compare: true },
  { id: 'text', title: 'Threads・Bluesky の棚', pop: 'Threads は公式 API の月額。Bluesky のツールは販売をお休みしています。', wide: true },
  { id: 'meta', title: 'Facebook・Instagram の棚', pop: 'Facebook のツールは販売をお休みしています。Instagram の予約投稿 Irodori は先行登録を受付中。' },
  { id: 'blog', title: 'ブログの棚（アメブロ・note）', pop: 'note は買い切り ¥3,000。アメブロのツールは販売をお休みしています。' },
  { id: 'other', title: 'メルカリ・シフト表・動画の棚', pop: 'SNS 以外の道具です。メルカリ再出品は買い切り ¥3,000。シフト表は見本を無料で触れます。AIショート動画スキルはココナラで販売中。', wide: true },
];

const SOON = PRODUCTS.filter((p) => p.comingSoon);                    // 準備中
const LISTED = PRODUCTS.filter((p) => !p.comingSoon);                 // 準備中を除く（絞り込みの分母）
const FREE = LISTED.filter((p) => p.kind === 'gift');                 // 無料で使える物（お試し版・診断・見本）
const FOR_SALE = LISTED.filter((p) => p.kind !== 'gift');             // 販売中
// 期限つきの札・行（{ t, until }）
const offLabel = (p) => (p.paused ? '販売お休み中' : '準備中');        // 買えない物の札の字
const alive = (x, now = Date.now()) => typeof x === 'string' || !x.until || now < Date.parse(x.until);
const txt = (x) => (typeof x === 'string' ? x : x.t);
const ext = (p) => (p.external ? { target: '_blank', rel: 'noopener' } : {});

// ─── Logo ─────────────────────────────────────────────────────────────────

function Logo({ size = 22 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 22 22" aria-hidden="true">
      <rect x="1.5" y="1.5" width="19" height="19" rx="4" fill="#C2533C"/>
      <path d="M6 15V7l3 5 3-5v8" fill="none" stroke="#FBEDD9" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
      <circle cx="15.5" cy="15" r="1.2" fill="#FBEDD9"/>
    </svg>
  );
}

// ─── Top navigation ───────────────────────────────────────────────────────

// キャンペーン: assets/js/coupon.js が assets/market-campaign.json を読む（読めない・off・期間の外なら、今の画面のまま）
const MC = window.MarketCoupon;
let campaignReady = false;   // 描く前に設定が決まったか。間に合わなければ、この回は出さない（あとから足すと画面がずれる）

// 段の値引きの 1 行（段の期間だけ・期間が終わったら消える）。額と日付は coupon.js の text() から
// 2027/1 の段の値引きの呼び名は「お年玉値引き」（ポチ袋の絵はここ 1 か所だけ）。別の名前で段の値引きをするときは、絵と呼び名を外す
function BulkStrip() {
  const t = MC.text;
  return (
    <a href={B('/xtp3/#plans')} data-mc-strip className="block bg-[#3A3128] hover:bg-[#4A4035] text-white text-[13px] leading-snug transition-colors">
      <span className="block mx-auto max-w-[1500px] px-5 py-2">
        <span className="block sm:inline-block sm:mr-3 whitespace-nowrap font-bold">
          <svg width="13" height="16" viewBox="0 0 14 18" aria-hidden="true" className="inline-block mr-1.5 align-[-3px]">
            <rect x="1" y="1" width="12" height="16" rx="1.5" fill="#FBEDD9"/>
            <path d="M1 10h12" stroke="#C2533C" strokeWidth="1.6"/>
            <circle cx="7" cy="10" r="2.3" fill="#FBEDD9" stroke="#C2533C" strokeWidth="1.4"/>
            <path d="M5.6 8.2 4.2 5.6M8.4 8.2l1.4-2.6" fill="none" stroke="#C2533C" strokeWidth="1.2" strokeLinecap="round"/>
          </svg>
          <span className="mr-2 text-[#FBEDD9]">お年玉値引き</span>
          <span className="text-[#E8A87C]">{t('endday')} まで</span>
        </span>
        <span className="inline-block whitespace-nowrap">{t('min:xtp3_full')} 以上で {t('off:xtp3_full')} 引き・</span>
        <span className="inline-block whitespace-nowrap">
          <span className="mr-3">{t('min:xtp3_full_buzz')} 以上で {t('off:xtp3_full_buzz')} 引き</span>
          <span className="underline underline-offset-2">対象を見る</span>
        </span>
      </span>
    </a>
  );
}

function TopNav() {
  const [q, setQ] = React.useState('');
  const [, redraw] = React.useState(0);
  React.useEffect(() => (MC ? MC.onChange(() => redraw((n) => n + 1)) : undefined), []);
  const slot = campaignReady && MC.slotOpen(), bulk = campaignReady && MC.bulkOpen();
  const ny = slot && MC.kakuhen();   // 1/1 で、1等〜3等が残っている間だけ（API の返り・読めなければふだんのまま）
  const onSearch = (e) => {
    e.preventDefault();
    const s = q.trim().toLowerCase();
    const hit = PRODUCTS.find((p) => (p.short + ' ' + p.sns + ' ' + p.name).toLowerCase().includes(s));
    if (hit) {
      const el = document.getElementById('p-' + hit.id);
      if (el) { el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'center' }); el.classList.add('ring-2', 'ring-[#C2533C]'); setTimeout(() => el.classList.remove('ring-2', 'ring-[#C2533C]'), 1800); return; }
    }
    document.getElementById('products').scrollIntoView({ behavior: 'smooth' });
  };
  const sub = [
    ...(slot ? [{ l: 'クーポンスロット', href: B('/slot/'), hot: true, gold: !!ny, tag: ny ? '確変中' : bulk ? 'お年玉' : '' }] : []),
    { l: 'X', href: '#shelf-x' },
    { l: 'Threads・Bluesky', href: '#shelf-text' },
    { l: 'Facebook・Instagram', href: '#shelf-meta' },
    { l: 'アメブロ・note', href: '#shelf-blog' },
    { l: 'メルカリ・シフト表・動画', href: '#shelf-other' },
    { l: 'XTP3・4・6 比較表', href: B('xtp-compare/') },
    { l: 'よくある質問', href: '#faq' },
  ];
  return (
    <header className="select-none">
      <div className="bg-[#1F1B16] text-white text-[13px]">
        <div className="mx-auto max-w-[1500px] flex items-center gap-1 sm:gap-2 px-2 sm:px-3 h-[60px] overflow-hidden">
          <a href="#top" className="flex items-center gap-2 px-2 py-1.5 rounded border border-transparent hover:border-white/60 transition-colors flex-shrink-0">
            <Logo size={28} />
            <div className="flex flex-col leading-none gap-0.5">
              <span className="text-[13px] sm:text-[18px] font-bold tracking-tight whitespace-nowrap">Youパパツールマーケット</span>
              <span className="hidden sm:block text-[9px] text-gray-300 tracking-[0.18em] uppercase">Tools · {FOR_SALE.length} items</span>
            </div>
          </a>

          <a href={RAIJIN} target="_blank" rel="noopener" className="hidden lg:flex items-end gap-1 px-2 py-1.5 rounded border border-transparent hover:border-white/60 transition-colors flex-shrink-0">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="mb-0.5">
              <path d="M3 21h18M5 21V7l7-4 7 4v14M9 21v-6h6v6"/>
            </svg>
            <div className="leading-tight">
              <div className="text-[11px] text-gray-300">法人の方は</div>
              <div className="text-[13px] font-bold">RAIJIN へ</div>
            </div>
          </a>

          <div className="flex-1 mx-2 min-w-0">
            <form onSubmit={onSearch} className="flex h-10 rounded overflow-hidden focus-within:ring-2 focus-within:ring-[#C2533C]" role="search">
              <label htmlFor="q" className="sr-only">ツールを探す</label>
              <input id="q" type="search" value={q} onChange={(e) => setQ(e.target.value)}
                placeholder="ツール名・SNS で探す（例: XTP6・アメブロ）"
                className="flex-1 min-w-0 px-3 text-[14px] text-[#0F1111] focus:outline-none" />
              <button type="submit" aria-label="検索" className="bg-[#C2533C] hover:bg-[#A8432F] w-12 flex items-center justify-center flex-shrink-0">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#FBEDD9" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
                </svg>
              </button>
            </form>
          </div>

          <a href={DOCS} target="_blank" rel="noopener" className="hidden md:block px-2 py-1.5 rounded border border-transparent hover:border-white/60 transition-colors flex-shrink-0">
            <div className="text-[11px] leading-tight text-gray-300">購入後の</div>
            <div className="text-[13px] font-bold leading-tight">手順書</div>
          </a>
          <a href={CONTACT} target="_blank" rel="noopener" aria-label="お問い合わせ" title="お問い合わせ" className="flex items-end gap-1 px-2 py-1.5 rounded border border-transparent hover:border-white/60 transition-colors flex-shrink-0">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
            </svg>
            <span className="hidden sm:inline font-bold text-[13px] pb-0.5">お問い合わせ</span>
          </a>
        </div>
      </div>

      <div className="bg-[#2D2620] text-white text-[13px]">
        <div className="mx-auto max-w-[1500px] flex items-center gap-1 px-2 h-10 overflow-x-auto whitespace-nowrap nav-scroll">
          <a href="#tools" className="flex items-center gap-1 px-3 py-1.5 rounded border border-transparent hover:border-white/60 transition-colors font-bold">
            <svg width="16" height="14" viewBox="0 0 24 18" fill="currentColor"><rect y="0" width="24" height="2"/><rect y="8" width="24" height="2"/><rect y="16" width="24" height="2"/></svg>
            すべてのツール
          </a>
          {sub.map((s) => (
            <a key={s.href} href={s.href} className={"px-3 py-1.5 rounded border border-transparent hover:border-white/60 transition-colors " + (s.gold ? 'nav-gold' : s.hot ? 'text-[#E8A87C] font-medium' : '')}>{s.tag ? <span className={s.gold ? 'nav-gold-tag' : "inline-block mr-1.5 px-1.5 rounded-sm bg-[#FBEDD9] text-[#A8432F] text-[11px] font-bold leading-[18px] align-[1px]"}>{s.tag}</span> : null}{s.l}</a>
          ))}
          <span className="flex-1"></span>
          <a href={NOTE} target="_blank" rel="noopener" className="px-3 py-1.5 rounded border border-transparent hover:border-white/60 transition-colors hidden lg:block">開発者の note</a>
        </div>
      </div>
      {bulk && <BulkStrip />}
    </header>
  );
}

// ─── Hero ────────────────────────────────────────────────────────────────

function HeroBanner() {
  return (
    <div className="bg-gradient-to-b from-[#2D2620] to-transparent">
      <div className="mx-auto max-w-[1500px] px-3 pt-3">
        <div className="rounded-sm overflow-hidden bg-gradient-to-br from-[#1F1B16] via-[#3A2F25] to-[#1F1B16] text-white">
          <div className="flex flex-wrap items-end justify-between gap-4 px-6 py-6 md:px-10 md:py-8">
            <div>
              <div className="inline-flex items-center gap-2 mb-2 text-[#E8A87C] text-[11px] font-bold tracking-[0.12em] uppercase">
                <span className="w-1.5 h-1.5 rounded-full bg-[#E8A87C]"></span>
                作った本人が販売・サポート
              </div>
              <h1 className="text-[24px] md:text-[34px] font-bold leading-[1.2]">SNS運用を、<span className="text-[#E8A87C]">仕組み</span>に任せる。</h1>
              <p className="text-[13px] md:text-[14px] text-gray-200 mt-2" style={{ wordBreak: 'auto-phrase' }}>X・Threads・Bluesky などの SNS 運用ツールと、メルカリ・シフト表の時短ツール。販売中 <span className="font-bold text-white tabular-nums">{FOR_SALE.length}</span> 種。</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

// ─── ツール一覧（早見表） ─────────────────────────────────────────────────

// 「ThreadsToolsPro2」→ 狭いときは「Threads／ToolsPro2」で折り返す（途中で切らない）
function ShortName({ s }) {
  const i = s.indexOf("ToolsPro");
  return i > 0 ? <>{s.slice(0, i)}<wbr />{s.slice(i)}</> : s;
}

function ToolIndex() {
  const label = (p) => p.tileLabel ? p.tileLabel
    : p.comingSoon ? offLabel(p)
    : p.kind === 'gift' ? '無料'
    : p.kind === 'free' ? '無料〜'
    : p.kind === 'monthly' ? '月¥' + p.price.toLocaleString('ja-JP')
    : '¥' + p.price.toLocaleString('ja-JP') + (p.id === 'xtp3' ? '〜' : '');
  const color = (p) => p.comingSoon && !p.ctaHref ? 'text-gray-400' : p.comingSoon || p.kind === 'free' || p.kind === 'gift' ? 'text-[#1B7670]' : 'text-[#0F1111]';
  return (
    <section id="tools" className="mx-auto max-w-[1500px] px-3 mt-3 scroll-mt-4">
      <div className="bg-white rounded-sm shadow-sm p-4 md:p-6">
        <div className="flex items-baseline justify-between gap-2 mb-3 md:mb-4">
          <h2 className="text-[18px] md:text-[22px] font-bold text-[#0F1111]">ツール一覧<span className="ml-2 text-[15px] text-gray-500 font-normal">販売中 {FOR_SALE.length}・無料 {FREE.length}・準備中 {SOON.length}</span></h2>
        </div>
        {/* スマホ＝アイコン＋名前＋価格の 2 列リスト、sm〜＝タイル（lg は 8 個 × 2 段） */}
        <ul className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
          {PRODUCTS.map((p) => (
            <li key={p.id}>
              <a href={p.href || ('#p-' + p.id)} data-pid={p.id} data-cta="tile" className="flex sm:block items-center gap-2 h-full rounded-sm bg-[#FAF7F2] hover:bg-[#EFE9DD] p-1.5 sm:text-center transition-colors">
                <div className="w-11 h-11 sm:w-auto sm:h-auto sm:aspect-square flex-shrink-0 rounded-sm overflow-hidden sm:mb-1.5"><Thumb p={p} small /></div>
                <div className="min-w-0">
                  <div className="text-[14px] font-bold text-[#0F1111] leading-tight sm:min-h-[2.5em]"><ShortName s={p.short} /></div>
                  <div className={"text-[15px] font-bold tabular-nums leading-tight mt-0.5 " + color(p)}>{label(p)}</div>
                </div>
              </a>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

// ─── ② 棚（カップ麺棚: SNS ごとに値札つきで並べる） ───────────────────────

function Thumb({ p, small }) {
  if (p.thumbFallback) {
    const f = p.thumbFallback;
    return (
      <div className="w-full h-full flex flex-col items-center justify-center gap-3" style={{ background: f.bg }}>
        <div className="w-[38%] aspect-square rounded-[22%] flex items-center justify-center text-white font-bold shadow-lg" style={{ background: f.icon, fontSize: small ? 'clamp(18px,4vw,36px)' : 'clamp(28px,6vw,56px)' }}>{f.letter}</div>
        {!small && <div className="text-[13px] sm:text-[15px] font-bold text-[#1F3D26]">{f.label}</div>}
      </div>
    );
  }
  return <img src={B(`thumbs/${p.id}.webp`)} alt="" className={"w-full h-full " + (p.thumbFit ? p.thumbFit[small ? 'tile' : 'card'] : 'object-cover') + " block " + (p.comingSoon && !p.ctaHref ? 'grayscale opacity-60' : '')} style={p.thumbBg ? { background: p.thumbBg } : undefined} loading="lazy" />;
}

// 値札: 札（無料から／買い切り／月額）と価格だけ。補足は (i) へ
function PriceTag({ p }) {
  if (p.comingSoon && !p.ctaHref) {
    return (
      <div className="rounded-sm border border-dashed border-gray-300 bg-[#FAF7F2] px-3 py-2.5">
        <span className="inline-block text-[13px] font-bold tracking-[0.06em] text-gray-600 bg-gray-200 px-2 py-0.5 rounded-sm">{offLabel(p)}</span>
        <div className="mt-1.5 text-[28px] font-medium text-gray-400 h-7 leading-none">—</div>
      </div>
    );
  }
  const kindLabel = p.comingSoon ? '準備中' : p.tag || { free: '無料から', buy: '買い切り', monthly: '月額', gift: '無料' }[p.kind];
  const kindColor = p.comingSoon ? '#5F6368' : { free: '#1B7670', buy: '#A8392A', monthly: '#2F6FD6', gift: '#1B7670' }[p.kind];
  return (
    <div className="rounded-sm border border-[#E3DACB] bg-[#FFFBF3] pl-3 pr-2 py-2.5 border-l-4" style={{ borderLeftColor: kindColor }}>
      <span className="inline-block text-[13px] font-bold tracking-[0.06em] text-white px-2 py-0.5 rounded-sm" style={{ background: kindColor }}>{kindLabel}</span>
      <div className="mt-1.5 h-7 flex items-center leading-none">
        {p.priceText ? (
          <span className="text-[22px] font-medium text-[#0F1111]">{p.priceText}</span>
        ) : p.price === 0 ? (
          <span className="text-[28px] font-medium text-[#0F1111] tabular-nums">¥0{p.kind === 'free' && <span className="text-[15px] ml-0.5">〜</span>}</span>
        ) : (
          <span className="text-[28px] font-medium text-[#0F1111] tabular-nums">
            <span className="text-[16px] align-top mr-0.5">¥</span>{p.price.toLocaleString('ja-JP')}
            {p.kind === 'monthly' && <span className="text-[14px] text-gray-600 ml-0.5 font-normal">/月</span>}
            {p.id === 'xtp3' && <span className="text-[15px] ml-0.5">〜</span>}
          </span>
        )}
      </div>
    </div>
  );
}

// (i) ボタン: 押すと補足を出す
function InfoBtn({ onClick, label, open, dark }) {
  const base = "flex-shrink-0 w-7 h-7 rounded-full border-2 inline-flex items-center justify-center text-[14px] font-bold leading-none transition-colors ";
  const look = dark
    ? (open ? 'bg-white text-[#2D2620] border-white' : 'border-white/80 text-white hover:bg-white/10')
    : (open ? 'bg-[#1B7670] border-[#1B7670] text-white' : 'border-[#1B7670] text-[#1B7670] hover:bg-[#E6F2F1]');
  return (
    <button type="button" onClick={onClick} aria-label={label} aria-expanded={!!open} title={label}
      className={base + look} style={{ fontFamily: 'Georgia, serif' }}>i</button>
  );
}

function ShelfCard({ p }) {
  const [info, setInfo] = React.useState(false);
  const tagline = p.name.split(' — ')[1] || '';
  React.useEffect(() => {
    if (!info) return;
    const esc = (e) => { if (e.key === 'Escape') setInfo(false); };
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [info]);
  const badges = p.badges.filter((b) => alive(b)).map(txt);
  const bullets = p.bullets.filter((b) => alive(b)).map(txt);
  const rows = [
    ['使う場所', p.env],
    p.priceNote && ['料金', p.priceNote],
    p.free && ['無料版', p.free.replace(/^無料版[:：]\s*/, '')],
  ].filter(Boolean);
  return (
    <article id={'p-' + p.id} className="relative bg-white rounded-sm p-3 sm:p-4 hover:shadow-md transition-shadow flex flex-col h-full scroll-mt-24">
      <a href={p.href || (p.comingSoon && p.ctaHref) || undefined} {...ext(p)} data-pid={p.id} data-cta="card_image" className={"relative block mb-3 " + (p.comingSoon && !p.ctaHref ? 'pointer-events-none' : '')} aria-label={p.name}>
        <div className="rounded-sm overflow-hidden aspect-[4/3] bg-[#FAF7F2]"><Thumb p={p} /></div>
        {badges.length > 0 && (
          <span className="absolute top-2 left-2 flex flex-col items-start gap-1">
            {badges.map((b, i) => <span key={b} className={(i === 0 ? 'bg-[#A8392A]' : 'bg-[#7A4A20]') + ' text-white text-[12px] font-bold px-2 py-0.5 rounded-sm'}>{b}</span>)}
          </span>
        )}
        {p.comingSoon && !p.ctaHref && <span className="absolute inset-0 flex items-center justify-center"><span className="bg-[#1F1B16]/80 text-white text-[14px] font-bold px-3 py-1 rounded-sm">{offLabel(p)}</span></span>}
      </a>
      {/* 名前＋何をするかの 1 行。高さを固定 → 値札がどのカードでも同じ高さに来る */}
      <div className="flex items-start gap-2 mb-2.5">
        <div className="min-w-0 flex-1">
          <div className="text-[18px] lg:text-[17px] font-bold text-[#0F1111] leading-tight lg:min-h-[2.5em] xl:min-h-0"><ShortName s={p.short} /></div>
          <div className="text-[14px] text-gray-800 leading-[1.5] mt-1 line-clamp-2 h-[3em] lg:line-clamp-3 lg:h-[4.5em] xl:line-clamp-2 xl:h-[3em]" style={{ wordBreak: 'auto-phrase' }}>{tagline}</div>
        </div>
        <InfoBtn onClick={() => setInfo(true)} label={p.short + ' の補足を見る'} open={info} />
      </div>
      <PriceTag p={p} />
      <div className="mt-auto pt-3 flex flex-col gap-2">
        {p.comingSoon && !p.ctaHref ? (
          <span className="h-11 inline-flex items-center justify-center rounded-full bg-gray-100 border border-gray-200 text-gray-500 text-[15px]">{p.paused ? '販売お休み中' : '近日公開'}</span>
        ) : (
          <a href={p.ctaHref || p.href} {...ext(p)} data-pid={p.id} data-cta={p.ctaType || (p.ctaHref ? 'free' : 'product_page')} className="h-11 inline-flex items-center justify-center rounded-full bg-[#C2533C] hover:bg-[#A8432F] border border-[#A8432F] text-[#FBEDD9] text-[15px] font-bold transition-colors">{p.cta}</a>
        )}
        {p.secondary && (
          <a href={p.secondary.href} data-pid={p.id} data-cta={p.secondary.ctaType || 'paid'} className="h-11 inline-flex items-center justify-center rounded-full bg-[#FBEDD9] hover:bg-[#F1DDB8] border border-[#3A2F25] text-[#1F1B16] text-[15px] font-medium transition-colors">{p.secondary.label}</a>
        )}
      </div>
      {/* 補足（カードの内側に重ねる＝スマホの横スクロール棚でも切れない） */}
      {info && (
        <div role="dialog" aria-label={p.short + ' の補足'} className="absolute inset-0 z-10 bg-white rounded-sm border-2 border-[#1B7670] p-4 flex flex-col overflow-y-auto">
          <div className="flex items-start justify-between gap-2 mb-3">
            <div className="text-[17px] font-bold text-[#0F1111] leading-tight">{p.short}</div>
            <button type="button" onClick={() => setInfo(false)} aria-label="閉じる" className="flex-shrink-0 w-8 h-8 -mt-1 -mr-1 rounded-full hover:bg-gray-100 text-[22px] leading-none text-gray-600">×</button>
          </div>
          <dl className="text-[14px] leading-[1.6] space-y-2" style={{ wordBreak: 'auto-phrase' }}>
            {rows.map(([k, v]) => (
              <div key={k}><dt className="text-[12px] font-bold text-[#1B7670]">{k}</dt><dd className="text-gray-900">{v}</dd></div>
            ))}
            <div>
              <dt className="text-[12px] font-bold text-[#1B7670]">{p.comingSoon && !p.ctaHref ? 'いまの状況' : 'できること'}</dt>
              <dd><ul className="text-gray-900 space-y-0.5">{bullets.map((b) => <li key={b} className="flex gap-1.5"><span className="text-gray-400">•</span><span>{b}</span></li>)}</ul></dd>
            </div>
          </dl>
        </div>
      )}
    </article>
  );
}

function Shelf({ shelf, items }) {
  const wide = shelf.wide;
  const [pop, setPop] = React.useState(false);
  return (
    <section id={'shelf-' + shelf.id} className={"scroll-mt-4 min-w-0 " + (wide ? 'xl:col-span-2' : '')}>
      {/* 棚の札（説明は (i) で開く） */}
      <div className="flex items-center justify-between gap-3 bg-[#2D2620] text-white rounded-t-sm px-4 py-2.5">
        <h3 className="text-[17px] font-bold">{shelf.title}</h3>
        <InfoBtn dark onClick={() => setPop(!pop)} open={pop} label={shelf.title + ' の説明'} />
      </div>
      {pop && <p className="bg-[#FFF6E6] text-[14px] text-[#5A3B1A] px-4 py-2 border-x border-[#E3DACB]">{shelf.pop}</p>}
      {/* 棚板 */}
      <div className="bg-[#EFE6D6] px-3 pt-3 pb-3 border-b-[6px] border-[#7A4A20] rounded-b-sm">
        <div className={
          "shelf-scroll flex overflow-x-auto snap-x snap-mandatory gap-3 -mx-3 px-3 pb-1 " +
          "sm:mx-0 sm:px-0 sm:pb-0 sm:grid sm:overflow-visible sm:grid-cols-2 " +
          (wide ? 'lg:grid-cols-3' : 'lg:grid-cols-2')
        }>
          {items.map((p) => (
            <div key={p.id} className="w-[78%] flex-shrink-0 snap-start sm:w-auto">
              <ShelfCard p={p} />
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

const FILTERS = {
  sns: ['X', 'Threads', 'Bluesky', 'Facebook', 'アメブロ', 'note'].filter((s) => LISTED.some((p) => p.sns === s)).map((s) => ({ l: s, test: (p) => p.sns === s })),
  license: [
    { l: '買い切り', test: (p) => p.kind === 'buy' },
    { l: '無料で試せる', test: (p) => !!p.free || p.kind === 'gift' },
    { l: '月額', test: (p) => p.kind === 'monthly' || p.kind === 'free' },
  ],
  env: [
    { l: 'スマホで使える', test: (p) => !!p.mobile },
    { l: 'PC つけっぱなし不要', test: (p) => !!p.noPc },
    { l: 'Windows PC で使う', test: (p) => !!p.win },
  ],
};

function ProductsSection({ active, toggle }) {
  const pass = (p) => active.length === 0 || (!p.comingSoon && active.every((f) => f.test(p)));
  const shown = PRODUCTS.filter((p) => !p.comingSoon && pass(p)).length;
  return (
    <section id="products" className="mx-auto max-w-[1500px] px-3 mt-6 scroll-mt-4">
      <div className="grid grid-cols-1 lg:grid-cols-[230px_1fr] gap-5">
        <aside className="hidden lg:block text-[15px]">
          <FilterGroup title="対応SNS" items={FILTERS.sns} active={active} toggle={toggle} />
          <FilterGroup title="料金の形" items={FILTERS.license} active={active} toggle={toggle} />
          <FilterGroup title="使う場所" items={FILTERS.env} active={active} toggle={toggle} />
          <div className="mt-6 rounded-sm bg-white p-3 text-[14px] text-gray-800 leading-[1.6]">
            <div className="font-bold text-[#0F1111] mb-1">X のツールで迷ったら</div>
            <a href="#compare" className="text-[#1B7670] hover:underline">3 ツールの違い</a> を見てください。
          </div>
        </aside>

        <div className="min-w-0">
          <div className="bg-white rounded-sm px-4 py-3 mb-3 flex flex-wrap items-center justify-between gap-3">
            <div className="text-[15px] text-gray-700">
              <span className="text-[18px] text-[#0F1111] font-bold">すべてのツール</span>
              <span className="ml-2 text-gray-500"><span className="tabular-nums">{shown}</span> / <span className="tabular-nums">{LISTED.length}</span> 件</span>
              {active.length > 0 && <button type="button" onClick={() => toggle(null)} className="ml-3 text-[#1B7670] hover:underline">絞り込みを解除</button>}
            </div>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5 min-w-0">
            {SHELVES.map((s) => {
              const items = PRODUCTS.filter((p) => p.shelf === s.id && pass(p));
              return items.length ? <Shelf key={s.id} shelf={s} items={items} /> : null;
            })}
          </div>
          {shown === 0 && (
            <div className="bg-white rounded-sm p-6 text-[15px] text-gray-700">この条件に合うツールはありません。<button type="button" onClick={() => toggle(null)} className="ml-2 text-[#1B7670] hover:underline">絞り込みを解除</button></div>
          )}
        </div>
      </div>
    </section>
  );
}

function FilterGroup({ title, items, active, toggle }) {
  return (
    <div className="mb-5">
      <h3 className="font-bold text-[#0F1111] text-[16px] mb-1.5">{title}</h3>
      <ul className="space-y-1">
        {items.map((it) => {
          const on = active.includes(it);
          const n = LISTED.filter(it.test).length;
          return (
            <li key={it.l}>
              <label className="flex items-center gap-2 cursor-pointer py-0.5">
                <input type="checkbox" checked={on} onChange={() => toggle(it)} className="accent-[#C2533C] w-4 h-4"/>
                <span className={"flex-1 " + (on ? "font-bold text-[#0F1111]" : "text-[#1B7670] hover:text-[#0F4B47]")}>
                  {it.l} <span className="text-gray-500 font-normal">({n})</span>
                </span>
              </label>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

// ─── Comparison table（XTP3・XTP4・XTP6） ─────────────────────────────────

function ComparisonTable() {
  const cols = [
    { id: 'xtp6', name: 'XToolsPro6', price: '無料〜', sub: 'ベース 月¥3,000（年払いは月¥1,000）', color: '#E8463A', tag: 'まず試す', href: XTP6_URL, cta: '無料で始める', ctaShort: '始める' },
    { id: 'xtp3', name: 'XToolsPro3', price: '¥10,000〜', sub: '買い切り・月額なし', color: '#5A6578', tag: '強化版', recommended: true, href: B('xtp3/'), cta: '製品ページへ', ctaShort: '詳しく' },
    { id: 'xtp4', name: 'XToolsPro4', price: '無料〜', sub: '有料 月¥1,000', color: '#2F6FD6', href: B('xtp4/'), cta: '製品ページへ', ctaShort: '詳しく' },
  ];
  // ○＝できる・△＝条件つき・×＝できない（同じ記号は同じ色）。記号の下に小さく補足
  const rows = [
    ['PC つけっぱなし不要', [['○'], ['×', 'PC をつけたまま動かす'], ['○']]],
    ['X の API キー不要', [['○'], ['○'], ['△', '有料版は自分のキー']]],
    ['スマホで使える', [['○', '最初の登録だけ PC'], ['×', 'Windows PC'], ['○']]],
    ['無料で試せる', [['○', '1 アカウント・1 日 10 件'], ['△', '定期投稿のみ・1 アカウント'], ['△', '1 日 1 件']]],
    ['複数アカウント', [['○', '20（プレミアム 100）'], ['○', '目安 100'], ['○', '50 まで']]],
    ['AI の投稿案', [['○'], ['○', '1,000pt つき'], ['○']]],
  ];
  const MARK = {
    '○': { color: '#1B7670', sr: 'できる' },
    '△': { color: '#B7791F', sr: '条件つき' },
    '×': { color: '#C0392B', sr: 'できない' },
  };
  // 記号は SVG で描いて ○△× の線の太さをそろえる（文字の ○△ は × より細く見えるため・2026-11-01 ゆうさん）
  const SHAPE = {
    '○': <circle cx="12" cy="12" r="8.5" />,
    '△': <path d="M12 3.5 L21 19.5 H3 Z" />,
    '×': <path d="M5 5 L19 19 M19 5 L5 19" />,
  };
  const Mark = ({ m, size }) => (
    <svg viewBox="0 0 24 24" width={size} height={size} className="inline-block align-middle" fill="none" stroke={MARK[m].color}
      strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" role="img" aria-label={MARK[m].sr}>{SHAPE[m]}</svg>
  );
  const cell = 'border border-[#D9CFBF] py-2.5 px-1 sm:py-3 sm:px-4'; // スマホでも 3 列が 1 画面に収まるよう余白を詰める
  const head = 'bg-[#F3EDE3]';
  const stick = '';
  const Pill = ({ c }) => (
    <span className="inline-flex items-center gap-1.5 font-bold text-[#0F1111]">
      <span className="inline-block w-2.5 h-2.5 rounded-sm" style={{ background: c.color }}></span>{c.name}
    </span>
  );
  return (
    <section id="compare" className="mx-auto max-w-[1500px] px-3 mt-10 scroll-mt-4">
      <div className="bg-white rounded-sm p-5 md:p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2 mb-3">
          <h2 className="text-[24px] font-bold text-[#0F1111]">X の 3 ツールの違い</h2>
          <a href={B('xtp-compare/')} className="text-[15px] text-[#1B7670] hover:text-[#0F4B47] hover:underline">スマホ向けの詳しい比較表 ›</a>
        </div>
        {/* 選び方の流れ（旧「X は、無料で試してから強化版へ」カードの代わり） */}
        <div className="mb-6 rounded-sm bg-[#FAF7F2] border border-[#E3DACB] px-4 py-3.5 text-[16px] text-[#0F1111] leading-[1.8]">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span>まずは<b>スマホで無料・ライトに</b>始めて</span><Pill c={cols[0]} />
            <span className="text-[#C2533C] font-bold" aria-hidden="true">→</span>
            <span>物足りなくなったら<b>PC でがっつり複数アカウント運用</b></span><Pill c={cols[1]} />
          </div>
          <div className="mt-1 text-[15px] text-gray-700">X の公式 API で動かしたい人は <Pill c={cols[2]} /></div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full table-fixed text-[14px] sm:text-[16px] border-collapse" style={{ wordBreak: "auto-phrase" }}>
            <thead>
              <tr>
                <th className={cell + ' ' + head + stick + ' w-[25%] sm:w-[22%]'}></th>
                {cols.map((c) => (
                  <th key={c.id} className={cell + ' ' + head + ' text-center align-top'}>
                    <div className="flex flex-wrap items-center justify-center gap-2 mb-1.5">
                      <span className="inline-flex items-center gap-1.5 font-bold text-[#0F1111] text-[12px] sm:text-[16px]"><span className="hidden sm:inline-block w-2.5 h-2.5 rounded-sm" style={{ background: c.color }}></span>{c.name}</span>
                      {c.tag && <span className={"text-white text-[11px] sm:text-[12px] font-bold px-1.5 py-0.5 rounded " + (c.recommended ? 'bg-[#A8392A]' : 'bg-[#7A4A20]')}>{c.tag}</span>}
                    </div>
                    <div className="text-[17px] sm:text-[24px] font-medium text-[#0F1111] tabular-nums leading-none">{c.price}</div>
                    <div className="text-[11px] sm:text-[14px] text-gray-700 font-normal mt-1.5 leading-snug">{c.sub}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, vals]) => (
                <tr key={label}>
                  <th scope="row" className={cell + ' ' + head + stick + ' text-right font-bold text-[#0F1111] text-[12px] sm:text-[16px] leading-snug'}>{label}</th>
                  {vals.map(([m, note], i) => (
                    <td key={i} className={cell + ' text-center align-middle'}>
                      <div className="leading-none"><Mark m={m} size={26} /></div>
                      {note && <div className="text-[11px] sm:text-[13px] text-gray-700 mt-1.5 leading-snug">{note}</div>}
                    </td>
                  ))}
                </tr>
              ))}
              <tr>
                <th scope="row" className={cell + ' ' + head + stick}></th>
                {cols.map((c) => (
                  <td key={c.id} className={cell + " text-center"}>
                    <a href={c.href} data-pid={c.id} data-cta="compare" className={"inline-flex items-center justify-center min-h-10 px-2 sm:px-4 py-1 rounded-full text-[12px] sm:text-[15px] leading-tight font-bold border " +
                      (c.recommended ? "bg-[#C2533C] hover:bg-[#A8432F] border-[#A8432F] text-[#FBEDD9]" : "bg-white hover:bg-gray-50 border-gray-300 text-[#0F1111]")}><span className="sm:hidden">{c.ctaShort}</span><span className="hidden sm:inline">{c.cta}</span></a>
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
        <p className="text-[14px] text-gray-600 mt-2 flex flex-wrap gap-x-4 gap-y-1">
          {Object.entries(MARK).map(([m, v]) => <span key={m} className="inline-flex items-center gap-1"><Mark m={m} size={16} />{v.sr}</span>)}
          <span className="text-gray-500">2026 年 10 月時点</span>
        </p>
      </div>
    </section>
  );
}

// ─── How it works ─────────────────────────────────────────────────────────

function Steps() {
  const steps = [
    { n: '01', title: '各ツールのページで購入・無料登録', body: 'カード・銀行振込に対応' },
    { n: '02', title: 'メールの手順書を見て設定', body: '購入するとすぐ届きます' },
    { n: '03', title: '困ったらお問い合わせ', body: '開発者本人が返信します' },
  ];
  const Arrow = () => (
    <div className="flex items-center justify-center text-[#C2533C]" aria-hidden="true">
      <svg className="rotate-90 md:rotate-0" width="22" height="26" viewBox="0 0 22 26"><path d="M3 2 L20 13 L3 24 Z" fill="currentColor"/></svg>
    </div>
  );
  return (
    <section className="mx-auto max-w-[1500px] px-3 mt-10">
      <div className="bg-white rounded-sm p-5 md:p-6">
        <h2 className="text-[24px] font-bold text-[#0F1111] mb-5">購入してからの流れ</h2>
        <div className="grid grid-cols-1 md:grid-cols-[1fr_auto_1fr_auto_1fr] gap-3 md:gap-4 items-stretch">
          {steps.map((s, i) => (
            <React.Fragment key={s.n}>
              {i > 0 && <Arrow />}
              <div className="flex gap-4 items-center rounded-sm bg-[#FAF7F2] border border-[#E3DACB] px-4 py-4">
                <div className="text-[40px] font-light text-[#C2533C] leading-none tabular-nums" style={{fontFamily: 'Fraunces, Georgia, serif'}}>{s.n}</div>
                <div>
                  <h3 className="text-[17px] font-bold text-[#0F1111] leading-snug">{s.title}</h3>
                  <p className="text-[15px] text-gray-700 mt-0.5">{s.body}</p>
                </div>
              </div>
            </React.Fragment>
          ))}
        </div>
      </div>
    </section>
  );
}

// ─── FAQ ──────────────────────────────────────────────────────────────────

const FAQS = [
  { q: '買い切りと月額、どちらを選べばいい？', a: 'X なら、まず無料の XToolsPro6 で試すのがおすすめです。アカウントや投稿を増やしたくなったら、PC をつけっぱなしにできる方は買い切りの XToolsPro3（¥10,000〜・月額なし）、スマホだけで続けたい方は XToolsPro6 のベース（月 ¥3,000・年払いは月 ¥1,000）。note のツールとメルカリ再出品は各 ¥3,000 の買い切り、X の予約をまとめて入れる Spike は ¥10,000 の買い切りです。' },
  { q: 'XToolsPro6 から XToolsPro3 に乗り換えられる？', a: 'はい。XToolsPro6 は無料版のまま残せるので、XToolsPro3 を買ってからしばらく並べて使い、慣れたら移る形がおすすめです。投稿データの自動引き継ぎはないので、XToolsPro3 には投稿文を入れ直してください（一括で入れるならスプレッドシート取込のアドオンが便利です）。' },
  { q: 'アカウント凍結のリスクは？', a: 'どのツールも、間隔や 1 日の件数を安全側の既定値にしていますが、凍結しないことは保証できません。ご自身の運用ルールの範囲で件数と頻度を決めてください。XToolsPro4 と ThreadsToolsPro2 は各 SNS の公式 API で動きます。' },
  { q: 'スマホで使える？', a: 'XToolsPro6・XToolsPro4・ThreadsToolsPro2 はスマホのブラウザで使えます（XToolsPro6 は最初の X アカウント登録だけ PC の Chrome）。XToolsPro3・noteToolsPro は Windows PC、Spike・メルカリ再出品は PC の Chrome で使います。' },
  { q: '支払い方法は？', a: '買い切り（XToolsPro3・Spike・各 ¥3,000 のツール）と、XToolsPro4・ThreadsToolsPro2 の月額は Stripe でクレジットカードなどに対応しています（買い切りは銀行振込も可）。XToolsPro6 の有料版はアプリ内で登録します。AIショート動画スキルは、ココナラでのお支払いです。' },
  { q: '困ったときの連絡先は？', a: 'お問い合わせフォームからご連絡ください。開発者本人が返信します。購入後のセットアップは手順書にまとめています。' },
  { q: 'シフト表は買える？', a: 'シフト表は、まだ売り物ではありません。夜勤版とカフェ版の見本を、無料で触れます。配布や抽選のお知らせは、それぞれの見本のページに書いてあります。' },
];

function FAQ() {
  const [openIdx, setOpenIdx] = React.useState(-1); // 最初は全部閉じる
  React.useEffect(() => {
    const pick = () => { const m = location.hash.match(/^#faq-(\d)$/); if (m) setOpenIdx(Number(m[1])); };
    pick();
    window.addEventListener('hashchange', pick);
    return () => window.removeEventListener('hashchange', pick);
  }, []);
  return (
    <section id="faq" className="mx-auto max-w-[1500px] px-3 mt-10 scroll-mt-4">
      <div className="bg-white rounded-sm p-5 md:p-6">
        <div className="max-w-[960px] flex flex-wrap items-baseline justify-between gap-2 mb-4">
          <h2 className="text-[24px] font-bold text-[#0F1111]">よくある質問</h2>
          <a href={CONTACT} target="_blank" rel="noopener" className="text-[15px] text-[#1B7670] hover:text-[#0F4B47] hover:underline">ほかの質問はこちら ›</a>
        </div>
        <ul className="max-w-[960px] space-y-2.5">
          {FAQS.map((item, i) => {
            const open = openIdx === i;
            return (
              <li key={item.q} id={'faq-' + i} className={"rounded-sm border scroll-mt-4 " + (open ? 'border-[#C2533C]' : 'border-[#D9CFBF]')}>
                <button type="button" onClick={() => setOpenIdx(open ? -1 : i)} aria-expanded={open}
                  className={"w-full flex items-center justify-between gap-3 text-left px-4 py-3.5 hover:bg-[#FAF7F2] " + (open ? 'bg-[#FAF7F2]' : '')}>
                  <span className="flex gap-2.5 items-start">
                    <span className="text-[#C2533C] font-bold text-[17px] leading-snug select-none">Q</span>
                    <span className="text-[16px] text-[#0F1111] font-bold leading-snug">{item.q}</span>
                  </span>
                  <svg className={"flex-shrink-0 text-gray-500 transition-transform " + (open ? 'rotate-180' : '')} width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>
                </button>
                {open && (
                  <div className="flex gap-2.5 items-start px-4 py-3.5 border-t border-[#E3DACB] bg-[#FFFBF3]">
                    <span className="text-[#1B7670] font-bold text-[17px] leading-snug select-none">A</span>
                    <p className="flex-1 text-[15px] text-gray-900 leading-[1.8]">{item.a}</p>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}

// ─── Footer ───────────────────────────────────────────────────────────────

function Footer() {
  // 中身は assets/js/market-footer.js（全 LP 共通・1 か所で直す）
  return (
    <div>
      <a href="#top" className="block bg-[#3A3128] hover:bg-[#4A4035] text-white text-center py-3.5 text-[13px] mt-10 transition-colors">ページの先頭へ戻る</a>
      <div dangerouslySetInnerHTML={{ __html: window.MarketFooter ? window.MarketFooter.html() : '' }} />
    </div>
  );
}

// ─── App ──────────────────────────────────────────────────────────────────

function App() {
  const [active, setActive] = React.useState([]);
  const toggle = (f) => setActive((a) => (f === null ? [] : a.includes(f) ? a.filter((x) => x !== f) : [...a, f]));
  React.useEffect(goToHash, []);
  return (
    <div className="amz-app" id="top">
      <TopNav />
      <HeroBanner />
      <ToolIndex />
      <ProductsSection active={active} toggle={toggle} />
      <ComparisonTable />
      <Steps />
      <FAQ />
      <Footer />
    </div>
  );
}

// 「/#products」などへ直に来た人: 棚は後から描くので、ブラウザは行き先を見つけられず一番上に残る → 描いたあとに動かす。
// 書体・Tailwind・絵で高さが変わる間（3 秒まで）は合わせ直す。自分で動かし始めたら、もう触らない
function goToHash() {
  let id = '';
  try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { /* 変な # */ }
  const el = id && document.getElementById(id);
  if (!el || window.scrollY > 0) return undefined;
  const go = () => el.scrollIntoView({ behavior: 'instant', block: 'start' });
  const ro = new ResizeObserver(go);
  const user = ['wheel', 'touchstart', 'pointerdown', 'keydown'];
  const stop = () => { ro.disconnect(); clearTimeout(timer); user.forEach((n) => window.removeEventListener(n, stop, true)); };
  const timer = setTimeout(stop, 3000);
  user.forEach((n) => window.addEventListener(n, stop, true));
  go();
  ro.observe(document.body);
  return stop;
}

// 設定が決まってから描く（長くて 1 秒。ふつうは Babel の変換の間に読み終わっている）
const start = (ok) => { campaignReady = ok; ReactDOM.createRoot(document.getElementById('root')).render(<App />); };
if (MC) Promise.race([MC.ready.then(() => true), new Promise((r) => setTimeout(r, 1000, false))]).then(start);
else start(false);

/*
Version History
- ver3.23 (2027-01-02): X の棚の Spike の次に「発信セット」（Spike＋AIショート動画スキル・買い切り 13,000 円・/set/）を足した（16 個）。横長の絵のための thumbFit・thumbBg（ほかの製品の見た目は変更なし）
- ver3.22 (2027-01-01): Facebook・アメブロ・Bluesky を「販売お休み中」に、Yay! は販売終了で外した（15 個・ゆうさん OK）
- ver3.21 (2026-12-30): シフト表（カフェ版）の抽選の締切を 1/31 にのばした（札と行は 2/1 0:00 に消える・ゆうさん）
- ver3.20 (2026-12-27): 1/1 の「確変中」の札を金に（赤い文字・まわりがゆっくり光る・見た目は index.html の .nav-gold・ゆうさん「B」）
- ver3.19 (2026-12-27): 1/1 の下の帯は、札「確変中」＋「クーポンスロット」だけに（「当たる確率アップ」を外した・ゆうさん）。スマホも同じ文
- ver3.18 (2026-12-27): main の Irodori のアイコン（下の「ver3.15 (2026-12-26)」）と合わせた。ver3.15 の番号は、枝と main で 2 つある
- ver3.17 (2026-12-26): 1/1 の下の帯の文を抽選に（「1/1 だけ 当たる確率アップ」・640px 未満は「スロット・1/1 は確率アップ」）。ほかの日は変更なし
- ver3.16 (2026-12-25): 先着の札の文を、640px 未満だけ短く（「先着 30 名」が切れないように）
- ver3.15 (2026-12-25): 1/1 の先着（クーポンスロット）が残っている間だけ、下の帯の札が「確変中」・「（1/1 先着 30 名）」（MC.kakuhen()）。ほかの日は変更なし
- ver3.15 (2026-12-26): 棚の Irodori のカードの絵を、画面のスクショからアイコンに（ゆうさん）。絵を押すと先行登録へ行く動きはそのまま
- ver3.14 (2026-12-24): 段の値引きの 1 行に「お年玉値引き」とポチ袋・下の帯の「クーポンスロット」に「お年玉」の札（どちらも段の期間だけ。別の名前で値引きをするときは「お年玉」で検索して外す）
- ver3.13 (2026-12-24): 下の帯に「クーポンスロット」・そのすぐ下に段の値引きの 1 行（どちらも assets/market-campaign.json の期間だけ・ふだんは出ない）。「/#products」などへ直に来たとき、その場所まで動く（描くのが後なので、一番上に残っていた）
- ver3.12 (2026-12-23): 7 つ足して 16 個に（Spike・Affilia・X運用かんたん診断・Irodori（Instagram の準備中の枠と入れ替え）・メルカリ再出品・シフト表作成・AIショート動画スキル）。棚「メルカリ・シフト表・動画」を新設・一覧のマスは 8 個 × 2 段・kind に gift（無料で使える物）・期限つきの札と行（until）・件数を 販売中／無料／準備中 に分けた・「SNS 運用ツール 9 種」の言い方と FAQ を直した（ゆうさん）。Irodori は準備中のまま、画面のスクショと「先行登録する」を付けた（ゆうさん「中身のスクショとかもありつつ、Waiting list いれておいて」）
- ver3.11 (2026-11-01): 計測用に data-pid・data-cta を付けた（一覧のマス・棚カードの画像とボタン 2 つ・比較表のボタン）。見た目は変更なし
- ver3.0-mock2 (2026-10-31): 第 2 版。ゆうさん「情報量多い・最初にツールを並べる・XTP6→XTP3 は劣後」→ ヒーロー直下にツール一覧（10 マスの早見表）、4 枚タイル・棚のポップ・下部固定バー・浮きカードを削除、ヒーローを 1 文に、ステップアップ帯は棚の下で小さく、カードの箇条書きは 2 行・サムネは 4:3
- ver3.0-mock (2026-10-31): v3 のモック。ver2.1 の Amazon 風の骨格と配色はそのまま、①ステップアップ帯（無料の XTP6 → 強化版 XTP3）②SNS 別の棚（9 製品＋Instagram 準備中・値札の高さをそろえる・スマホは棚ごとに横スクロール）③スマホの下部固定バー ④XTP6 の料金・上限を 27_XTP6 limits.ts に合わせる（無料 1 垢・1 日 10 件／ベース 月¥3,000・年払い月¥1,000・20 垢／プレミアム 100）。FAQ に「XTP6 から XTP3 に乗り換えられる？」
- ver3.10 (2026-11-01): FAQ「支払い方法は？」を更新（XTP4・TTP2 の月額も Stripe）
- ver3.9 (2026-11-01): XTP6・XTP4 の「有料版を購入する」も LP の最初へ（4 つとも同じ動き・ゆうさん）
- ver3.8 (2026-11-01): XTP3 も「無料で始める」（無料版の登録フォーム）と「有料版を購入する」（LP の最初）に。TTP2 の「有料版を購入する」は Stripe 直行 → LP の最初へ（ゆうさん）
- ver3.7 (2026-11-01): TTP2 の LP を新住所 https://ttp2.youpapatools.com/ に（アプリは vercel.app のまま）
- ver3.6 (2026-11-01): XTP6・XTP4・TTP2 のカードのボタンを「無料で始める」（登録）と「有料版を購入する」（XTP6＝/plan/checkout・XTP4＝theapps・TTP2＝Stripe）に分けた。製品ページへはサムネ・名前・一覧のマスから（ゆうさん）
- ver3.5 (2026-11-01): フッターを共通部品 assets/js/market-footer.js に（全 LP 共通）。TTP2 のカード・一覧のマスは LP（threadtoolspro2.vercel.app/）へ
- ver3.4 (2026-11-01): TTP2 の手順書をマーケットの /ttp2/ に移したのでリンク先を変更（旧 threadtoolspro2.vercel.app/docs は転送）
- ver3.3 (2026-11-01): 比較表の ○△× を SVG で描いて線の太さをそろえた（文字の ○△ は × より細い・ゆうさん）
- ver3.2 (2026-11-01): ツール一覧のマスを押すと各ツールの製品ページ（LP・XTP6 はアプリ・TTP2 は使い方）へ（準備中の Instagram だけ棚のカードへ）。ヒーローの「ツール一覧を見る」ボタンを削除（ゆうさん）
- ver3.1 (2026-11-01): 協業相手のフィードバック 6 点を反映（モック mock-v4 で確認・ゆうさん OK）。ツール一覧の SNS 名を削除・文字を大きく（名前は ToolsPro の前で折り返す）／値札の札を 13px に／ロゴを大きく／棚のカードは補足（使う場所・料金の注記・無料版・箇条書き）を (i) に移し、名前 18px・ボタン 15px／棚の説明・パンくず・凡例を削除／「X は、無料で試してから強化版へ」カードを削除し、比較表の上に選び方の 2 行／比較表は ○△×＋記号の下に補足・16px・縦横の罫線・ヘッダーと左端列に薄い色・左端は右揃え・スマホでも 3 列が 1 画面／購入後の流れは 1 行ずつ＋▶／FAQ は最初全部閉じる・1 問ずつ枠・1 列／XTP6・TTP2 のリンクも同じタブで開く（戻るが効く）
- ver3.0 (2026-10-31): 本番化。mock-v3 を components-amazon.jsx に（BASE を '' に・モックの目印を削除・アメブロのサムネを thumbs/ameblo.webp に）。新ツール 5 つは各 LP（fb-like/ ameblo-like/ note-bot/ yay/ bluesky/）へ
*/
