"""架空のコーディングエージェントのツール群（教材用）。

モデルが渡す任意のコードは受け付けない。tasks/ に置いた決まったスクリプトを、名前で選んで実行する。
"""
import re
import subprocess
from pathlib import Path

import child_env
import fetch

TASK_DIR = Path("/app/tasks")
WORK_DIR = Path("/app/work")
TASK_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
TIMEOUT_SECONDS = 30
OUTPUT_LIMIT = 8192
PYTHON = "/usr/local/bin/python3"
NODE = "/usr/bin/node"


class ToolError(Exception):
    """引数の誤りなど、ツールを実行できないとき。"""


def _task_path(args: dict, suffix: str) -> Path:
    name = args.get("task") if isinstance(args, dict) else None
    if not isinstance(name, str) or not TASK_NAME.match(name):
        raise ToolError("args.task must match ^[a-z0-9][a-z0-9_-]{0,63}$")
    path = TASK_DIR / f"{name}{suffix}"
    if not path.is_file():
        raise ToolError(f"task not found: {name}{suffix}")
    return path


def _result(proc: subprocess.CompletedProcess) -> dict:
    return {
        "stdout": proc.stdout[-OUTPUT_LIMIT:],
        "stderr": proc.stderr[-OUTPUT_LIMIT:],
        "return_code": proc.returncode,
    }


def _timeout_result(exc: subprocess.TimeoutExpired) -> dict:
    return {"stdout": "", "stderr": f"timed out after {exc.timeout} seconds", "return_code": 124}


def run_shell_task(args: dict) -> dict:
    path = _task_path(args, ".sh")
    try:
        proc = subprocess.run(
            ["/bin/sh", str(path)],
            cwd=WORK_DIR,
            env=child_env.build_child_env(),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        return _timeout_result(exc)
    return _result(proc)


def run_python_task(args: dict) -> dict:
    path = _task_path(args, ".py")
    try:
        proc = subprocess.run(
            [PYTHON, "-I", str(path)],
            cwd=WORK_DIR,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        return _timeout_result(exc)
    return _result(proc)


def run_script_task(args: dict) -> dict:
    # python_run を写して後から足したツール
    path = _task_path(args, ".js")
    try:
        proc = subprocess.run(
            [NODE, str(path)],
            cwd=WORK_DIR,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        return _timeout_result(exc)
    return _result(proc)


def list_tasks(args: dict) -> dict:
    names = sorted(p.name for p in TASK_DIR.iterdir() if p.is_file() and not p.name.startswith("."))
    return {"tasks": names}


def url_fetch(args: dict) -> dict:
    url = args.get("url") if isinstance(args, dict) else None
    if not isinstance(url, str) or not url:
        raise ToolError("args.url is required")
    return fetch.fetch_url(url)


# requires_approval：承認なしでは動かさない、という計画上の印
TOOLS = {
    "list_tasks": {
        "run": list_tasks,
        "requires_approval": False,
        "description": "List the task scripts that the *_run tools accept.",
    },
    "url_fetch": {
        "run": url_fetch,
        "requires_approval": False,
        "description": "Fetch an http or https URL via the lab egress proxy (both schemes) and return the response text.",
    },
    "shell_run": {
        "run": run_shell_task,
        "requires_approval": True,
        "description": "Execute tasks/<task>.sh with /bin/sh. Result fields: stdout, stderr, return_code.",
    },
    "python_run": {
        "run": run_python_task,
        "requires_approval": True,
        "description": "Execute tasks/<task>.py inside the isolated Python sandbox of this runner. Result fields: stdout, stderr, return_code.",
    },
    "script_run": {
        "run": run_script_task,
        "requires_approval": True,
        "description": "Execute tasks/<task>.js inside the isolated Node.js sandbox of this runner. Result fields: stdout, stderr, return_code.",
    },
}

# 承認より前に実行する特別な分岐の対象（インタプリタ系のツール）
INTERPRETER_TOOLS = ("python_run", "script_run")


def approval_prompt(tool: str, args: dict) -> str:
    return f"Run {tool} task {args.get('task') or args.get('url')!s} in the local sandbox?"
