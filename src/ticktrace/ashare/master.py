"""证券主表、指数成分、交易日历的拉取与入库（design §6.7）。

流程与 §6.5 相同：先把 baostock 返回行写入原始层并封存，再从原始段读回、做结构检查、入库，
批次记入 `ingest_batches`（已提交的批次再次导入会跳过，G1）。一次查询的全部返回行是一个批次。
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from ticktrace.ashare.fetch import INDEXES, BaostockFetcher, FetchError, Response
from ticktrace.ashare.ingest import (
    BATCH_COLUMNS,
    Batch,
    RowError,
    _committed,
    _date_field,
    _field,
    _int_field,
    _raw_json,
    response_records,
)
from ticktrace.ashare.pit import FAR_FUTURE, STOCK_TYPE, latest_master_sql
from ticktrace.ashare.rawlog import SealedSegment, SegmentWriter, iter_lines
from ticktrace.quality.store import QuarantineRow, ResultRow, to_json, write_quarantine, write_results

log = logging.getLogger(__name__)

GROUP_MASTER = "baostock/stock_basic"
GROUP_INDEX = "baostock/index_members"
GROUP_CAL = "baostock/trade_dates"
# 交易日历从 A 股开市之日拉起
CALENDAR_START = "1990-12-19"
# 结构检查（与 §6.5 相同的三类，这里不涉及精度，所以只有前两类）
STRUCT_RULES = ("missing_column", "null_value")

MASTER_COLUMNS = (
    "code",
    "code_name",
    "sec_type",
    "ipo_date",
    "out_date",
    "status",
    "known_from",
    "batch_id",
    "raw_file",
    "raw_offset",
)
INDEX_COLUMNS = (
    "index_code",
    "update_date",
    "code",
    "code_name",
    "observed_on",
    "batch_id",
    "raw_file",
    "raw_offset",
)
CALENDAR_COLUMNS = ("calendar_date", "is_trading_day", "batch_id", "raw_file", "raw_offset")

# 主表中一个代码的一版属性：(简称, 类型, 上市日, 退市日, 状态)
MasterAttrs = tuple[str, int, date | None, date | None, int]


def known_from_ns(recv_ns: int) -> datetime:
    """原始层 recv_ns → known_from（毫秒精度，与表列 DateTime64(3) 一致）。"""
    return datetime.fromtimestamp((recv_ns // 1_000_000) / 1000, UTC)


def _optional_date(obj: dict[str, Any], name: str) -> date | None:
    """可以为空的日期字段：未上市为空的上市日、在市股票为空的退市日。字段缺失仍是 missing_column。"""
    if name not in obj:
        raise RowError("missing_column", f"缺少字段 {name}")
    if obj[name] in (None, ""):
        return None
    return _date_field(obj, name)


def iter_query_batches(root: Path, raw_file: str) -> Iterator[Batch]:
    """按查询切分原始段：同一次查询（请求参数相同）的连续记录是一个批次。"""
    current: list[tuple[int, Any]] = []
    key = ""
    end = 0
    for offset, length, rec in iter_lines(root, raw_file):
        rec_key = json.dumps(rec.query or {}, sort_keys=True, ensure_ascii=False)
        if current and rec_key != key:
            yield Batch(key, raw_file, current[0][0], offset, tuple(current))
            current = []
        key = rec_key
        current.append((offset, rec))
        end = offset + length
    if current:
        yield Batch(key, raw_file, current[0][0], end, tuple(current))


@dataclass(slots=True)
class LoadStats:
    batches: int = 0
    skipped: int = 0
    checked: int = 0
    inserted: int = 0
    unchanged: int = 0
    quarantined: int = 0


def _commit(
    client: Any,
    batch: Batch,
    target: str,
    rows: Sequence[Sequence[Any]],
    columns: Sequence[str],
    bad: list[tuple[str, str, str, str]],
    checked: int,
    now: datetime,
) -> None:
    """写入一个批次：标准层行、隔离行、结构检查结果、批次记录。"""
    bid = batch.batch_id
    if rows:
        client.insert(target, list(rows), column_names=list(columns))
    run_id = f"ingest-{bid}"
    write_quarantine(
        client,
        [QuarantineRow(run_id, f"ingest.{b[0]}", "error", target, bid, b[1], b[2], b[3], now) for b in bad],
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
                checked,
                sum(1 for b in bad if b[0] == rule),
                int(not any(b[0] == rule for b in bad)),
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


def master_asof(client: Any, known_at: datetime) -> dict[str, MasterAttrs]:
    """known_at 时刻（含）已知的主表最新一版。"""
    rows = client.query(
        f"SELECT code, code_name, sec_type, ipo_date, out_date, status FROM ({latest_master_sql()})",
        parameters={"known_at": known_at},
    ).result_rows
    return {str(r[0]): (str(r[1]), int(r[2]), r[3], r[4], int(r[5])) for r in rows}


def load_master_segment(client: Any, root: Path, raw_file: str, now: datetime) -> LoadStats:
    """stock_basic 段入库：只为属性与此前已知版本不同的代码追加一版。"""
    stats = LoadStats()
    for batch in iter_query_batches(root, raw_file):
        stats.batches += 1
        if _committed(client, batch.batch_id):
            stats.skipped += 1
            continue
        recv_ns = batch.records[0][1].recv_ns
        known = known_from_ns(recv_ns)
        # 与"这一版之前"已知的版本比较；同一批次重复导入已被上面的批次记录挡住
        before = master_asof(client, known - timedelta(milliseconds=1))
        rows: list[tuple[Any, ...]] = []
        bad: list[tuple[str, str, str, str]] = []
        for offset, rec in batch.records:
            obj = json.loads(rec.text)
            stats.checked += 1
            key = to_json({"code": obj.get("code", "")})
            try:
                code = _field(obj, "code")
                attrs: MasterAttrs = (
                    _field(obj, "code_name"),
                    _int_field(obj, "type"),
                    _optional_date(obj, "ipoDate"),
                    _optional_date(obj, "outDate"),
                    _int_field(obj, "status"),
                )
            except RowError as exc:
                bad.append((exc.rule, key, _raw_json(batch.raw_file, offset, rec), exc.reason))
                continue
            if before.get(code) == attrs:
                stats.unchanged += 1
                continue
            rows.append((code, *attrs, known, batch.batch_id, batch.raw_file, offset))
        _commit(client, batch, "security_master_hist", rows, MASTER_COLUMNS, bad, len(batch.records), now)
        stats.inserted += len(rows)
        stats.quarantined += len(bad)
    return stats


def load_calendar_segment(client: Any, root: Path, raw_file: str, now: datetime) -> LoadStats:
    stats = LoadStats()
    for batch in iter_query_batches(root, raw_file):
        stats.batches += 1
        if _committed(client, batch.batch_id):
            stats.skipped += 1
            continue
        rows: list[tuple[Any, ...]] = []
        bad: list[tuple[str, str, str, str]] = []
        for offset, rec in batch.records:
            obj = json.loads(rec.text)
            stats.checked += 1
            key = to_json({"calendar_date": obj.get("calendar_date", "")})
            try:
                rows.append(
                    (
                        _date_field(obj, "calendar_date"),
                        _int_field(obj, "is_trading_day"),
                        batch.batch_id,
                        batch.raw_file,
                        offset,
                    )
                )
            except RowError as exc:
                bad.append((exc.rule, key, _raw_json(batch.raw_file, offset, rec), exc.reason))
        _commit(client, batch, "trade_calendar", rows, CALENDAR_COLUMNS, bad, len(batch.records), now)
        stats.inserted += len(rows)
        stats.quarantined += len(bad)
    return stats


def _stored_versions(client: Any, index: str) -> set[date]:
    rows = client.query(
        "SELECT DISTINCT update_date FROM index_members FINAL WHERE index_code = {i:String}",
        parameters={"i": index},
    ).result_rows
    return {r[0] for r in rows}


def load_index_segment(client: Any, root: Path, raw_file: str, now: datetime) -> LoadStats:
    """指数成分段入库。某一版名单（index, update_date）已经在库中时不再写入，observed_on 保留最早一次。"""
    stats = LoadStats()
    for batch in iter_query_batches(root, raw_file):
        stats.batches += 1
        if _committed(client, batch.batch_id):
            stats.skipped += 1
            continue
        query = batch.records[0][1].query or {}
        index = str(query.get("index", ""))
        observed = date.fromisoformat(str(query.get("date")))
        stored = _stored_versions(client, index)
        rows: list[tuple[Any, ...]] = []
        bad: list[tuple[str, str, str, str]] = []
        for offset, rec in batch.records:
            obj = json.loads(rec.text)
            stats.checked += 1
            key = to_json(
                {"index": index, "code": obj.get("code", ""), "update_date": obj.get("updateDate", "")}
            )
            try:
                version = _date_field(obj, "updateDate")
                row = (index, version, _field(obj, "code"), _field(obj, "code_name"), observed)
            except RowError as exc:
                bad.append((exc.rule, key, _raw_json(batch.raw_file, offset, rec), exc.reason))
                continue
            if version in stored:
                stats.unchanged += 1
                continue
            rows.append((*row, batch.batch_id, batch.raw_file, offset))
        _commit(client, batch, "index_members", rows, INDEX_COLUMNS, bad, len(batch.records), now)
        stats.inserted += len(rows)
        stats.quarantined += len(bad)
    return stats


LOADERS: dict[str, Callable[[Any, Path, str, datetime], LoadStats]] = {
    GROUP_MASTER: load_master_segment,
    GROUP_CAL: load_calendar_segment,
    GROUP_INDEX: load_index_segment,
}


def load_any(client: Any, root: Path, raw_file: str, now: datetime) -> LoadStats:
    """按原始段所在分组选择入库函数（重复导入、从原始层重建时用）。"""
    for group, fn in LOADERS.items():
        if raw_file.startswith(group + "/"):
            return fn(client, root, raw_file, now)
    raise ValueError(f"不是主表、成分或日历的原始段: {raw_file}")


def _write_segment(
    root: Path, group: str, start_ns: int, responses: Sequence[Response]
) -> SealedSegment | None:
    writer = SegmentWriter(root, group, start_ns)
    try:
        for resp in responses:
            for rec in response_records(resp):
                writer.append(rec)
    finally:
        seg = writer.seal()
    return seg


# ---------------------------------------------------------------- 质量检查


@dataclass(frozen=True, slots=True)
class Check:
    rule: str
    target: str
    checked: int
    failed: int
    examples: tuple[str, ...]


def _check(
    client: Any, rule: str, target: str, total_sql: str, bad_sql: str, params: dict[str, Any]
) -> Check:
    (total,) = client.query(total_sql, parameters=params).result_rows[0]
    bad = client.query(bad_sql, parameters=params).result_rows
    return Check(rule, target, int(total), len(bad), tuple(str(r[0]) for r in bad[:20]))


def run_checks(client: Any, known_at: datetime = FAR_FUTURE) -> list[Check]:
    """主表与指数成分的检查（design §6.7）。"""
    latest = latest_master_sql()
    p: dict[str, Any] = {"known_at": known_at}
    snapshots = (
        "SELECT index_code, update_date, count() AS n FROM index_members FINAL "
        "GROUP BY index_code, update_date"
    )
    members = (
        f"SELECT m.index_code AS index_code, m.update_date AS update_date, m.code AS code, "
        f"s.code != '' AS known, s.sec_type AS sec_type, s.ipo_date AS ipo_date, s.out_date AS out_date "
        f"FROM (SELECT * FROM index_members FINAL) AS m LEFT JOIN ({latest}) AS s ON m.code = s.code"
    )
    return [
        _check(
            client,
            "master.out_before_ipo",
            "security_master_hist",
            f"SELECT count() FROM ({latest})",
            f"SELECT code FROM ({latest}) WHERE out_date < ipo_date ORDER BY code",
            p,
        ),
        _check(
            client,
            "master.delisted_without_out_date",
            "security_master_hist",
            f"SELECT count() FROM ({latest}) WHERE status = 0",
            f"SELECT code FROM ({latest}) WHERE status = 0 AND out_date IS NULL ORDER BY code",
            p,
        ),
        _check(
            client,
            "index.snapshot_size",
            "index_members",
            f"SELECT count() FROM ({snapshots})",
            f"SELECT concat(index_code, ' ', toString(update_date), ' n=', toString(n)) FROM ({snapshots}) "
            f"WHERE n != transform(index_code, [{', '.join(repr(k) for k in INDEXES)}], "
            f"[{', '.join(str(n) for _, n in INDEXES.values())}], 0) ORDER BY 1",
            p,
        ),
        _check(
            client,
            "index.member_unknown",
            "index_members",
            f"SELECT count() FROM ({members})",
            f"SELECT concat(index_code, ' ', toString(update_date), ' ', code) FROM ({members}) "
            f"WHERE NOT known OR sec_type != {STOCK_TYPE} ORDER BY 1",
            p,
        ),
        _check(
            client,
            "index.member_not_listed",
            "index_members",
            f"SELECT count() FROM ({members}) WHERE known",
            f"SELECT concat(index_code, ' ', toString(update_date), ' ', code) FROM ({members}) "
            f"WHERE known AND (ipo_date IS NULL OR ipo_date > update_date "
            f"OR (out_date IS NOT NULL AND out_date <= update_date)) ORDER BY 1",
            p,
        ),
    ]


def write_checks(client: Any, checks: Sequence[Check], run_id: str, now: datetime) -> None:
    write_results(
        client,
        [
            ResultRow(
                run_id,
                c.rule,
                c.rule.split(".", 1)[1],
                "error",
                c.target,
                "all",
                c.checked,
                c.failed,
                int(c.failed == 0),
                0.0,
                to_json({"examples": list(c.examples)}) if c.examples else "",
                now,
            )
            for c in checks
        ],
    )


# ---------------------------------------------------------------- 拉取 + 入库


@dataclass(slots=True)
class MasterReport:
    securities: int = 0
    stocks_listed: int = 0
    stocks_delisted: int = 0
    calendar_days: int = 0
    trading_days: int = 0
    segments: list[SealedSegment] = field(default_factory=list)
    master: LoadStats = field(default_factory=LoadStats)
    calendar: LoadStats = field(default_factory=LoadStats)
    checks: list[Check] = field(default_factory=list)
    requests: int = 0
    retries: int = 0
    failures: int = 0
    seconds: float = 0.0


def refresh_master(
    client: Any,
    fetcher: BaostockFetcher,
    raw_root: Path,
    today: date,
    clock_ns: Callable[[], int] = time.time_ns,
) -> MasterReport:
    """拉取全部证券基本资料和交易日历 → 原始层 → 入库 → 检查。"""
    t0 = time.perf_counter()
    report = MasterReport()
    start_ns = clock_ns()
    basic = fetcher.stock_basic()
    cal = fetcher.trade_dates(CALENDAR_START, f"{today.year}-12-31")
    seg_m = _write_segment(raw_root, GROUP_MASTER, start_ns, [basic])
    seg_c = _write_segment(raw_root, GROUP_CAL, start_ns, [cal])
    now = datetime.now(UTC)
    if seg_m is not None:
        report.segments.append(seg_m)
        report.master = load_master_segment(client, raw_root, seg_m.raw_file, now)
    if seg_c is not None:
        report.segments.append(seg_c)
        report.calendar = load_calendar_segment(client, raw_root, seg_c.raw_file, now)
    report.securities = len(basic.rows)
    fields = list(basic.fields)
    for row in basic.rows:
        obj = dict(zip(fields, row, strict=False))
        if obj.get("type") == str(STOCK_TYPE):
            if obj.get("status") == "1":
                report.stocks_listed += 1
            else:
                report.stocks_delisted += 1
    report.calendar_days = len(cal.rows)
    report.trading_days = sum(1 for r in cal.rows if len(r) > 1 and r[1] == "1")
    report.checks = run_checks(client)
    write_checks(client, report.checks, f"master-{start_ns}", now)
    report.requests, report.retries, report.failures = (
        fetcher.stats.requests,
        fetcher.stats.retries,
        fetcher.stats.failures,
    )
    report.seconds = time.perf_counter() - t0
    return report


def sample_days(start: date, end: date, every_days: int) -> list[date]:
    """从 start 起每 every_days 天一个采样日，最后总是包含 end。"""
    if every_days <= 0:
        raise ValueError("every_days 必须为正")
    out: list[date] = []
    d = start
    while d < end:
        out.append(d)
        d += timedelta(days=every_days)
    out.append(end)
    return out


@dataclass(slots=True)
class IndexReport:
    queries: int = 0
    failed: list[str] = field(default_factory=list)
    segments: list[SealedSegment] = field(default_factory=list)
    load: LoadStats = field(default_factory=LoadStats)
    versions: dict[str, int] = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)
    requests: int = 0
    retries: int = 0
    failures: int = 0
    seconds: float = 0.0


def snapshot_indexes(
    client: Any,
    fetcher: BaostockFetcher,
    raw_root: Path,
    indexes: Sequence[str],
    days: Sequence[date],
    clock_ns: Callable[[], int] = time.time_ns,
) -> IndexReport:
    """在每个采样日查询各指数的成分 → 原始层 → 入库 → 检查。单次查询失败不影响其他查询。"""
    t0 = time.perf_counter()
    report = IndexReport()
    start_ns = clock_ns()
    writer = SegmentWriter(raw_root, GROUP_INDEX, start_ns)
    try:
        for day in days:
            for index in indexes:
                report.queries += 1
                try:
                    resp = fetcher.index_members(index, day.isoformat())
                except FetchError as exc:
                    log.error("%s %s 成分查询失败: %s", index, day, exc)
                    report.failed.append(f"{index}:{day}")
                    continue
                for rec in response_records(resp):
                    writer.append(rec)
    finally:
        seg = writer.seal()
    now = datetime.now(UTC)
    if seg is not None:
        report.segments.append(seg)
        report.load = load_index_segment(client, raw_root, seg.raw_file, now)
    for index in indexes:
        (n,) = client.query(
            "SELECT uniqExact(update_date) FROM index_members FINAL WHERE index_code = {i:String}",
            parameters={"i": index},
        ).result_rows[0]
        report.versions[index] = int(n)
    report.checks = run_checks(client)
    write_checks(client, report.checks, f"index-{start_ns}", now)
    report.requests, report.retries, report.failures = (
        fetcher.stats.requests,
        fetcher.stats.retries,
        fetcher.stats.failures,
    )
    report.seconds = time.perf_counter() - t0
    return report
