"""回放一致性（design §8.7，保证 G6）。

- ``compare_runs``：实时模拟盘与离线回放的留档逐笔比较。成交键为
  ``(订单号, 成交序号, 价格, 数量, 原因)``，一致率 = 两边都有的键数 / 两边成交数的较大者；
  另外检查整行（含时间、方向、手续费、流动性）、订单表、``result_sha256`` 和 ``events_sha256``。
- ``compare_market``：两路独立采集（模拟盘自己的连接和采集器）在同一时间窗内收到的行情差异，
  按 ``(标的, tradeId)`` 和 ``(标的, seqId)`` 比较覆盖率。
"""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ticktrace.backtest.events import BookEvent, TradeEvent
from ticktrace.backtest.feeds import RawDecoder, RawLine
from ticktrace.raw.store import iter_records

FILL_KEY = ("order_id", "fill_id", "px", "sz", "reason")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(io.StringIO(fh.read())))


@dataclass(frozen=True, slots=True)
class FillDiff:
    live_fills: int
    replay_fills: int
    matched: int
    rows_identical: int
    rate: float
    missing_in_replay: list[dict[str, str]]
    extra_in_replay: list[dict[str, str]]
    first_divergence: int | None

    @property
    def ok(self) -> bool:
        n = max(self.live_fills, self.replay_fills)
        return self.matched == n and self.rows_identical == n


def _key(row: dict[str, str]) -> tuple[str, ...]:
    return tuple(row[k] for k in FILL_KEY)


def compare_fills(
    live: Sequence[dict[str, str]], replay: Sequence[dict[str, str]], keep: int = 5
) -> FillDiff:
    """逐笔比较两份成交。两边都为空时一致率记为 1。"""
    lk, rk = Counter(_key(r) for r in live), Counter(_key(r) for r in replay)
    matched = sum((lk & rk).values())
    identical = 0
    first: int | None = None
    for i in range(max(len(live), len(replay))):
        a = live[i] if i < len(live) else None
        b = replay[i] if i < len(replay) else None
        if a is not None and a == b:
            identical += 1
        elif first is None:
            first = i
    n = max(len(live), len(replay))
    missing = [r for r in live if _key(r) not in rk][:keep]
    extra = [r for r in replay if _key(r) not in lk][:keep]
    rate = matched / n if n else 1.0
    return FillDiff(len(live), len(replay), matched, identical, rate, missing, extra, first)


@dataclass(frozen=True, slots=True)
class RunDiff:
    fills: FillDiff
    orders_identical: bool
    result_sha_equal: bool
    events_sha_equal: bool

    @property
    def ok(self) -> bool:
        return self.fills.ok and self.orders_identical and self.result_sha_equal and self.events_sha_equal

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self.fills)
        d["rate"] = round(self.fills.rate, 6)
        return {
            "ok": self.ok,
            "fill_consistency": d,
            "orders_identical": self.orders_identical,
            "result_sha256_equal": self.result_sha_equal,
            "events_sha256_equal": self.events_sha_equal,
        }


def _manifest(d: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    return data


def compare_runs(live_dir: Path, replay_dir: Path) -> RunDiff:
    fills = compare_fills(read_csv(live_dir / "fills.csv"), read_csv(replay_dir / "fills.csv"))
    orders_same = (live_dir / "orders.csv").read_bytes() == (replay_dir / "orders.csv").read_bytes()
    lm, rm = _manifest(live_dir), _manifest(replay_dir)
    return RunDiff(
        fills,
        orders_same,
        lm["result_sha256"] == rm["result_sha256"],
        lm.get("events_sha256") is not None and lm.get("events_sha256") == rm.get("events_sha256"),
    )


# ---------- 两路采集的行情差异 ----------


@dataclass(frozen=True, slots=True)
class MarketKeys:
    trades: set[tuple[str, int]]
    books: set[tuple[str, int]]


def market_keys(
    lines: Iterable[RawLine], insts: Iterable[str], exch_from_ms: int, exch_to_ms: int
) -> MarketKeys:
    """收集交易所时间落在 ``[exch_from_ms, exch_to_ms]`` 内的成交 tradeId 和订单簿 seqId。"""
    decoder = RawDecoder(insts, ("books", "trades-all"))
    trades: set[tuple[str, int]] = set()
    books: set[tuple[str, int]] = set()
    for line in lines:
        for ev in decoder.events(line):
            if isinstance(ev, TradeEvent):
                t = ev.trade
                if exch_from_ms <= t.exch_ts_ms <= exch_to_ms:
                    trades.add((t.inst_id, t.trade_id))
            elif isinstance(ev, BookEvent):
                m = ev.msg
                # 只比较增量；快照在两路连接各自的订阅时刻产生，seqId 不可比
                if m.action.value == "update" and exch_from_ms <= m.exch_ts_ms <= exch_to_ms:
                    books.add((m.inst_id, m.seq_id))
    return MarketKeys(trades, books)


def raw_lines(root: Path, rel_files: Iterable[str]) -> Iterable[RawLine]:
    """按文件顺序读原始层（封存段或活动段），不排序；只用于集合比较。"""
    for i, rel in enumerate(rel_files):
        for offset, rec in iter_records(root, rel):
            yield RawLine(rec.recv_ns, rec.conn_id, i, offset, rec.text, rel)


def _coverage(a: set[Any], b: set[Any]) -> dict[str, Any]:
    both = len(a & b)
    return {
        "paper": len(a),
        "collector": len(b),
        "both": both,
        "only_paper": len(a - b),
        "only_collector": len(b - a),
        "paper_covers_collector": round(both / len(b), 6) if b else None,
        "collector_covers_paper": round(both / len(a), 6) if a else None,
    }


def compare_market(paper: MarketKeys, collector: MarketKeys) -> dict[str, Any]:
    return {
        "trades": _coverage(paper.trades, collector.trades),
        "books": _coverage(paper.books, collector.books),
    }


def _open_ns(name: str) -> int | None:
    """原始段文件名 ``{前缀}-{打开时刻 ns}.jsonl.gz[.part]`` 中的打开时刻。"""
    stem = name.removesuffix(".part").removesuffix(".jsonl.gz")
    tail = stem.rsplit("-", 1)[-1]
    return int(tail) if tail.isdigit() else None


def segments_between(root: Path, group: str, start_ns: int, end_ns: int) -> list[str]:
    """``root/group`` 下可能含有 ``[start_ns, end_ns]`` 内报文的原始段（相对 root 的封存后文件名）。

    每段从打开时刻写到下一段打开前，所以取“打开时刻 ≤ end_ns，且下一段打开时刻 > start_ns”的段。
    只读，不触碰活动段以外的任何状态。
    """
    base = root / group
    if not base.is_dir():
        return []
    found: dict[str, int] = {}
    for path in base.rglob("*"):
        ns = _open_ns(path.name)
        if ns is None or not path.name.endswith((".jsonl.gz", ".jsonl.gz.part")):
            continue
        final = path.with_name(path.name.removesuffix(".part"))
        found[final.relative_to(root).as_posix()] = ns
    ordered = sorted(found.items(), key=lambda kv: (kv[1], kv[0]))
    out = []
    for i, (rel, ns) in enumerate(ordered):
        nxt = ordered[i + 1][1] if i + 1 < len(ordered) else None
        if ns <= end_ns and (nxt is None or nxt > start_ns):
            out.append(rel)
    return out
