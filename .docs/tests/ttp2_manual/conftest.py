"""TTP2 手順書（ttp2/**）のテストの共通部品。

- `built`: scripts/ttp2_manual/build.py を呼んで ttp2/**/index.html を書き出し、その結果（ページの一覧・足りない絵）を返す
- `pages`: 書き出した HTML を小さな木（Node）にしたもの。{住所: Page}
- `--release`: 絵のファイルが足りないときに落とす（ふだんは一覧を出すだけ）

実行:
    uv run --no-project --with pytest pytest .docs/tests/ttp2_manual
    uv run --no-project --with pytest --with playwright==1.64.1 pytest .docs/tests/ttp2_manual   # 画面の検査も
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
BUILD_PY = REPO / "scripts" / "ttp2_manual" / "build.py"
SITE = REPO / "ttp2"

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


def pytest_addoption(parser):
    parser.addoption("--release", action="store_true", default=False,
                     help="絵のファイルが 1 枚でも足りなければ落とす")


class Node:
    def __init__(self, tag: str, attrs: dict, parent: "Node | None"):
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: list = []  # Node か str

    @property
    def classes(self) -> list[str]:
        return (self.attrs.get("class") or "").split()

    def walk(self):
        yield self
        for c in self.children:
            if isinstance(c, Node):
                yield from c.walk()

    def find_all(self, pred) -> list["Node"]:
        return [n for n in self.walk() if pred(n)]

    def by_class(self, cls: str) -> list["Node"]:
        return self.find_all(lambda n: cls in n.classes)

    def by_tag(self, tag: str) -> list["Node"]:
        return self.find_all(lambda n: n.tag == tag)

    def by_id(self, id_: str) -> "Node | None":
        for n in self.walk():
            if n.attrs.get("id") == id_:
                return n
        return None

    def text(self, skip_classes: tuple[str, ...] = ()) -> str:
        out = []
        for c in self.children:
            if isinstance(c, str):
                out.append(c)
            elif not any(k in c.classes for k in skip_classes) and c.tag not in ("script", "style"):
                out.append(c.text(skip_classes))
        return re.sub(r"\s+", " ", "".join(out)).strip()

    def raw_text(self) -> str:
        return "".join(c if isinstance(c, str) else c.raw_text() for c in self.children)


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs}, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, {k: (v if v is not None else "") for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def parse_html(text: str) -> Node:
    b = _Builder()
    b.feed(text)
    b.close()
    return b.root


class Page:
    def __init__(self, url: str, file: Path, data: dict):
        self.url = url            # 例: "/ttp2/" "/ttp2/tree/"
        self.file = file
        self.data = data          # ページの JSON
        self.html = file.read_text(encoding="utf-8")
        self.root = parse_html(self.html)

    @property
    def main(self) -> Node:
        return self.root.by_tag("main")[0]


def _load_build():
    spec = importlib.util.spec_from_file_location("ttp2_manual_build", BUILD_PY)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclass が自分のモジュールを引けるように
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def build_mod():
    return _load_build()


@pytest.fixture(scope="session")
def built(build_mod):
    return build_mod.build(release=False)


@pytest.fixture(scope="session")
def site_data(build_mod):
    return json.loads((BUILD_PY.parent / "site.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def pages(built, build_mod) -> dict[str, Page]:
    out = {}
    for p in built["pages"]:
        out[p["url"]] = Page(p["url"], Path(p["file"]), p["data"])
    return out


@pytest.fixture(scope="session")
def top(pages) -> Page:
    return pages["/ttp2/"]
