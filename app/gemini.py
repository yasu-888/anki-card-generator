import json
import os
import threading

import google.auth.exceptions
import httpx
from google import genai
from google.genai import errors

from app.schemas import WordAnalysis


def _required(name):
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"必須の環境変数 {name} が未設定です")
    return value


# 経路ごとの Client をインスタンス内で使い回す。Cloud Run では複数リクエストが並列に走るため、
# 生成はロックで一度だけに抑える。
_clients = {}
_lock = threading.Lock()

# 無料枠（Gemini Developer API の API キー）を先に試し、使えなければ実行 SA の権限で
# Agent Platform（旧 Vertex AI）を従量で呼ぶ。有料の API キーは持たない（yasu-sandbox の個人アプリの決まり）。
# global は preview を含む新しいモデルを受けるエンドポイント。
_AGENT_PLATFORM_LOCATION = "global"


def _client(route):
    with _lock:
        if route not in _clients:
            if route == "developer-api":
                _clients[route] = genai.Client(api_key=_required("GEMINI_API_KEY"))
            else:
                _clients[route] = genai.Client(
                    vertexai=True,
                    project=_required("PROJECT_ID"),
                    location=_AGENT_PLATFORM_LOCATION,
                )
        return _clients[route]


# 無料枠の上限を一度踏んだら、このインスタンスの間は Agent Platform を先に呼ぶ。
# 上限は分・日単位で戻るので、次のインスタンスからはまた無料枠を先に試す。
_prefer_agent_platform = False

_QUOTA_WORDS = ("quota", "resource_exhausted", "too many requests", "rate limit", "exceeded")


class UnparsableResponseError(RuntimeError):
    """structured output を解釈できない応答。別の経路なら解釈できる応答が返り得る。"""


def _is_quota_exhausted(error):
    if not isinstance(error, errors.APIError):
        return False
    text = f"{error.status} {error.message}".lower()
    return error.code == 429 or any(word in text for word in _QUOTA_WORDS)


def _can_fall_back(error):
    """経路を変えれば直り得る失敗か。400・404 のような依頼そのものの誤りは別の経路でも直らない。"""
    if isinstance(error, errors.APIError):
        return error.code in (403, 429) or error.code >= 500 or _is_quota_exhausted(error)
    return isinstance(
        error,
        (httpx.TransportError, google.auth.exceptions.GoogleAuthError, UnparsableResponseError),
    )


def _generate(route, prompt):
    response = _client(route).models.generate_content(
        # 既定のモデル名は持たない。持つと提供終了したモデルを黙って呼び続ける（gemini-2.0-flash は
        # 2026-06-01 に提供終了した）。本番の値は cloudbuild.yaml、ローカルの値は .env にだけ置く。
        model=_required("GEMINI_MODEL"),
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_schema": WordAnalysis,
        },
    )
    parsed = response.parsed
    if not isinstance(parsed, WordAnalysis):
        raise UnparsableResponseError("Gemini の応答を WordAnalysis として解釈できません")
    return json.loads(parsed.model_dump_json())


def analysis_words_by_gemini(prompt):
    global _prefer_agent_platform
    _required("GEMINI_API_KEY")  # 無料枠を先に試す決まりを、キーの渡し忘れで黙って崩さない
    _required("GEMINI_MODEL")
    routes = ["developer-api", "agent-platform"]
    if _prefer_agent_platform:
        routes.reverse()
    for index, route in enumerate(routes):
        try:
            return _generate(route, prompt)
        except Exception as e:
            if index == len(routes) - 1 or not _can_fall_back(e):
                raise
            if route == "developer-api" and _is_quota_exhausted(e):
                _prefer_agent_platform = True
            print(f"Gemini を {route} で呼べなかったため {routes[index + 1]} でやり直します: {e}")
    raise AssertionError("経路が空")
