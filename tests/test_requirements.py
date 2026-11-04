"""requirements.txt が uv.lock の本番依存と一致することを確かめる。

Cloud Run の buildpack は pyproject.toml / uv.lock を読まず requirements.txt だけを入れる。
書き出しを忘れると、テストは uv.lock の版で通るのに本番は古い requirements.txt の版で動く
（開発用の依存が本番に混ざったこともある）。
"""

import subprocess

from tests.env_names import ROOT


def _without_header(text):
    # 先頭のコメントは書き出したときのコマンドを写すだけなので比べない
    return [line for line in text.splitlines() if not line.startswith("#")]


def test_requirements_txtがuv_lockの本番依存から書き出したものと一致する():
    exported = subprocess.run(
        ["uv", "export", "--format", "requirements-txt", "--no-dev", "--frozen", "--no-header", "--quiet"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    current = (ROOT / "requirements.txt").read_text(encoding="utf-8")

    assert _without_header(current) == _without_header(exported), (
        "uv export --format requirements-txt --no-dev > requirements.txt で書き出し直してください"
    )
