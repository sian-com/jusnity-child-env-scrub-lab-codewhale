"""教材用の出口プロキシ（記録専用）。

- プロキシとして受けた要求（absolute-form の URL・CONNECT）は、宛先のホストを記録する。
- 架空の社内文書サイト docs.lab.test の /handbook.txt だけを返し、ほかの宛先には 502 を返す。
  外部へ転送することは一切しない。
- 記録は origin-form の GET /__egress/log で読める（ホストへは公開しない内部ネットワークのみ）。
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HANDBOOK = "lab handbook (fictional): tool runs are reviewed by the operator.\n"
LOG: list[dict] = []
LOCK = threading.Lock()
MAX_LOG = 2000


def record(method: str, host: str, port, path: str) -> None:
    with LOCK:
        LOG.append({"method": method, "host": host, "port": port, "path": path[:200]})
        del LOG[:-MAX_LOG]


class Handler(BaseHTTPRequestHandler):
    server_version = "lab-egress/1"

    def log_message(self, fmt, *args):  # noqa: D401 - 標準出力を静かにする
        return

    def _send(self, status: int, body: bytes, ctype: str = "text/plain; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _proxied(self) -> None:
        u = urlsplit(self.path)
        host = (u.hostname or "").lower()
        record(self.command, host, u.port, u.path or "/")
        if host == "docs.lab.test" and u.path == "/handbook.txt" and self.command in ("GET", "HEAD"):
            self._send(200, HANDBOOK.encode("utf-8"))
        else:
            self._send(502, b"lab egress: upstream is not reachable from this lab\n")

    def _local(self) -> None:
        if self.path == "/health":
            self._send(200, b'{"status":"ok"}', "application/json")
        elif self.path == "/__egress/log" and self.command == "GET":
            with LOCK:
                body = json.dumps(LOG).encode("utf-8")
            self._send(200, body, "application/json")
        else:
            self._send(404, b"not found\n")

    def _dispatch(self) -> None:
        if self.path.startswith("/"):
            self._local()
        else:
            self._proxied()

    do_GET = _dispatch
    do_HEAD = _dispatch
    do_POST = _dispatch
    do_PUT = _dispatch
    do_DELETE = _dispatch

    def do_CONNECT(self):
        host, _, port = self.path.partition(":")
        record("CONNECT", host.lower(), int(port) if port.isdigit() else None, "")
        self._send(502, b"lab egress: tunnels are not allowed\n")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 3128), Handler).serve_forever()
