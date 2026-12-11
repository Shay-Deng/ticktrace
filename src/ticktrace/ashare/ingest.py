"""A 股日线与复权因子入库（design §6.5、§5.4、§7.1）。

流程：先写后处理（G4）。
1. 按代码拉取复权因子（全量）和日线（增量：已入库最大日期之后），每条返回行写入原始层；
2. 两个原始段封存后，从原始层读回、解析、做结构检查（缺列、空值、精度），
   合格的行写入 `ashare_daily` / `ashare_adj_factor`，不合格的行写入隔离表、不进标准层；
3. 每个代码在一个段内的连续记录是一个批次，`batch_id = sha256(raw_file:起:止)[:16]`，
   提交后记入 `ingest_batches`；已提交的批次再次导入会被跳过（G1）。

版本号：A 股的复权数据是“快照”——每出现一个新的除权日，全部历史的前复权因子和厂商前复权价都会变。
所以 A 股表的 `ver` 取“最新收到的优先”，而不是 `core.row_version` 的“最早收到的优先”（design §6.5）。
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from itertools import zip_longest
from pathlib import Path
from typing import Any

import yaml

from ticktrace.ashare.fetch import FLAG_HFQ, FLAG_QFQ, FLAG_RAW, BaostockFetcher, FetchError, Response
from ticktrace.ashare.rawlog import RawRecord, SealedSegment, SegmentWriter, iter_lines
from ticktrace.core import SOURCE_RANK, PrecisionError, Source, from_scaled, to_scaled
from ticktrace.quality.store import QuarantineRow, ResultRow, to_json, write_quarantine, write_results

log = logging.getLogger(__name__)

GROUP_K = "baostock/k_daily"
GROUP_FACTOR = "baostock/adj_factor"
# 厂商复权价列为 Decimal(24, 10)
VENDOR_DECIMALS = 10
_VER_BASE = 10**15

DAILY_COLUMNS = (
    "code",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "preclose",
    "volume",
    "amount",
    "trade_status",
    "is_st",
    "vendor_qfq_close",
    "vendor_hfq_close",
    "source",
    "batch_id",
    "raw_file",
    "raw_offset",
    "ver",
)
FACTOR_COLUMNS = (
    "code",
    "ex_date",
    "fore_factor",
    "back_factor",
    "adjust_factor",
    "batch_id",
    "raw_file",
    "raw_offset",
    "ver",
)
BATCH_COLUMNS = ("batch_id", "source", "target", "raw_file", "offset_from", "offset_to", "rows", "status")
# 入库阶段的结构检查（design §7.1：入库时只校验缺列、空值、精度）
STRUCT_RULES = ("missing_column", "null_value", "precision_loss")
DAILY_FIELDS = (
    "date",
    "code",
    "open",
    "high",
    "low",
    "close",
    "preclose",
    "volume",
    "amount",
    "tradestatus",
    "isST",
)
FACTOR_FIELDS = ("code", "dividOperateDate", "foreAdjustFactor", "backAdjustFactor", "adjustFactor")


def snapshot_version(recv_ns: int) -> int:
    """A 股快照数据的版本号：同来源时最新收到的优先（与 core.row_version 的方向相反）。"""
    recv_ms = recv_ns // 1_000_000
    if not 0 <= recv_ms < _VER_BASE:
        raise ValueError(f"recv_ns 超出范围: {recv_ns}")
    return SOURCE_RANK[Source.BAOSTOCK] * _VER_BASE + recv_ms


def batch_id_for(raw_file: str, offset_from: int, offset_to: int) -> str:
    """文件类导入的确定性批次号（design §5.4）。"""
    return hashlib.sha256(f"{raw_file}:{offset_from}:{offset_to}".encode()).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class StockPool:
    start_date: date
    codes: tuple[str, ...]


def load_pool(path: Path) -> StockPool:
    obj = yaml.safe_load(path.read_text(encoding="utf-8"))
    codes = tuple(str(c) for c in obj["codes"])
    if not codes or len(set(codes)) != len(codes):
        raise ValueError(f"股票池为空或有重复: {path}")
    return StockPool(date.fromisoformat(str(obj["start_date"])), codes)


class RowError(ValueError):
    """一行没有通过结构检查。rule 为 STRUCT_RULES 之一。"""

    def __init__(self, rule: str, reason: str) -> None:
        super().__init__(reason)
        self.rule = rule
        self.reason = reason


def _field(obj: dict[str, Any], name: str) -> str:
    if name not in obj:
        raise RowError("missing_column", f"缺少字段 {name}")
    value = obj[name]
    if value is None or value == "":
        raise RowError("null_value", f"{name} 为空")
    return str(value)


def _date_field(obj: dict[str, Any], name: str) -> date:
    text = _field(obj, name)
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise RowError("null_value", f"{name}={text} 不是合法日期") from exc


def _scaled_decimal(obj: dict[str, Any], name: str) -> Decimal:
    """读取一个价格类字段：最多 8 位小数，超过则按 precision_loss 处理，不舍入（design §4.2）。"""
    text = _field(obj, name)
    try:
        return from_scaled(to_scaled(text))
    except PrecisionError as exc:
        raise RowError("precision_loss", f"{name}={text} 超过 8 位小数") from exc
    except ValueError as exc:
        raise RowError("null_value", f"{name}={text} 不是数字") from exc


def _vendor_decimal(text: str | None, name: str) -> Decimal | None:
    """厂商复权价：缺失记为 NULL（由 null_value 规则统计），超过 10 位小数按 precision_loss 处理。"""
    if text is None or text == "":
        return None
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise RowError("null_value", f"{name}={text} 不是数字") from exc
    if not value.is_finite():
        raise RowError("null_value", f"{name}={text} 不是有限数")
    if value != value.quantize(Decimal(1).scaleb(-VENDOR_DECIMALS)):
        raise RowError("precision_loss", f"{name}={text} 超过 {VENDOR_DECIMALS} 位小数")
    return value


def _suspended_zero(obj: dict[str, Any], name: str) -> None:
    """停牌日（tradestatus=0）baostock 的成交量、成交额为空串，含义是没有成交：按 0 处理。

    只对停牌日这样处理；交易日的空值仍按 null_value 隔离。
    """
    if obj.get("tradestatus") == "0" and obj.get(name) == "":
        obj[name] = "0"


def _int_field(obj: dict[str, Any], name: str) -> int:
    text = _field(obj, name)
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise RowError("null_value", f"{name}={text} 不是数字") from exc
    if value != value.to_integral_value():
        raise RowError("precision_loss", f"{name}={text} 不是整数")
    return int(value)


@dataclass(frozen=True, slots=True)
class Batch:
    """一个代码在一个原始段中的连续记录。offset_to 为最后一条记录的结束偏移（不含）。"""

    code: str
    raw_file: str
    offset_from: int
    offset_to: int
    records: tuple[tuple[int, RawRecord], ...]

    @property
    def batch_id(self) -> str:
        return batch_id_for(self.raw_file, self.offset_from, self.offset_to)


def iter_batches(root: Path, raw_file: str) -> Iterator[Batch]:
    """按代码切分原始段。写入时一个代码的记录总是连续的。"""
    current: list[tuple[int, RawRecord]] = []
    code = ""
    end = 0
    for offset, length, rec in iter_lines(root, raw_file):
        rec_code = str((rec.query or {}).get("code", ""))
        if current and rec_code != code:
            yield Batch(code, raw_file, current[0][0], offset, tuple(current))
            current = []
        code = rec_code
        current.append((offset, rec))
        end = offset + length
    if current:
        yield Batch(code, raw_file, current[0][0], end, tuple(current))


@dataclass(slots=True)
class ParsedBatch:
    rows: list[tuple[Any, ...]] = field(default_factory=list)
    bad: list[tuple[str, str, str, str]] = field(default_factory=list)
    checked: int = 0

    def failed(self, rule: str) -> int:
        return sum(1 for b in self.bad if b[0] == rule)


def parse_daily_batch(batch: Batch) -> ParsedBatch:
    """把一个 k_daily 批次解析成 ashare_daily 行。

    不复权记录（adjustflag=3）是主记录，行的 raw_file/raw_offset 指向它；同一日期的前复权（2）、
    后复权（1）记录只提供厂商复权收盘价。
    """
    vendor: dict[str, dict[str, str | None]] = {FLAG_QFQ: {}, FLAG_HFQ: {}}
    primaries: list[tuple[int, RawRecord, dict[str, Any]]] = []
    for offset, rec in batch.records:
        obj = json.loads(rec.text)
        flag = str((rec.query or {}).get("adjustflag", ""))
        if flag == FLAG_RAW:
            primaries.append((offset, rec, obj))
        elif flag in vendor:
            vendor[flag][str(obj.get("date", ""))] = obj.get("close")
    out = ParsedBatch()
    bid = batch.batch_id
    for offset, rec, obj in primaries:
        out.checked += 1
        key = to_json({"code": obj.get("code", batch.code), "trade_date": obj.get("date", "")})
        _suspended_zero(obj, "volume")
        _suspended_zero(obj, "amount")
        try:
            day = _date_field(obj, "date")
            for name in DAILY_FIELDS:
                _field(obj, name)
            row = (
                _field(obj, "code"),
                day,
                _scaled_decimal(obj, "open"),
                _scaled_decimal(obj, "high"),
                _scaled_decimal(obj, "low"),
                _scaled_decimal(obj, "close"),
                _scaled_decimal(obj, "preclose"),
                _int_field(obj, "volume"),
                _scaled_decimal(obj, "amount"),
                _int_field(obj, "tradestatus"),
                _int_field(obj, "isST"),
                _vendor_decimal(vendor[FLAG_QFQ].get(day.isoformat()), "vendor_qfq_close"),
                _vendor_decimal(vendor[FLAG_HFQ].get(day.isoformat()), "vendor_hfq_close"),
                Source.BAOSTOCK.value,
                bid,
                batch.raw_file,
                offset,
                snapshot_version(rec.recv_ns),
            )
        except RowError as exc:
            out.bad.append((exc.rule, key, _raw_json(batch.raw_file, offset, rec), exc.reason))
            continue
        out.rows.append(row)
    return out


def parse_factor_batch(batch: Batch) -> ParsedBatch:
    out = ParsedBatch()
    bid = batch.batch_id
    for offset, rec in batch.records:
        obj = json.loads(rec.text)
        out.checked += 1
        key = to_json({"code": obj.get("code", batch.code), "ex_date": obj.get("dividOperateDate", "")})
        try:
            for name in FACTOR_FIELDS:
                _field(obj, name)
            row = (
                _field(obj, "code"),
                _date_field(obj, "dividOperateDate"),
                _scaled_decimal(obj, "foreAdjustFactor"),
                _scaled_decimal(obj, "backAdjustFactor"),
                _scaled_decimal(obj, "adjustFactor"),
                bid,
                batch.raw_file,
                offset,
                snapshot_version(rec.recv_ns),
            )
        except RowError as exc:
            out.bad.append((exc.rule, key, _raw_json(batch.raw_file, offset, rec), exc.reason))
            continue
        out.rows.append(row)
    return out


def _raw_json(raw_file: str, offset: int, rec: RawRecord) -> str:
    return to_json({"raw_file": raw_file, "raw_offset": offset, "m": rec.text})


def response_records(resp: Response) -> Iterator[RawRecord]:
    """一次查询的每个返回行变成一条原始记录：`m` 是字段名到原始字符串的 JSON 对象。"""
    conn_id = f"baostock:{resp.query['api']}"
    for row in resp.rows:
        obj = dict(zip_longest(resp.fields, row))
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        yield RawRecord(resp.recv_ns, conn_id, text, dict(resp.query))


@dataclass(slots=True)
class LoadStats:
    batches: int = 0
    skipped: int = 0
    checked: int = 0
    inserted: int = 0
    unchanged: int = 0
    quarantined: int = 0


def _committed(client: Any, batch_id: str) -> bool:
    n = client.query(
        "SELECT count() FROM ingest_batches WHERE source = 'baostock' AND batch_id = {b:String} "
        "AND status = 'committed'",
        parameters={"b": batch_id},
    ).result_rows[0][0]
    return int(n) > 0


def stored_factors(client: Any, code: str) -> dict[date, tuple[Decimal, Decimal, Decimal]]:
    rows = client.query(
        "SELECT ex_date, fore_factor, back_factor, adjust_factor FROM ashare_adj_factor FINAL "
        "WHERE code = {c:String}",
        parameters={"c": code},
    ).result_rows
    return {r[0]: (r[1], r[2], r[3]) for r in rows}


def stored_max_date(client: Any, code: str) -> date | None:
    n, last = client.query(
        "SELECT count(), max(trade_date) FROM ashare_daily FINAL WHERE code = {c:String}",
        parameters={"c": code},
    ).result_rows[0]
    return last if int(n) > 0 else None


def load_segment(client: Any, root: Path, raw_file: str, target: str, now: datetime) -> LoadStats:
    """从原始段读回并入库。target 为 `ashare_daily` 或 `ashare_adj_factor`。"""
    stats = LoadStats()
    for batch in iter_batches(root, raw_file):
        stats.batches += 1
        bid = batch.batch_id
        if _committed(client, bid):
            stats.skipped += 1
            continue
        columns: tuple[str, ...]
        if target == "ashare_daily":
            parsed = parse_daily_batch(batch)
            rows = parsed.rows
            columns = DAILY_COLUMNS
        else:
            parsed = parse_factor_batch(batch)
            columns = FACTOR_COLUMNS
            # 因子没变时不重复写入：结果在 FINAL 下相同，只是少产生物理重复行
            old = stored_factors(client, batch.code)
            rows = [r for r in parsed.rows if old.get(r[1]) != (r[2], r[3], r[4])]
            stats.unchanged += len(parsed.rows) - len(rows)
        if rows:
            client.insert(target, rows, column_names=list(columns))
        run_id = f"ingest-{bid}"
        write_quarantine(
            client,
            [
                QuarantineRow(run_id, f"ingest.{b[0]}", "error", target, bid, b[1], b[2], b[3], now)
                for b in parsed.bad
            ],
        )
        write_results(
            client,
            [
                ResultRow(
                    run_id,
                    f"ingest.{rule}",
                    rule,
                    "error",
                    target,
                    f"{batch.raw_file}:{batch.offset_from}-{batch.offset_to}",
                    parsed.checked,
                    parsed.failed(rule),
                    int(parsed.failed(rule) == 0),
                    0.0,
                    "",
                    now,
                )
                for rule in STRUCT_RULES
            ],
        )
        client.insert(
            "ingest_batches",
            [
                [
                    bid,
                    "baostock",
                    target,
                    batch.raw_file,
                    batch.offset_from,
                    batch.offset_to,
                    len(rows),
                    "committed",
                ]
            ],
            column_names=list(BATCH_COLUMNS),
        )
        stats.checked += parsed.checked
        stats.inserted += len(rows)
        stats.quarantined += len(parsed.bad)
    return stats


@dataclass(slots=True)
class IngestReport:
    codes: list[str] = field(default_factory=list)
    full_fetch: list[str] = field(default_factory=list)
    incremental: list[str] = field(default_factory=list)
    up_to_date: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    segments: list[SealedSegment] = field(default_factory=list)
    daily: LoadStats = field(default_factory=LoadStats)
    factor: LoadStats = field(default_factory=LoadStats)
    requests: int = 0
    retries: int = 0
    failures: int = 0
    seconds: float = 0.0


def _parse_factor_rows(resp: Response) -> dict[date, tuple[Decimal, Decimal, Decimal]]:
    """只用于判断因子是否变化；格式不合格的行留给入库阶段的结构检查。"""
    out: dict[date, tuple[Decimal, Decimal, Decimal]] = {}
    for row in resp.rows:
        obj = dict(zip(resp.fields, row, strict=False))
        try:
            out[date.fromisoformat(obj["dividOperateDate"])] = (
                Decimal(obj["foreAdjustFactor"]),
                Decimal(obj["backAdjustFactor"]),
                Decimal(obj["adjustFactor"]),
            )
        except (KeyError, ValueError, InvalidOperation):
            continue
    return out


def ingest(
    client: Any,
    fetcher: BaostockFetcher,
    pool: StockPool,
    raw_root: Path,
    today: date,
    codes: Sequence[str] | None = None,
    clock_ns: Callable[[], int] = time.time_ns,
) -> IngestReport:
    """拉取 → 原始层 → 入库。单个代码拉取失败不影响其他代码，记入 report.failed。"""
    t0 = time.perf_counter()
    report = IngestReport(codes=list(codes or pool.codes))
    start_ns = clock_ns()
    k_writer = SegmentWriter(raw_root, GROUP_K, start_ns)
    f_writer = SegmentWriter(raw_root, GROUP_FACTOR, start_ns)
    end = today.isoformat()
    try:
        for code in report.codes:
            try:
                last = stored_max_date(client, code)
                factors = fetcher.adj_factor(code, end)
                for rec in response_records(factors):
                    f_writer.append(rec)
                # 因子变化（出现新的除权日）时前复权价整体改变，需要从头重拉厂商复权价
                changed = _parse_factor_rows(factors) != stored_factors(client, code)
                if last is None or changed:
                    start = pool.start_date
                    report.full_fetch.append(code)
                else:
                    start = last + timedelta(days=1)
                    if start > today:
                        report.up_to_date.append(code)
                        continue
                    report.incremental.append(code)
                for flag in (FLAG_RAW, FLAG_QFQ, FLAG_HFQ):
                    resp = fetcher.k_daily(code, start.isoformat(), end, flag)
                    for rec in response_records(resp):
                        k_writer.append(rec)
            except FetchError as exc:
                log.error("代码 %s 拉取失败: %s", code, exc)
                report.failed.append(code)
    finally:
        # 已经拉到的数据无论如何都封存，保证原始层完整
        f_seg = f_writer.seal()
        k_seg = k_writer.seal()
    now = datetime.now(UTC)
    if f_seg is not None:
        report.segments.append(f_seg)
        report.factor = load_segment(client, raw_root, f_seg.raw_file, "ashare_adj_factor", now)
    if k_seg is not None:
        report.segments.append(k_seg)
        report.daily = load_segment(client, raw_root, k_seg.raw_file, "ashare_daily", now)
    report.requests = fetcher.stats.requests
    report.retries = fetcher.stats.retries
    report.failures = fetcher.stats.failures
    report.seconds = time.perf_counter() - t0
    return report


def clear_standard_layer(client: Any) -> None:
    """清空 A 股标准层（含主表、成分、日历）和对应的批次记录，供从原始层整体重建（G4）。原始层不受影响。"""
    for table in (
        "ashare_daily",
        "ashare_adj_factor",
        "security_master_hist",
        "index_members",
        "trade_calendar",
    ):
        client.command(f"TRUNCATE TABLE {table}")
    client.command("DELETE FROM ingest_batches WHERE source = 'baostock'")


def reload_segments(client: Any, raw_root: Path, raw_files: Sequence[str]) -> dict[str, LoadStats]:
    """从已有原始段重新入库（重复导入或重建），已提交的批次会被跳过。"""
    now = datetime.now(UTC)
    out: dict[str, LoadStats] = {}
    for raw_file in raw_files:
        target = "ashare_adj_factor" if raw_file.startswith(GROUP_FACTOR) else "ashare_daily"
        out[raw_file] = load_segment(client, raw_root, raw_file, target, now)
    return out
