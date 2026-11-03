"""
Characterization tests for main.py
観測可能な振る舞いを固定するテスト（code-as-spec 方針）。
main.py は一切変更せず、テスト側でモックする。
"""

import json
import os
import sys
import importlib
import unittest.mock as mock
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def reset_gemini_singleton():
    """GeminiClient シングルトンをテストごとにリセットする。"""
    # main モジュールが既にロード済みの場合はシングルトンをリセット
    if "main" in sys.modules:
        sys.modules["main"].GeminiClient._instance = None
        sys.modules["main"].GeminiClient._model = None
    yield
    if "main" in sys.modules:
        sys.modules["main"].GeminiClient._instance = None
        sys.modules["main"].GeminiClient._model = None


@pytest.fixture(scope="session")
def main_module(tmp_path_factory):
    """main モジュールを一度だけインポートする。"""
    os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
    import importlib
    if "main" in sys.modules:
        return sys.modules["main"]
    # google.genai の Client が API キーを検証しないよう、import 前にモック
    with patch("google.genai.Client"):
        import main as m
    return m


@pytest.fixture()
def main_mod(main_module, monkeypatch):
    """各テストで使う main モジュール参照 + 共通環境変数セット。"""
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    # シングルトンリセット
    main_module.GeminiClient._instance = None
    main_module.GeminiClient._model = None
    return main_module


# ---------------------------------------------------------------------------
# generate_unique_file_name
# ---------------------------------------------------------------------------


class TestGenerateUniqueFileName:
    def test_日本語入力はascii_slug_と6桁hex_suffixになる(self, main_mod):
        result = main_mod.generate_unique_file_name("承諾")
        # 日本語はASCIIに変換できないため slug は空になり "term-XXXXXX" になる
        parts = result.rsplit("-", 1)
        assert len(parts) == 2
        slug_part, hex_part = parts
        assert slug_part == "term", f"Expected 'term' but got '{slug_part}'"
        assert len(hex_part) == 6
        assert all(c in "0123456789abcdef" for c in hex_part)

    def test_記号入り入力はascii_slugになる(self, main_mod):
        result = main_mod.generate_unique_file_name("hello-world!")
        # "hello-world" → slug は "hello-world"
        parts = result.rsplit("-", 1)
        # hex suffix は末尾6文字
        hex_part = parts[-1]
        assert len(hex_part) == 6
        slug_part = result[: -(6 + 1)]  # "-XXXXXX" を除いた部分
        assert slug_part == "hello-world"

    def test_空文字列入力はtermにフォールバックする(self, main_mod):
        result = main_mod.generate_unique_file_name("")
        parts = result.rsplit("-", 1)
        assert parts[0] == "term"
        assert len(parts[1]) == 6

    def test_記号のみ入力はtermにフォールバックする(self, main_mod):
        result = main_mod.generate_unique_file_name("!!!###")
        parts = result.rsplit("-", 1)
        assert parts[0] == "term"

    def test_50文字を超えるslugは50文字に切り詰められる(self, main_mod):
        long_word = "a" * 60
        result = main_mod.generate_unique_file_name(long_word)
        # slug部分 + "-" + 6文字hex = 50 + 1 + 6 = 57 文字以内
        slug_part = result.rsplit("-", 1)[0]
        assert len(slug_part) <= 50

    def test_ascii英数字入力はそのままslugになる(self, main_mod):
        result = main_mod.generate_unique_file_name("test")
        assert result.startswith("test-")
        assert len(result.split("-")[-1]) == 6

    def test_大文字は小文字に変換される(self, main_mod):
        result = main_mod.generate_unique_file_name("Hello")
        assert result.startswith("hello-")


# ---------------------------------------------------------------------------
# create_formatted_data – deck 振り分け & rating_star
# ---------------------------------------------------------------------------


def _make_response_dict(frequency_rating, example_sentence="I like it.（私は好きです）"):
    """テスト用の最小 response_dict を返す。"""
    return {
        "frequency_rating": frequency_rating,
        "example_sentence": example_sentence,
        "synonyms": [],
        "antonyms": [],
        "contextual_translation": "意訳",
        "precise_translation": "正確訳",
        "ipa": "/test/",
        "part_of_speech": "verb",
        "english_definition": "definition",
        "japanese_meaning": "意味",
        "core_meaning": "核心",
        "slang": "",
        "idioms": "",
        "japanese_usage": "",
        "memory_aids": "",
        "terminology": "",
        "explanation": "説明",
    }


class TestCreateFormattedDataDeckRouting:
    def _call(self, main_mod, rating, deck_name="MyDeck"):
        rd = _make_response_dict(rating)
        return main_mod.create_formatted_data(
            deck_name, "I love it.", "love", "love-abc123", rd, "base64data", "![[love-abc123-example.mp3]]"
        )

    def test_frequency_rating_5はFrequentデッキになる(self, main_mod):
        result = self._call(main_mod, 5)
        assert result["target_deck"] == "MyDeck::01-Frequent"

    def test_frequency_rating_4はCommonデッキになる(self, main_mod):
        result = self._call(main_mod, 4)
        assert result["target_deck"] == "MyDeck::02-Common"

    def test_frequency_rating_3はCommonデッキになる(self, main_mod):
        result = self._call(main_mod, 3)
        assert result["target_deck"] == "MyDeck::02-Common"

    def test_frequency_rating_2はRareデッキになる(self, main_mod):
        result = self._call(main_mod, 2)
        assert result["target_deck"] == "MyDeck::03-Rare"

    def test_frequency_rating_1はRareデッキになる(self, main_mod):
        result = self._call(main_mod, 1)
        assert result["target_deck"] == "MyDeck::03-Rare"

    def test_rating_star_は星n個になる(self, main_mod):
        for rating in range(1, 6):
            result = self._call(main_mod, rating)
            assert result["rating_star"] == "★" * rating, f"rating {rating} failed"


# ---------------------------------------------------------------------------
# create_formatted_data – 例文の分割
# ---------------------------------------------------------------------------


class TestExampleSentenceSplitting:
    def _call(self, main_mod, example_sentence):
        rd = _make_response_dict(3, example_sentence=example_sentence)
        return main_mod.create_formatted_data(
            "Deck", "I test it.", "test", "test-abc123", rd, "b64", "![[test-example.mp3]]"
        )

    def test_全角括弧ありの例文は英語と日本語に分割される(self, main_mod):
        result = self._call(main_mod, "I love programming.（私はプログラミングが好きです）")
        assert result["ex_sentence_english"] == "I love programming."
        assert result["ex_sentence_japanese"] == "私はプログラミングが好きです"

    def test_全角括弧なしの場合は日本語が空文字になる(self, main_mod):
        result = self._call(main_mod, "I love programming.")
        assert result["ex_sentence_english"] == "I love programming."
        assert result["ex_sentence_japanese"] == ""

    def test_例文内の単語がboldに置換される(self, main_mod):
        result = self._call(main_mod, "I love test.（テストが好き）")
        assert "**test**" in result["formatted_ex_english"]


# ---------------------------------------------------------------------------
# highlighted_sentence
# ---------------------------------------------------------------------------


class TestHighlightedSentence:
    def test_wordが二重イコールで囲まれる(self, main_mod):
        rd = _make_response_dict(3)
        result = main_mod.create_formatted_data(
            "Deck", "I love coding.", "love", "love-abc", rd, "b64", "![[love-abc-example.mp3]]"
        )
        assert result["highlighted_sentence"] == "I ==love== coding."

    def test_対象wordが複数箇所にある場合すべて置換される(self, main_mod):
        rd = _make_response_dict(3)
        result = main_mod.create_formatted_data(
            "Deck", "love is love.", "love", "love-abc", rd, "b64", "![[love-abc-example.mp3]]"
        )
        # 単語境界で全箇所を置換する。末尾のピリオドはそのまま残る
        assert result["highlighted_sentence"] == "==love== is ==love==."

    def test_部分一致する語は置換されない_単語境界(self, main_mod):
        # word="run" が "running" の中で "==run==ning" にならないこと（bug #7）
        rd = _make_response_dict(3)
        result = main_mod.create_formatted_data(
            "Deck", "She is running.", "run", "run-abc", rd, "b64", "![[run-abc-example.mp3]]"
        )
        assert result["highlighted_sentence"] == "She is running."

    def test_完全一致する語のみ置換される_部分一致は除外(self, main_mod):
        rd = _make_response_dict(3)
        result = main_mod.create_formatted_data(
            "Deck", "I run while running.", "run", "run-abc", rd, "b64", "![[run-abc-example.mp3]]"
        )
        assert result["highlighted_sentence"] == "I ==run== while running."

    def test_正規表現メタ文字を含むwordも安全に置換される(self, main_mod):
        # word に "." 等が含まれても regex として解釈されないこと（re.escape）
        rd = _make_response_dict(3)
        result = main_mod.create_formatted_data(
            "Deck", "Visit example.com now.", "example.com", "ex-abc", rd, "b64", "![[ex-abc-example.mp3]]"
        )
        assert result["highlighted_sentence"] == "Visit ==example.com== now."

    def test_バックスラッシュを含むwordでも置換テンプレートとして解釈されない(self, main_mod):
        # repl 側に word が埋め込まれるため、re.sub のテンプレート展開（\1 や \g<0>）で
        # 壊れないことを固定する
        rd = _make_response_dict(3)
        result = main_mod.create_formatted_data(
            "Deck", r"Path is C:\1 here.", r"C:\1", "ex-abc", rd, "b64", "![[ex.mp3]]"
        )
        assert result["highlighted_sentence"] == r"Path is ==C:\1== here."


class TestExampleBoldWordBoundary:
    def test_例文boldも部分一致しない_単語境界(self, main_mod):
        # bug #7: formatted_ex_english の **word** 置換も単語境界を考慮する
        rd = _make_response_dict(3, example_sentence="I am running fast.（速く走る）")
        result = main_mod.create_formatted_data(
            "Deck", "irrelevant", "run", "run-abc", rd, "b64", "![[run-abc-example.mp3]]"
        )
        # "running" の中の "run" は bold されない
        assert "**run**ning" not in result["formatted_ex_english"]
        assert result["formatted_ex_english"] == "*I am running fast.*"

    def test_例文の完全一致語はboldされる(self, main_mod):
        rd = _make_response_dict(3, example_sentence="I run fast.（速く走る）")
        result = main_mod.create_formatted_data(
            "Deck", "irrelevant", "run", "run-abc", rd, "b64", "![[run-abc-example.mp3]]"
        )
        assert result["formatted_ex_english"] == "*I **run** fast.*"


# ---------------------------------------------------------------------------
# synonyms / antonyms
# ---------------------------------------------------------------------------


class TestSynonymsAntonyms:
    def _call(self, main_mod, synonyms, antonyms):
        rd = _make_response_dict(3)
        rd["synonyms"] = synonyms
        rd["antonyms"] = antonyms
        return main_mod.create_formatted_data(
            "Deck", "I like it.", "like", "like-abc", rd, "b64", "![[like-abc-example.mp3]]"
        )

    def test_synonymsがカンマ結合される(self, main_mod):
        result = self._call(main_mod, ["enjoy", "love", "adore"], [])
        assert result["synonyms_str"] == "enjoy, love, adore"

    def test_antonymsがカンマ結合される(self, main_mod):
        result = self._call(main_mod, [], ["dislike", "hate"])
        assert result["antonyms_str"] == "dislike, hate"

    def test_空リストのsynonymsは空文字になる(self, main_mod):
        result = self._call(main_mod, [], [])
        assert result["synonyms_str"] == ""

    def test_空リストのantonymsは空文字になる(self, main_mod):
        result = self._call(main_mod, [], [])
        assert result["antonyms_str"] == ""


# ---------------------------------------------------------------------------
# create_anki_template
# ---------------------------------------------------------------------------


class TestCreateAnkiTemplate:
    def _make_json_data(self, main_mod):
        rd = _make_response_dict(4)
        return main_mod.create_formatted_data(
            "MyDeck", "I test it.", "test", "test-abc", rd, "b64data", "![[test-abc-example.mp3]]"
        )

    def test_TARGET_DECK行が含まれる(self, main_mod):
        json_data = self._make_json_data(main_mod)
        template = main_mod.create_anki_template(json_data, "test", "Drama", "![[test-abc.mp3]]")
        assert "TARGET DECK:" in template

    def test_START行が含まれる(self, main_mod):
        json_data = self._make_json_data(main_mod)
        template = main_mod.create_anki_template(json_data, "test", "Drama", "![[test-abc.mp3]]")
        assert "START" in template

    def test_END行が含まれる(self, main_mod):
        json_data = self._make_json_data(main_mod)
        template = main_mod.create_anki_template(json_data, "test", "Drama", "![[test-abc.mp3]]")
        assert "END" in template

    def test_主要フィールド行が含まれる(self, main_mod):
        json_data = self._make_json_data(main_mod)
        template = main_mod.create_anki_template(json_data, "test", "Drama", "![[test-abc.mp3]]")
        for field in ["Sentence:", "Word:", "IPA:", "Definition:", "Tags:"]:
            assert field in template, f"Field '{field}' not found in template"

    def test_target_deck名がTARGET_DECK行に反映される(self, main_mod):
        json_data = self._make_json_data(main_mod)
        template = main_mod.create_anki_template(json_data, "test", "Drama", "![[test-abc.mp3]]")
        assert "MyDeck::02-Common" in template


# ---------------------------------------------------------------------------
# create_prompt
# ---------------------------------------------------------------------------


class TestCreatePrompt:
    def test_sentenceがプロンプトに埋め込まれる(self, main_mod):
        prompt = main_mod.create_prompt("She runs fast.", "runs", "Other")
        assert "She runs fast." in prompt

    def test_wordがプロンプトに埋め込まれる(self, main_mod):
        prompt = main_mod.create_prompt("She runs fast.", "runs", "Other")
        assert "runs" in prompt

    def test_tag_Otherのときは前置きが入らない(self, main_mod):
        prompt = main_mod.create_prompt("She runs fast.", "runs", "Other")
        # tag が "Other" のとき「『Other』を視聴していた時に登場した、」という前置きがない
        assert "『Other』" not in prompt
        assert "視聴していた時に登場した" not in prompt

    def test_tag_がOther以外のときは前置きが入る(self, main_mod):
        prompt = main_mod.create_prompt("She runs fast.", "runs", "Breaking Bad")
        assert "『Breaking Bad』" in prompt
        assert "視聴していた時に登場した" in prompt


# ---------------------------------------------------------------------------
# env_bool / parse_bool（distutils.strtobool 置換）
# ---------------------------------------------------------------------------


class TestEnvBool:
    def test_truthyな文字列はTrue(self):
        from app.env import parse_bool

        for v in ["true", "True", "TRUE", "1", "yes", "y", "on", "t"]:
            assert parse_bool(v) is True, v

    def test_falsyな文字列はFalse(self):
        from app.env import parse_bool

        for v in ["false", "False", "0", "no", "n", "off", "f"]:
            assert parse_bool(v) is False, v

    def test_Noneや未設定はFalse(self):
        from app.env import parse_bool

        assert parse_bool(None) is False

    def test_不正な値はValueError(self):
        from app.env import parse_bool

        with pytest.raises(ValueError):
            parse_bool("maybe")

    def test_env_boolは環境変数を読む(self, monkeypatch):
        from app.env import env_bool

        monkeypatch.setenv("SOME_FLAG", "true")
        assert env_bool("SOME_FLAG") is True
        monkeypatch.delenv("SOME_FLAG", raising=False)
        assert env_bool("SOME_FLAG", "false") is False


# ---------------------------------------------------------------------------
# HTTP ハンドラ main_function
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def flask_app():
    """functions_framework の test_client を使って Flask アプリを作る。"""
    os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
    with patch("google.genai.Client"):
        app = __import__("functions_framework").create_app(
            "main_function",
            str(
                __import__("pathlib")
                .Path(__file__)
                .parent.parent / "main.py"
            ),
        )
    app.config["TESTING"] = True
    return app


_API_KEY = "test-api-key"


@pytest.fixture()
def anonymous_client(flask_app, monkeypatch):
    """Authorization ヘッダーを付けないクライアント（サーバー側の API キーは設定済み）。"""
    monkeypatch.setenv("CARD_GENERATOR_API_KEY", _API_KEY)
    return flask_app.test_client()


@pytest.fixture()
def client(anonymous_client):
    """正しい API キーを Bearer で送るクライアント。"""
    anonymous_client.environ_base["HTTP_AUTHORIZATION"] = f"Bearer {_API_KEY}"
    return anonymous_client


class TestMainFunctionAuthorization:
    @pytest.mark.parametrize(
        "headers",
        [
            {},
            {"Authorization": "Bearer wrong-key"},
            {"Authorization": _API_KEY},  # Bearer の前置きが無い
            {"Authorization": f"Basic {_API_KEY}"},
        ],
    )
    def test_正しいBearerトークンが無ければ401を返しGeminiを呼ばない(
        self, anonymous_client, headers
    ):
        payload = {
            "target_deck_name": "Deck",
            "sentence": "I run.",
            "word": "run",
            "tag": "Other",
        }
        with patch("main.analysis_words_by_gemini") as gemini:
            resp = anonymous_client.post("/", json=payload, headers=headers)

        assert resp.status_code == 401
        gemini.assert_not_called()

    def test_サーバー側のAPIキーが未設定なら正しい形式でも通さない(
        self, anonymous_client, monkeypatch
    ):
        monkeypatch.delenv("CARD_GENERATOR_API_KEY")
        with patch("main.analysis_words_by_gemini") as gemini:
            resp = anonymous_client.post(
                "/",
                json={"target_deck_name": "D", "sentence": "s", "word": "w", "tag": "t"},
                headers={"Authorization": "Bearer "},
            )

        assert resp.status_code != 200
        gemini.assert_not_called()


def _minimal_gemini_response():
    """analysis_words_by_gemini の返り値として使う最小辞書。"""
    return {
        "contextual_translation": "意訳",
        "precise_translation": "正確訳",
        "frequency_rating": 5,
        "ipa": "/test/",
        "part_of_speech": "verb",
        "english_definition": "definition",
        "japanese_meaning": "意味",
        "example_sentence": "I test it.（テストします）",
        "core_meaning": "核心",
        "antonyms": ["hate"],
        "synonyms": ["love"],
        "slang": "",
        "idioms": "",
        "japanese_usage": "",
        "memory_aids": "",
        "terminology": "",
        "explanation": "説明",
    }


class TestMainFunctionHTTPHandler:
    def test_非JSONリクエストは415を返す(self, client):
        resp = client.post("/", data="plain text", content_type="text/plain")
        assert resp.status_code == 415

    def test_必須フィールド欠落は400を返す(self, client):
        # target_deck_name が欠けている
        payload = {"sentence": "I run.", "word": "run", "tag": "Other"}
        resp = client.post("/", json=payload)
        assert resp.status_code == 400

    def test_必須フィールドsentence欠落は400を返す(self, client):
        payload = {"target_deck_name": "Deck", "word": "run", "tag": "Other"}
        resp = client.post("/", json=payload)
        assert resp.status_code == 400

    def test_必須フィールドword欠落は400を返す(self, client):
        payload = {"target_deck_name": "Deck", "sentence": "I run.", "tag": "Other"}
        resp = client.post("/", json=payload)
        assert resp.status_code == 400

    def test_必須フィールドtag欠落は400を返す(self, client):
        payload = {"target_deck_name": "Deck", "sentence": "I run.", "word": "run"}
        resp = client.post("/", json=payload)
        assert resp.status_code == 400

    def test_正常系200でanki_templateが含まれる(self, client, monkeypatch):
        gemini_response = _minimal_gemini_response()
        audio_tuple = ("base64audiodata", "![[run-abc123.mp3]]")

        with (
            patch("main.analysis_words_by_gemini", return_value=gemini_response),
            patch("main.generate_audio_clip", return_value=audio_tuple),
        ):
            payload = {
                "target_deck_name": "TestDeck",
                "sentence": "I run fast.",
                "word": "run",
                "tag": "Other",
            }
            resp = client.post("/", json=payload)

        assert resp.status_code == 200
        body = resp.get_json()
        assert "anki_template" in body

    def test_正常系レスポンスにaudio_base64が含まれる(self, client):
        gemini_response = _minimal_gemini_response()
        audio_tuple = ("base64audiodata", "![[run-abc123.mp3]]")

        with (
            patch("main.analysis_words_by_gemini", return_value=gemini_response),
            patch("main.generate_audio_clip", return_value=audio_tuple),
        ):
            payload = {
                "target_deck_name": "TestDeck",
                "sentence": "I run fast.",
                "word": "run",
                "tag": "Other",
            }
            resp = client.post("/", json=payload)

        assert resp.status_code == 200
        body = resp.get_json()
        assert "audio_base64" in body

    def test_正常系レスポンスにtarget_deckが含まれる(self, client):
        gemini_response = _minimal_gemini_response()
        audio_tuple = ("base64audiodata", "![[run-abc123.mp3]]")

        with (
            patch("main.analysis_words_by_gemini", return_value=gemini_response),
            patch("main.generate_audio_clip", return_value=audio_tuple),
        ):
            payload = {
                "target_deck_name": "TestDeck",
                "sentence": "I run fast.",
                "word": "run",
                "tag": "Other",
            }
            resp = client.post("/", json=payload)

        assert resp.status_code == 200
        body = resp.get_json()
        assert "target_deck" in body
        # frequency_rating=5 → Frequent
        assert body["target_deck"] == "TestDeck::01-Frequent"

    def test_USE_NOTION_falseのときsave_to_notionが呼ばれない(self, client, monkeypatch):
        monkeypatch.setenv("USE_NOTION", "false")
        gemini_response = _minimal_gemini_response()
        audio_tuple = ("base64audiodata", "![[run-abc123.mp3]]")

        with (
            patch("main.analysis_words_by_gemini", return_value=gemini_response),
            patch("main.generate_audio_clip", return_value=audio_tuple),
            patch("main.save_to_notion") as mock_notion,
        ):
            payload = {
                "target_deck_name": "TestDeck",
                "sentence": "I run fast.",
                "word": "run",
                "tag": "Other",
            }
            resp = client.post("/", json=payload)

        assert resp.status_code == 200
        mock_notion.assert_not_called()

    def test_USE_NOTION_trueのときsave_to_notionが別スレッドで呼ばれる(self, client, monkeypatch):
        monkeypatch.setenv("USE_NOTION", "true")
        gemini_response = _minimal_gemini_response()
        audio_tuple = ("base64audiodata", "![[run-abc123.mp3]]")
        notion_called = []

        def fake_notion(*args, **kwargs):
            notion_called.append(True)

        with (
            patch("main.analysis_words_by_gemini", return_value=gemini_response),
            patch("main.generate_audio_clip", return_value=audio_tuple),
            patch("main.save_to_notion", side_effect=fake_notion),
        ):
            payload = {
                "target_deck_name": "TestDeck",
                "sentence": "I run fast.",
                "word": "run",
                "tag": "Other",
            }
            resp = client.post("/", json=payload)
            # daemon スレッドが完了するのを少し待つ
            import time
            time.sleep(0.3)

        assert resp.status_code == 200
        assert len(notion_called) > 0, "save_to_notion should have been called"


# ---------------------------------------------------------------------------
# save_to_notion
# ---------------------------------------------------------------------------


class TestSaveToNotion:
    def test_NOTION_TOKEN未設定のときNoneを返しrequests_postを呼ばない(self, main_mod, monkeypatch):
        monkeypatch.delenv("NOTION_TOKEN", raising=False)
        monkeypatch.delenv("NOTION_DB_ID", raising=False)

        with patch("main.requests.post") as mock_post:
            result = main_mod.save_to_notion({}, "sentence", "word", "tag")

        assert result is None
        mock_post.assert_not_called()

    def test_NOTION_DB_ID未設定のときNoneを返しrequests_postを呼ばない(self, main_mod, monkeypatch):
        monkeypatch.setenv("NOTION_TOKEN", "test-token")
        monkeypatch.delenv("NOTION_DB_ID", raising=False)

        with patch("main.requests.post") as mock_post:
            result = main_mod.save_to_notion({}, "sentence", "word", "tag")

        assert result is None
        mock_post.assert_not_called()

    def test_環境変数設定済みのときrequests_postが呼ばれる(self, main_mod, monkeypatch):
        monkeypatch.setenv("NOTION_TOKEN", "test-token")
        monkeypatch.setenv("NOTION_DB_ID", "test-db-id")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"object": "page"}

        with patch("main.requests.post", return_value=mock_response) as mock_post:
            json_data = {
                "contextual_translation": "意訳",
                "precise_translation": "正確訳",
                "frequency_rating": 3,
                "rating_star": "★★★",
                "ipa": "/test/",
                "part_of_speech": "verb",
                "english_definition": "def",
                "japanese_meaning": "意味",
                "ex_sentence_english": "I run.",
                "ex_sentence_japanese": "私は走る",
                "synonyms_str": "jog",
                "antonyms_str": "stop",
                "core_meaning": "核心",
                "idioms": "",
                "slang": "",
                "japanese_usage": "",
                "memory_aids": "",
                "terminology": "",
                "explanation": "説明",
                "obsidian_uri": "obsidian://test",
                "playphrase_me_url": "https://playphrase.me",
                "target_deck": "Deck::02-Common",
                "job_id": "abc-123",
            }
            result = main_mod.save_to_notion(json_data, "I run.", "run", "Drama")

        mock_post.assert_called_once()

    def test_2xxレスポンスは成功扱いでjsonを返す(self, main_mod, monkeypatch):
        # bug #8: status_code != 200 ではなく response.ok 相当で判定する。
        # 201 等の 2xx も成功とみなす。
        monkeypatch.setenv("NOTION_TOKEN", "test-token")
        monkeypatch.setenv("NOTION_DB_ID", "test-db-id")

        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.status_code = 201
        mock_response.json.return_value = {"object": "page"}

        with patch("main.requests.post", return_value=mock_response):
            result = main_mod.save_to_notion({}, "I run.", "run", "Drama")

        assert result == {"object": "page"}

    def test_requests_postにtimeoutが渡される(self, main_mod, monkeypatch):
        # bug #8: timeout が無いとワーカースレッドが無限ブロックしうる。
        monkeypatch.setenv("NOTION_TOKEN", "test-token")
        monkeypatch.setenv("NOTION_DB_ID", "test-db-id")

        mock_response = MagicMock()
        mock_response.ok = True
        mock_response.json.return_value = {"object": "page"}

        with patch("main.requests.post", return_value=mock_response) as mock_post:
            main_mod.save_to_notion({}, "I run.", "run", "Drama")

        assert mock_post.call_args.kwargs.get("timeout") is not None

    def test_4xxレスポンスはNoneを返す(self, main_mod, monkeypatch):
        monkeypatch.setenv("NOTION_TOKEN", "test-token")
        monkeypatch.setenv("NOTION_DB_ID", "test-db-id")

        mock_response = MagicMock()
        mock_response.ok = False
        mock_response.status_code = 400
        mock_response.text = "bad request"

        with patch("main.requests.post", return_value=mock_response):
            result = main_mod.save_to_notion({}, "I run.", "run", "Drama")

        assert result is None

    def test_payload_propertiesにWordとSentenceが構築される(self, main_mod, monkeypatch):
        monkeypatch.setenv("NOTION_TOKEN", "test-token")
        monkeypatch.setenv("NOTION_DB_ID", "test-db-id")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"object": "page"}

        with patch("main.requests.post", return_value=mock_response) as mock_post:
            json_data = {
                "contextual_translation": "意訳",
                "precise_translation": "正確訳",
                "frequency_rating": 3,
                "rating_star": "★★★",
                "ipa": "/test/",
                "part_of_speech": "verb",
                "english_definition": "def",
                "japanese_meaning": "意味",
                "ex_sentence_english": "I run.",
                "ex_sentence_japanese": "私は走る",
                "synonyms_str": "jog",
                "antonyms_str": "stop",
                "core_meaning": "核心",
                "idioms": "",
                "slang": "",
                "japanese_usage": "",
                "memory_aids": "",
                "terminology": "",
                "explanation": "説明",
                "obsidian_uri": "obsidian://test",
                "playphrase_me_url": "https://playphrase.me",
                "target_deck": "Deck::02-Common",
                "job_id": "abc-123",
            }
            main_mod.save_to_notion(json_data, "I run fast.", "run", "Drama")

        call_kwargs = mock_post.call_args
        payload = call_kwargs[1]["json"] if call_kwargs[1] else call_kwargs[0][1]
        properties = payload["properties"]

        assert "Word" in properties
        # Word フィールドの content が "run" になっている
        assert properties["Word"]["title"][0]["text"]["content"] == "run"
        assert "Sentence" in properties
        assert properties["Sentence"]["rich_text"][0]["text"]["content"] == "I run fast."
