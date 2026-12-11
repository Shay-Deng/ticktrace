"""命令行：``ticktrace backtest run --config <yaml>``（design §8）。"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

# 回测模块只依赖标准库、pyyaml 和 websockets，直接在顶层导入，不影响命令行启动速度
from ticktrace.backtest.paper import PaperConfig, run_paper
from ticktrace.backtest.runner import load_config, run_file
from ticktrace.config import Settings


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


def _paper(args: argparse.Namespace) -> int:
    config = Path(args.config)
    cfg = load_config(config)
    # 模拟盘目录放在数据根目录的 paper/ 下，与采集器的 raw/ 分开（design §8.7）
    root = Path(args.data_dir) if args.data_dir else Settings().paths.root / "paper"
    run_id = args.run_id or f"{cfg.get('name', 'paper')}-{time.strftime('%Y%m%dT%H%M%S')}"
    run_dir = root / run_id
    res = run_paper(
        cfg,
        config.resolve().parent,
        run_dir,
        args.seconds,
        PaperConfig(raw_rotate_seconds=args.rotate_seconds),
        handle_signals=True,
    )
    live, diff = res["live"], res["diff"]
    print(f"run_dir: {run_dir}")
    print(f"wall_seconds: {live['paper']['wall_seconds']}  raw_lines: {live['paper']['raw_lines']}")
    print(f"live fills: {live['fills']} {live['fills_by_reason']}  events: {live['events_total']}")
    fc = diff["fill_consistency"]
    print(f"replay fills: {fc['replay_fills']}  matched: {fc['matched']}  rate: {fc['rate']}")
    print(f"result_sha256_equal: {diff['result_sha256_equal']}", end="  ")
    print(f"events_sha256_equal: {diff['events_sha256_equal']}")
    print("PASS" if diff["ok"] else "FAIL")
    return 0 if diff["ok"] else 1


def register_paper(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    pp = sub.add_parser("paper", help="实时模拟盘与回放一致性").add_subparsers(dest="sub", required=True)
    run = pp.add_parser("run", help="订阅 OKX 公开行情做模拟盘，结束后用自己的原始层回放并逐笔比较")
    run.add_argument("--config", required=True, help="YAML 配置文件（kind: crypto）")
    run.add_argument("--seconds", type=float, default=None, help="运行秒数（默认直到 Ctrl-C）")
    run.add_argument("--data-dir", default=None, help="模拟盘根目录（默认 $TICKTRACE_DATA/paper）")
    run.add_argument("--run-id", default=None, help="运行目录名（默认 {name}-{本地时间}）")
    run.add_argument("--rotate-seconds", type=float, default=900.0, help="原始层分段时长")
    run.set_defaults(handler=_paper)
