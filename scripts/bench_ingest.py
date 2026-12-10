"""写入吞吐基准（plan M6，design §5）：只记录实测值。

在独立的库 ``ticktrace_bench`` 里测两种口径，正式库和测试库都不受影响：

- ``load_day``：完整导入一天的 OKX 日归档（解压 → CSV 解析 → 精确十进制转换 → 按 10 万行一批写入 trades
  → 写批次日志），即 ``ticktrace backfill archive`` 的导入部分；每次重复前清空 trades 和批次日志；
- ``insert_only``：同一份归档的前 ``--insert-rows`` 行先解析成行，只计 ``client.insert`` 的耗时，
  衡量 ClickHouse HTTP 写入本身。

数据来自原始层里已下载的归档（默认 BTC-USDT 2026-12-05，回补区间里成交最多的一天）。
结果写入 ``results/m6/bench_ingest.json``，附机器信息与 git 提交。

用法::

    uv run python scripts/bench_ingest.py --repeat 3
"""

from __future__ import annotations

import argparse
import os
import platform
import statistics
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

BENCH_DB = "ticktrace_bench"
# 必须在导入 ticktrace 配置之前设置，保证所有连接都指向基准库
os.environ["TICKTRACE_CH_DB"] = BENCH_DB

from ticktrace.config import load  # noqa: E402
from ticktrace.pipeline.load_archive import load_day  # noqa: E402
from ticktrace.results import write_result  # noqa: E402
from ticktrace.sources.okx.archive import archive_rel_path, iter_csv_rows  # noqa: E402
from ticktrace.sources.okx.parse import archive_lineage, parse_archive_row  # noqa: E402
from ticktrace.store.clickhouse import connect, migrate  # noqa: E402
from ticktrace.store.rows import TRADE_COLUMNS, columns, trade_row  # noqa: E402

BATCH = 100_000


def _reset(client: Any) -> None:
    client.command("TRUNCATE TABLE IF EXISTS trades")
    client.command("TRUNCATE TABLE IF EXISTS ingest_batches")
    client.command("TRUNCATE TABLE IF EXISTS dq_quarantine")


def _summary(rows: int, seconds: list[float]) -> dict[str, Any]:
    rates = [rows / s for s in seconds]
    return {
        "rows": rows,
        "seconds": [round(s, 3) for s in seconds],
        "rows_per_s_median": round(statistics.median(rates)),
        "rows_per_s_min": round(min(rates)),
        "rows_per_s_max": round(max(rates)),
    }


def bench_load_day(client: Any, raw: Path, inst: str, day: date, repeat: int) -> dict[str, Any]:
    times: list[float] = []
    rows = 0
    # 第一次为预热（文件系统缓存、建连），不计入结果
    for i in range(repeat + 1):
        _reset(client)
        t0 = time.perf_counter()
        rep = load_day(client, raw, inst, day, batch_rows=BATCH)
        secs = time.perf_counter() - t0
        rows = rep.rows_inserted
        if i:
            times.append(secs)
    return _summary(rows, times)


def bench_insert_only(client: Any, raw: Path, inst: str, day: date, n: int, repeat: int) -> dict[str, Any]:
    rel = archive_rel_path(inst, day)
    lin = archive_lineage(rel, 0, "bench", "")
    rows: list[list[Any]] = []
    for _offset, r in iter_csv_rows(raw / rel):
        t, _ = parse_archive_row(r, 1, lin)
        rows.append(trade_row(t, "bench"))
        if len(rows) >= n:
            break
    batches = [columns(rows[i : i + BATCH], len(TRADE_COLUMNS)) for i in range(0, len(rows), BATCH)]
    times: list[float] = []
    for i in range(repeat + 1):
        _reset(client)
        t0 = time.perf_counter()
        for cols in batches:
            client.insert("trades", cols, column_names=list(TRADE_COLUMNS), column_oriented=True)
        secs = time.perf_counter() - t0
        if i:
            times.append(secs)
    return _summary(len(rows), times) | {"batch_rows": BATCH}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inst", default="BTC-USDT")
    ap.add_argument("--day", default="2026-12-05")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--insert-rows", type=int, default=500_000)
    ap.add_argument("--out", type=Path, default=Path("results/m6/bench_ingest.json"))
    args = ap.parse_args()

    settings = load()
    migrate(settings.clickhouse)
    client = connect(settings.clickhouse)
    day = date.fromisoformat(args.day)
    results = {
        "load_day": bench_load_day(client, settings.paths.raw, args.inst, day, args.repeat),
        "insert_only": bench_insert_only(
            client, settings.paths.raw, args.inst, day, args.insert_rows, args.repeat
        ),
    }
    _reset(client)
    payload = {
        "database": BENCH_DB,
        "dataset": {"inst": args.inst, "day": args.day, "raw_file": archive_rel_path(args.inst, day)},
        "repeat": args.repeat,
        "cpu_count": os.cpu_count(),
        "clickhouse": client.command("SELECT version()"),
        "python_impl": platform.python_implementation(),
        "results": results,
    }
    write_result(args.out, __file__, payload)
    for name, r in results.items():
        print(
            f"{name:12s} rows={r['rows']:>9d}  median={r['rows_per_s_median']:>9d}/s  "
            f"min={r['rows_per_s_min']:>9d}/s  max={r['rows_per_s_max']:>9d}/s"
        )
    print(f"写入 {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
