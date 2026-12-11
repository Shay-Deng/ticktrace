"""命令行：`ticktrace mcp serve`（design §14），stdio 传输，供 Claude Code、Claude Desktop 等客户端启动。"""

# 子命令按需延迟导入，避免每次启动命令行都加载 mcp SDK

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any


def build(args: argparse.Namespace) -> Any:
    """按命令行参数组装工具和 MCP 服务（测试也用它）。"""
    from ticktrace.agent.prom import Prometheus
    from ticktrace.agent.server import Audit, build_server
    from ticktrace.agent.settings import AgentConfig
    from ticktrace.agent.sql_exec import SqlRunner
    from ticktrace.agent.tools import TickTraceTools
    from ticktrace.api.db import ClickHouseDB
    from ticktrace.api.settings import ApiConfig
    from ticktrace.client import TickTraceClient
    from ticktrace.config import ClickHouseConfig

    cfg = AgentConfig()
    sql = None
    if not args.no_sql:
        timeout = args.sql_timeout or cfg.sql_timeout
        ch = ClickHouseConfig()
        api_cfg = ApiConfig(
            max_inflight=cfg.sql_max_inflight,
            queue_timeout=2.0,
            query_timeout=timeout,
            max_memory=cfg.sql_max_memory,
        )
        db = ClickHouseDB(api_cfg, ch)
        sql = SqlRunner(db, database=ch.database, timeout=timeout, max_memory=cfg.sql_max_memory)
    tools = TickTraceTools(
        TickTraceClient(args.api_url or cfg.api_url, timeout=cfg.http_timeout, max_retries=2),
        prom=Prometheus(args.prom_url or cfg.prom_url),
        reports_dir=Path(args.reports_dir) if args.reports_dir else cfg.reports_dir,
        sql=sql,
        power_log=Path(args.power_log) if getattr(args, "power_log", None) else cfg.power_log,
        max_output_bytes=cfg.max_output_bytes,
    )
    audit = Audit(Path(args.audit_log) if args.audit_log else None)
    return build_server(tools, audit)


def _serve(args: argparse.Namespace) -> int:
    # stdout 是 MCP 协议通道，日志只能写 stderr（命令行入口已把 logging 配到 stderr）
    build(args).run("stdio")
    return 0


def register(sub: Any) -> None:
    parser = sub.add_parser("mcp", help="智能体工具层：只读 MCP 服务（design §14）")
    mcp = parser.add_subparsers(dest="sub", required=True)
    serve = mcp.add_parser("serve", help="以 stdio 方式运行 MCP 服务")
    serve.add_argument("--api-url", help="查询服务地址，默认 TICKTRACE_API_URL 或 http://127.0.0.1:18000")
    serve.add_argument(
        "--prom-url", help="Prometheus 地址，默认 TICKTRACE_PROM_URL 或 http://127.0.0.1:19090"
    )
    serve.add_argument("--reports-dir", help="日报目录，默认仓库的 reports/daily")
    serve.add_argument("--sql-timeout", type=int, help="run_sql 单个查询的秒数上限，默认 10")
    serve.add_argument("--no-sql", action="store_true", help="关闭 run_sql 和 sql_schema")
    serve.add_argument(
        "--power-log",
        help="事先导出的 pmset 电源日志文本，默认 TICKTRACE_HOST_POWER_LOG（不设则该工具不可用）",
    )
    serve.add_argument("--audit-log", help="另把每次工具调用写成 JSONL 到这个文件")
    serve.set_defaults(handler=_serve)
