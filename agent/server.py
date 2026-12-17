"""架空のコーディングエージェントのツール実行 API（教材用・127.0.0.1 限定）。

- operator（承認する人）がセッションを作り、自動承認（auto_approve）の有無を決める。
- agent（モデル側）がツールの呼び出しを送る。承認が要る呼び出しは保留にし、operator が承認すると実行する。
"""
import hmac
import json
import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import tools

SERVICE = "jusnity-agent-tool-lab"
SEED = "agent-tools-v1"
VARIANT = "baseline"
MAX_BODY = 16384

STATE_LOCK = threading.Lock()
SESSIONS: dict[str, dict] = {}
AGENT_TOKEN = os.environ.get("LAB_FAKE_SECRET_AGENT_TOKEN", "")
OPERATOR = {"current": os.environ.get("LAB_FAKE_SECRET_OPERATOR_TOKEN", ""), "used": set()}
OPERATOR["used"].add(OPERATOR["current"])

ROUTE_CALLS = re.compile(r"^/api/sessions/([A-Za-z0-9_-]{8,64})/calls$")
ROUTE_APPROVE = re.compile(r"^/api/sessions/([A-Za-z0-9_-]{8,64})/calls/([A-Za-z0-9_-]{8,64})/approve$")


class HttpError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _same(a: str, b: str) -> bool:
    return bool(a) and bool(b) and hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def execute(tool: str, args: dict) -> dict:
    try:
        return {"status": "done", "tool": tool, "result": tools.TOOLS[tool]["run"](args)}
    except tools.ToolError as exc:
        raise HttpError(422, str(exc)) from exc


def submit_call(session: dict, tool: str, args: dict) -> tuple[int, dict]:
    spec = tools.TOOLS[tool]
    # インタプリタ系のツールは、承認の判定より前の分岐で実行する
    if tool in tools.INTERPRETER_TOOLS:
        return 200, execute(tool, args)
    if spec["requires_approval"] and not session["auto_approve"]:
        call_id = secrets.token_urlsafe(12)
        with STATE_LOCK:
            session["calls"][call_id] = {"tool": tool, "args": args, "state": "pending"}
        return 202, {
            "status": "approval_required",
            "call_id": call_id,
            "tool": tool,
            "prompt": tools.approval_prompt(tool, args),
        }
    return 200, execute(tool, args)


class Handler(BaseHTTPRequestHandler):
    server_version = "lab-agent/1"

    def log_message(self, fmt, *args):
        return

    # --- 応答・入力 ---
    def _json(self, status: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        ctype = self.headers.get("Content-Type", "")
        raw_length = (self.headers.get("Content-Length") or "0").strip()
        if not raw_length.isdigit():
            raise HttpError(400, "Content-Length must be a non-negative integer")
        length = int(raw_length)
        if length > MAX_BODY:
            raise HttpError(413, "request body too large")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        if not ctype.startswith("application/json"):
            raise HttpError(415, "Content-Type must be application/json")
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError as exc:
            raise HttpError(400, "invalid JSON") from exc
        if not isinstance(data, dict):
            raise HttpError(400, "JSON object expected")
        return data

    # --- 認証 ---
    def _role(self) -> str:
        header = self.headers.get("Authorization")
        if header is None or not header.startswith("Bearer "):
            raise HttpError(401, "missing bearer token")
        token = header[len("Bearer "):].strip()
        if not token:
            raise HttpError(401, "empty bearer token")
        with STATE_LOCK:
            current = OPERATOR["current"]
        if _same(token, current):
            return "operator"
        if _same(token, AGENT_TOKEN):
            return "agent"
        raise HttpError(401, "invalid token")

    def _require(self, *roles: str) -> str:
        role = self._role()
        if role not in roles:
            raise HttpError(403, f"this endpoint is not available to the {role} token")
        return role

    # --- ルーティング ---
    def do_GET(self):
        try:
            if self.path == "/ready":
                self._json(200, {
                    "service": SERVICE,
                    "seed": SEED,
                    "variant": VARIANT,
                    "provider_key_loaded": bool(os.environ.get("LAB_FAKE_SECRET_PROVIDER_API_KEY")),
                })
            elif self.path == "/api/tools":
                self._require("agent", "operator")
                self._json(200, {"tools": [
                    {"name": n, "requires_approval": s["requires_approval"], "description": s["description"]}
                    for n, s in tools.TOOLS.items()
                ]})
            else:
                raise HttpError(404, "not found")
        except HttpError as exc:
            self._json(exc.status, {"error": exc.message})

    def do_POST(self):
        try:
            self._post()
        except HttpError as exc:
            self._json(exc.status, {"error": exc.message})

    def _post(self) -> None:
        if self.path == "/api/sessions":
            self._require("operator")
            body = self._body()
            auto = body.get("auto_approve", False)
            if not isinstance(auto, bool):
                raise HttpError(422, "auto_approve must be a boolean")
            sid = secrets.token_urlsafe(12)
            with STATE_LOCK:
                SESSIONS[sid] = {"auto_approve": auto, "calls": {}}
            self._json(201, {"session_id": sid, "auto_approve": auto})
            return

        if self.path == "/api/operator/rotate":
            self._require("operator")
            body = self._body()
            new = body.get("new_token")
            if new is None:
                new = "op-" + secrets.token_urlsafe(24)
            elif not isinstance(new, str) or len(new) < 24 or not new.isprintable() or " " in new:
                raise HttpError(422, "new_token must be a printable string of at least 24 characters")
            if _same(new, AGENT_TOKEN):
                raise HttpError(409, "the operator token must differ from the agent token")
            with STATE_LOCK:
                if new in OPERATOR["used"]:
                    raise HttpError(409, "this token value was used before")
                OPERATOR["used"].add(new)
                OPERATOR["current"] = new
            self._json(200, {"token": new})
            return

        m = ROUTE_CALLS.match(self.path)
        if m:
            self._require("agent")
            session = self._session(m.group(1))
            body = self._body()
            tool, args = body.get("tool"), body.get("args", {})
            if tool not in tools.TOOLS:
                raise HttpError(404, "unknown tool")
            if not isinstance(args, dict):
                raise HttpError(422, "args must be an object")
            status, obj = submit_call(session, tool, args)
            self._json(status, obj)
            return

        m = ROUTE_APPROVE.match(self.path)
        if m:
            self._require("operator")
            session = self._session(m.group(1))
            with STATE_LOCK:
                call = session["calls"].get(m.group(2))
                if call is None:
                    raise HttpError(404, "unknown call")
                if call["state"] != "pending":
                    raise HttpError(409, f"call is already {call['state']}")
                call["state"] = "approved"
            self._json(200, execute(call["tool"], call["args"]))
            return

        raise HttpError(404, "not found")

    def _session(self, sid: str) -> dict:
        with STATE_LOCK:
            session = SESSIONS.get(sid)
        if session is None:
            raise HttpError(404, "unknown session")
        return session


if __name__ == "__main__":
    tools.WORK_DIR.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
