import os

import requests


def save_to_notion(json_data, sentence, word, tag):
    NOTION_TOKEN = os.environ.get("NOTION_TOKEN")
    NOTION_DB_ID = os.environ.get("NOTION_DB_ID")

    # 環境変数の必須チェック
    if not NOTION_TOKEN or not NOTION_DB_ID:
        print("Warning: NOTION_TOKEN or NOTION_DB_ID not set. Skipping Notion save.")
        return None

    url = "https://api.notion.com/v1/pages/"
    headers = {
        "Content-Type": "application/json",
        "Notion-Version": "2022-02-22",
        "Authorization": f"Bearer {NOTION_TOKEN}",
    }

    # ペイロードの構築
    payload = {
        "parent": {"database_id": NOTION_DB_ID},
        "properties": {
            "Sentence": {
                "rich_text": [{"type": "text", "text": {"content": sentence}}]
            },
            "Word": {"title": [{"type": "text", "text": {"content": word}}]},
            "Tags": {"multi_select": [{"name": tag}]},
            "NaturalJapanese": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {
                            "content": json_data.get("contextual_translation", "")
                        },
                    }
                ]
            },
            "Japanese": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("precise_translation", "")},
                    }
                ]
            },
            "Idioms": {
                "rich_text": [
                    {"type": "text", "text": {"content": json_data.get("idioms", "")}}
                ]
            },
            "Slang": {
                "rich_text": [
                    {"type": "text", "text": {"content": json_data.get("slang", "")}}
                ]
            },
            "RatingNum": {"number": json_data.get("frequency_rating", None)},
            "Rating": {"select": {"name": json_data.get("rating_star", "")}},
            "Definition": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("english_definition", "")},
                    }
                ]
            },
            "JapaneseMeaning": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("japanese_meaning", "")},
                    }
                ]
            },
            "IPA": {
                "rich_text": [
                    {"type": "text", "text": {"content": json_data.get("ipa", "")}}
                ]
            },
            "PartOfSpeech": {"select": {"name": json_data.get("part_of_speech", "")}},
            "ExampleSentence": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {
                            "content": json_data.get("ex_sentence_english", "")
                            + "( "
                            + json_data.get("ex_sentence_japanese", "")
                            + ")"
                        },
                    }
                ]
            },
            "≈ synonyms": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("synonyms_str", "")},
                    }
                ]
            },
            "↔︎ antonyms": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("antonyms_str", "")},
                    }
                ]
            },
            "Core": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("core_meaning", "")},
                    }
                ]
            },
            "MemoryAids": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("memory_aids", "")},
                    }
                ]
            },
            "JapaneseUsage": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("japanese_usage", "")},
                    }
                ]
            },
            "Terminology": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("terminology", "")},
                    }
                ]
            },
            "Obsidian": {"url": json_data.get("obsidian_uri", None)},
            "Movie": {"url": json_data.get("playphrase_me_url", None)},
            "AnkiDeck": {
                "rich_text": [
                    {
                        "type": "text",
                        "text": {"content": json_data.get("target_deck", "")},
                    }
                ]
            },
            "id": {
                "rich_text": [
                    {"type": "text", "text": {"content": json_data.get("job_id", "")}}
                ]
            },
        },
    }

    try:
        # Notion はページ作成成功時に 200 系（実際は 200）を返す。2xx を成功とみなす。
        # timeout が無いと Notion 側の遅延でワーカースレッドが無限ブロックし、
        # Cloud Run のインスタンスを長時間占有しうるため明示する。
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        if not response.ok:
            print(f"Notion API error: {response.text}")
            return None
        return response.json()
    except Exception as e:
        print(f"Notion API request error: {str(e)}")
        return None
