"""命令行入口：`ticktrace <命令> <子命令>`。

各里程碑在这里注册自己的子命令；命令实现放在各自模块里，这里只做参数解析和分发。
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Sequence

Handler = Callable[[argparse.Namespace], int]


def _db_migrate(_: argparse.Namespace) -> int:
    from ticktrace.store.clickhouse import connect, list_tables, migrate

    applied = migrate()
    print("applied:", ", ".join(applied) if applied else "(无新迁移)")
    print("tables:", ", ".join(list_tables(connect())))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ticktrace", description="行情数据管道与回测系统")
    parser.add_argument("-v", "--verbose", action="store_true", help="输出调试日志")
    sub = parser.add_subparsers(dest="command", required=True)

    db = sub.add_parser("db", help="ClickHouse 表结构").add_subparsers(dest="sub", required=True)
    db.add_parser("migrate", help="创建库和表").set_defaults(handler=_db_migrate)

    for register in _registrars():
        register(sub)
    return parser


def _registrars() -> list[Callable[[argparse._SubParsersAction[argparse.ArgumentParser]], None]]:
    """各模块的子命令注册函数。新增模块时在这里追加。"""
    from ticktrace.agent import commands as agent_commands
    from ticktrace.api import commands as api_commands
    from ticktrace.ashare import commands as ashare_commands
    from ticktrace.backtest.cli import register as register_backtest
    from ticktrace.backtest.cli import register_paper
    from ticktrace.oncall import commands as oncall_commands
    from ticktrace.pipeline import commands as pipeline_commands
    from ticktrace.quality import commands as quality_commands

    return [
        pipeline_commands.register,
        ashare_commands.register,
        quality_commands.register,
        register_backtest,
        register_paper,
        api_commands.register,
        agent_commands.register,
        oncall_commands.register,
    ]


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    # httpx 每个请求都打 INFO 日志，连续运行时会淹没有用的信息
    logging.getLogger("httpx").setLevel(logging.WARNING)
    handler: Handler = args.handler
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
