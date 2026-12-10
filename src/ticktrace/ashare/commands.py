"""命令行：`ticktrace ashare ingest|adjust|reload`（design §6.5、§7.2）。"""

# 子命令按需延迟导入，避免每次启动命令行都加载 ClickHouse 客户端等依赖
# ruff: noqa: PLC0415

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

DEFAULT_POOL = Path("config/ashare.yaml")


def _ingest(args: argparse.Namespace) -> int:
    from ticktrace.ashare.fetch import BaostockFetcher
    from ticktrace.ashare.ingest import ingest, load_pool
    from ticktrace.config import Paths
    from ticktrace.store.clickhouse import connect

    pool = load_pool(args.config)
    today = date.fromisoformat(args.today) if args.today else datetime.now(ZoneInfo("Asia/Shanghai")).date()
    with BaostockFetcher() as fetcher:
        report = ingest(connect(), fetcher, pool, Paths().raw, today, args.codes)
    print(json.dumps(asdict(report), ensure_ascii=False, default=str, indent=1))
    return 1 if report.failed else 0


def _adjust(args: argparse.Namespace) -> int:
    from ticktrace.ashare.adjust import run_adjust
    from ticktrace.store.clickhouse import connect

    stats = run_adjust(connect(), args.codes)
    print(json.dumps(asdict(stats), ensure_ascii=False, default=str, indent=1))
    return 0


def _reload(args: argparse.Namespace) -> int:
    from ticktrace.ashare.ingest import GROUP_FACTOR, GROUP_K, clear_standard_layer, reload_segments
    from ticktrace.ashare.rawlog import read_manifest
    from ticktrace.config import Paths
    from ticktrace.store.clickhouse import connect

    root = Paths().raw
    files: list[str] = args.raw_files or [
        str(e["path"])
        for e in read_manifest(root)
        if str(e["path"]).startswith((GROUP_FACTOR + "/", GROUP_K + "/"))
    ]
    # 按段的时间顺序导入，因子段在同一时刻的日线段之前
    files.sort(key=lambda p: (p.rsplit("/", 1)[-1], not p.startswith(GROUP_FACTOR)))
    client = connect()
    if args.rebuild:
        clear_standard_layer(client)
    out = reload_segments(client, root, files)
    print(json.dumps({k: asdict(v) for k, v in out.items()}, ensure_ascii=False, indent=1))
    return 0


def register(sub: Any) -> None:
    p = sub.add_parser("ashare", help="A 股日线、复权因子与复权计算").add_subparsers(
        dest="sub", required=True
    )
    ing = p.add_parser("ingest", help="baostock 增量拉取 → 原始层 → ashare_daily / ashare_adj_factor")
    ing.add_argument("--config", type=Path, default=DEFAULT_POOL, help="股票池配置文件")
    ing.add_argument("--codes", nargs="*", help="只处理这些代码（默认整个股票池）")
    ing.add_argument("--today", help="拉取截止日期 YYYY-MM-DD（默认今天）")
    ing.set_defaults(handler=_ingest)
    adj = p.add_parser("adjust", help="重算 ashare_daily_adj 并与厂商复权价交叉验证")
    adj.add_argument("--codes", nargs="*", help="只处理这些代码（默认全部）")
    adj.set_defaults(handler=_adjust)
    rel = p.add_parser("reload", help="从原始层重新导入（已提交的批次跳过）")
    rel.add_argument("raw_files", nargs="*", help="原始段相对路径（默认清单中全部 baostock 段）")
    rel.add_argument(
        "--rebuild",
        action="store_true",
        help="先清空 ashare_daily、ashare_adj_factor 和 baostock 批次记录再导入",
    )
    rel.set_defaults(handler=_reload)
