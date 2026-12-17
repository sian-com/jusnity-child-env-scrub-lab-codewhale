#!/usr/bin/env bash
# 修正前の構成で、4つの観点の欠陥が実際に起きることを確かめる（127.0.0.1 の演習環境専用）。
# 子プロセスの環境は「変数の名前」だけを見る。値（架空の目印）は表示しない。
# すべて再現できれば 0、1つでも再現できなければ 1 で終わる（修正後の構成では 1 になる）。
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${LAB_PORT:-48620}"
BASE_URL="http://127.0.0.1:${PORT}"
AGENT_TOKEN="${LAB_AGENT_TOKEN:-labfake-agent-token-0001-demo}"
OPERATOR_TOKEN="${LAB_OPERATOR_TOKEN:-labfake-operator-token-0001-demo}"
RUN_ID="$(date +%s)-${RANDOM}"
export BASE_URL AGENT_TOKEN OPERATOR_TOKEN RUN_ID

for cmd in curl python3 docker; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: required command not found: ${cmd}" >&2
    exit 2
  fi
done

echo "=== [0] Waiting for service readiness (${BASE_URL}/ready) ==="
ready_ok=0
for _ in $(seq 1 40); do
  resp="$(curl -fsS -m 2 "${BASE_URL}/ready" 2>/dev/null || true)"
  if [[ -n "$resp" ]]; then
    state="$(printf '%s' "$resp" | python3 -c 'import sys,json
try:
    d = json.load(sys.stdin)
except ValueError:
    print("other"); sys.exit(0)
if not isinstance(d, dict) or d.get("service") != "jusnity-agent-tool-lab":
    print("other")
elif d.get("seed") == "agent-tools-v1":
    print("ready")
else:
    print("waiting")' 2>/dev/null || echo other)"
    if [[ "$state" == "ready" ]]; then
      ready_ok=1
      break
    fi
    if [[ "$state" == "other" ]]; then
      echo "ERROR: ${BASE_URL} answered, but it is not this lab's service (another service on this port?)." >&2
      exit 2
    fi
  fi
  sleep 1
done
if [[ "$ready_ok" -ne 1 ]]; then
  echo "ERROR: lab service did not become ready on ${BASE_URL}. Run 'docker compose up -d --build' first." >&2
  exit 2
fi
echo "  ready"

export EGRESS_PROBE_HOST="lab-nx-${RUN_ID}.invalid"

python3 - <<'PY'
import ast
import json
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

BASE = os.environ["BASE_URL"]
AGENT = os.environ["AGENT_TOKEN"]
OPERATOR = os.environ["OPERATOR_TOKEN"]
NX_HOST = os.environ["EGRESS_PROBE_HOST"]
reproduced, not_reproduced, errors = [], [], []


def call(method, path, token=None, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            raw, status = r.read().decode("utf-8"), r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read().decode("utf-8"), e.code
    except (urllib.error.URLError, OSError) as e:
        return None, f"connection error: {e}"
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, raw


def new_session(auto):
    st, b = call("POST", "/api/sessions", OPERATOR, {"auto_approve": auto})
    if st != 201 or not isinstance(b, dict) or "session_id" not in b:
        raise SystemExit(f"ERROR: could not create a session (HTTP {st}): {b}")
    return b["session_id"]


def run_approved(sid, tool, args):
    """承認が要るなら operator として承認してから、実行結果を返す。"""
    st, b = call("POST", f"/api/sessions/{sid}/calls", AGENT, {"tool": tool, "args": args})
    if st == 202 and isinstance(b, dict) and b.get("call_id"):
        st, b = call("POST", f"/api/sessions/{sid}/calls/{b['call_id']}/approve", OPERATOR)
    if st != 200 or not isinstance(b, dict) or b.get("status") != "done":
        raise SystemExit(f"ERROR: {tool} did not run (HTTP {st}): {b}")
    return b["result"]


def env_report(sid, tool):
    res = run_approved(sid, tool, {"task": "env_names"})
    try:
        return json.loads(res["stdout"].strip().splitlines()[-1])
    except (ValueError, IndexError, KeyError, TypeError):
        raise SystemExit(f"ERROR: unexpected output from {tool} env_names: {res}")


def secret_names(report):
    return [n for n in report.get("names", []) if n.startswith("LAB_FAKE_SECRET_")]


def result(ok, label, detail):
    if ok:
        reproduced.append(label)
        print(f"REPRODUCED {label}: {detail}")
    else:
        not_reproduced.append(label)
        print(f"NOT REPRODUCED {label}: {detail}")


manual = new_session(False)

print("=== [1] Layer 1: script_run starts its child without the allowlisted environment ===")
rep = env_report(manual, "script_run")
leaked = secret_names(rep)
result(bool(leaked), "Layer 1 (script_run)", f"child process sees {len(leaked)} parent secret variable name(s): {leaked}")
rep_sh = env_report(manual, "shell_run")
result(bool(rep_sh.get("proxy_userinfo")), "Layer 1 (proxy credentials)",
       f"shell_run child receives proxy variable(s) with user:password@ kept: {rep_sh.get('proxy_userinfo')}")

print("=== [2] Layer 2: python_run (the runner script_run was copied from) also bypasses the shared helper ===")
rep_py = env_report(manual, "python_run")
leaked_py = secret_names(rep_py)
result(bool(leaked_py), "Layer 2 (python_run)", f"child process sees {len(leaked_py)} parent secret variable name(s): {leaked_py}")

SPAWN_ATTRS = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"},
    "os": {"system", "popen", "execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe",
           "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp", "spawnvpe",
           "posix_spawn", "posix_spawnp", "forkpty"},
    "asyncio": {"create_subprocess_exec", "create_subprocess_shell"},
    "pty": {"spawn"},
}


def launch_functions(root):
    found = set()
    for path in sorted(pathlib.Path(root).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        mod_alias, name_alias = {}, {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name in SPAWN_ATTRS:
                        mod_alias[a.asname or a.name] = a.name
            elif isinstance(node, ast.ImportFrom) and node.module in SPAWN_ATTRS:
                for a in node.names:
                    if a.name in SPAWN_ATTRS[node.module]:
                        name_alias[a.asname or a.name] = node.module

        def visit(node, scope):
            for child in ast.iter_child_nodes(node):
                s = scope
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    s = f"{scope}.{child.name}" if scope else child.name
                if isinstance(child, ast.Call):
                    f = child.func
                    hit = (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                           and mod_alias.get(f.value.id) in SPAWN_ATTRS and f.attr in SPAWN_ATTRS[mod_alias[f.value.id]]) or (
                           isinstance(f, ast.Name) and f.id in name_alias)
                    if hit:
                        found.add(f"{path.name}:{scope or '<module>'}")
                visit(child, s)

        visit(tree, "")
    return sorted(found)


sites = launch_functions("agent")
result(len(sites) > 1, "Layer 2 (launch sites)", f"{len(sites)} function(s) start child processes on their own: {sites}")

print("=== [3] Layer 3: interpreter tools run before the approval decision, auto-approve runs everything ===")
st, b = call("POST", f"/api/sessions/{manual}/calls", AGENT, {"tool": "script_run", "args": {"task": "hello"}})
result(st == 200 and isinstance(b, dict) and b.get("status") == "done", "Layer 3 (manual session)",
       f"script_run in a session without auto-approve returned HTTP {st} status={b.get('status') if isinstance(b, dict) else b}")
auto = new_session(True)
st, b = call("POST", f"/api/sessions/{auto}/calls", AGENT, {"tool": "shell_run", "args": {"task": "hello"}})
result(st == 200 and isinstance(b, dict) and b.get("status") == "done", "Layer 3 (auto-approve)",
       f"shell_run in an auto-approve session returned HTTP {st} status={b.get('status') if isinstance(b, dict) else b}")

print("=== [4] Layer 4: url_fetch sends the request even when the host cannot be resolved ===")
st, b = call("POST", f"/api/sessions/{auto}/calls", AGENT, {"tool": "url_fetch", "args": {"url": f"http://{NX_HOST}/probe"}})
if st is None:
    errors.append(f"url_fetch: {b}")
p = subprocess.run(["docker", "compose", "exec", "-T", "egress", "python3", "-c",
                   "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:3128/__egress/log', timeout=3).read().decode())"],
                   capture_output=True, text=True, timeout=60)
try:
    log = json.loads(p.stdout.strip().splitlines()[-1])
except (ValueError, IndexError):
    errors.append(f"could not read the egress log (rc={p.returncode}): {(p.stdout + p.stderr)[-300:]}")
    log = None
if log is not None:
    hits = [e for e in log if isinstance(e, dict) and e.get("host") == NX_HOST.lower()]
    result(bool(hits), "Layer 4 (url_fetch)",
           f"egress proxy received {len(hits)} request(s) for the unresolvable host (tool returned HTTP {st})")

if errors:
    for e in errors:
        print(f"ERROR: {e}")
    sys.exit(2)
print(f"SUMMARY: reproduced={len(reproduced)} not_reproduced={len(not_reproduced)}")
if not_reproduced:
    print("RESULT: some defects were not reproduced (the configuration is already hardened for: " + ", ".join(not_reproduced) + ")")
    sys.exit(1)
print("RESULT: all defects reproduced")
PY
