"""采集延迟分位数（design §7.3）：`latency_daily`。

latency = recv_ts − exch_ts（毫秒），只统计 `source='ws'`，按交易对、交易日（UTC+8）、小时（UTC+8）分组，
给出 P50、P90、P99、P999（`quantilesExact`：不插值，取排序后下标 ⌊n·q⌋ 的样本）和最大值。

时钟偏差校正：`clock_offsets.offset_ms` 的含义是“交易所时钟 − 本机时钟”（与主线 `ticktrace_clock_offset_ms`
指标一致）。每笔成交取 recv_ts 之前最近一次的偏差样本（ASOF JOIN），校正后的延迟 = latency + offset_ms，
即把本机收到时间换算到交易所时钟上。没有更早样本的成交不参与校正值，`offset_samples` 记录参与校正的笔数。
"""

from __future__ import annotations

import math
from dataclasses import astuple, dataclass
from datetime import UTC, date, datetime
from typing import Any

LATENCY_COLUMNS = (
    "trade_date",
    "inst_id",
    "hour",
    "samples",
    "p50_ms",
    "p90_ms",
    "p99_ms",
    "p999_ms",
    "max_ms",
    "offset_ms",
    "offset_samples",
    "p50_corr_ms",
    "p90_corr_ms",
    "p99_corr_ms",
    "p999_corr_ms",
    "max_corr_ms",
    "computed_at",
)

_SQL = """
SELECT
    t.inst_id AS inst_id,
    toHour(t.exch_ts, 'Asia/Shanghai') AS hour,
    count() AS samples,
    quantilesExact(0.5, 0.9, 0.99, 0.999)(t.lat) AS q,
    max(t.lat) AS mx,
    countIf(o.offset_ms IS NOT NULL) AS n_off,
    avgIf(o.offset_ms, o.offset_ms IS NOT NULL) AS avg_off,
    quantilesExactIf(0.5, 0.9, 0.99, 0.999)(t.lat + o.offset_ms, o.offset_ms IS NOT NULL) AS qc,
    maxIf(t.lat + o.offset_ms, o.offset_ms IS NOT NULL) AS mxc
FROM
(
    SELECT inst_id, exch_ts, recv_ts, dateDiff('microsecond', exch_ts, recv_ts) / 1000.0 AS lat, 0 AS k
    FROM trades FINAL
    WHERE source = 'ws' AND toDate(exch_ts, 'Asia/Shanghai') = {d:Date}
) AS t
ASOF LEFT JOIN
(
    SELECT 0 AS k, toDateTime64(ts, 6, 'UTC') AS ts, offset_ms FROM clock_offsets
) AS o ON t.k = o.k AND t.recv_ts >= o.ts
GROUP BY inst_id, hour
ORDER BY inst_id, hour
"""


@dataclass(frozen=True, slots=True)
class LatencyRow:
    trade_date: date
    inst_id: str
    hour: int
    samples: int
    p50_ms: float
    p90_ms: float
    p99_ms: float
    p999_ms: float
    max_ms: float
    offset_ms: float
    offset_samples: int
    p50_corr_ms: float | None
    p90_corr_ms: float | None
    p99_corr_ms: float | None
    p999_corr_ms: float | None
    max_corr_ms: float | None
    computed_at: datetime


def _f(x: Any) -> float | None:
    if x is None:
        return None
    v = float(x)
    return None if math.isnan(v) else v


def compute_latency(client: Any, day: date) -> list[LatencyRow]:
    rows = client.query(_SQL, parameters={"d": day}, settings={"join_use_nulls": 1}).result_rows
    now = datetime.now(UTC)
    out: list[LatencyRow] = []
    for inst, hour, n, q, mx, n_off, avg_off, qc, mxc in rows:
        has_off = int(n_off) > 0
        corr = [_f(x) for x in qc] if has_off and qc else [None] * 4
        out.append(
            LatencyRow(
                day,
                str(inst),
                int(hour),
                int(n),
                float(q[0]),
                float(q[1]),
                float(q[2]),
                float(q[3]),
                float(mx),
                (_f(avg_off) or 0.0) if has_off else 0.0,
                int(n_off),
                corr[0],
                corr[1],
                corr[2],
                corr[3],
                _f(mxc) if has_off else None,
                now,
            )
        )
    return out


def write_latency(client: Any, rows: list[LatencyRow]) -> None:
    if rows:
        client.insert("latency_daily", [astuple(r) for r in rows], column_names=list(LATENCY_COLUMNS))
