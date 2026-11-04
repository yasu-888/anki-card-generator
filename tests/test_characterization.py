"""
Characterization tests for main.py
観測可能な振る舞い（HTTP の入出力、Anki / Notion へ渡す形）を固定するテスト（code-as-spec 方針）。
外部 API（Gemini・gTTS・Notion）はテスト側でモックする。
"""

import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import functions_framework
import pytest

import main

_STAR = "\u2605"  # 黒い星。レーティングの表示に使う

# ---------------------------------------------------------------------------
# generate_unique_file_name
# ---------------------------------------------------------------------------


class TestGenerateUniqueFileName:
    def test_日本語入力はascii_slug_と6桁hex_suffixになる(self):
        result = main.generate_unique_file_name("承諾")
        # 日本語はASCIIに変換できないため slug は空になり "term-XXXXXX" になる
        parts = result.rsplit("-", 1)
        assert len(parts) == 2
        slug_part, hex_part = parts
        assert slug_part == "term", f"Expected 'term' but got '{slug_part}'"
        assert len(hex_part) == 6
        assert all(c in "0123456789abcdef" for c in hex_part)

    def test_記号入り入力はascii_slugになる(self):
        result = main.generate_unique_file_name("hello-world!")
        # "hello-world" → slug は "hello-world"
        parts = result.rsplit("-", 1)
        # hex suffix は末尾6文字
        hex_part = parts[-1]
        assert len(hex_part) == 6
        slug_part = result[: -(6 + 1)]  # "-XXXXXX" を除いた部分
        assert slug_part == "hello-world"

    def test_空文字列入力はtermにフォールバックする(self):
        result = main.generate_unique_file_name("")
        parts = result.rsplit("-", 1)
        assert parts[0] == "term"
        assert len(parts[1]) == 6

    def test_記号のみ入力はtermにフォールバックする(self):
        result = main.generate_unique_file_name("!!!###")
        parts = result.rsplit("-", 1)
        assert parts[0] == "term"

    def test_50文字を超えるslugは50文字に切り詰められる(self):
        long_word = "a" * 60
        result = main.generate_unique_file_name(long_word)
        # slug部分 + "-" + 6文字hex = 50 + 1 + 6 = 57 文字以内
        slug_part = result.rsplit("-", 1)[0]
        assert len(slug_part) <= 50

    def test_ascii英数字入力はそのままslugになる(self):
        result = main.generate_unique_file_name("test")
        assert result.startswith("test-")
        assert len(result.split("-")[-1]) == 6

    def test_大文字は小文字に変換される(self):
        result = main.generate_unique_file_name("Hello")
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
    @pytest.mark.parametrize(
        ("rating", "deck"),
        [
            (5, "MyDeck::01-Frequent"),
            (4, "MyDeck::02-Common"),
            (3, "MyDeck::02-Common"),
            (2, "MyDeck::03-Rare"),
            (1, "MyDeck::03-Rare"),
        ],
    )
    def test_frequency_ratingでデッキと星の数が決まる(self, rating, deck):
        result = main.create_formatted_data(
            "MyDeck", "I love it.", "love", "love-abc123", _make_response_dict(rating), "base64data", "![[love-abc123-example.mp3]]"
        )
        assert result["target_deck"] == deck
        assert result["rating_star"] == _STAR * rating


# ---------------------------------------------------------------------------
# create_formatted_data – 例文の分割
# ---------------------------------------------------------------------------


class TestExampleSentenceSplitting:
    def _call(self, example_sentence):
        rd = _make_response_dict(3, example_sentence=example_sentence)
        return main.create_formatted_data(
            "Deck", "I test it.", "test", "test-abc123", rd, "b64", "![[test-example.mp3]]"
        )

    def test_全角括弧ありの例文は英語と日本語に分割される(self):
        result = self._call("I love programming.（私はプログラミングが好きです）")
        assert result["ex_sentence_english"] == "I love programming."
        assert result["ex_sentence_japanese"] == "私はプログラミングが好きです"

    def test_全角括弧なしの場合は日本語が空文字になる(self):
        result = self._call("I love programming.")
        assert result["ex_sentence_english"] == "I love programming."
        assert result["ex_sentence_japanese"] == ""


# ---------------------------------------------------------------------------
# highlighted_sentence
# ---------------------------------------------------------------------------


def _highlighted(sentence, word):
    result = main.create_formatted_data(
        "Deck", sentence, word, "x-abc", _make_response_dict(3), "b64", "![[x-abc-example.mp3]]"
    )
    return result["highlighted_sentence"]


class TestHighlightedSentence:
    def test_wordが二重イコールで囲まれる(self):
        assert _highlighted("I love coding.", "love") == "I ==love== coding."

    def test_対象wordが複数箇所にある場合すべて置換される(self):
        # 単語境界で全箇所を置換する。末尾のピリオドはそのまま残る
        assert _highlighted("love is love.", "love") == "==love== is ==love==."

    def test_完全一致する語のみ置換される_部分一致は除外(self):
        # word="run" が "running" の中で "==run==ning" にならないこと（bug #7）
        assert _highlighted("I run while running.", "run") == "I ==run== while running."

    def test_正規表現メタ文字を含むwordも安全に置換される(self):
        # word に "." 等が含まれても regex として解釈されないこと（re.escape）
        assert _highlighted("Visit example.com now.", "example.com") == "Visit ==example.com== now."

    def test_バックスラッシュを含むwordでも置換テンプレートとして解釈されない(self):
        # repl 側に word が埋め込まれるため、re.sub のテンプレート展開（\1 や \g<0>）で
        # 壊れないことを固定する
        assert _highlighted(r"Path is C:\1 here.", r"C:\1") == r"Path is ==C:\1== here."


class TestExampleBoldWordBoundary:
    def _formatted_ex_english(self, example_sentence):
        rd = _make_response_dict(3, example_sentence=example_sentence)
        result = main.create_formatted_data(
            "Deck", "irrelevant", "run", "run-abc", rd, "b64", "![[run-abc-example.mp3]]"
        )
        return result["formatted_ex_english"]

    def test_例文boldも部分一致しない_単語境界(self):
        # bug #7: formatted_ex_english の **word** 置換も単語境界を考慮する
        assert self._formatted_ex_english("I am running fast.（速く走る）") == "*I am running fast.*"

    def test_例文の完全一致語はboldされる(self):
        assert self._formatted_ex_english("I run fast.（速く走る）") == "*I **run** fast.*"


# ---------------------------------------------------------------------------
# synonyms / antonyms
# ---------------------------------------------------------------------------


class TestSynonymsAntonyms:
    def _call(self, synonyms, antonyms):
        rd = _make_response_dict(3)
        rd["synonyms"] = synonyms
        rd["antonyms"] = antonyms
        return main.create_formatted_data(
            "Deck", "I like it.", "like", "like-abc", rd, "b64", "![[like-abc-example.mp3]]"
        )

    def test_synonymsとantonymsがカンマ結合される(self):
        result = self._call(["enjoy", "love", "adore"], ["dislike", "hate"])
        assert result["synonyms_str"] == "enjoy, love, adore"
        assert result["antonyms_str"] == "dislike, hate"

    def test_空リストは空文字になる(self):
        result = self._call([], [])
        assert result["synonyms_str"] == ""
        assert result["antonyms_str"] == ""


# ---------------------------------------------------------------------------
# create_anki_template
# ---------------------------------------------------------------------------


class TestCreateAnkiTemplate:
    def test_Obsidian_to_Ankiの区切りとデッキと主要フィールドの行を持つ(self):
        rd = _make_response_dict(4)
        json_data = main.create_formatted_data(
            "MyDeck", "I test it.", "test", "test-abc", rd, "b64data", "![[test-abc-example.mp3]]"
        )
        lines = main.create_anki_template(json_data, "test", "Drama", "![[test-abc.mp3]]").splitlines()

        assert "TARGET DECK: MyDeck::02-Common" in lines
        assert "START" in lines
        assert "END" in lines
        for line in ["Sentence: I ==test== it.", "Word: test", "IPA: /test/", "Definition: definition", "Tags: Drama"]:
            assert line in lines, f"'{line}' not found in template"


# ---------------------------------------------------------------------------
# create_prompt
# ---------------------------------------------------------------------------


class TestCreatePrompt:
    def test_sentenceとwordがプロンプトに埋め込まれる(self):
        prompt = main.create_prompt("She runs fast.", "runs", "Other")
        assert "「She runs fast.」" in prompt
        assert "「runs」" in prompt

    def test_tag_Otherのときは前置きが入らない(self):
        prompt = main.create_prompt("She runs fast.", "runs", "Other")
        # tag が "Other" のとき「『Other』を視聴していた時に登場した、」という前置きがない
        assert "『Other』" not in prompt
        assert "視聴していた時に登場した" not in prompt

    def test_tag_がOther以外のときは前置きが入る(self):
        prompt = main.create_prompt("She runs fast.", "runs", "Breaking Bad")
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
    app = functions_framework.create_app("main_function", str(Path(__file__).parent.parent / "main.py"))
    app.config["TESTING"] = True
    return app


_API_KEY = "test-api-key"

_PAYLOAD = {
    "target_deck_name": "TestDeck",
    "sentence": "I run fast.",
    "word": "run",
    "tag": "Other",
}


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
        with patch("main.analysis_words_by_gemini") as gemini:
            resp = anonymous_client.post("/", json=_PAYLOAD, headers=headers)

        assert resp.status_code == 401
        gemini.assert_not_called()

    def test_サーバー側のAPIキーが未設定なら正しい形式でも通さない(
        self, anonymous_client, monkeypatch
    ):
        monkeypatch.delenv("CARD_GENERATOR_API_KEY")
        with patch("main.analysis_words_by_gemini") as gemini:
            resp = anonymous_client.post("/", json=_PAYLOAD, headers={"Authorization": "Bearer "})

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


@pytest.fixture()
def external_apis():
    """Gemini と gTTS をモックする。"""
    with (
        patch("main.analysis_words_by_gemini", return_value=_minimal_gemini_response()),
        patch("main.generate_audio_clip", return_value=("base64audiodata", "![[run-abc123.mp3]]")),
    ):
        yield


class TestMainFunctionHTTPHandler:
    def test_非JSONリクエストは415を返す(self, client):
        resp = client.post("/", data="plain text", content_type="text/plain")
        assert resp.status_code == 415

    @pytest.mark.parametrize("missing", ["target_deck_name", "sentence", "word", "tag"])
    def test_必須フィールド欠落は400を返す(self, client, missing):
        payload = {k: v for k, v in _PAYLOAD.items() if k != missing}
        resp = client.post("/", json=payload)
        assert resp.status_code == 400

    def test_正常系200でカードと音声とデッキを返す(self, client, external_apis):
        resp = client.post("/", json=_PAYLOAD)

        assert resp.status_code == 200
        body = resp.get_json()
        assert "TARGET DECK: TestDeck::01-Frequent" in body["anki_template"]
        assert body["audio_base64"] == "base64audiodata"
        # frequency_rating=5 → Frequent
        assert body["target_deck"] == "TestDeck::01-Frequent"

    def test_USE_NOTION_falseのときsave_to_notionが呼ばれない(self, client, external_apis, monkeypatch):
        monkeypatch.setenv("USE_NOTION", "false")

        with patch("main.save_to_notion") as mock_notion:
            resp = client.post("/", json=_PAYLOAD)

        assert resp.status_code == 200
        mock_notion.assert_not_called()

    def test_USE_NOTION_trueのときsave_to_notionが別スレッドで呼ばれる(self, client, external_apis, monkeypatch):
        monkeypatch.setenv("USE_NOTION", "true")
        called = threading.Event()

        with patch("main.save_to_notion", side_effect=lambda *args: called.set()):
            resp = client.post("/", json=_PAYLOAD)
            # 保存はレスポンスを待たせない daemon スレッドで走るので、呼ばれるまで待つ
            assert called.wait(timeout=5), "save_to_notion should have been called"

        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# save_to_notion
# ---------------------------------------------------------------------------


@pytest.fixture()
def notion_env(monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "test-token")
    monkeypatch.setenv("NOTION_DB_ID", "test-db-id")


def _notion_response(ok=True, status_code=200, text=""):
    response = MagicMock()
    response.ok = ok
    response.status_code = status_code
    response.text = text
    response.json.return_value = {"object": "page"}
    return response


class TestSaveToNotion:
    def test_NOTION_TOKEN未設定のときNoneを返しrequests_postを呼ばない(self, monkeypatch):
        monkeypatch.delenv("NOTION_TOKEN", raising=False)
        monkeypatch.delenv("NOTION_DB_ID", raising=False)

        with patch("app.notion.requests.post") as mock_post:
            result = main.save_to_notion({}, "sentence", "word", "tag")

        assert result is None
        mock_post.assert_not_called()

    def test_NOTION_DB_ID未設定のときNoneを返しrequests_postを呼ばない(self, monkeypatch):
        monkeypatch.setenv("NOTION_TOKEN", "test-token")
        monkeypatch.delenv("NOTION_DB_ID", raising=False)

        with patch("app.notion.requests.post") as mock_post:
            result = main.save_to_notion({}, "sentence", "word", "tag")

        assert result is None
        mock_post.assert_not_called()

    def test_2xxレスポンスは成功扱いでjsonを返す(self, notion_env):
        # bug #8: status_code != 200 ではなく response.ok 相当で判定する。
        # 201 等の 2xx も成功とみなす。
        with patch("app.notion.requests.post", return_value=_notion_response(status_code=201)):
            result = main.save_to_notion({}, "I run.", "run", "Drama")

        assert result == {"object": "page"}

    def test_requests_postにtimeoutが渡される(self, notion_env):
        # bug #8: timeout が無いとワーカースレッドが無限ブロックしうる。
        with patch("app.notion.requests.post", return_value=_notion_response()) as mock_post:
            main.save_to_notion({}, "I run.", "run", "Drama")

        assert mock_post.call_args.kwargs.get("timeout") is not None

    def test_4xxレスポンスはNoneを返す(self, notion_env):
        with patch("app.notion.requests.post", return_value=_notion_response(ok=False, status_code=400, text="bad request")):
            result = main.save_to_notion({}, "I run.", "run", "Drama")

        assert result is None

    def test_payload_propertiesにWordとSentenceが構築される(self, notion_env):
        json_data = {
            "contextual_translation": "意訳",
            "precise_translation": "正確訳",
            "frequency_rating": 3,
            "rating_star": _STAR * 3,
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
        with patch("app.notion.requests.post", return_value=_notion_response()) as mock_post:
            main.save_to_notion(json_data, "I run fast.", "run", "Drama")

        mock_post.assert_called_once()
        properties = mock_post.call_args.kwargs["json"]["properties"]
        assert properties["Word"]["title"][0]["text"]["content"] == "run"
        assert properties["Sentence"]["rich_text"][0]["text"]["content"] == "I run fast."
