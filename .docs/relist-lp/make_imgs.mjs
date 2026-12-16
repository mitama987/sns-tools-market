// img_entry.ts を 1 ファイルの HTML にまとめる（外の読み込みなし）。拡張のリポ（60_furima-relist）は読むだけ。
// 使い方（11_Market の一番上で）:
//   RELIST_REPO=<60_furima-relist の場所> node .docs/relist-lp/make_imgs.mjs <出す HTML の道>
// esbuild は拡張のリポの node_modules の物を借りる（このリポには node_modules が無い）。
import { createRequire } from "node:module";
import { writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const repo = process.env.RELIST_REPO;
const out = process.argv[2];
if (!repo || !out) {
  console.error("RELIST_REPO（拡張のリポの場所）と、出す HTML の道を渡してください");
  process.exit(2);
}
const here = dirname(fileURLToPath(import.meta.url));
const { build } = createRequire(join(resolve(repo), "package.json"))("esbuild");
const r = await build({
  entryPoints: [join(here, "img_entry.ts")],
  bundle: true,
  write: false,
  format: "iife",
  target: "chrome116",
  charset: "utf8",
  alias: { "relist-src": join(resolve(repo), "src") },
  nodePaths: [join(resolve(repo), "node_modules")],
});
const js = r.outputFiles[0].text.replace(/<\/script/g, "<\\/script");
writeFileSync(out, `<!doctype html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n<title>メルカリ再出品: 販売ページの絵</title>\n</head>\n<body>\n<script>\n${js}\n</script>\n</body>\n</html>\n`);
console.log(out);

// Version History
// ver1.0 (2026-12-16): 新規。販売ページ・手引きの絵の元を 1 ファイルの HTML に
