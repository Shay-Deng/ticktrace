"""历史回补：OKX 日归档 → 标准层 trades（design §6.4，保证 G1）。

批次按固定行数切分，batch_id 由（原始文件, 起止偏移）确定，重复执行时已提交的批次直接跳过；
即使批次日志漏记（插入后、记日志前崩溃），行级 ReplacingMergeTree 也保证不重。
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ticktrace.core import PrecisionError, Trade
from ticktrace.sources.okx.archive import download, iter_csv_rows
from ticktrace.sources.okx.parse import archive_lineage, parse_archive_row
from ticktrace.store.rows import TRADE_COLUMNS, columns, trade_row

log = logging.getLogger(__name__)
CN_TZ = timezone(timedelta(hours=8))


def batch_id_for(raw_file: str, start: int, end: int) -> str:
    return hashlib.sha256(f"{raw_file}|{start}|{end}".encode()).hexdigest()[:16]


def trade_date_cn(exch_ts_ms: int) -> date:
    """交易日：UTC+8 自然日（design §4.1）。"""
    return datetime.fromtimestamp(exch_ts_ms / 1000, CN_TZ).date()


@dataclass
class LoadReport:
    inst_id: str
    day: str
    raw_file: str
    batches_total: int = 0
    batches_skipped: int = 0
    rows_inserted: int = 0
    rows_quarantined: int = 0
    rows_normalized: int = 0
    rows_out_of_day: int = 0
    seconds: float = 0.0
    quarantine_reasons: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def committed_batches(client: Any, raw_file: str) -> set[str]:
    rows = client.query(
        "SELECT batch_id FROM ingest_batches WHERE raw_file = {f:String} AND status = 'committed'",
        parameters={"f": raw_file},
    ).result_rows
    return {str(r[0]) for r in rows}


def _quarantine_rows(run_id: str, batch_id: str, items: list[tuple[int, list[str], str]]) -> list[list[Any]]:
    """隔离表行。float_artifact 是 warn：该行已规范化入库，这里留存原值以备审计。"""
    now = datetime.now(UTC)
    out = []
    for offset, row, reason in items:
        kind = reason.split(":", 1)[0]
        rule = {"precision": "precision_loss", "float_artifact": "float_artifact"}.get(kind, "parse_error")
        severity = "warn" if rule == "float_artifact" else "error"
        out.append(
            [
                run_id,
                rule,
                severity,
                "trades",
                batch_id,
                f"offset={offset}",
                json.dumps(row, ensure_ascii=False),
                reason,
                now,
            ]
        )
    return out


QUARANTINE_COLUMNS = (
    "run_id",
    "rule",
    "severity",
    "target",
    "batch_id",
    "row_key",
    "row_json",
    "reason",
    "checked_at",
)


def load_day(
    client: Any,
    raw_root: Path,
    inst_id: str,
    day: date,
    *,
    batch_rows: int = 100_000,
    ignore_batch_log: bool = False,
) -> LoadReport:
    """把一个交易对一天的归档导入 trades。可重复执行（G1）。

    归档已在原始层时不重新下载；recv_ns 取清单里记录的下载时间，保证重复导入的行完全相同。
    """
    t0 = time.perf_counter()
    rel, recv_ns = download(raw_root, inst_id, day)
    zip_path = raw_root / rel
    report = LoadReport(inst_id, day.isoformat(), rel)
    # ignore_batch_log 只用于验证行级去重（G1 验证脚本），正常运行不使用
    done = set() if ignore_batch_log else committed_batches(client, rel)
    run_id = uuid.uuid4().hex[:12]
    conn_id = f"archive:{Path(rel).name}"

    pending: list[tuple[int, list[str]]] = []

    def flush() -> None:
        if not pending:
            return
        start, end = pending[0][0], pending[-1][0]
        bid = batch_id_for(rel, start, end)
        report.batches_total += 1
        if bid in done:
            report.batches_skipped += 1
            pending.clear()
            return
        good: list[Trade] = []
        bad: list[tuple[int, list[str], str]] = []
        fixed: list[tuple[int, list[str], str]] = []
        for offset, row in pending:
            try:
                t, notes = parse_archive_row(row, recv_ns, archive_lineage(rel, offset, bid, conn_id))
            except PrecisionError as exc:
                bad.append((offset, row, f"precision: {exc}"))
                continue
            except (ValueError, IndexError) as exc:
                bad.append((offset, row, f"parse: {exc}"))
                continue
            if t.inst_id != inst_id:
                bad.append((offset, row, f"parse: 交易对不符 {t.inst_id}"))
                continue
            if trade_date_cn(t.exch_ts_ms) != day:
                report.rows_out_of_day += 1
            if notes:
                fixed.append((offset, row, "float_artifact: " + "; ".join(notes)))
            good.append(t)
        if good:
            rows = [trade_row(t, bid) for t in good]
            client.insert("trades", columns(rows, len(TRADE_COLUMNS)), TRADE_COLUMNS, column_oriented=True)
        if bad or fixed:
            client.insert("dq_quarantine", _quarantine_rows(run_id, bid, bad + fixed), QUARANTINE_COLUMNS)
            for _, _, reason in bad + fixed:
                key = reason.split(":", 1)[0]
                report.quarantine_reasons[key] = report.quarantine_reasons.get(key, 0) + 1
        report.rows_normalized += len(fixed)
        client.insert(
            "ingest_batches",
            [[bid, "archive", "trades", rel, start, end, len(good), "committed"]],
            ("batch_id", "source", "target", "raw_file", "offset_from", "offset_to", "rows", "status"),
        )
        report.rows_inserted += len(good)
        report.rows_quarantined += len(bad)
        pending.clear()

    for offset, row in iter_csv_rows(zip_path):
        pending.append((offset, row))
        if len(pending) >= batch_rows:
            flush()
    flush()
    report.seconds = round(time.perf_counter() - t0, 3)
    log.info("归档导入完成 %s", report.as_dict())
    return report
