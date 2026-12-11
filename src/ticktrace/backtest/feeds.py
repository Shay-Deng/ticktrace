"""行情来源（design §8.1）。

- ``RawFeed``：读原始层格式的 ``.jsonl.gz``（每行 ``{"r": recv_ns, "c": conn_id, "m": 原文}``），
  按 ``(recv_ns, conn, 文件序号, 行字节偏移)`` 稳定排序，用 ``parse_ws`` 解析。事件时间取 ``recv_ns``。
- ``DailyBarFeed``：A 股不复权日线，支持 baostock 字段的 CSV 和 JSONL。事件时间取交易日 15:00（UTC+8）。
- ``ClickHouseFeed``：只定义接口，合并后由主线实现。

每个 Feed 都给出 ``describe()``：文件、sha256、记录数、首末时间，写进 manifest（§8.6）。
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import heapq
import io
import json
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ticktrace.backtest.events import BarEvent, BookEvent, MarketEvent, TradeEvent
from ticktrace.core import BookMsg, DailyBar, Lineage, Source, to_scaled
from ticktrace.sources.okx.parse import Control, parse_ws


class Feed(Protocol):
    """行情来源：按事件时间非递减地产出行情事件。"""

    def __iter__(self) -> Iterator[MarketEvent]: ...

    def describe(self) -> dict[str, Any]: ...


def display_path(path: Path, root: Path | None) -> str:
    """写进血缘和 manifest 的文件名：相对 root 的路径，避免机器相关的绝对路径进入事件流。"""
    if root is not None:
        try:
            return path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            pass
    return path.as_posix()


def _files(paths: list[Path], names: list[str]) -> list[dict[str, str]]:
    return [{"path": n, "sha256": file_sha256(p)} for p, n in zip(paths, names, strict=True)]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(slots=True)
class FeedStats:
    """Feed 产出统计，写进 manifest。"""

    lines: int = 0
    trades: int = 0
    books: int = 0
    bars: int = 0
    # 被跳过的报文：控制报文（订阅确认、pong）、未选中的频道或标的
    skipped: dict[str, int] = field(default_factory=dict)
    first_ts: int | None = None
    last_ts: int | None = None

    def skip(self, why: str) -> None:
        self.skipped[why] = self.skipped.get(why, 0) + 1

    def seen(self, ts: int) -> None:
        if self.first_ts is None:
            self.first_ts = ts
        self.last_ts = ts


@dataclass(frozen=True, slots=True)
class RawLine:
    recv_ns: int
    conn: str
    file_idx: int
    offset: int
    msg: str
    raw_file: str


def read_raw_lines(path: Path, file_idx: int, raw_file: str | None = None) -> list[RawLine]:
    """读一个原始层文件的全部行，记录每行在解压后字节流中的起始偏移（design §4.3 raw_offset）。"""
    out: list[RawLine] = []
    offset = 0
    raw_file = raw_file if raw_file is not None else path.as_posix()
    with gzip.open(path, "rb") as fh:
        for line in fh:
            obj = json.loads(line)
            out.append(RawLine(int(obj["r"]), str(obj["c"]), file_idx, offset, str(obj["m"]), raw_file))
            offset += len(line)
    return out


def _raw_key(x: RawLine) -> tuple[int, str, int, int]:
    return (x.recv_ns, x.conn, x.file_idx, x.offset)


class RawDecoder:
    """原始层一行 → 行情事件。``RawFeed``（回放）和模拟盘的 ``LiveFeed`` 共用这一份逻辑（G6），
    保证两条路径对同一行报文产出完全相同的事件。"""

    def __init__(self, insts: Iterable[str] | None, channels: Iterable[str]) -> None:
        self.insts = frozenset(insts) if insts is not None else None
        self.channels = frozenset(channels)
        self.stats = FeedStats()

    def events(self, line: RawLine) -> Iterator[MarketEvent]:
        self.stats.lines += 1
        # 先做便宜的频道筛选，避免解析不需要的 books5 全量快照
        channel = _peek_channel(line.msg)
        if channel is not None and channel not in self.channels:
            self.stats.skip(f"channel:{channel}")
            return
        lineage = Lineage(Source.WS, line.conn, line.raw_file, line.offset)
        parsed = parse_ws(line.msg, line.recv_ns, lineage)
        if isinstance(parsed, Control):
            self.stats.skip(f"control:{parsed.kind}")
            return
        if isinstance(parsed, BookMsg):
            if parsed.channel not in self.channels:
                self.stats.skip(f"channel:{parsed.channel}")
                return
            if self.insts is not None and parsed.inst_id not in self.insts:
                self.stats.skip("inst")
                return
            self.stats.books += 1
            self.stats.seen(line.recv_ns)
            yield BookEvent(line.recv_ns, parsed)
            return
        for trade in parsed:
            if self.insts is not None and trade.inst_id not in self.insts:
                self.stats.skip("inst")
                continue
            self.stats.trades += 1
            self.stats.seen(line.recv_ns)
            yield TradeEvent(line.recv_ns, trade)


DEFAULT_CHANNELS = ("books", "trades-all")


class RawFeed:
    """从原始层重放 OKX WebSocket 报文。

    每个文件整体读入后按 ``(recv_ns, conn, 文件序号, 偏移)`` 排序，多个文件再做归并，
    结果与文件的给出顺序以外的任何因素无关（G5）。``channels`` 选择要回放的频道：
    默认只回放 ``books``（重建 L2）和 ``trades-all``；``books5`` 是采集侧的校验参照，回测不需要。
    """

    def __init__(
        self,
        paths: Sequence[Path],
        insts: Iterable[str] | None = None,
        channels: Iterable[str] = DEFAULT_CHANNELS,
        root: Path | None = None,
    ) -> None:
        self.paths = [Path(p) for p in paths]
        self.names = [display_path(p, root) for p in self.paths]
        self.insts = frozenset(insts) if insts is not None else None
        self.channels = frozenset(channels)
        self.stats = FeedStats()

    def _lines(self) -> Iterator[RawLine]:
        per_file = [
            sorted(read_raw_lines(p, i, self.names[i]), key=_raw_key) for i, p in enumerate(self.paths)
        ]
        return heapq.merge(*per_file, key=_raw_key)

    def __iter__(self) -> Iterator[MarketEvent]:
        decoder = RawDecoder(self.insts, self.channels)
        self.stats = decoder.stats
        for line in self._lines():
            yield from decoder.events(line)

    def describe(self) -> dict[str, Any]:
        return {
            "kind": "raw",
            "files": _files(self.paths, self.names),
            "insts": sorted(self.insts) if self.insts is not None else None,
            "channels": sorted(self.channels),
            "lines": self.stats.lines,
            "trades": self.stats.trades,
            "books": self.stats.books,
            "skipped": dict(sorted(self.stats.skipped.items())),
            "first_ts_ns": self.stats.first_ts,
            "last_ts_ns": self.stats.last_ts,
        }


def _peek_channel(msg: str) -> str | None:
    """不完整解析 JSON，只取 ``"channel":"..."`` 的值；取不到返回 None，交给 parse_ws 处理。"""
    i = msg.find('"channel":"')
    if i < 0:
        return None
    j = i + len('"channel":"')
    k = msg.find('"', j)
    if k < 0:
        return None
    # 订阅确认等控制报文也带 channel，用 event 字段区分，交给 parse_ws
    if msg.startswith('{"event"'):
        return None
    return msg[j:k]


# A 股日线的事件时间：交易日 15:00（UTC+8）收盘
_CLOSE_SECONDS_UTC = (15 - 8) * 3600
_EPOCH_ORDINAL = dt.date(1970, 1, 1).toordinal()


def bar_ts_ns(trade_date: str) -> int:
    """交易日字符串 → 当日 15:00（UTC+8）的 UTC 纳秒时间戳。只做日历换算，不读时钟。"""
    days = dt.date.fromisoformat(trade_date).toordinal() - _EPOCH_ORDINAL
    return (days * 86400 + _CLOSE_SECONDS_UTC) * 1_000_000_000


def _scaled_or_zero(text: str) -> int:
    # 停牌日 baostock 的 volume、amount 为空字符串
    return to_scaled(text) if text else 0


def bar_from_row(row: dict[str, str], lineage: Lineage) -> DailyBar:
    """baostock 字段（字符串）→ DailyBar。价格、成交额按 1e-8 定点；成交量单位为股（整数）。"""
    volume = row.get("volume", "")
    return DailyBar(
        code=row["code"],
        trade_date=row["date"],
        open=to_scaled(row["open"]),
        high=to_scaled(row["high"]),
        low=to_scaled(row["low"]),
        close=to_scaled(row["close"]),
        preclose=to_scaled(row["preclose"]),
        volume=int(volume) if volume else 0,
        amount=_scaled_or_zero(row.get("amount", "")),
        trade_status=int(row["tradestatus"]),
        is_st=row.get("isST", "0") == "1",
        lineage=lineage,
    )


class DailyBarFeed:
    """A 股日线：CSV（表头为 baostock 字段名）或 JSONL（每行一个同名字段的对象）。

    排序键 ``(交易日, 代码, 文件序号, 偏移)``；同一交易日的所有股票共用同一个事件时间，由 seq 保持该顺序。
    """

    def __init__(
        self, paths: Sequence[Path], codes: Iterable[str] | None = None, root: Path | None = None
    ) -> None:
        self.paths = [Path(p) for p in paths]
        self.names = [display_path(p, root) for p in self.paths]
        self.codes = frozenset(codes) if codes is not None else None
        self.stats = FeedStats()

    def _rows(self) -> list[tuple[dict[str, str], Lineage, int]]:
        out: list[tuple[dict[str, str], Lineage, int]] = []
        for idx, path in enumerate(self.paths):
            data = path.read_bytes()
            raw_file = self.names[idx]
            offset = 0
            lines = data.splitlines(keepends=True)
            if path.suffix == ".csv":
                header = next(csv.reader([lines[0].decode("utf-8")]))
                offset = len(lines[0])
                body = lines[1:]
            else:
                header = []
                body = lines
            for raw in body:
                text = raw.decode("utf-8")
                if text.strip():
                    if header:
                        values = next(csv.reader(io.StringIO(text)))
                        row = dict(zip(header, values, strict=True))
                    else:
                        row = {k: str(v) for k, v in json.loads(text).items()}
                    out.append((row, Lineage(Source.BAOSTOCK, "file", raw_file, offset), idx))
                offset += len(raw)
        return out

    def __iter__(self) -> Iterator[MarketEvent]:
        self.stats = FeedStats()
        rows = self._rows()
        rows.sort(key=lambda x: (x[0]["date"], x[0]["code"], x[2], x[1].raw_offset))
        for row, lineage, _ in rows:
            self.stats.lines += 1
            if self.codes is not None and row["code"] not in self.codes:
                self.stats.skip("code")
                continue
            bar = bar_from_row(row, lineage)
            ts = bar_ts_ns(bar.trade_date)
            self.stats.bars += 1
            self.stats.seen(ts)
            yield BarEvent(ts, bar)

    def describe(self) -> dict[str, Any]:
        return {
            "kind": "daily",
            "files": _files(self.paths, self.names),
            "codes": sorted(self.codes) if self.codes is not None else None,
            "lines": self.stats.lines,
            "bars": self.stats.bars,
            "skipped": dict(sorted(self.stats.skipped.items())),
            "first_ts_ns": self.stats.first_ts,
            "last_ts_ns": self.stats.last_ts,
        }


class ClickHouseFeed:
    """从标准层读取行情（接口，合并后由主线实现）。

    约定：``trades FINAL`` 与 ``book_deltas FINAL`` 按 ``(exch_ts, 唯一键)`` 排序后按时间归并；
    事件时间取 ``exch_ts``（毫秒 × 1e6）。同一 ``exch_ts`` 内先订单簿后成交，再按唯一键排序。
    """

    def __init__(self, client: Any, inst: str, start: str, end: str) -> None:
        self.client = client
        self.inst = inst
        self.start = start
        self.end = end

    def __iter__(self) -> Iterator[MarketEvent]:
        raise NotImplementedError("ClickHouseFeed 待合并后由主线实现")

    def describe(self) -> dict[str, Any]:
        return {"kind": "clickhouse", "inst": self.inst, "start": self.start, "end": self.end}
