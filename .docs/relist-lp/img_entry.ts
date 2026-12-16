// メルカリ再出品の販売ページ・手引きの絵を、拡張の本物の描き方（renderPanel・BASE_CSS・PANEL_CSS）で描く。
// 組み立て: RELIST_REPO=<60_furima-relist の場所> node .docs/relist-lp/make_imgs.mjs → 1 ファイルの HTML
// 写すのは .docs/relist-lp/shoot_imgs.py（窓の無い Playwright → relist/img/*.webp）。
// 商品・値段・キーは作り物（キーは契約の例 RLS-A00123-…・本物のキーではない）。サイトの名前・ロゴは出さない。
// 描き方は 60_furima-relist の store/entry.ts（ストアの絵）を写した。拡張のリポは変えない（読むだけ）。

import { BASE_CSS, PANEL_CSS } from "relist-src/ui/styles";
import { renderPanel, type PanelModel } from "relist-src/content/panelView";
import { initialState, type RunState } from "relist-src/core/flow";
import { compareItems } from "relist-src/core/compare";
import { EMPTY_PROGRESS } from "relist-src/content/drivers";
import type { ItemValues } from "relist-src/core/readItemPage";
import { applyVerifyResult, emptyLicense, enterKey, licenseView, type LicenseState } from "relist-src/core/license";
import { LICENSE_UI0, type LicenseUi } from "relist-src/content/licenseUi";

function photo(bg: string, fg: string): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80"><rect width="80" height="80" fill="${bg}"/><path d="M18 52c0-14 10-26 22-26s22 12 22 26z" fill="${fg}"/><rect x="14" y="50" width="52" height="9" rx="3" fill="${fg}" opacity=".8"/><circle cx="40" cy="22" r="6" fill="${fg}"/></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}
const PHOTO = photo("#e9e6e1", "#5b5b60");

const VALUES: ItemValues = {
  photos: ["1", "2", "3", "4"].map((n) => `https://example.invalid/${n}.jpg`),
  name: "ニット帽 チャコールグレー 未使用",
  description: "ご覧いただきありがとうございます。\n一度も使っていないニット帽です。",
  category: "ファッション > 小物 > 帽子 > ニットキャップ",
  features: [],
  brand: "",
  size: "",
  condition: "新品、未使用",
  shippingPayer: "送料込み（出品者負担）",
  shippingMethod: "らくらく便（ネコポス）",
  shippingFromArea: "東京都",
  shippingDuration: "1~2日で発送",
  price: 1200,
};
const T0 = "2026-12-07T10:05:00.000+09:00";
const NOW = Date.parse(T0);
const keep = { takenAt: T0, values: VALUES };
// 契約の例のキー（12_stripe-webhook の .docs/relist-license.md 2 章）。本物のキーではない
const KEY = "RLS-A00123-1-7K2MX-9QW4T-B3N8Z-HD5RC";

function state(p: Partial<RunState>): RunState {
  return { ...initialState(), oldItemId: "m00000000001", keep, updatedAt: T0, ...p };
}
function model(s: RunState, opts: { item?: boolean; license?: LicenseUi } = {}): PanelModel {
  return {
    state: s,
    page: { kind: "item", itemId: "m00000000001" } as PanelModel["page"],
    isOwnItem: true,
    item: opts.item ? { title: VALUES.name, price: VALUES.price, photo: PHOTO } : null,
    busy: null,
    notice: null,
    task: null,
    progress: EMPTY_PROGRESS,
    collapsed: false,
    searching: false,
    license: opts.license,
  };
}

// お試し・ライセンスの様子（裏の relist:license-get の返事と同じ形）
const lic = (s: LicenseState, used: number, ui: Partial<LicenseUi> = {}): LicenseUi => ({ ...LICENSE_UI0, view: licenseView(s, NOW, used), ...ui });
const entered = enterKey(emptyLicense(), KEY, "00000000-0000-4000-8000-000000000001");
const TRIAL3 = lic(emptyLicense(), 0);
const FORM = lic(emptyLicense(), 0, { form: true, input: KEY });
const ON = lic(applyVerifyResult(entered, "ok", NOW), 3);
const OUT = lic(emptyLicense(), 3);
const REFUSED = lic(applyVerifyResult(entered, "invalid_key", NOW), 1);

const same = compareItems(VALUES, VALUES);
const cheaper = compareItems(VALUES, { ...VALUES, price: 1000 });

function sellPage(): string {
  const field = (l: string, v: string) => `<div class="s-field"><span>${l}</span><div class="s-in">${v}</div></div>`;
  return `<div class="sell"><p class="s-head">商品の情報を入力</p>
<div class="s-photos">${[0, 1, 2, 3].map(() => `<img src="${PHOTO}" alt="">`).join("")}</div>
${field("商品名", VALUES.name ?? "")}${field("カテゴリー", VALUES.category ?? "")}${field("商品の状態", VALUES.condition ?? "")}${field("配送料の負担", VALUES.shippingPayer ?? "")}${field("販売価格", "¥1,200")}
<div class="s-submit">出品する</div></div>`;
}

// パネルだけの絵（id・パネルの中身・切る高さ＝無ければ全部）
const PANELS: { id: string; html: string; crop?: number }[] = [
  { id: "panel-start", html: renderPanel(model(initialState(), { item: true, license: TRIAL3 })) },
  { id: "step-1", html: renderPanel(model(state({ phase: "kept" }))), crop: 520 },
  { id: "step-2", html: renderPanel(model(state({ phase: "paused", oldPaused: true }))), crop: 520 },
  { id: "step-3", html: renderPanel(model(state({ phase: "checked", oldPaused: true, newItemId: "m00000000002", compare: cheaper }))), crop: 520 },
  { id: "key-form", html: renderPanel(model(initialState(), { item: true, license: FORM })) },
  { id: "key-on", html: renderPanel(model(initialState(), { item: true, license: ON })) },
  { id: "trial-out", html: renderPanel(model(initialState(), { item: true, license: OUT })) },
  { id: "key-refused", html: renderPanel(model(initialState(), { item: true, license: REFUSED })) },
  { id: "done", html: renderPanel(model(state({ phase: "done", oldPaused: true, oldDeleted: true, newItemId: "m00000000002", compare: same }))) },
];

const PAGE_CSS = `
body { margin: 0; background: #fff; font-family: "Noto Sans JP", "BIZ UDPGothic", "Yu Gothic UI", "Meiryo", sans-serif; }
.cut { width: 372px; padding: 16px; background: #eeeef0; box-sizing: border-box; }
.cut .panel { position: static; max-height: none; overflow: visible; }
.cut.crop { position: relative; overflow: hidden; }
.cut.crop::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 72px; background: linear-gradient(rgba(238,238,240,0), #eeeef0 85%); }
.win-shot { width: 1280px; height: 720px; position: relative; overflow: hidden; background: #eeeef0; }
.win { position: absolute; left: 40px; right: 40px; top: 36px; bottom: 0; background: #fff; border-radius: 12px 12px 0 0; box-shadow: 0 10px 40px -10px #0003; overflow: hidden; }
.win .bar { height: 34px; background: #e2e2e6; display: flex; align-items: center; gap: 7px; padding: 0 14px; }
.win .bar i { width: 11px; height: 11px; border-radius: 50%; background: #c6c6cc; }
.win .bar span { margin-left: 14px; width: 360px; height: 18px; border-radius: 9px; background: #f6f6f7; }
.view { position: absolute; top: 34px; left: 0; right: 0; bottom: 0; }
.view .root .panel { position: absolute; top: 18px; right: 18px; max-height: calc(100% - 18px); overflow: hidden; }
.sell { width: 700px; padding: 22px 50px; display: grid; gap: 11px; }
.s-head { margin: 0 0 4px; font-size: 20px; font-weight: 700; text-align: center; }
.s-photos { display: flex; gap: 10px; }
.s-photos img { width: 74px; height: 74px; border-radius: 4px; }
.s-field { display: grid; gap: 5px; font-size: 13px; font-weight: 700; }
.s-in { font-weight: 400; padding: 9px 12px; border: 1px solid #ddd; border-radius: 4px; background: #fafafa; font-size: 14px; }
.s-submit { margin-top: 6px; padding: 12px; text-align: center; border-radius: 4px; background: #4a4a50; color: #fff; font-weight: 700; }
`;

document.head.insertAdjacentHTML("beforeend", `<style>${BASE_CSS}${PANEL_CSS.replace(":host { all: initial; }", "")}${PAGE_CSS}</style>`);
document.body.innerHTML =
  PANELS.map(
    (p) =>
      `<section class="cut${p.crop ? " crop" : ""}" id="${p.id}"${p.crop ? ` style="height:${p.crop}px"` : ""}><div class="root"><aside class="panel">${p.html}</aside></div></section>`,
  ).join("") +
  // 紹介動画の置き場の絵（出品画面に入れ終わった所）
  `<section class="win-shot" id="video-poster"><div class="win"><div class="bar"><i></i><i></i><i></i><span></span></div><div class="view">${sellPage()}<div class="root"><aside class="panel">${renderPanel(model(state({ phase: "paused", oldPaused: true })))}</aside></div></div></div></section>`;

// Version History
// ver1.0 (2026-12-16): 新規。パネルだけの絵 9 枚（始める前＋お試しの行・3 段・キーの欄・有効・使い切り・断り・出し直しました）と動画の置き場の絵 1 枚。
//   左の作り物の出品画面の「出品する」は灰色（販売ページにサイトの色を持ち込まない）
