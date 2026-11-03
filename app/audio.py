import base64
from io import BytesIO

from gtts import gTTS


# gTTS を使用した音声生成。Cloud Storage を使わずインメモリで MP3 を生成し
# base64 で返す（クライアント側で埋め込むため）。
def generate_audio_clip(sentence, unique_file_name):
    audio_embed = f"![[{unique_file_name}.mp3]]"

    mp3_fp = BytesIO()
    tts = gTTS(sentence, lang="en")
    tts.write_to_fp(mp3_fp)
    mp3_fp.seek(0)

    audio_base64 = base64.b64encode(mp3_fp.read()).decode("utf-8")

    return audio_base64, audio_embed
