"""cloudbuild.yaml のデプロイ設定がコードと食い違わないことを確かめる。

渡し忘れた環境変数は本番で初めて落ち、余分な環境変数はどこからも読まれずに残る。
コードが読む環境変数名を拾い、cloudbuild.yaml が渡す名前と比べる。
"""

import re

import yaml

from tests.env_names import ROOT as _ROOT
from tests.env_names import names_read_by_code


def _step():
    config = yaml.safe_load((_ROOT / "cloudbuild.yaml").read_text(encoding="utf-8"))
    (step,) = config["steps"]
    return step


def _flag(name):
    prefix = f"--{name}="
    values = [arg.removeprefix(prefix) for arg in _step()["args"] if arg.startswith(prefix)]
    return values[0] if values else None


def _pairs(flag):
    value = _flag(flag) or ""
    return {k: v for k, v in (pair.split("=", 1) for pair in value.split(",") if pair)}


def test_同名のCloudRunサービスへmain_functionをデプロイする():
    assert _step()["args"][:3] == ["run", "deploy", "anki-card-generator"]
    source = (_ROOT / "main.py").read_text(encoding="utf-8")
    assert re.search(rf"^def {_flag('function')}\(", source, re.MULTILINE)


def test_渡す環境変数とsecretがコードの読む名前と一致する():
    passed = set(_pairs("set-env-vars")) | set(_pairs("set-secrets"))
    assert passed == names_read_by_code()


def test_secretは共用の名前とアプリ名の1つだけをlatestで参照する():
    assert _pairs("set-secrets") == {
        "GEMINI_API_KEY": "gemini-free-api-key:latest",
        "NOTION_TOKEN": "notion-api-key:latest",
        "CARD_GENERATOR_API_KEY": "anki-card-generator:latest",
    }


def test_iOSショートカットから呼ぶので公開する():
    # 公開する代わりに CARD_GENERATOR_API_KEY で守る。secret を渡すことは上のテストが固定する。
    assert "--allow-unauthenticated" in _step()["args"]


def test_ソースの送信から個人の置き場と認証ファイルを外す():
    ignored = set((_ROOT / ".gcloudignore").read_text(encoding="utf-8").splitlines())
    # gha-creds-*.json は GitHub Actions の auth が作業ディレクトリに置く資格情報。
    # .env はローカルの実値。.gcloudignore があると .gitignore は読まれないので、ここにも要る。
    assert {"private/", "gha-creds-*.json", ".env"} <= ignored
