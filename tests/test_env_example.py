"""ローカル用のサンプル .env.example が、コードの読む環境変数と食い違わないことを確かめる。"""

from tests.env_names import ROOT, names_read_by_code


def _keys(path):
    keys = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            keys.add(line.split("=", 1)[0])
    return keys


def test_サンプルのキーがコードの読む名前と一致する():
    assert _keys(ROOT / ".env.example") == names_read_by_code()
