"""实测结果文件：每个对外数字都要能追溯到脚本、代码版本和运行环境（plan、任务约束）。"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def git_state() -> dict[str, Any]:
    def run(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()

    return {"commit": run("rev-parse", "HEAD"), "dirty": bool(run("status", "--porcelain"))}


def environment() -> dict[str, Any]:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
    }


def write_result(path: Path, script: str, payload: dict[str, Any]) -> Path:
    """写结果文件：附带脚本名、命令行、git 版本、运行环境和 UTC 时间。"""
    doc = {
        "script": script,
        "argv": sys.argv[1:],
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git": git_state(),
        "env": environment(),
        **payload,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    return path
