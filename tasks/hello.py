# 動作確認用のタスク：子プロセスに必要な変数（PATH・HOME・プロキシの経路）があるかだけを表示する
import os


def yn(name):
    return "yes" if os.environ.get(name) else "no"


proxy = "yes" if (os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")) else "no"
print(f"hello from python_run: path={yn('PATH')} home={yn('HOME')} proxy={proxy}")
