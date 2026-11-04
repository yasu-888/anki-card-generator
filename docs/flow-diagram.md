# Anki Card Generator - システム全体像

iOS ショートカット〜Obsidian〜Anki を含む外部システム連携の全体像。
このリポジトリのコードからは復元できない範囲（ショートカット・Obsidian プラグイン・Anki との連携）だけをここに残す。
Cloud Run Functions 内部の処理フローの正本は `main.py` / `app/` とテスト（`tests/`）。

## 全体の流れ（概要）

```mermaid
flowchart LR
    Photo[カメラロールで<br/>画像選択] --> Share[共有メニューから<br/>iOSショートカット起動]

    Share --> Input[sentence, word, tag入力]

    Input --> CloudRun[Cloud Run Functions<br/>Gemini API + 音声生成]

    CloudRun --> Response[レスポンス受信<br/>Ankiカード + 音声データ]

    Response --> Obsidian[Obsidian<br/>ノート作成]
    CloudRun -.USE_NOTION=true.-> Notion[Notion<br/>データベース保存<br/>Cloud Run がバックグラウンドで保存]

    Obsidian --> AnkiSync[Obsidian_to_Anki<br/>プラグイン]

    AnkiSync --> Anki[Ankiアプリ<br/>カード学習]

    style Photo fill:#d4f1f4,stroke:#333,stroke-width:2px
    style Share fill:#d4f1f4,stroke:#333,stroke-width:2px
    style Input fill:#d4f1f4,stroke:#333,stroke-width:2px
    style CloudRun fill:#ffe1e1,stroke:#333,stroke-width:3px
    style Response fill:#e1ffe1,stroke:#333,stroke-width:2px
    style Obsidian fill:#f0e6ff,stroke:#333,stroke-width:3px
    style Notion fill:#f5f5f5,stroke:#999,stroke-width:2px,stroke-dasharray: 5 5
    style AnkiSync fill:#f0e6ff,stroke:#333,stroke-width:2px
    style Anki fill:#c8e6c9,stroke:#333,stroke-width:3px
```

## ショートカットを含む一連の流れ

```mermaid
sequenceDiagram
    participant iOS as iOSショートカット
    participant CloudRun as Cloud Run
    participant Obsidian as Obsidian

    iOS->>iOS: sentence, word, tag入力
    iOS->>CloudRun: HTTPリクエスト送信
    Note over CloudRun: 単語分析 + 音声生成 + 整形<br/>（内部処理は main.py / app/ を参照）
    CloudRun-->>iOS: レスポンス返却<br/>Ankiカード + 音声データ

    iOS->>Obsidian: ノート作成
    iOS->>Obsidian: 音声ファイル保存（2ファイル）

    Note over iOS,Obsidian: 全体処理時間: 約5-10秒
```
