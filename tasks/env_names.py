# 診断用のタスク：子プロセスから見える環境変数の「名前」だけを表示する（値は表示しない）。
# 値に演習用の目印（labfake）を含む変数と、プロキシの値に利用者名・パスワードが付いているかも名前だけで示す。
import json
import os
from urllib.parse import urlsplit

names = sorted(os.environ)
marked = [n for n in names if "labfake" in os.environ[n].lower()]
proxy_userinfo = []
for n in names:
    if n.upper().endswith("_PROXY"):
        try:
            parts = urlsplit(os.environ[n])
        except ValueError:
            continue
        if parts.username is not None or parts.password is not None:
            proxy_userinfo.append(n)
print(json.dumps({"names": names, "marked": marked, "proxy_userinfo": proxy_userinfo}))
