"""实时模拟盘回放一致率（design §8.7，保证 G6）。

1. 订阅 OKX 公开 WebSocket（books、trades-all），报文先写本次运行自己的原始层，
   再喂给与回测同一个 Engine/Matcher 和做市示例策略，运行 ``--seconds`` 秒。
2. 用这份原始层离线回放，逐笔比较成交（键：订单号、成交序号、价格、数量、原因），算回放一致率；
   同时比较订单表、``result_sha256`` 和事件流哈希。
3. 给了 ``--collector-raw`` 时，再与采集器在同一时间窗收到的行情比较（tradeId、seqId 覆盖率），
   量化两路独立采集之间的差异。只读采集器目录，不写任何东西。

结果写 ``results/m5/paper_consistency.json``。用法::

    TICKTRACE_DATA=data-m5 uv run python scripts/paper_consistency.py --seconds 3600 \\
        --collector-raw ../../../data/raw
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from ticktrace.backtest.consistency import compare_market, market_keys, raw_lines, segments_between
from ticktrace.backtest.paper import BUSINESS_GROUP, PUBLIC_GROUP, PaperConfig, raw_files, run_paper
from ticktrace.backtest.runner import load_config
from ticktrace.config import Settings
from ticktrace.results import write_result

ROOT = Path(__file__).resolve().parents[1]
# 比较两路采集时去掉时间窗两端各 10 秒：两条连接的订阅时刻不同，边缘的差异不代表漏收
EDGE_MS = 10_000


def collector_diff(
    run_dir: Path, collector: Path, insts: list[str], first_ns: int, last_ns: int
) -> dict[str, Any]:
    lo_ms, hi_ms = first_ns // 1_000_000 + EDGE_MS, last_ns // 1_000_000 - EDGE_MS
    paper_raw = run_dir / "raw"
    paper_files = [f.relative_to(paper_raw).as_posix() for f in raw_files(paper_raw)]
    coll_files = [
        rel
        for g in (PUBLIC_GROUP, BUSINESS_GROUP)
        for rel in segments_between(collector, g, first_ns, last_ns)
    ]
    paper = market_keys(raw_lines(paper_raw, paper_files), insts, lo_ms, hi_ms)
    coll = market_keys(raw_lines(collector, coll_files), insts, lo_ms, hi_ms)
    return {
        "exch_window_ms": [lo_ms, hi_ms],
        "collector_segments": len(coll_files),
        **compare_market(paper, coll),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(ROOT / "config" / "paper_okx_mm.yaml"))
    ap.add_argument("--seconds", type=float, required=True)
    ap.add_argument("--data-dir", default=None, help="模拟盘根目录（默认 $TICKTRACE_DATA/paper）")
    ap.add_argument("--collector-raw", default=None, help="采集器原始层根目录（只读）")
    ap.add_argument("--rotate-seconds", type=float, default=900.0)
    ap.add_argument("--out", default=str(ROOT / "results" / "m5" / "paper_consistency.json"))
    args = ap.parse_args()

    config = Path(args.config)
    cfg = load_config(config)
    root = Path(args.data_dir) if args.data_dir else Settings().paths.root / "paper"
    run_id = f"{cfg.get('name', 'paper')}-{time.strftime('%Y%m%dT%H%M%S')}"
    run_dir = root / run_id
    res = run_paper(
        cfg,
        config.resolve().parent,
        run_dir,
        args.seconds,
        PaperConfig(raw_rotate_seconds=args.rotate_seconds),
        handle_signals=True,
    )
    live, rep, diff = res["live"], res["replay"], res["diff"]
    paper = live["paper"]
    fc = diff["fill_consistency"]

    coll: dict[str, Any] | str = "未测"
    if args.collector_raw and paper["first_recv_ns"] is not None:
        coll = collector_diff(
            run_dir,
            Path(args.collector_raw),
            [str(i) for i in cfg["data"]["insts"]],
            int(paper["first_recv_ns"]),
            int(paper["last_recv_ns"]),
        )

    payload = {
        "verdict": "PASS" if diff["ok"] else "FAIL",
        "config": Path(args.config).resolve().relative_to(ROOT).as_posix(),
        "run_id": run_id,
        "seconds_requested": args.seconds,
        "wall_seconds": paper["wall_seconds"],
        "event_span_seconds": round((live["end_ts_ns"] - live["start_ts_ns"]) / 1e9, 3)
        if live["start_ts_ns"] is not None and live["end_ts_ns"] is not None
        else None,
        "sample": {
            "raw_lines": paper["raw_lines"],
            "book_msgs": live["data"]["books"],
            "trades": live["data"]["trades"],
            "events": live["events_total"],
            "orders": live["orders"],
            "fills": live["fills"],
            "fills_by_reason": live["fills_by_reason"],
        },
        "replay_consistency": {
            "fill_rate": fc["rate"],
            "fills_live": fc["live_fills"],
            "fills_replay": fc["replay_fills"],
            "fills_matched": fc["matched"],
            "fills_rows_identical": fc["rows_identical"],
            "first_divergence": fc["first_divergence"],
            "orders_identical": diff["orders_identical"],
            "result_sha256_equal": diff["result_sha256_equal"],
            "events_sha256_equal": diff["events_sha256_equal"],
            "result_sha256": live["result_sha256"],
            "events_sha256": live["events_sha256"],
            "replay_events": rep["events_total"],
        },
        "live": {
            "book_status": paper["book_status"],
            "resync_requests": paper["resync_requests"],
            "recv_ns_adjusted": paper["recv_ns_adjusted"],
            "queue_backlog_max": paper["queue_backlog_max"],
            "ws": paper["ws"],
            "conserved": live["conserved"],
            "final_equity": live["final_equity"],
            "fees_total": live["fees_total"],
        },
        "vs_collector": coll,
    }
    out = write_result(Path(args.out), __file__, payload)
    total = max(fc["live_fills"], fc["replay_fills"])
    print(f"{payload['verdict']} 回放一致率 {fc['rate']:.6f}（{fc['matched']}/{total}）")
    print(f"实跑 {paper['wall_seconds']} 秒，报文 {paper['raw_lines']} 条，事件 {live['events_total']} 个")
    print(f"result_sha256 一致: {diff['result_sha256_equal']}", end="，")
    print(f"events_sha256 一致: {diff['events_sha256_equal']}")
    if isinstance(coll, dict):
        print(f"与采集器比较：成交 {coll['trades']}，订单簿增量 {coll['books']}")
    print(f"结果: {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0 if diff["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
