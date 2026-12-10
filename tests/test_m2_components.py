"""M2 组件：攒批写入、重放日志、断档检测与 REST 回补、订单簿参照校验（design §6.1～§6.3）。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from ticktrace.book.l2 import OrderBook
from ticktrace.book.verify import BookVerifier, RefResult
from ticktrace.core import BookAction, BookMsg, Level, Lineage, Side, Source, Trade
from ticktrace.pipeline.gaps import Gap, GapFiller, TradeSeqTracker
from ticktrace.pipeline.journal import ReplayJournal
from ticktrace.raw.store import RawRecord, RawWriter, iter_records
from ticktrace.sources.okx.rest import OkxRest
from ticktrace.store.batcher import TableBatcher

LIN = Lineage(Source.WS, "c", "f", 0)


def trade(tid: int, inst: str = "BTC-USDT") -> Trade:
    return Trade("okx", inst, tid, 100, 1, Side.BUY, 1, 1, LIN)


# ---------- 攒批写入 ----------


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_batcher_cuts_by_rows_and_age_and_drops_oldest() -> None:
    clock = FakeClock()
    dropped: list[list[tuple[str, int]]] = []
    b = TableBatcher(
        "t",
        ("a", "f", "o"),
        lambda *_: None,
        max_rows=3,
        max_age=1.0,
        max_pending=2,
        pos_cols=(1, 2),
        on_drop=dropped.append,
        clock=clock,
    )
    b.add([[1, "x", 10], [2, "x", 20], [3, "x", 20]])
    assert len(b.pending) == 1
    b.add([[4, "y", 5]])
    b.tick()
    assert len(b.pending) == 1
    clock.t = 1.5
    b.tick()
    assert len(b.pending) == 2
    b.add([[5, "z", 1]])
    b.flush_all()
    # 第三个批次让积压超过上限，最旧的批次被丢弃，其原始层位置（去重后）交给重放日志
    assert len(b.pending) == 2
    assert dropped == [[("x", 10), ("x", 20)]]
    assert (b.batches_dropped, b.rows_dropped) == (1, 3)
    b.add([])
    assert len(b.pending) == 2


async def test_batcher_retries_until_success() -> None:
    calls: list[int] = []

    def insert(table: str, rows: list[list[Any]], cols: Any) -> None:
        calls.append(len(rows))
        if len(calls) < 3:
            raise ConnectionError("down")

    b = TableBatcher("t", ("a",), insert, max_rows=2, backoff_initial=0.01, backoff_max=0.02)
    stop = asyncio.Event()
    task = asyncio.create_task(b.run(stop))
    b.add([[1], [2]])
    for _ in range(200):
        await asyncio.sleep(0.01)
        if b.rows_written:
            break
    stop.set()
    await task
    assert calls == [2, 2, 2]
    assert (b.rows_written, b.insert_errors, b.healthy) == (2, 2, True)


async def test_batcher_on_stop_hands_unwritable_batches_to_journal() -> None:
    dropped: list[list[tuple[str, int]]] = []

    def insert(*_: Any) -> None:
        raise ConnectionError("down")

    b = TableBatcher("t", ("f", "o"), insert, pos_cols=(0, 1), on_drop=dropped.append, backoff_initial=0.01)
    b.add([["a", 1], ["a", 2]])
    stop = asyncio.Event()
    stop.set()
    await b.run(stop)
    assert dropped == [[("a", 1), ("a", 2)]]


# ---------- 重放日志 ----------


def test_journal_take_dedup_and_resume(tmp_path: Path) -> None:
    j = ReplayJournal(tmp_path / "j.jsonl")
    assert j.take() == []
    j.add([("f1", 1), ("f1", 2)], "queue_full")
    j.add([("f1", 2)], "queue_full")
    j.add([], "x")
    items = j.take()
    assert items == [("f1", 1, "queue_full"), ("f1", 2, "queue_full")]
    # 处理中断（没有调用 done）后新增的条目会和未完成的合并
    j.add([("f2", 9)], "db")
    assert len(j.take()) == 3
    assert j.pending()
    j.done()
    assert not j.pending()


# ---------- 断档 ----------


def test_tracker_gap_dup_disorder() -> None:
    tr = TradeSeqTracker()
    assert tr.observe(trade(10), 1) is None
    assert tr.observe(trade(11), 1) is None
    gap = tr.observe(trade(15), 7)
    assert gap == Gap("BTC-USDT", 12, 14, "online", 7)
    assert gap.size == 3
    assert tr.observe(trade(15), 1) is None
    assert tr.observe(trade(13), 1) is None
    assert tr.dup_or_disorder == {"BTC-USDT": 2}
    tr.seed("ETH-USDT", 100)
    gap2 = tr.observe(trade(102, "ETH-USDT"), 1)
    assert gap2 is not None
    assert (gap2.start, gap2.end) == (101, 101)


def rest_page(ids: list[int]) -> dict[str, Any]:
    data = [
        {
            "instId": "BTC-USDT",
            "tradeId": str(i),
            "px": "1",
            "sz": "1",
            "side": "buy",
            "ts": "1",
            "source": "0",
        }
        for i in ids
    ]
    return {"code": "0", "msg": "", "data": data}


async def test_gap_filler_rest_paging(tmp_path: Path) -> None:
    requests: list[dict[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        params = dict(req.url.params)
        requests.append(params)
        after = int(params["after"])
        # 每页最多 3 笔，按 tradeId 从新到旧
        ids = [i for i in range(after - 1, after - 4, -1) if i >= 90]
        return httpx.Response(200, json=rest_page(ids))

    writer = RawWriter(tmp_path, "okx/rest", "rest")
    rest = OkxRest(
        writer,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://x"),
        min_interval=0.0,
    )
    inserted: list[Trade] = []
    present = {"n": 0}

    async def insert(ts: list[Trade]) -> None:
        inserted.extend(ts)
        present["n"] = len({t.trade_id for t in inserted})

    async def replay() -> int:
        return 0

    async def fake_present(g: Gap) -> int:
        return present["n"]

    filler = GapFiller(rest, fake_present, insert, replay, settle_seconds=0.0)
    out = await filler.fill(Gap("BTC-USDT", 100, 106, "online", 0))
    assert out.status == "filled"
    assert sorted(t.trade_id for t in inserted) == list(range(100, 107))
    assert [r["after"] for r in requests] == ["107", "104", "101"]
    # 每个 REST 响应都先写入原始层，回补的成交指向这些原始记录
    writer.close()
    files = {t.lineage.raw_file for t in inserted}
    assert len(files) == 1
    records = list(iter_records(tmp_path, files.pop()))
    assert len(records) == 3
    assert records[0][1].query is not None
    assert records[0][1].query["after"] == "107"
    assert all(t.lineage.source is Source.REST for t in inserted)
    await rest.aclose()


async def test_gap_filler_unfillable_and_raw_replay(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=rest_page([]))

    rest = OkxRest(
        RawWriter(tmp_path, "okx/rest", "rest"),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://x"),
        min_interval=0.0,
    )

    async def insert(ts: list[Trade]) -> None:
        raise AssertionError("不应写入")

    replays = {"n": 0}

    async def replay() -> int:
        replays["n"] += 1
        return 5

    async def present_none(g: Gap) -> int:
        return 0

    filler = GapFiller(rest, present_none, insert, replay, settle_seconds=0.0)
    out = await filler.fill(Gap("BTC-USDT", 1, 2, "online", 0))
    assert (out.status, out.method) == ("unfillable", "rest")

    async def present_all(g: Gap) -> int:
        return g.size

    filler = GapFiller(rest, present_all, insert, replay, settle_seconds=0.0)
    out = await filler.fill(Gap("BTC-USDT", 1, 2, "online", 0))
    assert (out.status, out.method) == ("filled", "raw_replay")
    await rest.aclose()


async def test_rest_books_and_time(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/books"):
            body = {
                "code": "0",
                "data": [{"asks": [["2", "1", "0", "1"]], "bids": [], "ts": "1", "seqId": 9}],
            }
            return httpx.Response(200, json=body)
        return httpx.Response(200, json={"code": "0", "data": [{"ts": "1000"}]})

    rest = OkxRest(
        RawWriter(tmp_path, "okx/rest", "rest"),
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://x"),
        min_interval=0.0,
    )
    m = await rest.books("BTC-USDT", 5)
    assert (m.seq_id, m.lineage.source) == (9, Source.REST)
    s = await rest.server_time(samples=2)
    assert s.rtt_ms >= 0
    await rest.aclose()


# ---------- 订单簿参照校验 ----------


def bmsg(
    seq: int,
    prev: int,
    bids: list[tuple[int, int]],
    asks: list[tuple[int, int]],
    channel: str = "books",
    action: BookAction = BookAction.UPDATE,
) -> BookMsg:
    return BookMsg(
        "okx",
        "BTC-USDT",
        channel,
        action,
        seq,
        prev,
        0,
        0,
        tuple(Level(p, s, 1) for p, s in bids),
        tuple(Level(p, s, 1) for p, s in asks),
        LIN,
    )


def test_verifier_pass_fail_unmatched_and_eviction() -> None:
    book = OrderBook("BTC-USDT")
    ver = BookVerifier("BTC-USDT", history=2, levels=5)
    book.apply(bmsg(1, -1, [(10, 1), (9, 1)], [(11, 1)], action=BookAction.SNAPSHOT))
    ver.record(book)
    book.apply(bmsg(2, 1, [(10, 5)], []))
    ver.record(book)
    ref_ok = bmsg(2, -1, [(10, 5), (9, 1)], [(11, 1)], channel="books5", action=BookAction.SNAPSHOT)
    assert ver.check(ref_ok, 5) is RefResult.PASS
    ref_bad = bmsg(1, -1, [(10, 2), (9, 1)], [(11, 1)], channel="books5", action=BookAction.SNAPSHOT)
    assert ver.check(ref_bad, 5) is RefResult.FAIL
    assert "seq=1" in ver.last_diff
    book.apply(bmsg(3, 2, [], [(12, 1)]))
    ver.record(book)
    # history=2：seq 1 已被淘汰
    assert ver.check(ref_bad, 5) is RefResult.UNMATCHED
    ver.clear()
    assert ver.check(ref_ok, 5) is RefResult.UNMATCHED


def test_raw_record_query_roundtrip(tmp_path: Path) -> None:
    w = RawWriter(tmp_path, "g", "p")
    pos = w.append(RawRecord(1, "rest:/x", json.dumps({"a": 1}), {"k": "v"}))
    seg = w.close()
    assert seg is not None
    ((off, rec),) = list(iter_records(tmp_path, pos.raw_file))
    assert (off, rec.query) == (0, {"k": "v"})


@pytest.mark.parametrize("n", [0, 3])
def test_gap_size(n: int) -> None:
    assert Gap("X", 5, 5 + n, "online", 0).size == n + 1
