"""トップと共通フッターのリンクが生きているかを確かめる（読むだけ・決済はたどらない）。

使い方: uv run --no-project python tests/top/links_check.py [--base https://market.youpapatools.com/]
"""
from __future__ import annotations

import argparse
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUY = "https://stripe-webhook-r260221-01.web.app/api/buy/"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):  # noqa: D102
        return None


def status(url: str, follow: bool = True) -> int:
    op = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    try:
        with op.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://market.youpapatools.com/")
    base = ap.parse_args().base
    jsx = (ROOT / "components-amazon.jsx").read_text(encoding="utf-8").split("// ─── Logo")[0]
    foot = (ROOT / "assets/js/market-footer.js").read_text(encoding="utf-8").split("var LOGO")[0]
    urls = set(re.findall(r"'(https://[^']+)'", jsx + foot))
    urls |= {base + p for p in re.findall(r"(?:B\(|M \+ )'([a-z0-9-]+/)'", jsx + foot)}
    ng = 0
    todo = sorted(urls)
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(status, todo))
    for u, s in zip(todo, got):
        ng += s != 200
        print(("OK  " if s == 200 else "NG  ") + f"{s} {u}")
    for sku in ("spike_base", "relist_base", "hasshin_set_base"):
        s = status(BUY + sku, follow=False)
        ng += s != 303
        print(("OK  " if s == 303 else "NG  ") + f"{s} 決済 {sku}")
    print("NG %d 件" % ng if ng else "すべて OK")
    return 1 if ng else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

# Version History
# - ver1.0 (2026-12-23): 新規（トップに 7 つ足したとき）
# - ver1.1 (2027-01-02): 発信セットの購入 URL を足した（本番の商品ができてから回す。前に回すと 404 が 10 分残る）
