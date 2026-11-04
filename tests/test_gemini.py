"""Gemini の呼び出し経路: 無料枠の API キー（Developer API）を先に試し、失敗したら実行 SA で Agent Platform を呼ぶ。"""

from unittest.mock import MagicMock, patch

import httpx
import pytest
from google.genai import errors

import app.gemini as gemini
from app.schemas import WordAnalysis


def _analysis():
    return WordAnalysis(
        contextual_translation="意訳",
        precise_translation="正確訳",
        frequency_rating=5,
        ipa="/test/",
        part_of_speech="verb",
        english_definition="definition",
        japanese_meaning="意味",
        example_sentence="I test it.（テストします）",
        core_meaning="核心",
        antonyms=[],
        synonyms=[],
        slang="",
        idioms="",
        japanese_usage="",
        memory_aids="",
        terminology="",
        explanation="説明",
    )


def _api_error(code, message="", status=""):
    # SDK が HTTP 応答から例外を作るのと同じ経路で作る。APIError のコンストラクタは
    # 版で引数の形が変わる（1.5→2.x で message が None になりテストが誤って落ちた）。
    response = httpx.Response(code, json={"error": {"message": message, "status": status}})
    try:
        errors.APIError.raise_for_response(response)
    except errors.APIError as e:
        return e
    raise AssertionError(f"{code} で APIError が出ない")


def _client(result):
    """generate_content が result を返す（例外なら投げる）Client のモック。"""
    client = MagicMock()
    if isinstance(result, Exception):
        client.models.generate_content.side_effect = result
    else:
        client.models.generate_content.return_value = MagicMock(parsed=result)
    return client


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "free-key")
    monkeypatch.setenv("PROJECT_ID", "test-project")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setattr(gemini, "_clients", {})
    monkeypatch.setattr(gemini, "_prefer_agent_platform", False)


@pytest.fixture()
def routes():
    """genai.Client の生成を差し替え、経路ごとのモックを返す。"""
    clients = {}

    def factory(**kwargs):
        route = "agent-platform" if kwargs.get("vertexai") else "developer-api"
        clients.setdefault(route, {})["kwargs"] = kwargs
        return clients[route]["client"]

    def setup(developer_api, agent_platform):
        clients["developer-api"] = {"client": _client(developer_api)}
        clients["agent-platform"] = {"client": _client(agent_platform)}
        return clients

    with patch("app.gemini.genai.Client", side_effect=factory):
        yield setup


def _calls(clients, route):
    return clients[route]["client"].models.generate_content.call_count


class TestDeveloperApiFirst:
    def test_無料枠で成功したらDeveloperAPIを1回だけ呼ぶ(self, routes):
        clients = routes(_analysis(), _analysis())

        result = gemini.analysis_words_by_gemini("prompt")

        assert result["ipa"] == "/test/"
        assert _calls(clients, "developer-api") == 1
        assert _calls(clients, "agent-platform") == 0
        assert clients["developer-api"]["kwargs"] == {"api_key": "free-key"}

    def test_GEMINI_API_KEYが未設定なら呼ばずに失敗する(self, routes, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY")
        routes(_analysis(), _analysis())

        with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
            gemini.analysis_words_by_gemini("prompt")

    def test_GEMINI_MODELが未設定なら呼ばずに失敗する(self, routes, monkeypatch):
        # 既定のモデル名を持つと、提供終了したモデルを黙って呼び続ける（gemini-2.0-flash で起きた）。
        monkeypatch.delenv("GEMINI_MODEL")
        clients = routes(_analysis(), _analysis())

        with pytest.raises(RuntimeError, match="GEMINI_MODEL"):
            gemini.analysis_words_by_gemini("prompt")

        assert _calls(clients, "developer-api") == 0


class TestFallbackToAgentPlatform:
    @pytest.mark.parametrize(
        "error",
        [
            _api_error(429, "Resource has been exhausted", "RESOURCE_EXHAUSTED"),
            _api_error(400, "Quota exceeded for quota metric", "INVALID_ARGUMENT"),
            _api_error(403, "permission denied", "PERMISSION_DENIED"),
            _api_error(503, "overloaded", "UNAVAILABLE"),
        ],
    )
    def test_無料枠の失敗で実行SAのAgentPlatformへ退避する(self, routes, error):
        clients = routes(error, _analysis())

        result = gemini.analysis_words_by_gemini("prompt")

        assert result["ipa"] == "/test/"
        assert _calls(clients, "agent-platform") == 1
        assert clients["agent-platform"]["kwargs"] == {
            "vertexai": True,
            "project": "test-project",
            "location": "global",
        }

    def test_応答を解釈できなければ退避する(self, routes):
        clients = routes(None, _analysis())

        gemini.analysis_words_by_gemini("prompt")

        assert _calls(clients, "agent-platform") == 1

    @pytest.mark.parametrize(
        "error",
        [_api_error(400, "Invalid JSON payload", "INVALID_ARGUMENT"), _api_error(404, "model not found", "NOT_FOUND")],
    )
    def test_経路を変えても直らない失敗では退避しない(self, routes, error):
        clients = routes(error, _analysis())

        with pytest.raises(errors.APIError):
            gemini.analysis_words_by_gemini("prompt")

        assert _calls(clients, "agent-platform") == 0

    def test_無料枠の上限を踏んだら次の呼び出しはAgentPlatformから始める(self, routes):
        clients = routes(_api_error(429, "exhausted", "RESOURCE_EXHAUSTED"), _analysis())

        gemini.analysis_words_by_gemini("prompt")
        gemini.analysis_words_by_gemini("prompt")

        assert _calls(clients, "developer-api") == 1
        assert _calls(clients, "agent-platform") == 2

    def test_両方失敗したら最後の経路の失敗を投げる(self, routes):
        routes(
            _api_error(429, "exhausted", "RESOURCE_EXHAUSTED"),
            _api_error(403, "aiplatform denied", "PERMISSION_DENIED"),
        )

        with pytest.raises(errors.APIError, match="403"):
            gemini.analysis_words_by_gemini("prompt")
