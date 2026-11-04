"""コードが読む環境変数名を、ソースから拾う。

デプロイ設定（cloudbuild.yaml）とローカルのサンプル（.env.example）の両方を、この集合と比べる。
名前の一覧をテストに書き写すと、それ自体が手で同期する 3 つ目の写しになるため、毎回ソースから作る。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# os.environ.get("X") / os.environ["X"] と、必須変数のヘルパー _required("X")・真偽値の env_bool("X") を拾う。
_READ_PATTERNS = [
    re.compile(r"""os\.environ\.get\(\s*["']([A-Z][A-Z0-9_]*)["']"""),
    re.compile(r"""os\.environ\[\s*["']([A-Z][A-Z0-9_]*)["']\s*\]"""),
    re.compile(r"""_required\(\s*["']([A-Z][A-Z0-9_]*)["']"""),
    re.compile(r"""env_bool\(\s*["']([A-Z][A-Z0-9_]*)["']"""),
]


def names_read_by_code():
    names = set()
    for path in [ROOT / "main.py", *(ROOT / "app").glob("*.py")]:
        source = path.read_text(encoding="utf-8")
        for pattern in _READ_PATTERNS:
            names.update(pattern.findall(source))
    return names
