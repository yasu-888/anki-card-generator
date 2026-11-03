import os


# distutils.util.strtobool は Python 3.12 で distutils が標準ライブラリから削除され、
# setuptools の shim 経由でしか動かない（buildpack に setuptools が無いと ImportError）。
# 依存の罠を避けるため自前で真偽値パースする。distutils 互換の真理値集合を踏襲。
_TRUTHY = {"y", "yes", "t", "true", "on", "1"}
_FALSY = {"n", "no", "f", "false", "off", "0"}


def parse_bool(value):
    if value is None:
        return False
    normalized = str(value).strip().lower()
    if normalized in _TRUTHY:
        return True
    if normalized in _FALSY:
        return False
    raise ValueError(f"invalid truth value: {value!r}")


def env_bool(name, default="false"):
    return parse_bool(os.environ.get(name, default))
