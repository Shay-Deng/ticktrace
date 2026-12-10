"""数据管道相关的命令行子命令（design §6）。"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from typing import Any

from ticktrace.config import load


def _days(args: argparse.Namespace) -> list[date]:
    start = date.fromisoformat(args.start)
    end = date.fromisoformat(args.end) if args.end else start
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _backfill_archive(args: argparse.Namespace) -> int:
    from ticktrace.pipeline.load_archive import load_day
    from ticktrace.store.clickhouse import connect

    settings = load()
    client = connect(settings.clickhouse)
    for inst in args.inst:
        for day in _days(args):
            report = load_day(client, settings.paths.raw, inst, day, batch_rows=args.batch_rows)
            print(json.dumps(report.as_dict(), ensure_ascii=False))
    return 0


def _raw_verify(_: argparse.Namespace) -> int:
    from ticktrace.raw.store import verify

    report = verify(load().paths.raw)
    print(
        json.dumps(
            {
                "checked": report.checked,
                "bad_hash": report.bad_hash,
                "missing": report.missing,
                "writable": report.writable,
                "unregistered": report.unregistered,
                "ok": report.ok,
            },
            ensure_ascii=False,
        )
    )
    return 0 if report.ok else 1


def _checksum(args: argparse.Namespace) -> int:
    from ticktrace.store.checksums import trade_checksum
    from ticktrace.store.clickhouse import connect

    client = connect(load().clickhouse)
    for inst in args.inst:
        for day in _days(args):
            cs = trade_checksum(client, inst, day)
            print(json.dumps({"inst_id": inst, "day": day.isoformat(), **cs.as_dict()}))
    return 0


def _add_range(p: argparse.ArgumentParser) -> None:
    p.add_argument("--inst", nargs="+", required=True, help="交易对，如 BTC-USDT")
    p.add_argument("--start", required=True, help="起始交易日（UTC+8），YYYY-MM-DD")
    p.add_argument("--end", help="结束交易日（含），默认等于起始日")


def register(sub: Any) -> None:
    backfill = sub.add_parser("backfill", help="历史回补").add_subparsers(dest="sub", required=True)
    p = backfill.add_parser("archive", help="下载 OKX 日归档并导入 trades")
    _add_range(p)
    p.add_argument("--batch-rows", type=int, default=100_000)
    p.set_defaults(handler=_backfill_archive)

    raw = sub.add_parser("raw", help="原始层").add_subparsers(dest="sub", required=True)
    raw.add_parser("verify", help="复核原始层清单哈希与只读权限").set_defaults(handler=_raw_verify)

    cs = sub.add_parser("checksum", help="标准层校验和").add_subparsers(dest="sub", required=True)
    p = cs.add_parser("trades", help="按交易对、交易日计算 trades 校验和")
    _add_range(p)
    p.set_defaults(handler=_checksum)
