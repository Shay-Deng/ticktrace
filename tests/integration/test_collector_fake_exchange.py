"""采集器端到端：本地仿交易所 + 真实 ClickHouse（design §6.1～§6.3，G2、G3、G4）。

仿交易所行为：
- business：推送 tradeId 1..10，然后 14..20（11..13 缺失），然后主动断开；重连后推送 21..25。
- public：books 快照 seq=1，增量 2..4；books5 在 seq=3 与本地一致，在 seq=4 故意给出错误数量；
  收到重订阅后推送新快照 seq=100。
- REST（MockTransport）：history-trades 返回 11..13；books 返回与本地不匹配的 seqId；public/time 正常。
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from websockets.asyncio.server import ServerConnection, serve

from ticktrace.config import ClickHouseConfig, Paths, Settings
from ticktrace.pipeline.collector import Collector, CollectorConfig
from ticktrace.raw.store import read_manifest, verify
from ticktrace.store.clickhouse import connect, migrate

pytestmark = pytest.mark.integration

INST = "FAKE-USDT"
TS = 1_800_000_000_000


def trade_msg(tid: int) -> str:
    d = {"instId": INST, "tradeId": str(tid), "px": "100.5", "sz": "0.1", "side": "buy", "ts": str(TS + tid)}
    return json.dumps({"arg": {"channel": "trades-all", "instId": INST}, "data": [d]})


def book_msg(
    channel: str, seq: int, prev: int, bids: list[list[str]], asks: list[list[str]], action: str | None
) -> str:
    obj: dict[str, Any] = {
        "arg": {"channel": channel, "instId": INST},
        "data": [
            {"asks": asks, "bids": bids, "ts": str(TS + seq), "checksum": 0, "seqId": seq, "prevSeqId": prev}
        ],
    }
    if action:
        obj["action"] = action
    return json.dumps(obj)


def lv(px: str, sz: str) -> list[str]:
    return [px, sz, "0", "1"]


class FakeExchange:
    def __init__(self) -> None:
        self.business_connects = 0
        self.public_subscribes = 0

    async def business(self, ws: ServerConnection) -> None:
        self.business_connects += 1
        await ws.recv()
        await ws.send(json.dumps({"event": "subscribe", "arg": {"channel": "trades-all"}, "connId": "b"}))
        if self.business_connects == 1:
            for tid in [*range(1, 11), *range(14, 21)]:
                await ws.send(trade_msg(tid))
            await asyncio.sleep(0.2)
            await ws.close()
            return
        for tid in range(21, 26):
            await ws.send(trade_msg(tid))
        await self._idle(ws)

    async def public(self, ws: ServerConnection) -> None:
        async for raw in ws:
            msg = json.loads(raw) if raw != "ping" else {"op": "ping"}
            if msg["op"] == "ping":
                await ws.send("pong")
                continue
            if msg["op"] != "subscribe":
                continue
            self.public_subscribes += 1
            if self.public_subscribes == 1:
                await ws.send(
                    book_msg("books", 1, -1, [lv("100", "1"), lv("99", "2")], [lv("101", "1")], "snapshot")
                )
                await ws.send(book_msg("books", 2, 1, [lv("100", "3")], [], "update"))
                await ws.send(book_msg("books", 3, 2, [], [lv("102", "4")], "update"))
                await ws.send(
                    book_msg(
                        "books5",
                        3,
                        -1,
                        [lv("100", "3"), lv("99", "2")],
                        [lv("101", "1"), lv("102", "4")],
                        None,
                    )
                )
                await ws.send(book_msg("books", 4, 3, [lv("98", "1")], [], "update"))
                # 故意错误的参照快照：买一数量应为 3
                await ws.send(book_msg("books5", 4, -1, [lv("100", "9")], [lv("101", "1")], None))
            else:
                await ws.send(book_msg("books", 100, -1, [lv("100", "1")], [lv("101", "1")], "snapshot"))

    async def _idle(self, ws: ServerConnection) -> None:
        async for raw in ws:
            if raw == "ping":
                await ws.send("pong")


def rest_handler(req: httpx.Request) -> httpx.Response:
    path = req.url.path
    if path.endswith("/history-trades"):
        after = int(req.url.params["after"])
        ids = list(range(after - 1, 10, -1))[:100]
        data = [
            {"instId": INST, "tradeId": str(i), "px": "100.5", "sz": "0.1", "side": "buy", "ts": str(TS + i)}
            for i in ids
        ]
        return httpx.Response(200, json={"code": "0", "msg": "", "data": data})
    if path.endswith("/books"):
        body = {"code": "0", "data": [{"asks": [lv("101", "1")], "bids": [], "ts": "1", "seqId": 77777}]}
        return httpx.Response(200, json=body)
    return httpx.Response(200, json={"code": "0", "data": [{"ts": "1800000000000"}]})


def cleanup(client: Any) -> None:
    for table in ("trades", "book_deltas", "book_l1", "gaps"):
        client.command(f"DELETE FROM {table} WHERE inst_id = '{INST}'", settings={"mutations_sync": 2})
    for table in ("book_checks", "book_resyncs"):
        client.command(f"DELETE FROM {table} WHERE inst_id = '{INST}'", settings={"mutations_sync": 2})


async def test_collector_end_to_end(tmp_path: Path) -> None:
    migrate()
    client = connect()
    cleanup(client)
    fake = FakeExchange()
    async with serve(fake.business, "127.0.0.1", 0) as bsrv, serve(fake.public, "127.0.0.1", 0) as psrv:
        bport = next(iter(bsrv.sockets)).getsockname()[1]
        pport = next(iter(psrv.sockets)).getsockname()[1]
        settings = Settings(
            clickhouse=ClickHouseConfig(),
            paths=Paths(root=tmp_path),
            trade_insts=(INST,),
            book_insts=(INST,),
            metrics_port=0,
        )
        cfg = CollectorConfig(
            batch_age=0.2,
            books5_agg_seconds=1.0,
            rest_book_interval=1.0,
            gap_settle_seconds=0.5,
            replay_interval=1.0,
            resync_min_interval=0.1,
        )
        collector = Collector(
            settings,
            cfg,
            public_url=f"ws://127.0.0.1:{pport}",
            business_url=f"ws://127.0.0.1:{bport}",
            rest_client=httpx.AsyncClient(transport=httpx.MockTransport(rest_handler), base_url="http://okx"),
        )
        summary = await collector.run(duration=6.0)

    ids = [
        r[0]
        for r in client.query(
            f"SELECT trade_id FROM trades FINAL WHERE inst_id = '{INST}' ORDER BY trade_id"
        ).result_rows
    ]
    sources = dict(
        client.query(
            f"SELECT source, count() FROM trades FINAL WHERE inst_id = '{INST}' GROUP BY source"
        ).result_rows
    )
    gaps = client.query(
        f"SELECT from_id, to_id, argMax(status, updated_at) FROM gaps WHERE inst_id = '{INST}' "
        "GROUP BY from_id, to_id"
    ).result_rows
    resyncs = [
        r[0]
        for r in client.query(
            f"SELECT reason FROM book_resyncs WHERE inst_id = '{INST}' ORDER BY ts"
        ).result_rows
    ]
    checks = dict(
        client.query(
            f"SELECT check_type, sum(passed) FROM book_checks WHERE inst_id = '{INST}' GROUP BY check_type"
        ).result_rows
    )
    snapshot_after_resync = client.query(
        f"SELECT count() FROM book_deltas WHERE inst_id = '{INST}' AND seq_id = 100"
    ).result_rows[0][0]
    cleanup(client)

    # G2：断档 11..13 被 REST 补齐，断线后的 21..25 正常接续，最终 1..25 完整且不重
    assert ids == list(range(1, 26))
    assert sources == {"ws": 22, "rest": 3}
    assert (11, 13, "filled") in gaps
    assert summary["ws"]["business"]["disconnects"] >= 1
    assert summary["ws"]["business"]["recovery_seconds"]
    # G3：books5 在 seq=3 一致、seq=4 不一致触发重同步，新快照入库
    assert "ref_books5" in resyncs
    assert checks.get("ref_books5", 0) >= 1
    assert "ref_rest" in checks
    assert snapshot_after_resync == 2
    # G4：原始层全部封存且复核通过，REST 响应也在原始层
    assert verify(tmp_path / "raw").ok
    groups = {e["path"].split("/")[2] for e in read_manifest(tmp_path / "raw")}
    assert {"ws", "rest"} <= {e["path"].split("/")[1] for e in read_manifest(tmp_path / "raw")}
    assert groups
