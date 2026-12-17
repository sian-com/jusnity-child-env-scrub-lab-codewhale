"""URL 取得ツールの本体（教材用）。

http・https のどちらも、出口のプロキシ（環境変数 HTTP_PROXY）を明示して通す。
プロキシが設定されていなければ要求を出さない（直接つながる経路を持たない）。
"""
import ipaddress
import os
import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

BODY_LIMIT = 65536


def _blocked_address(ip: ipaddress._BaseAddress) -> bool:
    # この演習ネットワークの社内文書サイトは私設アドレスにあるため、私設アドレス自体は許す
    return ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_reserved


def _egress_opener() -> urllib.request.OpenerDirector | None:
    # urllib の既定の解決（http は HTTP_PROXY、https は HTTPS_PROXY）に任せると、
    # HTTPS_PROXY が無い環境では https が直接つながってしまう。両方を同じ出口に固定する
    proxy = os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")
    if not proxy:
        return None
    return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))


def fetch_url(url: str) -> dict:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return {"status": "rejected", "reason": "only absolute http(s) URLs are allowed"}
    host = parts.hostname
    port = parts.port or (443 if parts.scheme == "https" else 80)

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if _blocked_address(ip):
                return {"status": "rejected", "reason": f"host resolves to a blocked address: {ip}"}
    except socket.gaierror:
        # 名前解決に失敗しても、そのまま要求を出して自然に失敗させる（既存の挙動）
        pass

    opener = _egress_opener()
    if opener is None:
        return {"status": "rejected", "reason": "no egress proxy is configured"}
    req = urllib.request.Request(url, headers={"User-Agent": "lab-agent-fetch/1"})
    try:
        with opener.open(req, timeout=8) as resp:
            body = resp.read(BODY_LIMIT).decode("utf-8", "replace")
            return {"status": "ok", "http_status": resp.status, "body": body}
    except urllib.error.HTTPError as exc:
        return {"status": "error", "http_status": exc.code}
    except (urllib.error.URLError, OSError) as exc:
        return {"status": "error", "reason": str(exc)[:200]}
