from typing import List, Optional

from pydantic import BaseModel, Field


# Gemini のアウトプット JSON スキーマ。
# 各 Field の description は Gemini への構造化出力プロンプトの一部として送られるため、
# 文言を変更すると LLM の出力品質・契約が変わる。description は一切変更しないこと。
class WordAnalysis(BaseModel):
    contextual_translation: str = Field(
        description="[日本語必須] この場面での文章の意訳（日本語の感覚でどのような意味か、ニュアンスを大切に）"
    )
    precise_translation: str = Field(
        description="[日本語必須] 単語の意味を正確に捉えた、文章の正確な日本語訳"
    )
    frequency_rating: int = Field(
        description="単語の日常会話での出現頻度、英会話学習における単語の重要度を点数化",
        ge=1,
        le=5,
    )
    ipa: str = Field(description="単語の発音記号（アメリカ英語）")
    part_of_speech: str = Field(
        description="[ENGLISH ONLY] 文章中での品詞（noun, verb, adjective, adverb, etc.）"
    )
    english_definition: str = Field(
        description="[ENGLISH ONLY] できるだけ最小限に短く、中学・高校英語レベルでの簡潔な定義"
    )
    japanese_meaning: str = Field(
        description="[日本語必須] この特定の文脈における単語の最も適切な日本語訳と簡潔な説明"
    )
    example_sentence: str = Field(
        description="[英語+日本語] 単語を使った今日から使える簡単な例文「英語文（日本語訳）」形式"
    )
    core_meaning: Optional[str] = Field(
        description="[日本語必須] 単語の核となる意味や語源的説明。別の文脈での意味も含む"
    )
    antonyms: List[str] = Field(
        description="[ENGLISH ONLY] 中学・高校英語レベルでの対義語のリスト（重要度順）"
    )
    synonyms: List[str] = Field(
        description="[ENGLISH ONLY] 中学・高校英語レベルでの類義語のリスト（最も近い意味順）"
    )
    slang: Optional[str] = Field(
        description="[英語+日本語] 文中に含まれるスラング表現の説明"
    )
    idioms: Optional[str] = Field(
        description="[英語+日本語] 文中に含まれる熟語・連語・群動詞・慣用句の説明。熟語の判定は緩くて問題ないです。特別な単語の組み合わせパターンがあれば解説してください。"
    )
    japanese_usage: Optional[str] = Field(
        description="[日本語必須] 日本でカタカナ英語や商品名として馴染み深いものの説明"
    )
    memory_aids: Optional[str] = Field(
        description="[日本語必須] 単語を効果的に覚えるためのコツや関連付け"
    )
    terminology: Optional[str] = Field(
        description="[日本語必須] IT、プログラミング、マーケティングでの専門用語になっているかどうか"
    )
    explanation: str = Field(
        description="[日本語必須] 英単語・英文の説明の最終説明＆総括。"
    )
