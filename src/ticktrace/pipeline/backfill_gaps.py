"""离线断档回补：扫描交易日 → REST 补齐 → 记录 gaps 表（design §6.2，每日调度使用）。"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, date, datetime
from typing import Any

from ticktrace.config import Settings
from ticktrace.core import Trade
from ticktrace.pipeline.gaps import GAP_COLUMNS, Gap, GapFiller, gap_row, present_counter, scan_day
from ticktrace.raw.store import RawWriter
from ticktrace.sources.okx.rest import OkxRest
from ticktrace.store.clickhouse import connect
from ticktrace.store.rows import TRADE_COLUMNS, trade_row


async def fill_days(settings: Settings, insts: list[str], days: list[date]) -> list[dict[str, Any]]:
    client = connect(settings.clickhouse)
    writer = RawWriter(settings.paths.raw, "okx/rest", "rest-offline")
    rest = OkxRest(writer)

    async def insert(trades: list[Trade]) -> None:
        rows = [trade_row(t, "gapfill-offline") for t in trades]
        await asyncio.to_thread(client.insert, "trades", rows, column_names=list(TRADE_COLUMNS))

    async def no_journal() -> int:
        return 0

    filler = GapFiller(rest, present_counter(client), insert, no_journal, settle_seconds=0.0)
    results: list[dict[str, Any]] = []
    try:
        for inst in insts:
            for day in days:
                for start, end in await asyncio.to_thread(scan_day, client, inst, day):
                    gap = Gap(inst, start, end, "offline_scan", time.time_ns())
                    out = await filler.fill(gap)
                    client.insert(
                        "gaps",
                        [gap_row(gap, out.status, out.filled, out.method, round(out.seconds, 3))],
                        column_names=list(GAP_COLUMNS),
                    )
                    results.append(
                        {
                            "inst_id": inst,
                            "day": day.isoformat(),
                            "from": start,
                            "to": end,
                            "status": out.status,
                            "filled": out.filled,
                            "seconds": round(out.seconds, 3),
                            "at": datetime.now(UTC).isoformat(),
                        }
                    )
    finally:
        writer.close()
        await rest.aclose()
    return results
