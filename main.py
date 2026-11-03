"""Cloud Run Functions のエントリポイント。

Cloud Run の buildpack デプロイの都合で、エントリポイントを含む main.py は
リポジトリ直下に置く必要がある。責務は app/ パッケージへ分割し、ここは
HTTP の入出力とオーケストレーションだけを担う thin entrypoint に保つ。
"""

import threading
from concurrent.futures import ThreadPoolExecutor

import functions_framework

# requests を main 名前空間へ取り込む。テストが patch("main.requests.post") で
# Notion 呼び出しをモックするため、参照を残す（app.notion も同じ module を共有する）。
import requests  # noqa: F401
from flask import jsonify

from app.audio import generate_audio_clip
from app.auth import is_authorized
from app.env import env_bool
from app.formatting import (
    create_anki_template,
    create_formatted_data,
    generate_unique_file_name,
    split_example_sentence,
)
from app.gemini import GeminiClient, analysis_words_by_gemini
from app.notion import save_to_notion
from app.prompting import create_prompt
from app.schemas import WordAnalysis

__all__ = [
    "GeminiClient",
    "WordAnalysis",
    "analysis_words_by_gemini",
    "create_anki_template",
    "create_formatted_data",
    "create_prompt",
    "generate_audio_clip",
    "generate_unique_file_name",
    "main_function",
    "save_to_notion",
    "split_example_sentence",
]


@functions_framework.http
def main_function(request):
    try:
        if not is_authorized(request):
            return jsonify({"error": "unauthorized"}), 401

        if not request.is_json:
            return jsonify({"error": "Unsupported Media Type"}), 415

        request_dict = request.get_json()

        if not all(
            key in request_dict
            for key in ["target_deck_name", "sentence", "word", "tag"]
        ):
            return jsonify({"error": "Missing required fields"}), 400

        target_deck_name = request_dict["target_deck_name"]
        sentence = request_dict["sentence"]
        word = request_dict["word"]
        tag = request_dict["tag"]

        unique_file_name = generate_unique_file_name(word)
        prompt = create_prompt(sentence, word, tag)

        # Gemini 分析と元文章の音声生成を並列実行する。
        with ThreadPoolExecutor() as executor:
            future_gemini = executor.submit(analysis_words_by_gemini, prompt)
            future_audio = executor.submit(
                generate_audio_clip, sentence, unique_file_name
            )

            response_dict = future_gemini.result()
            audio_base64, audio_embed = future_audio.result()

            # 例文の英語部分だけを音声化する（日本語訳は読み上げない）。
            example_sentence = response_dict.get("example_sentence", "")
            ex_sentence_english, _ = split_example_sentence(example_sentence)

            future_ex_audio = executor.submit(
                generate_audio_clip, ex_sentence_english, f"{unique_file_name}-example"
            )
            ex_audio_base64, ex_audio_embed = future_ex_audio.result()

        formatted_data = create_formatted_data(
            target_deck_name,
            sentence,
            word,
            unique_file_name,
            response_dict,
            ex_audio_base64,
            ex_audio_embed,
        )

        anki_template = create_anki_template(formatted_data, word, tag, audio_embed)

        # USE_NOTION が真のときだけ Notion 保存をバックグラウンドスレッドで実行し、
        # レスポンスを待たせない。
        if env_bool("USE_NOTION", "false"):
            threading.Thread(
                target=save_to_notion,
                args=(formatted_data, sentence, word, tag),
                daemon=True,
            ).start()

        result_dict = formatted_data.copy()
        result_dict["sentence"] = sentence
        result_dict["word"] = word
        result_dict["tag"] = tag
        result_dict["unique_file_name"] = unique_file_name
        result_dict["audio_base64"] = audio_base64
        result_dict["audio_embed"] = audio_embed
        result_dict["anki_template"] = anki_template

        return jsonify(result_dict), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
