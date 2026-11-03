import json
import os
import threading

from google import genai

from app.schemas import WordAnalysis


# シングルトンパターンで Gemini API クライアントを初期化する。
# Cloud Run のインスタンス内で複数リクエストが並列に走るため、二重チェックロックで
# クライアント生成を一度だけに抑える。
class GeminiClient:
    _instance = None
    _model = None
    _lock = threading.Lock()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:  # 二重チェックロック
                    gemini_api_key = os.environ.get(
                        "GEMINI_API_KEY", "your-gemini-api-key-here"
                    )
                    cls._instance = genai.Client(api_key=gemini_api_key)
                    cls._model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
        return cls._instance, cls._model


def analysis_words_by_gemini(prompt):
    gemini_client, gemini_model = GeminiClient.get_instance()

    response = gemini_client.models.generate_content(
        model=gemini_model,
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_schema": WordAnalysis,
        },
    )

    response_parsed: WordAnalysis = response.parsed
    response_dict_str = response_parsed.model_dump_json(indent=2)
    return json.loads(response_dict_str)
