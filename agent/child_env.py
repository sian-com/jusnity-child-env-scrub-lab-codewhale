"""子プロセスに渡す環境変数を作る共通の関数（教材用）。

親プロセスの環境をそのまま引き継がず、許可リストに通った変数だけを入れ直す。
シェルのタスク（shell_run）はこの関数を使って起動している。
"""
import os
from collections.abc import Mapping

# 子プロセスが動くのに必要な変数だけを許可する（値に秘密を持たないもの）
ALLOWED_KEYS = frozenset({
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "TERM", "SHELL", "TMPDIR", "TZ",
})
ALLOWED_PREFIXES = ("LC_",)
# 社内ネットワークなどでは、子プロセスにも出口のプロキシの経路が必要になる
PROXY_KEYS = frozenset({"HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "FTP_PROXY"})


def is_passthrough_key(key: str) -> bool:
    """子プロセスへそのまま渡してよい変数名か（許可リスト）。"""
    if key in ALLOWED_KEYS or key.startswith(ALLOWED_PREFIXES):
        return True
    return key.upper() in PROXY_KEYS


def build_child_env(overrides: Mapping[str, str] | None = None, parent: Mapping[str, str] | None = None) -> dict[str, str]:
    """親の環境から、許可リストに通った変数だけを取り出す。overrides は呼び出し側が明示する値で、最後に上書きする。"""
    source = os.environ if parent is None else parent
    env = {k: v for k, v in source.items() if is_passthrough_key(k)}
    if overrides:
        env.update(overrides)
    return env
