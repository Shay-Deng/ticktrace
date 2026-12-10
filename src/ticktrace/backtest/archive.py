"""运行留档与结果哈希（design §8.6）。

``runs/{run_id}/`` 下：

- ``manifest.json``：git 提交与是否有未提交改动、配置规范化 JSON 及其 sha256、数据文件与 sha256、数据区间、
  ``result_sha256``、``events_sha256``、事件数、耗时；
- ``events.jsonl.gz``：全量事件流（每个被处理的事件一行，包含订单到达后的状态和原因），
  gzip 头的 mtime 固定为 0；
- ``fills.csv``：每笔成交，含成交原因；
- ``orders.csv``：每张订单的终态与原因码；
- ``equity.csv``：净值曲线。

``result_sha256`` = sha256(``fills.csv`` 的字节 + ``equity.csv`` 的字节)。两个文件由本模块按固定列序、
定点整数的精确十进制写出，换行固定为 ``\\n``，不含耗时等非确定字段，所以同样的输入必然得到同样的哈希。
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import subprocess
from collections.abc import Iterable
from pathlib import Path
from typing import IO, Any

from ticktrace.backtest.engine import EquityRow
from ticktrace.backtest.events import (
    BarEvent,
    BookEvent,
    Event,
    FillEvent,
    OrderEvent,
    OrderUpdateEvent,
    TimerEvent,
    TradeEvent,
)
from ticktrace.backtest.orders import Fill, Order
from ticktrace.backtest.units import fmt_cash, fmt_px
from ticktrace.core import Level

FILLS_HEADER = "fill_id,ts_ns,order_id,inst,side,px,sz,notional,fee,liquidity,reason"
EQUITY_HEADER = "ts_ns,cash,position_value,equity,positions"
ORDERS_HEADER = (
    "order_id,inst,side,type,tif,px,qty,filled,status,reason,submit_ns,arrive_ns,done_ns,queue_ahead,tag"
)


def canonical_json(obj: Any) -> str:
    """规范化 JSON：键排序、无多余空白、保留非 ASCII 字符。用于配置哈希。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fills_csv(fills: Iterable[Fill]) -> str:
    lines = [FILLS_HEADER]
    for f in fills:
        lines.append(
            ",".join(
                (
                    str(f.fill_id),
                    str(f.ts_ns),
                    str(f.order_id),
                    f.inst,
                    f.side.label,
                    fmt_px(f.px),
                    fmt_px(f.sz),
                    fmt_cash(f.notional),
                    fmt_cash(f.fee),
                    f.liquidity,
                    f.reason.value,
                )
            )
        )
    return "\n".join(lines) + "\n"


def equity_csv(rows: Iterable[EquityRow]) -> str:
    lines = [EQUITY_HEADER]
    for r in rows:
        pos = ";".join(f"{i}:{fmt_px(q)}" for i, q in r.positions)
        lines.append(f"{r.ts_ns},{fmt_cash(r.cash)},{fmt_cash(r.value)},{fmt_cash(r.equity)},{pos}")
    return "\n".join(lines) + "\n"


def orders_csv(orders: Iterable[Order]) -> str:
    lines = [ORDERS_HEADER]
    for o in orders:
        lines.append(
            ",".join(
                (
                    str(o.order_id),
                    o.inst,
                    o.side.label,
                    o.order_type.value,
                    o.tif.value,
                    fmt_px(o.px) if o.px is not None else "",
                    fmt_px(o.qty),
                    fmt_px(o.filled),
                    o.status.value,
                    o.reason,
                    str(o.submit_ns),
                    str(o.arrive_ns),
                    str(o.done_ns),
                    fmt_px(o.queue_ahead),
                    o.tag,
                )
            )
        )
    return "\n".join(lines) + "\n"


def result_sha256(fills_text: str, equity_text: str) -> str:
    h = hashlib.sha256()
    h.update(fills_text.encode("utf-8"))
    h.update(equity_text.encode("utf-8"))
    return h.hexdigest()


def _levels(levels: tuple[Level, ...]) -> list[list[int]]:
    return [[lv.px, lv.sz, lv.orders] for lv in levels]


def event_record(seq: int, ev: Event, order: Order | None) -> dict[str, Any]:
    """一个事件的审计记录。价格、数量、现金一律是定点整数（价格数量 1e-8，现金 1e-16）。"""
    rec: dict[str, Any] = {"q": seq, "t": ev.ts_ns, "k": ev.kind}
    if isinstance(ev, TradeEvent):
        t = ev.trade
        rec.update(inst=t.inst_id, id=t.trade_id, px=t.px, sz=t.sz, side=t.side.label, ets=t.exch_ts_ms)
        rec.update(src=t.lineage.raw_file, off=t.lineage.raw_offset)
    elif isinstance(ev, BookEvent):
        m = ev.msg
        rec.update(inst=m.inst_id, act=m.action.value, seq=m.seq_id, prev=m.prev_seq_id, ets=m.exch_ts_ms)
        rec.update(bids=_levels(m.bids), asks=_levels(m.asks))
        rec.update(src=m.lineage.raw_file, off=m.lineage.raw_offset)
    elif isinstance(ev, BarEvent):
        b = ev.bar
        rec.update(code=b.code, date=b.trade_date, open=b.open, high=b.high, low=b.low, close=b.close)
        rec.update(pre=b.preclose, vol=b.volume, status=b.trade_status, is_st=b.is_st)
        rec.update(src=b.lineage.raw_file, off=b.lineage.raw_offset)
    elif isinstance(ev, OrderEvent):
        o = ev.order
        rec.update(act=ev.action.value, id=o.order_id, inst=o.inst, side=o.side.label, px=o.px, qty=o.qty)
        rec.update(type=o.order_type.value, tif=o.tif.value)
        rec.update(status=o.status.value, filled=o.filled, qa=o.queue_ahead, reason=o.reason)
    elif isinstance(ev, FillEvent):
        f = ev.fill
        rec.update(fid=f.fill_id, id=f.order_id, inst=f.inst, side=f.side.label, px=f.px, sz=f.sz)
        rec.update(fee=f.fee, liq=f.liquidity, reason=f.reason.value)
    elif isinstance(ev, OrderUpdateEvent):
        u = ev.update
        rec.update(id=u.order_id, status=u.status.value, reason=u.reason)
    elif isinstance(ev, TimerEvent):
        rec.update(tag=ev.tag)
    return rec


class EventLog:
    """把事件流写成 gzip JSONL。gzip 头的 mtime 固定为 0，同样的事件流得到同样的字节。"""

    def __init__(self, path: Path) -> None:
        self.path = path
        # 文件句柄要跨多次写入保持打开，由 close() 负责关闭
        self._fh: IO[bytes] = open(path, "wb")  # noqa: SIM115
        self._gz = gzip.GzipFile(filename="", mode="wb", fileobj=self._fh, mtime=0)
        self._buf = io.StringIO()
        self._n = 0
        self._hash = hashlib.sha256()

    def __call__(self, seq: int, ev: Event, order: Order | None) -> None:
        line = json.dumps(event_record(seq, ev, order), separators=(",", ":"), ensure_ascii=False) + "\n"
        self._buf.write(line)
        self._n += 1
        if self._n % 4096 == 0:
            self._flush()

    def _flush(self) -> None:
        data = self._buf.getvalue().encode("utf-8")
        self._hash.update(data)
        self._gz.write(data)
        self._buf = io.StringIO()

    def close(self) -> str:
        """关闭并返回未压缩内容的 sha256。"""
        self._flush()
        self._gz.close()
        self._fh.close()
        return self._hash.hexdigest()


def git_state(cwd: Path | None = None) -> dict[str, Any]:
    """当前 git 提交和是否有未提交改动。不在 git 仓库里时返回 None。"""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True, check=True
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"], cwd=cwd, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return {"git_commit": None, "git_dirty": None}
    return {"git_commit": commit, "git_dirty": bool(status.strip())}
