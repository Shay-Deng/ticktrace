"""实测结果文件：每个对外数字都要能追溯到脚本、代码版本和运行环境（plan、任务约束）。"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def git_state() -> dict[str, Any]:
    def run(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()
        except FileNotFoundError:
            return ""

    commit = run("rev-parse", "HEAD")
    if not commit:
        # 容器里没有 .git（如 Airflow 镜像），用构建时写入的版本；dirty 无法判断，记为 None
        return {"commit": os.environ.get("TICKTRACE_GIT_COMMIT", "unknown"), "dirty": None}
    return {"commit": commit, "dirty": bool(run("status", "--porcelain"))}


def environment() -> dict[str, Any]:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
    }


def _relative(script: str) -> str:
    """脚本路径记成相对仓库根目录的形式，结果文件里不出现本机目录。"""
    try:
        return Path(script).resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return Path(script).name if Path(script).is_absolute() else script


def _clean_arg(arg: str) -> str:
    """命令行参数里的本机路径：仓库内的记成相对路径，家目录下的记成 ~，结果文件里不出现本机用户名。"""
    if not arg.startswith("/"):
        return arg
    p = Path(arg)
    for base, prefix in ((Path.cwd(), ""), (Path.home(), "~/")):
        try:
            rel = p.resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            continue
        return prefix + rel if prefix or rel != "." else "."
    return arg


def write_result(path: Path, script: str, payload: dict[str, Any]) -> Path:
    """写结果文件：附带脚本名、命令行、git 版本、运行环境和 UTC 时间。"""
    doc = {
        "script": _relative(script),
        "argv": [_clean_arg(a) for a in sys.argv[1:]],
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git": git_state(),
        "env": environment(),
        **payload,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    return path
