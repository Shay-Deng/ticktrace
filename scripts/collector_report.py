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
from typing import Any

from ticktrace.config import load
from ticktrace.results import write_result
from ticktrace.store.clickhouse import connect


def parse_ts(text: str) -> datetime:
    dt = datetime.fromisoformat(text)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def report(client: Any, since: datetime, until: datetime) -> dict[str, Any]:
    p = {"a": since, "b": until}
    win = "BETWEEN {a:DateTime64(3)} AND {b:DateTime64(3)}"

    def q(sql: str) -> list[tuple[Any, ...]]:
        return [tuple(r) for r in client.query(sql, parameters=p).result_rows]

    out: dict[str, Any] = {"window": {"since": since.isoformat(), "until": until.isoformat()}}
    out["trades_by_source"] = {
        f"{inst}/{src}": n
        for inst, src, n in q(
            f"SELECT inst_id, source, count() FROM trades FINAL WHERE recv_ts {win} GROUP BY inst_id, source "
            "ORDER BY inst_id, source"
        )
    }
    out["gaps"] = [
        {"inst_id": i, "status": s, "count": n, "missing_trades": m, "max_fill_seconds": f}
        for i, s, n, m, f in q(
            "SELECT inst_id, st, count(), sum(to_id - from_id + 1), max(secs) FROM ("
            " SELECT inst_id, from_id, to_id, argMax(status, updated_at) AS st,"
            " argMax(fill_seconds, updated_at) AS secs"
            f" FROM gaps WHERE detected_at {win} GROUP BY inst_id, from_id, to_id"
            ") GROUP BY inst_id, st ORDER BY inst_id, st"
        )
    ]
    out["book_checks"] = [
        {
            "inst_id": i,
            "type": t,
            "checks": c,
            "passed": ps,
            "unmatched": u,
            "pass_rate_of_matched": (ps / (c - u)) if c - u else None,
        }
        for i, t, c, ps, u in q(
            "SELECT inst_id, check_type, sum(checks), sum(passed), sum(unmatched) "
            f"FROM book_checks WHERE ts {win} GROUP BY inst_id, check_type ORDER BY inst_id, check_type"
        )
    ]
    out["book_resyncs"] = {
        f"{i}/{r}": n
        for i, r, n in q(
            f"SELECT inst_id, reason, count() FROM book_resyncs WHERE ts {win} GROUP BY inst_id, reason "
            "ORDER BY inst_id, reason"
        )
    }
    offset = q(f"SELECT avg(offset_ms), min(rtt_ms), count() FROM clock_offsets WHERE ts {win}")[0]
    offset_ms = float(offset[0]) if offset[2] else 0.0
    out["clock_offset"] = {"avg_offset_ms": offset_ms, "min_rtt_ms": offset[1], "samples": offset[2]}
    # 校正值 = 原始延迟 + 偏差（偏差 = 交易所时钟 − 本机时钟）
    out["latency_ms"] = [
        {
            "inst_id": i,
            "samples": n,
            "raw": {"p50": a, "p90": b, "p99": c, "p999": d, "max": mx},
            "corrected": {"p50": a + offset_ms, "p99": c + offset_ms},
        }
        for i, n, a, b, c, d, mx in q(
            "SELECT inst_id, count(), quantileExact(0.5)(l), quantileExact(0.9)(l), quantileExact(0.99)(l), "
            "quantileExact(0.999)(l), max(l) FROM ("
            " SELECT inst_id, (toUnixTimestamp64Micro(recv_ts) - toUnixTimestamp64Micro(exch_ts)) / 1000 AS l"
            f" FROM trades FINAL WHERE source = 'ws' AND recv_ts {win}"
            ") GROUP BY inst_id ORDER BY inst_id"
        )
    ]
    out["connection_events"] = dict(
        q(f"SELECT kind, count() FROM collector_events WHERE ts {win} GROUP BY kind ORDER BY kind")
    )
    rec = q(
        "SELECT count(), quantileExact(0.5)(duration_ms), quantileExact(0.99)(duration_ms), "
        f"max(duration_ms) FROM collector_events WHERE kind = 'recovered' AND ts {win}"
    )[0]
    out["recovery_ms"] = {"count": rec[0], "p50": rec[1], "p99": rec[2], "max": rec[3]}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True, help="UTC 时间，ISO 格式")
    ap.add_argument("--until", default=None, help="UTC 时间，默认现在")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    until = parse_ts(args.until) if args.until else datetime.now(UTC)
    data = report(connect(load().clickhouse), parse_ts(args.since), until)
    print(json.dumps(data, ensure_ascii=False, indent=1, default=str))
    write_result(Path(args.out), __file__, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
