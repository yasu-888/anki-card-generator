# Anki カードジェネレーター

## 概要

iOSショートカットによって、iPhoneから[Anki](https://apps.ankiweb.net/)カードを自動で生成するツールです。
ショートカットも含めたシステム全体像は [docs/flow-diagram.md](docs/flow-diagram.md) を参照してください。

## 処理フロー

```mermaid
flowchart TD
    Start([Cloud Run Functions<br/>リクエスト受信]) --> CreatePrompt[Geminiへのプロンプト作成]

    CreatePrompt --> ParallelProcessing[並列処理開始]

    ParallelProcessing --> GeminiAPI[Gemini APIで単語分析<br/>Ankiカード項目情報を作成]
    ParallelProcessing --> AudioGen1[音声生成①<br/>元の文章の音声]

    GeminiAPI --> MergeData[分析結果の統合]
    AudioGen1 --> MergeData

    MergeData --> AudioGen2[音声生成②<br/>例文の音声]

    AudioGen2 --> FormatData[データフォーマット<br/>Ankiカード形式に整形]

    FormatData --> ReturnResponse[Cloud Run Functions<br/>レスポンス返却<br/>Ankiカード + 音声データ]

    FormatData -.USE_NOTION=true.-> NotionSave[Notionへ保存<br/>バックグラウンド処理]

    style Start fill:#e1f5ff,stroke:#333,stroke-width:2px
    style GeminiAPI fill:#ffe1e1,stroke:#333,stroke-width:2px
    style AudioGen1 fill:#fff4e1,stroke:#333,stroke-width:2px
    style AudioGen2 fill:#fff4e1,stroke:#333,stroke-width:2px
    style ReturnResponse fill:#e1ffe1,stroke:#333,stroke-width:2px
    style NotionSave fill:#f5f5f5,stroke:#999,stroke-width:2px,stroke-dasharray: 5 5
```

## 主な機能

**生成される情報**

- 意訳・正確な訳、発音記号（IPA）、品詞、英英定義
- 類義語・対義語、例文、覚え方のコツ
- スラング・イディオム・熟語の説明
- IT/マーケティング専門用語、日本での使われ方
- 音声データ（センテンス + 例文）、Obsidianリンク、動画検索リンク
- 頻出度評価（★1〜5）による自動デッキ振り分け
  - ★★★★★ → `Immersion::01-Frequent`
  - ★★★/★★★★ → `Immersion::02-Common`
  - ★/★★ → `Immersion::03-Rare`

---

## プロジェクト構成

- **main.py** — Cloud Run Functions のエントリポイント
- **app/** — 実装本体（Gemini API による単語分析、[gTTS](https://github.com/pndurette/gTTS) による音声生成、Anki/Notion データベースへの整形と保存、API キーの照合）
- **tests/** — 振る舞いテスト（`uv run pytest` で実行）
- **AnkiCardDesign/** — 生成したカードを表示する Anki のノートタイプ用テンプレート（表面・裏面の HTML）
- **ios_shortcut_only/** — Cloud Run を使わず、iOS ショートカットから直接 Gemini を呼ぶ場合の貼り付け用素材（[README](ios_shortcut_only/README.md)）

iOS ショートカット本体はこのリポジトリでは配布していません。ショートカットの「URL の内容を取得」で、
下の[リクエストのテスト](#4-リクエストのテスト)と同じ JSON とヘッダーを POST し、返ってきた `anki_template` と音声（`audio_base64`）を Obsidian に保存する構成です。

---

## 認証・費用・データの扱い

- **認証**: 関数は iOS ショートカットから呼ぶため URL を公開します（`--allow-unauthenticated`）。その代わり、
  `Authorization: Bearer <API キー>` が環境変数 `CARD_GENERATOR_API_KEY` と一致しない呼び出しは 401 で拒否します。
  キーが無いと、URL を知った誰でも Gemini の呼び出し（課金）を起こせます。キーは他人に渡さないでください。
- **費用**: Cloud Run・Cloud Build・Secret Manager の利用料がかかります。Gemini は無料枠の API キーを先に使い、
  無料枠を使い切ったり失敗したりしたときだけ、実行サービスアカウントの権限で Agent Platform（旧 Vertex AI）の Gemini を
  従量課金で呼びます（[Gemini API の料金](https://ai.google.dev/gemini-api/docs/pricing)、
  [Agent Platform の料金](https://cloud.google.com/vertex-ai/generative-ai/pricing)）。
- **データ**: 入力した文章と単語は Gemini API に送られます。無料枠（Unpaid Services）では、送った内容と応答が
  Google の製品改善に使われ、人が読むことがあります（[Gemini API Additional Terms of Service](https://aistudio.google.com/docs/terms)）。
  音声は gTTS が Google 翻訳の読み上げに文章を送って作ります。Notion を使う場合は、生成したカードの内容が Notion に保存されます。

---

## 導入方法

### 前提条件

1. **Google Cloudのプロジェクトを作成済み**
   - [Google Cloud](https://cloud.google.com/) から作成

2. **gcloud CLIインストール済み**
   - [Install the gcloud CLI](https://docs.cloud.google.com/sdk/docs/install)

3. **Gemini APIキーを作成済み**
   - [Google AI Studio](https://aistudio.google.com/api-keys)でAPIキーを取得
   - 無料枠にするには、課金を有効にしていない project で発行する（課金のある project で発行したキーは有料枠になる。
     [Billing](https://ai.google.dev/gemini-api/docs/billing)）

### ローカルテスト

#### 1. 依存関係のインストール

Python は **3.12 系** を使用してください（Cloud Run の `python312` と一致させるため）。

```bash
uv sync
```

#### 2. 環境変数の設定

```bash
export GEMINI_API_KEY=[取得したAPIキー]
export GEMINI_MODEL=gemini-2.0-flash
export CARD_GENERATOR_API_KEY=[呼び出し側と共有する任意の文字列]
```

#### 3. ローカルサーバーの起動

```bash
uv run functions-framework --target=main_function --debug
```

#### 4. リクエストのテスト

```bash
curl -X POST http://localhost:8080/ \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $CARD_GENERATOR_API_KEY" \
  -d '{
    "target_deck_name": "Immersion",
    "sentence": "This is a test sentence.",
    "word": "test",
    "tag": "Other"
  }'
```

自動テストの実行：

```bash
uv run pytest
```

### デプロイ手順

デプロイ設定の正本は [cloudbuild.yaml](cloudbuild.yaml) です。Notion への保存を有効にした構成なので、
Notion を使わない場合は `USE_NOTION=false` にしてください（`NOTION_*` は読まれなくなります）。

1. 実行サービスアカウントを作り、Agent Platform を呼ぶ権限を付ける。

   ```bash
   gcloud iam service-accounts create anki-card-generator
   gcloud projects add-iam-policy-binding [PROJECT_ID] \
     --member=serviceAccount:anki-card-generator@[PROJECT_ID].iam.gserviceaccount.com --role=roles/aiplatform.user
   ```

2. Secret Manager に secret を作り、実行サービスアカウントに secret ごとの `roles/secretmanager.secretAccessor` を付ける。
   名前を変える場合は `cloudbuild.yaml` の `--set-secrets` も合わせる。
   - `gemini-free-api-key`: Gemini の API キー
   - `notion-api-key`: Notion インテグレーションのトークン
   - `anki-card-generator`: 呼び出し側（iOS ショートカット）と共有する API キー。ランダムな値にする:

     ```bash
     head -c 32 /dev/urandom | base64 | tr -d '\n=+/' | gcloud secrets create anki-card-generator --data-file=-
     ```

3. 依存関係を変更した場合は、`requirements.txt` を更新する（Cloud Run の buildpack は `pyproject.toml` に対応しておらず、`requirements.txt` を読むため）。

   ```bash
   uv export --format requirements-txt --no-dev > requirements.txt
   ```

4. デプロイする。

   ```bash
   gcloud builds submit --config cloudbuild.yaml \
     --substitutions=_NOTION_DB_ID=[NotionデータベースID],_RUNTIME_SERVICE_ACCOUNT=anki-card-generator@[PROJECT_ID].iam.gserviceaccount.com
   ```

   Cloud Build を動かすサービスアカウント（既定は Compute Engine の既定のサービスアカウント）に、
   実行サービスアカウントへの `roles/iam.serviceAccountUser` が要ります。

5. サービスの URL を取得し、iOS ショートカットで使う。リクエストには
   `Authorization: Bearer [anki-card-generator の値]` ヘッダーを付ける。

   ```bash
   gcloud run services describe anki-card-generator --region=asia-northeast1 --format="value(status.url)"
   ```

---

## Notionを使用する場合

以下の追加設定をすることで、生成したカード情報をNotionデータベースにも保存することができます。

### 前提条件

1. **Notionインテグレーションの作成**
   - [Notion Integrations](https://www.notion.so/my-integrations) でインテグレーションを作成
   - APIトークンを取得

2. **Notionデータベースの作成と接続**
   - Notionでデータベースを作成
   - データベースにインテグレーションを接続
   - データベースIDを取得（URLの末尾の32文字）

3. **データベースプロパティの設定**

   以下のプロパティ（フィールド）を作成してください：

   | フィールド名    | タイプ       | 説明                       |
   | --------------- | ------------ | -------------------------- |
   | Word            | Title        | 単語（タイトルフィールド） |
   | Sentence        | Rich Text    | 元の文章                   |
   | Tags            | Multi-select | タグ                       |
   | NaturalJapanese | Rich Text    | 自然な日本語訳             |
   | Japanese        | Rich Text    | 正確な日本語訳             |
   | Idioms          | Rich Text    | イディオム                 |
   | Slang           | Rich Text    | スラング                   |
   | RatingNum       | Number       | 頻度レーティング（数値）   |
   | Rating          | Select       | 頻度レーティング（星）     |
   | Definition      | Rich Text    | 英語の定義                 |
   | JapaneseMeaning | Rich Text    | 日本語の意味               |
   | IPA             | Rich Text    | 発音記号                   |
   | PartOfSpeech    | Select       | 品詞                       |
   | ExampleSentence | Rich Text    | 例文                       |
   | ≈ synonyms      | Rich Text    | 類義語                     |
   | ↔︎ antonyms      | Rich Text    | 対義語                     |
   | Core            | Rich Text    | 核となる意味               |
   | MemoryAids      | Rich Text    | 記憶のヒント               |
   | JapaneseUsage   | Rich Text    | 日本語での使用例           |
   | Terminology     | Rich Text    | 専門用語                   |
   | Obsidian        | URL          | Obsidianリンク             |
   | Movie           | URL          | PlayPhrase.meリンク        |
   | AnkiDeck        | Rich Text    | Ankiデッキ名               |
   | id              | Rich Text    | ジョブID                   |

### ローカルテスト（Notion使用時）

環境変数に以下を追加：

```bash
export GEMINI_API_KEY=[取得したAPIキー]
export GEMINI_MODEL=gemini-2.0-flash
export CARD_GENERATOR_API_KEY=[呼び出し側と共有する任意の文字列]
export USE_NOTION=true
export NOTION_TOKEN=[取得したNotionトークン]
export NOTION_DB_ID=[NotionデータベースID]
```

### デプロイ（Notion使用時）

[デプロイ手順](#デプロイ手順)のとおりです。トークンは `notion-api-key`、データベース ID は秘密ではないので
substitutions の `_NOTION_DB_ID` で渡します。

---

## ライセンス

[MIT License](LICENSE)。`AnkiCardDesign/` と `ios_shortcut_only/` のテンプレート・プロンプトも対象です。
