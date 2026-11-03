# ios_shortcut_only

Cloud Run を経由せず、iOS ショートカットから直接 Gemini API を呼ぶ単体運用向けの貼り付け用素材。

- `prompt_template.md` — ショートカット内に貼るプロンプト（`$SENTENCE` / `$WORD` / `$TAG` を置換して使う）
- `schema.json` — Gemini の structured output 用 JSON スキーマ

正本は `app/prompting.py`（プロンプト）と `app/schemas.py`（スキーマ）。
ここにあるのは手動でエクスポートした複製であり、自動同期はしない。正本を変更したとき、単体運用も更新したい場合だけ手動で再生成する。
