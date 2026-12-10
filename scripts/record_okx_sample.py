"""录制一段 OKX 公开行情，存成原始层行格式的回测固定数据集（design §5.1、§8.1）。

两条连接：
- public：`books`（400 档快照 + 100ms 增量）和 `books5`（5 档全量快照），用于重建订单簿和比对；
- business：`trades-all`（逐笔成交）。

每条报文一行：``{"r": recv_ns, "c": conn_id, "m": "<交易所原始文本>"}``，``m`` 逐字节保留原文。
recv_ns 来自 ``time.time_ns()``——这是采集侧，回测引擎本身不读系统时钟（G5）。

用法::

    uv run python scripts/record_okx_sample.py --seconds 600 --out tests/fixtures/okx_btcusdt_sample.jsonl.gz
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import sys
import time
from pathlib import Path

from websockets.asyncio.client import connect

PUBLIC = "wss://ws.okx.com/ws/v5/public"
BUSINESS = "wss://ws.okx.com/ws/v5/business"


async def _pump(
    url: str, conn_id: str, args: list[dict[str, str]], deadline_ns: int, out: list[tuple[int, str, str]]
) -> None:
    async with connect(url, ping_interval=None, max_size=2**24) as ws:
        await ws.send(json.dumps({"op": "subscribe", "args": args}))
        while time.time_ns() < deadline_ns:
            try:
                msg = await asyncio.wait_for(ws.recv(decode=True), timeout=20)
            except TimeoutError:
                # 20 秒无推送时发文本 ping 保活（design §2.1）
                await ws.send("ping")
                continue
            out.append((time.time_ns(), conn_id, msg))


async def _record(seconds: int, inst: str) -> list[tuple[int, str, str]]:
    start_ns = time.time_ns()
    deadline = start_ns + seconds * 1_000_000_000
    out: list[tuple[int, str, str]] = []
    await asyncio.gather(
        _pump(
            PUBLIC,
            f"public-{start_ns}-1",
            [{"channel": "books", "instId": inst}, {"channel": "books5", "instId": inst}],
            deadline,
            out,
        ),
        _pump(BUSINESS, f"business-{start_ns}-1", [{"channel": "trades-all", "instId": inst}], deadline, out),
    )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seconds", type=int, default=600)
    ap.add_argument("--inst", default="BTC-USDT")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    rows = asyncio.run(_record(a.seconds, a.inst))
    # 两条连接在同一个事件循环里按到达顺序追加，再按 recv_ns 稳定排序一次，与原始层写入顺序一致
    rows.sort(key=lambda x: x[0])
    a.out.parent.mkdir(parents=True, exist_ok=True)
    # mtime=0：同样的内容压缩出同样的字节，便于做数据内容哈希
    with (
        open(a.out, "wb") as fh,
        gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0) as gz,
    ):
        for r, c, m in rows:
            line = json.dumps({"r": r, "c": c, "m": m}, ensure_ascii=False, separators=(",", ":"))
            gz.write(line.encode("utf-8") + b"\n")
    print(f"写入 {a.out}：{len(rows)} 行，{a.out.stat().st_size} 字节", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
