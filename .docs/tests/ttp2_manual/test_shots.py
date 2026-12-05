"""TTP2 手順書: 絵のファイルがそろっているか（ふだんは一覧を出すだけ・`--release` のときだけ落とす）。

    uv run --no-project --with pytest pytest .docs/tests/ttp2_manual -k shots -s            # 足りない絵の一覧
    uv run --no-project --with pytest pytest .docs/tests/ttp2_manual -k shots --release     # 配る前（足りなければ落ちる）
"""
from __future__ import annotations

import pytest


def test_shot_files_present(built, request):
    missing = built["missing"]
    if missing:
        lines = [f"  {m['file']}  （{m['page']}）" for m in missing]
        msg = f"足りない絵 {len(missing)} 枚:\n" + "\n".join(lines)
        print("\n" + msg)
        if request.config.getoption("--release"):
            pytest.fail(msg)
