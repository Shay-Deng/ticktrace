"""从原始层重建标准层（design §5.1、§3 G4）。

M1 覆盖归档来源；M2 起加入 WebSocket 与 REST 原始段的重放。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from ticktrace.core import Lineage, Source, from_scaled
from ticktrace.pipeline.load_archive import load_day
from ticktrace.sources.okx.archive import archive_rel_path, read_row_at
from ticktrace.sources.okx.parse import parse_archive_row
from ticktrace.store.checksums import DAY_FILTER


def drop_day(client: Any, inst_id: str, day: date) -> None:
    """删除某交易对某交易日的标准层数据与对应批次日志（重建前调用）。

    分区按交易日划分且包含所有交易对，所以用按条件删除而不是 DROP PARTITION，避免误删其他交易对。
    """
    params = {"exchange": "okx", "inst": inst_id, "day": day}
    client.command(
        f"DELETE FROM trades WHERE {DAY_FILTER}", parameters=params, settings={"mutations_sync": 2}
    )
    client.command(
        "DELETE FROM ingest_batches WHERE raw_file = {f:String}",
        parameters={"f": archive_rel_path(inst_id, day)},
        settings={"mutations_sync": 2},
    )


def rebuild_trades_day(client: Any, raw_root: Path, inst_id: str, day: date) -> int:
    """从原始层重建一天的 trades，返回导入行数。"""
    report = load_day(client, raw_root, inst_id, day)
    return report.rows_inserted


@dataclass(frozen=True, slots=True)
class LineageCheck:
    sampled: int
    matched: int
    mismatches: list[str]


def check_lineage(
    client: Any, raw_root: Path, inst_id: str, day: date, sample: int, seed: int
) -> LineageCheck:
    """随机抽样标准层行，按 raw_file/raw_offset 回到原始层重新解析，逐字段比对（G4）。"""
    params = {"exchange": "okx", "inst": inst_id, "day": day}
    rows = client.query(
        f"SELECT trade_id, toString(price), toString(size), side, toUnixTimestamp64Milli(exch_ts), "
        f"source, raw_file, raw_offset FROM trades FINAL WHERE {DAY_FILTER} ORDER BY trade_id",
        parameters=params,
    ).result_rows
    rng = random.Random(seed)
    picked = rng.sample(rows, min(sample, len(rows)))
    matched = 0
    mismatches = []
    for trade_id, price, size, side, ts_ms, source, raw_file, offset in picked:
        if source != Source.ARCHIVE.value:
            # M2 起补充 ws/rest 原始段的回指
            continue
        row = read_row_at(raw_root / raw_file, int(offset))
        t, _ = parse_archive_row(row, 0, Lineage(Source.ARCHIVE, "", raw_file, int(offset)))
        got = (
            t.trade_id,
            _norm(str(from_scaled(t.px))),
            _norm(str(from_scaled(t.sz))),
            t.side.label,
            t.exch_ts_ms,
        )
        want = (int(trade_id), _norm(price), _norm(size), side, int(ts_ms))
        if got == want:
            matched += 1
        else:
            mismatches.append(f"{raw_file}@{offset}: 原始层 {got} != 标准层 {want}")
    return LineageCheck(len(picked), matched, mismatches[:20])


def _norm(text: str) -> str:
    """统一小数的字符串表示（去掉末尾 0），用于跨来源比较。"""
    return format(Decimal(text).normalize(), "f")
