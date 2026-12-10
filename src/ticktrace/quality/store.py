"""质量结果表与隔离表的写入（design §7.1）。入库阶段的结构检查和入库后的规则共用。"""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from dataclasses import astuple, dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

RESULT_COLUMNS = (
    "run_id",
    "rule",
    "kind",
    "severity",
    "target",
    "scope",
    "checked_rows",
    "failed_rows",
    "passed",
    "duration_ms",
    "detail",
    "started_at",
)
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


@dataclass(frozen=True, slots=True)
class ResultRow:
    """dq_results 的一行：一次运行中一条规则的结果。"""

    run_id: str
    rule: str
    kind: str
    severity: str
    target: str
    scope: str
    checked_rows: int
    failed_rows: int
    passed: int
    duration_ms: float
    detail: str
    started_at: datetime


@dataclass(frozen=True, slots=True)
class QuarantineRow:
    """dq_quarantine 的一行：一条违规数据，原样保存为 JSON，不从标准层删除。"""

    run_id: str
    rule: str
    severity: str
    target: str
    batch_id: str
    row_key: str
    row_json: str
    reason: str
    checked_at: datetime


def new_run_id(prefix: str, now: datetime) -> str:
    """运行编号：前缀 + UTC 时间 + 随机后缀（运行编号不要求确定性，只要求唯一）。"""
    return f"{prefix}-{now.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"


def _plain(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def to_json(obj: dict[str, Any]) -> str:
    """键值对编码成紧凑 JSON；日期、Decimal 转成字符串，保证可读且不丢精度。"""
    return json.dumps({k: _plain(v) for k, v in obj.items()}, ensure_ascii=False, separators=(",", ":"))


def write_results(client: Any, rows: Sequence[ResultRow]) -> None:
    if rows:
        client.insert("dq_results", [astuple(r) for r in rows], column_names=list(RESULT_COLUMNS))


def write_quarantine(client: Any, rows: Sequence[QuarantineRow]) -> None:
    if rows:
        client.insert("dq_quarantine", [astuple(r) for r in rows], column_names=list(QUARANTINE_COLUMNS))
