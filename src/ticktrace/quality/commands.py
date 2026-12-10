"""命令行：`ticktrace quality run|latency`（design §7.1、§7.3）。"""

# 子命令按需延迟导入，避免每次启动命令行都加载 ClickHouse 客户端等依赖
# ruff: noqa: PLC0415

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_RULES = Path("config/quality.yaml")


def _run(args: argparse.Namespace) -> int:
    from ticktrace.quality.config import Scope, load_rules
    from ticktrace.quality.engine import run_rules
    from ticktrace.store.clickhouse import connect

    if args.date:
        d0 = d1 = date.fromisoformat(args.date)
    elif args.date_from and args.date_to:
        d0, d1 = date.fromisoformat(args.date_from), date.fromisoformat(args.date_to)
    else:
        raise SystemExit("需要 --date，或同时给出 --from 和 --to")
    scope = Scope(d0, d1, tuple(args.entities or ()))
    report = run_rules(connect(), load_rules(args.config), scope, args.rules, args.max_quarantine)
    print(f"run_id: {report.run_id}  scope: {report.scope}  quarantined: {report.quarantined}")
    print(f"{'rule':32} {'table':18} {'checked':>10} {'failed':>8} {'ms':>9}  passed")
    for r in report.results:
        print(
            f"{r.rule:32} {r.target:18} {r.checked_rows:>10} {r.failed_rows:>8} "
            f"{r.duration_ms:>9.1f}  {r.passed}"
        )
    return 1 if report.failed_rules and args.strict else 0


def _latency(args: argparse.Namespace) -> int:
    from ticktrace.quality.latency import compute_latency, write_latency
    from ticktrace.store.clickhouse import connect

    client = connect()
    rows = compute_latency(client, date.fromisoformat(args.date))
    write_latency(client, rows)
    print(f"latency_daily: 写入 {len(rows)} 行")
    for r in rows:
        print(
            f"{r.inst_id} {r.hour:02d}h n={r.samples} p50={r.p50_ms:.1f} p99={r.p99_ms:.1f} "
            f"max={r.max_ms:.1f} "
            f"corr_p50={r.p50_corr_ms} corr_p99={r.p99_corr_ms}"
        )
    return 0


def register(sub: Any) -> None:
    p = sub.add_parser("quality", help="数据质量规则与采集延迟").add_subparsers(dest="sub", required=True)
    run = p.add_parser("run", help="执行质量规则，结果写 dq_results，违规行写 dq_quarantine")
    run.add_argument("--date", help="交易日 YYYY-MM-DD")
    run.add_argument("--from", dest="date_from", help="起始交易日（与 --to 一起用）")
    run.add_argument("--to", dest="date_to", help="结束交易日")
    run.add_argument("--rules", nargs="*", help="只执行这些规则（默认全部启用的规则）")
    run.add_argument("--entities", nargs="*", help="只检查这些交易对或股票代码")
    run.add_argument("--config", type=Path, default=DEFAULT_RULES, help="规则配置文件")
    run.add_argument("--max-quarantine", type=int, default=10_000, help="每条规则最多写入隔离表的行数")
    run.add_argument("--strict", action="store_true", help="有 error 级规则不通过时返回非 0")
    run.set_defaults(handler=_run)
    lat = p.add_parser("latency", help="计算采集延迟分位数，写 latency_daily")
    lat.add_argument("--date", required=True, help="交易日 YYYY-MM-DD（UTC+8）")
    lat.set_defaults(handler=_latency)
