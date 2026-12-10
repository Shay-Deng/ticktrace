"""OKX 公开 REST：历史成交（断档回补）、订单簿快照（参照校验）、服务器时间（时钟偏差）。

每个行情响应都先写入原始层（RawWriter，分组 okx/rest），再解析（design §5.1、§6.2）。
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from ticktrace.core import BookMsg, Lineage, Source, Trade
from ticktrace.raw.store import RawRecord, RawWriter
from ticktrace.sources.okx.parse import parse_rest_book, parse_rest_trades

BASE = "https://www.okx.com"


@dataclass(frozen=True, slots=True)
class ClockSample:
    offset_ms: float
    rtt_ms: float


class OkxRest:
    """限频：history-trades 文档为 20 次/2 秒，这里按每次请求间隔 min_interval 控制（默认 0.15 秒）。"""

    def __init__(
        self,
        writer: RawWriter,
        *,
        client: httpx.AsyncClient | None = None,
        min_interval: float = 0.15,
        clock_ns: Callable[[], int] = time.time_ns,
    ) -> None:
        self.writer = writer
        self.client = client or httpx.AsyncClient(base_url=BASE, timeout=10.0)
        self.min_interval = min_interval
        self.clock_ns = clock_ns
        self._last = 0.0
        self._lock = asyncio.Lock()

    async def _get(self, path: str, params: dict[str, str]) -> tuple[str, int, Lineage]:
        async with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            resp = await self.client.get(path, params=params)
            self._last = time.monotonic()
        recv_ns = self.clock_ns()
        resp.raise_for_status()
        conn = f"rest:{path}"
        pos = self.writer.append(RawRecord(recv_ns, conn, resp.text, {"path": path, **params}))
        return resp.text, recv_ns, Lineage(Source.REST, conn, pos.raw_file, pos.offset)

    async def history_trades(self, inst_id: str, after: int, limit: int = 100) -> list[Trade]:
        """返回 tradeId < after 的最近 limit 笔（按 tradeId 分页，type=1）。"""
        text, recv_ns, lin = await self._get(
            "/api/v5/market/history-trades",
            {"instId": inst_id, "type": "1", "after": str(after), "limit": str(limit)},
        )
        return parse_rest_trades(text, recv_ns, lin)

    async def books(self, inst_id: str, depth: int) -> BookMsg:
        text, recv_ns, lin = await self._get("/api/v5/market/books", {"instId": inst_id, "sz": str(depth)})
        return parse_rest_book(text, inst_id, recv_ns, lin)

    async def server_time(self, samples: int = 5) -> ClockSample:
        """以往返中点估计时钟偏差：offset = 服务器时间 − 本机中点时间。

        连续采样 samples 次取往返最短的一次（往返越短，中点假设的误差上界 rtt/2 越小）。
        """
        best: ClockSample | None = None
        for _ in range(samples):
            t0 = time.time_ns()
            resp = await self.client.get("/api/v5/public/time")
            t1 = time.time_ns()
            resp.raise_for_status()
            server_ms = int(resp.json()["data"][0]["ts"])
            sample = ClockSample(offset_ms=server_ms - (t0 + t1) / 2 / 1e6, rtt_ms=(t1 - t0) / 1e6)
            if best is None or sample.rtt_ms < best.rtt_ms:
                best = sample
            await asyncio.sleep(0.2)
        assert best is not None
        return best

    async def aclose(self) -> None:
        await self.client.aclose()
