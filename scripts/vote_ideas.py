"""機能投票の「追加の案」を読む（レイナ用・読むだけ）。

  uv run --no-project python scripts/vote_ideas.py [製品=ttp2] [--env FILE] [--json]

案は Upstash Redis のリスト vote:<製品>:ideas に {at, voter, text} の JSON で古い順に入っている。
鍵は `vercel env pull C:\\Users\\mitam\\.secrets\\market-vote.env` で取った env ファイルから読む（リポジトリの外・commit しない）。
読み取り専用の鍵（KV_REST_API_READ_ONLY_TOKEN）があればそれを使う。
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests' / 'vote'))
from redis_env import Redis, load_env  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('product', nargs='?', default='ttp2')
ap.add_argument('--env')
ap.add_argument('--json', action='store_true', help='1 行 1 件の JSON で出す')
a = ap.parse_args()

sys.stdout.reconfigure(encoding='utf-8')
r = Redis(load_env(a.env), read_only=True)
items = r.cmd('LRANGE', 'vote:%s:ideas' % a.product, 0, -1) or []
if a.json:
    for raw in items:
        print(raw)
    sys.exit(0)
print('%s の追加の案: %d 件' % (a.product, len(items)))
for i, raw in enumerate(items, 1):
    try:
        e = json.loads(raw)
    except ValueError:
        print('%3d. (読めない) %s' % (i, raw))
        continue
    print('%3d. %s  [%s]  %s' % (i, e.get('at', '')[:16].replace('T', ' '), e.get('voter', '')[:8], e.get('text', '')))

# Version History
# ver2.0 (2026-12-07): 新規。GAS のシート「追加の案」の代わり（Upstash Redis のリストを読む）
