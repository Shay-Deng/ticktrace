"""采集运行报告：统计一个时间窗内的采集结果（design §6、§10 的实测项）。

所有数字都直接从 ClickHouse 查询得出：成交来源构成、断档与回补、订单簿校验通过率与重同步、
采集延迟分位数（原始值与时钟偏差校正值）、断线恢复时间。

用法：uv run python scripts/collector_report.py --since 2026-12-10T17:55:00 --until 2026-12-10T17:57:00 \
        --out results/m2/report.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from ticktrace.config import load
from ticktrace.ops.window_stats import window_stats
from ticktrace.results import write_result
from ticktrace.store.clickhouse import connect


def parse_ts(text: str) -> datetime:
    dt = datetime.fromisoformat(text)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True, help="UTC 时间，ISO 格式")
    ap.add_argument("--until", default=None, help="UTC 时间，默认现在")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    until = parse_ts(args.until) if args.until else datetime.now(UTC)
    data = window_stats(connect(load().clickhouse), parse_ts(args.since), until)
    print(json.dumps(data, ensure_ascii=False, indent=1, default=str))
    write_result(Path(args.out), __file__, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
