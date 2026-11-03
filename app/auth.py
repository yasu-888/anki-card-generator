import hmac
import os


# 呼び出し元（iOS ショートカット）と共有する API キー。Secret Manager から環境変数で注入する。
# 関数の URL は IAM 無しで公開しているので、これが無いと URL を知った誰でも Gemini の課金を起こせる。
# 既定値を持つと未設定でも黙って通すため、未設定・空はエラーにする（呼び出し側で 500 になり、通さない）。
# 呼び出し時に読むのは、import 時に固定すると monkeypatch.setenv が効かないため。
def _api_key():
    value = os.environ.get("CARD_GENERATOR_API_KEY", "")
    if not value:
        raise RuntimeError("必須の環境変数 CARD_GENERATOR_API_KEY が未設定です")
    return value


def is_authorized(request):
    """Authorization: Bearer <API キー> を、比べる時間から推測されないよう定数時間で比べる。"""
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    return scheme == "Bearer" and hmac.compare_digest(
        token.encode(), _api_key().encode()
    )
