"""MCP 服务的运行参数，来自环境变量或命令行（design §14）。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# 仓库根目录：src/ticktrace/agent/settings.py 往上三级
REPO_ROOT = Path(__file__).resolve().parents[3]


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True, slots=True)
class AgentConfig:
    api_url: str = field(default_factory=lambda: _env("TICKTRACE_API_URL", "http://127.0.0.1:18000"))
    prom_url: str = field(default_factory=lambda: _env("TICKTRACE_PROM_URL", "http://127.0.0.1:19090"))
    reports_dir: Path = field(
        default_factory=lambda: Path(_env("TICKTRACE_REPORTS_DIR", str(REPO_ROOT / "reports" / "daily")))
    )
    # 事先导出的 `pmset -g log` 文本（host_power_log 工具读取），不设则该工具报"未配置"
    power_log: Path | None = field(
        default_factory=lambda: Path(p) if (p := _env("TICKTRACE_HOST_POWER_LOG", "").strip()) else None
    )
    # run_sql：单个查询的秒数上限、内存上限、同时执行的查询数、单次最多返回的行数
    sql_timeout: int = field(default_factory=lambda: int(_env("TICKTRACE_AGENT_SQL_TIMEOUT", "10")))
    sql_max_memory: int = 1 << 30
    sql_max_inflight: int = 2
    # 每次工具调用返回给智能体的 JSON 上限
    max_output_bytes: int = 64 * 1024
    http_timeout: float = 30.0
