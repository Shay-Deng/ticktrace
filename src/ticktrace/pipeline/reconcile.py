"""每日对账：实时链路采到的成交 vs OKX 官方日归档（design §7.4，保证 G2）。

顺序：
1. 归档下载进原始层，逐行解析后写入暂存表 archive_stage；
2. 计算实时链路口径（只看 ws，以及 ws 加 REST 补档）的完整率、缺失区间、多余、字段不一致；
3. （可选）把归档导入标准层，补齐实时链路没补上的缺口；
4. 复核最终完整率，写入 reconcile_daily（每个交易对每天一行，重跑以最后一次为准）。
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from ticktrace.core import PrecisionError, from_scaled
from ticktrace.pipeline.load_archive import load_day, trade_date_cn
from ticktrace.sources.okx.archive import download, iter_csv_rows
from ticktrace.sources.okx.parse import archive_lineage, parse_archive_row
from ticktrace.store.checksums import DAY_FILTER
from ticktrace.store.rows import ms_to_dt

log = logging.getLogger(__name__)

STAGE_COLUMNS = ("inst_id", "trade_date", "trade_id", "price", "size", "side", "exch_ts")
RECONCILE_COLUMNS = (
    "trade_date",
    "exchange",
    "inst_id",
    "archive_count",
    "db_count",
    "ws_count",
    "live_count",
    "archive_volume",
    "db_volume",
    "archive_first",
    "archive_last",
    "db_first",
    "db_last",
    "missing",
    "extra",
    "mismatched",
    "missing_ranges",
    "ws_completeness",
    "live_completeness",
    "completeness",
    "passed",
    "checked_at",
)
# 实时链路口径：标准层里来源为 ws 或 rest 的行（归档来源不算实时链路的功劳）
LIVE = (
    "SELECT trade_id, price, size, toString(side) AS side, exch_ts, toString(source) AS source "
    f"FROM trades FINAL WHERE {DAY_FILTER} AND source IN ('ws', 'rest')"
)
STAGE = (
    "SELECT trade_id, price, size, toString(side) AS side, exch_ts FROM archive_stage "
    "WHERE inst_id = {inst:String} AND trade_date = {day:Date}"
)


@dataclass
class ReconcileResult:
    inst_id: str
    day: str
    archive_count: int = 0
    archive_volume: str = "0"
    archive_first: int = 0
    archive_last: int = 0
    archive_out_of_day: int = 0
    ws_count: int = 0
    live_count: int = 0
    ws_in_archive: int = 0
    live_in_archive: int = 0
    missing: int = 0
    extra: int = 0
    mismatched: int = 0
    missing_range_count: int = 0
    missing_ranges: list[tuple[int, int]] = field(default_factory=list)
    ws_completeness: float = 0.0
    live_completeness: float = 0.0
    filled_from_archive: int = 0
    db_count: int = 0
    db_volume: str = "0"
    db_first: int = 0
    db_last: int = 0
    completeness: float = 0.0
    passed: bool = False
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def stage_archive(
    client: Any, raw_root: Path, inst_id: str, day: date, batch_rows: int = 100_000
) -> tuple[int, int]:
    """归档写入暂存表，返回 (写入行数, 不属于该交易日的行数)。先清掉旧暂存，保证可重复执行。"""
    rel, recv_ns = download(raw_root, inst_id, day)
    client.command(
        "DELETE FROM archive_stage WHERE inst_id = {inst:String} AND trade_date = {day:Date}",
        parameters={"inst": inst_id, "day": day},
        settings={"mutations_sync": 2},
    )
    total = out_of_day = 0
    rows: list[list[Any]] = []
    for offset, row in iter_csv_rows(raw_root / rel):
        try:
            t, _ = parse_archive_row(row, recv_ns, archive_lineage(rel, offset, "", ""))
        except (PrecisionError, ValueError, IndexError):
            # 解析失败的行在导入标准层时进隔离表，这里不重复记录
            continue
        # 与标准层按交易日（UTC+8）取数的口径保持一致
        if t.inst_id != inst_id or trade_date_cn(t.exch_ts_ms) != day:
            out_of_day += 1
            continue
        rows.append(
            [
                t.inst_id,
                day,
                t.trade_id,
                from_scaled(t.px),
                from_scaled(t.sz),
                t.side.label,
                ms_to_dt(t.exch_ts_ms),
            ]
        )
        if len(rows) >= batch_rows:
            client.insert("archive_stage", rows, column_names=list(STAGE_COLUMNS))
            total += len(rows)
            rows = []
    if rows:
        client.insert("archive_stage", rows, column_names=list(STAGE_COLUMNS))
        total += len(rows)
    return total, out_of_day


def _one(client: Any, sql: str, params: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(client.query(sql, parameters=params).result_rows[0])


def compare_live(client: Any, r: ReconcileResult, params: dict[str, Any], max_ranges: int) -> None:
    """实时链路口径的比对，结果写回 r。"""
    a = _one(
        client,
        "SELECT count(), toString(sum(size)), min(trade_id), max(trade_id) FROM archive_stage "
        "WHERE inst_id = {inst:String} AND trade_date = {day:Date}",
        params,
    )
    r.archive_count, r.archive_volume, r.archive_first, r.archive_last = (
        int(a[0]),
        str(a[1]),
        int(a[2]),
        int(a[3]),
    )
    live = _one(client, f"SELECT count(), countIf(source = 'ws') FROM ({LIVE})", params)
    r.live_count, r.ws_count = int(live[0]), int(live[1])
    cover = _one(
        client,
        f"SELECT count(), countIf(l.source = 'ws'), "
        "countIf(a.price != l.price OR a.size != l.size OR a.side != l.side OR a.exch_ts != l.exch_ts) "
        f"FROM ({STAGE}) AS a INNER JOIN ({LIVE}) AS l USING (trade_id)",
        params,
    )
    r.live_in_archive, r.ws_in_archive, r.mismatched = int(cover[0]), int(cover[1]), int(cover[2])
    r.missing = r.archive_count - r.live_in_archive
    r.extra = r.live_count - r.live_in_archive
    # 缺失区间：连续的 trade_id 减去行号后差值相同，按差值分组即得区间
    ranges = client.query(
        "SELECT min(trade_id), max(trade_id) FROM ("
        " SELECT trade_id, trade_id - row_number() OVER (ORDER BY trade_id) AS g"
        f" FROM ({STAGE}) WHERE trade_id NOT IN (SELECT trade_id FROM ({LIVE}))"
        ") GROUP BY g ORDER BY 1",
        parameters=params,
    ).result_rows
    r.missing_range_count = len(ranges)
    r.missing_ranges = [(int(x), int(y)) for x, y in ranges[:max_ranges]]
    if r.archive_count:
        r.ws_completeness = r.ws_in_archive / r.archive_count
        r.live_completeness = r.live_in_archive / r.archive_count


def compare_final(client: Any, r: ReconcileResult, params: dict[str, Any]) -> None:
    """标准层最终口径：不分来源。"""
    db = _one(
        client,
        "SELECT count(), toString(sum(size)), min(trade_id), max(trade_id) "
        f"FROM trades FINAL WHERE {DAY_FILTER}",
        params,
    )
    r.db_count, r.db_volume, r.db_first, r.db_last = int(db[0]), str(db[1]), int(db[2]), int(db[3])
    covered = int(
        _one(
            client,
            f"SELECT count() FROM ({STAGE}) AS a INNER JOIN "
            f"(SELECT trade_id FROM trades FINAL WHERE {DAY_FILTER}) AS d USING (trade_id)",
            params,
        )[0]
    )
    r.completeness = covered / r.archive_count if r.archive_count else 0.0
    r.passed = (
        r.archive_count > 0
        and covered == r.archive_count
        and r.db_count == r.archive_count
        and r.mismatched == 0
        and r.db_first == r.archive_first
        and r.db_last == r.archive_last
        and Decimal(r.db_volume) == Decimal(r.archive_volume)
    )


def reconcile_day(
    client: Any, raw_root: Path, inst_id: str, day: date, *, fill: bool = True, max_ranges: int = 50
) -> ReconcileResult:
    t0 = time.perf_counter()
    r = ReconcileResult(inst_id, day.isoformat())
    _, r.archive_out_of_day = stage_archive(client, raw_root, inst_id, day)
    params = {"exchange": "okx", "inst": inst_id, "day": day}
    compare_live(client, r, params, max_ranges)
    if fill:
        if r.missing:
            r.filled_from_archive = load_day(client, raw_root, inst_id, day).rows_inserted
        # 合并去重后再取最终口径，保证读到的是去重后的行数
        client.command(f"OPTIMIZE TABLE trades PARTITION ID '{day:%Y%m%d}' FINAL", settings={"alter_sync": 2})
    compare_final(client, r, params)
    r.seconds = round(time.perf_counter() - t0, 3)
    write_result(client, r)
    log.info(
        "对账 %s %s ws=%.6f live=%.6f final=%.6f passed=%s",
        inst_id,
        day,
        r.ws_completeness,
        r.live_completeness,
        r.completeness,
        r.passed,
    )
    return r


def write_result(client: Any, r: ReconcileResult) -> None:
    row = [
        date.fromisoformat(r.day),
        "okx",
        r.inst_id,
        r.archive_count,
        r.db_count,
        r.ws_count,
        r.live_count,
        Decimal(r.archive_volume),
        Decimal(r.db_volume),
        r.archive_first,
        r.archive_last,
        r.db_first,
        r.db_last,
        r.missing,
        r.extra,
        r.mismatched,
        json.dumps({"count": r.missing_range_count, "ranges": r.missing_ranges}),
        r.ws_completeness,
        r.live_completeness,
        r.completeness,
        int(r.passed),
        datetime.now(UTC),
    ]
    client.insert("reconcile_daily", [row], column_names=list(RECONCILE_COLUMNS))
