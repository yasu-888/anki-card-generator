# AGENTS

AI がこのリポジトリで作業するときのルール。

`private/` がある clone が正本（作業場）。public の repo はそこから `private/bin/publish.sh` で書き出すだけなので、`private/` が無い clone では編集しない。

## 正本（code-as-spec）

- 正本はソースコード（`main.py`, `app/`）、テスト（`tests/`）、型・スキーマ（`app/schemas.py`）、コード近くの why コメント。
- ドキュメントとコードが矛盾したら、コードとテストを正とする。
- `docs/` は入口・全体像のみ。実装のたびに追従更新する義務はない。
- 実装計画ドキュメントは一時的な作業メモであり、実装後に追従更新しない。不要になったら削除してよい。

## ドキュメントの役割

- `README.md` — 導入・ローカルテスト・デプロイ手順の入口。
- `docs/flow-diagram.md` — iOS ショートカット〜Obsidian〜Anki を含む外部システム連携の全体像（コードから復元できない範囲のみ）。内部処理の正本は `main.py` / `app/`。
- `ios_shortcut_only/` — iOS ショートカット単体運用向けに貼り付けるプロンプトとスキーマの複製。正本は `app/prompting.py` と `app/schemas.py`。自動同期はしない。プロンプトやスキーマを変更したとき、単体運用も更新したい場合だけ手動で再生成する。

## コメント方針

- コードから読み取れない情報（設計判断、採用 OSS、外部仕様の罠、障害由来の制約、数値の根拠）は該当コードの近くにコメントで残す。
- well-named identifier と型で読める what コメントは書かない。
- 既存の why コメントを「冗長」として消さない。code-as-spec ではコメントが正本の一部。
- TODO / FIXME は外す条件を併記できるものだけ書く。

## 検証

- テスト: `uv run pytest`（外部 API はモック済み、ネットワーク不要）
- 依存変更時: `uv export --format requirements-txt --no-dev > requirements.txt` を忘れない（Cloud Run buildpack は pyproject 非対応。詳細は README）。
