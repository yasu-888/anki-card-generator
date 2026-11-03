import re
import unicodedata
import uuid
import textwrap
from datetime import datetime
from urllib.parse import quote


def generate_unique_file_name(word):
    # Keep filenames markdown-safe and URL-safe.
    normalized = unicodedata.normalize("NFKD", str(word))
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only.lower()).strip("-")
    slug = slug[:50].strip("-")
    if not slug:
        slug = "term"
    return f"{slug}-{uuid.uuid4().hex[:6]}"


def split_example_sentence(example_sentence):
    """例文「英語文（日本語訳）」を英語部分と日本語部分に分割する。

    全角括弧が無い場合は全体を英語、日本語は空文字とする。
    main_function と create_formatted_data で重複していた分割ロジックの単一の出どころ。
    """
    if "（" in example_sentence and "）" in example_sentence:
        english, japanese = example_sentence.split("（", 1)
        japanese = japanese.replace("）", "")
        return english, japanese
    return example_sentence, ""


def _replace_word(text, word, repl):
    r"""text 中の word を単語境界で囲った箇所だけ repl へ置換する。

    単純な str.replace だと部分一致してしまう（word="run" が "running" の中で
    "==run==ning" になる）。単語境界 \b で囲んで完全な語のみ置換する。
    word に正規表現メタ文字が含まれても安全なよう re.escape し、
    repl が置換テンプレートとして解釈されないよう lambda で渡す。
    """
    pattern = rf"\b{re.escape(word)}\b"
    return re.sub(pattern, lambda _: repl, text)


def route_deck(target_deck_name, rating_num):
    """frequency_rating からデッキを決定する。

    WordAnalysis.frequency_rating は int(ge=1, le=5) として Pydantic が契約を保証するため、
    1〜5 の int だけを扱えばよい（旧コードの int/str 二重チェックは不要）。
    """
    if rating_num == 5:
        return f"{target_deck_name}::01-Frequent"
    if rating_num in (3, 4):
        return f"{target_deck_name}::02-Common"
    if rating_num in (1, 2):
        return f"{target_deck_name}::03-Rare"
    # ge=1,le=5 の契約上ここには到達しないが、保険として親デッキへ。
    return f"{target_deck_name}"


def create_formatted_data(
    target_deck_name,
    sentence,
    word,
    unique_file_name,
    response_dict,
    ex_audio_base64,
    ex_audio_embed,
):
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    job_id = str(uuid.uuid4())

    obsidian_uri = f"obsidian://open?vault=anki-vault&file=AnkiCard%2F{quote(word)}"
    playphrase_me_url = f"https://www.playphrase.me/#/search?q={quote(word)}"
    image_embed = f"![[{unique_file_name}.jpeg]]"
    highlighted_sentence = _replace_word(sentence, word, f"=={word}==")

    # レーティングを星に
    rating_num = response_dict["frequency_rating"]
    rating_star = "★" * rating_num

    target_deck = route_deck(target_deck_name, rating_num)

    # 例文内の単語を Bold、全体を Italic
    example_sentence = response_dict["example_sentence"]
    ex_sentence_english, ex_sentence_japanese = split_example_sentence(example_sentence)

    bolded = _replace_word(ex_sentence_english, word, f"**{word}**")
    formatted_ex_english = f"*{bolded}*"
    formatted_ex_sentence = f"*{bolded}* ({ex_sentence_japanese})"
    formatted_ex_english_audio = f"*{bolded}* {ex_audio_embed}"

    synonyms_str = (
        ", ".join(response_dict["synonyms"]) if response_dict["synonyms"] else ""
    )
    antonyms_str = (
        ", ".join(response_dict["antonyms"]) if response_dict["antonyms"] else ""
    )

    result = {
        "created_at": created_at,
        "job_id": job_id,
        "obsidian_uri": obsidian_uri,
        "playphrase_me_url": playphrase_me_url,
        "image_embed": image_embed,
        "highlighted_sentence": highlighted_sentence,
        "rating_star": rating_star,
        "target_deck": target_deck,
        "formatted_ex_english": formatted_ex_english,
        "ex_sentence_english": ex_sentence_english,
        "ex_sentence_japanese": ex_sentence_japanese,
        "formatted_ex_sentence": formatted_ex_sentence,
        "formatted_ex_english_audio": formatted_ex_english_audio,
        "ex_audio_base64": ex_audio_base64,
        "ex_audio_embed": ex_audio_embed,
        "synonyms_str": synonyms_str,
        "antonyms_str": antonyms_str,
    }

    result.update(response_dict)

    return result


def create_anki_template(json_data, word, tag, audio_embed):
    anki_template = f"""
        TARGET DECK: {json_data.get("target_deck", "Immersion")}
        START
        Immersion
        Image: {json_data.get("image_embed", None)}
        Sentence: {json_data.get("highlighted_sentence", None)}
        NaturalJapanese: {json_data.get("contextual_translation", None)}
        Japanese: {json_data.get("precise_translation", None)}
        Word: {word}
        IPA: {json_data.get("ipa", None)}
        PartOfSpeech: {json_data.get("part_of_speech", None)}
        Definition: {json_data.get("english_definition", None)}
        Synonyms: {json_data.get("synonyms_str", None)}
        Antonyms: {json_data.get("antonyms_str", None)}
        JapaneseMeaning: {json_data.get("japanese_meaning", None)}
        ExampleSentence: {json_data.get("ex_sentence_english", None)}
        ExSentenceJapanese: {json_data.get("ex_sentence_japanese", None)}
        Core: {json_data.get("core_meaning", None)}
        MemoryAids: {json_data.get("memory_aids", None)}
        JapaneseUsage: {json_data.get("japanese_usage", None)}
        Terminology: {json_data.get("terminology", None)}
        Idioms: {json_data.get("idioms", None)}
        Slang: {json_data.get("slang", None)}
        Rating: {json_data.get("rating_star", None)}
        Explanation: {json_data.get("explanation", None)}
        Voice: {audio_embed}
        ObsidianLink: {json_data.get("obsidian_uri", None)}
        PlayPhraseMe: {json_data.get("playphrase_me_url", None)}
        Tags: {tag}
        END
        """

    return textwrap.dedent(anki_template)
