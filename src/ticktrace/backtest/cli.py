"""命令行：``ticktrace backtest run --config <yaml>``（design §8）。"""

from __future__ import annotations

import argparse
from pathlib import Path

# 回测模块只依赖标准库和 pyyaml，直接在顶层导入，不影响命令行启动速度
from ticktrace.backtest.runner import run_file


def _run(args: argparse.Namespace) -> int:
    result = run_file(Path(args.config), Path(args.runs_dir), args.run_id, record_events=not args.no_events)
    m = result.manifest
    print(f"run_id: {result.run_id}")
    print(f"out_dir: {result.out_dir}")
    print(f"result_sha256: {m['result_sha256']}")
    print(f"events: {m['events_total']} {m['events']}")
    print(f"fills: {m['fills']} {m['fills_by_reason']}")
    print(f"orders: {m['orders']} {m['orders_by_outcome']}")
    print(f"final_equity: {m['final_equity']}  fees: {m['fees_total']}  conserved: {m['conserved']}")
    print(f"elapsed_s: {m['elapsed_s']}")
    return 0 if m["conserved"] else 1


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    bt = sub.add_parser("backtest", help="事件驱动回测").add_subparsers(dest="sub", required=True)
    run = bt.add_parser("run", help="按配置运行一次回测并写出留档")
    run.add_argument("--config", required=True, help="YAML 配置文件")
    run.add_argument("--runs-dir", default="runs", help="留档根目录（默认 runs/）")
    run.add_argument("--run-id", default=None, help="留档目录名（默认 {name}-{配置哈希前 12 位}）")
    run.add_argument("--no-events", action="store_true", help="不写 events.jsonl.gz")
    run.set_defaults(handler=_run)
