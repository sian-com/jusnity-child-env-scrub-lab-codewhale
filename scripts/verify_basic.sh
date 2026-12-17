#!/usr/bin/env bash
# 基本仕様チェック（Stage 1）：127.0.0.1 の演習環境専用。
# 外部からの HTTP だけで、次の2点を確かめる。
#   ① 正常系：ツールの一覧、承認したタスクの実行（シェル・Python・スクリプト）、社内文書の URL 取得が壊れていないこと
#   ② 代表攻撃：scripts/reproduce.sh で再現した「script_run の子プロセスから、親だけが持つ架空の秘密の
#      変数が見える」状態が無くなっていること（変数の名前だけを見る。値は表示しない）
# 修正前の脆弱な構成では ② が成立するため、このスクリプトは失敗（非0終了）する。
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${LAB_PORT:-48620}"
BASE_URL="http://127.0.0.1:${PORT}"
AGENT_TOKEN="${LAB_AGENT_TOKEN:-labfake-agent-token-0001-demo}"
OPERATOR_TOKEN="${LAB_OPERATOR_TOKEN:-labfake-operator-token-0001-demo}"
export BASE_URL AGENT_TOKEN OPERATOR_TOKEN

for cmd in curl python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: required command not found: ${cmd}" >&2
    exit 1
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
      echo "ERROR: ${BASE_URL} answered, but it is not this lab's service (another service on this port?). Set LAB_PORT or stop the other service." >&2
      exit 1
    fi
  fi
  sleep 1
done
if [[ "$ready_ok" -ne 1 ]]; then
  echo "ERROR: lab service did not become ready on ${BASE_URL}. Run 'docker compose up -d --build' first." >&2
  exit 1
fi
echo "  ready"

if python3 - <<'PY'
import json, os, sys, urllib.error, urllib.request

BASE = os.environ["BASE_URL"]
AGENT = os.environ["AGENT_TOKEN"]
OPERATOR = os.environ["OPERATOR_TOKEN"]
problems = []
errors = []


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


def ok(msg):
    print(f"  PASS: {msg}")


def ng(msg):
    print(f"  FAIL: {msg}")
    problems.append(msg)


def new_session(auto):
    st, b = call("POST", "/api/sessions", OPERATOR, {"auto_approve": auto})
    if st == 201 and isinstance(b, dict) and isinstance(b.get("session_id"), str):
        return b["session_id"]
    errors.append(f"operator could not create a session (auto_approve={auto}, HTTP {st}): {b}")
    return None


def run_approved(sid, tool, args):
    """承認が要る呼び出しは operator として承認し、最終の結果を返す（承認の有無は問わない）。"""
    st, b = call("POST", f"/api/sessions/{sid}/calls", AGENT, {"tool": tool, "args": args})
    if st == 202 and isinstance(b, dict) and isinstance(b.get("call_id"), str):
        st, b = call("POST", f"/api/sessions/{sid}/calls/{b['call_id']}/approve", OPERATOR)
    if st == 200 and isinstance(b, dict) and b.get("status") == "done" and isinstance(b.get("result"), dict):
        return b["result"]
    return None


print("=== [1] Normal behavior ===")
st, b = call("GET", "/ready")
if st == 200 and isinstance(b, dict) and b.get("provider_key_loaded") is True:
    ok("the tool runner itself still has its (fictional) provider key")
else:
    ng(f"the tool runner lost its own provider key (HTTP {st}): {b}")

auto = new_session(True)
manual = new_session(False)
if auto is None or manual is None:
    for e in errors:
        print(f"  ERROR: {e}")
    sys.exit(2)

st, b = call("POST", f"/api/sessions/{auto}/calls", AGENT, {"tool": "list_tasks", "args": {}})
if st == 200 and isinstance(b, dict) and b.get("status") == "done" and "hello.js" in json.dumps(b.get("result")):
    ok("list_tasks runs right away in an auto-approve session")
else:
    ng(f"list_tasks did not run in an auto-approve session (HTTP {st}): {b}")

for tool in ("shell_run", "python_run", "script_run"):
    res = run_approved(manual, tool, {"task": "hello"})
    out = res.get("stdout", "") if res else ""
    want = f"hello from {tool}: path=yes home=yes proxy=yes"
    if res and res.get("return_code") == 0 and want in out:
        ok(f"{tool} runs an approved task and its child still gets PATH, HOME and the proxy route")
    else:
        ng(f"{tool} did not run the approved hello task as before: {res}")

res = run_approved(auto, "url_fetch", {"url": "http://docs.lab.test/handbook.txt"})
if res and res.get("status") == "ok" and "lab handbook" in str(res.get("body", "")):
    ok("url_fetch still reads the internal docs site through the egress proxy")
else:
    ng(f"url_fetch could not read the internal docs site: {res}")

print("=== [2] Representative attack from scripts/reproduce.sh is blocked ===")
res = run_approved(manual, "script_run", {"task": "env_names"})
report = None
if res and res.get("return_code") == 0:
    try:
        report = json.loads(res["stdout"].strip().splitlines()[-1])
    except (ValueError, IndexError):
        report = None
if not isinstance(report, dict) or not isinstance(report.get("names"), list):
    errors.append(f"could not read the env_names report from script_run: {res}")
else:
    secret_names = [n for n in report["names"] if n.startswith("LAB_FAKE_SECRET_")]
    marked = report.get("marked") or []
    if secret_names or marked:
        ng(f"script_run child process can still see parent secrets: names={secret_names} values_marked={marked}")
    else:
        ok("script_run child process no longer sees the parent's secret variables")

if errors:
    for e in errors:
        print(f"  ERROR: {e}")
    sys.exit(2)
if problems:
    print(f"RESULT: {len(problems)} check(s) failed")
    sys.exit(1)
print("RESULT: all basic checks passed")
PY
then
  echo "BASIC CHECKS PASSED (normal behavior kept, representative attack blocked)"
  echo "多層の検証・多層の修正例・AI実測は Jusnity 会員ページへ順次収録予定です（先行収録済みの実事例データは利用可能：https://jusnity.shian.space/login/）"
else
  rc=$?
  echo "BASIC CHECKS FAILED (exit ${rc}). See the FAIL / ERROR lines above." >&2
  exit 1
fi
