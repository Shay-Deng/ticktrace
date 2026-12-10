"""数据管道相关的命令行子命令（design §6）。"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path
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


def _collect(args: argparse.Namespace) -> int:
    import asyncio

    from ticktrace.pipeline.collector import Collector
    from ticktrace.results import write_result

    summary = asyncio.run(Collector(load()).run(args.duration))
    if args.summary:
        write_result(Path(args.summary), "ticktrace collect", {"summary": summary})
    return 0


def _gaps_scan(args: argparse.Namespace) -> int:
    from ticktrace.pipeline.gaps import scan_day
    from ticktrace.store.clickhouse import connect

    client = connect(load().clickhouse)
    total = 0
    for inst in args.inst:
        for day in _days(args):
            gaps = scan_day(client, inst, day)
            missing = sum(b - a + 1 for a, b in gaps)
            total += missing
            print(
                json.dumps(
                    {
                        "inst_id": inst,
                        "day": day.isoformat(),
                        "gaps": len(gaps),
                        "missing": missing,
                        "ranges": gaps[:20],
                    }
                )
            )
    return 0 if total == 0 else 1


def _gaps_fill(args: argparse.Namespace) -> int:
    import asyncio

    from ticktrace.pipeline.backfill_gaps import fill_days

    results = asyncio.run(fill_days(load(), args.inst, _days(args)))
    for r in results:
        print(json.dumps(r, ensure_ascii=False))
    return 0 if all(r["status"] == "filled" for r in results) else 1


def _reconcile(args: argparse.Namespace) -> int:
    from ticktrace.pipeline.reconcile import reconcile_day
    from ticktrace.store.clickhouse import connect

    settings = load()
    client = connect(settings.clickhouse)
    ok = True
    for inst in args.inst:
        for day in _days(args):
            r = reconcile_day(client, settings.paths.raw, inst, day, fill=not args.no_fill)
            ok = ok and r.passed
            print(json.dumps(r.as_dict(), ensure_ascii=False))
    return 0 if ok or not args.strict else 1


def _report_daily(args: argparse.Namespace) -> int:
    from ticktrace.ops.daily_report import write_report
    from ticktrace.store.clickhouse import connect

    client = connect(load().clickhouse)
    print(write_report(client, date.fromisoformat(args.day), Path(args.out_dir)))
    return 0


def _derive_candles(args: argparse.Namespace) -> int:
    from ticktrace.pipeline.derive import build_candles_day
    from ticktrace.store.clickhouse import connect

    client = connect(load().clickhouse)
    ok = True
    for inst in args.inst:
        for day in _days(args):
            rep = build_candles_day(client, inst, day)
            ok = ok and rep.consistent
            print(json.dumps(rep.as_dict(), ensure_ascii=False))
    return 0 if ok else 1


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

    p = sub.add_parser("collect", help="实时采集（Ctrl+C 或 SIGTERM 平滑退出）")
    p.add_argument("--duration", type=float, help="运行秒数，默认一直运行")
    p.add_argument("--summary", help="退出时把运行摘要写到该结果文件")
    p.set_defaults(handler=_collect)

    gaps = sub.add_parser("gaps", help="断档").add_subparsers(dest="sub", required=True)
    p = gaps.add_parser("scan", help="离线扫描交易日内的 tradeId 断档")
    _add_range(p)
    p.set_defaults(handler=_gaps_scan)
    p = gaps.add_parser("fill", help="扫描并用 REST 回补断档")
    _add_range(p)
    p.set_defaults(handler=_gaps_fill)

    cs = sub.add_parser("checksum", help="标准层校验和").add_subparsers(dest="sub", required=True)
    p = cs.add_parser("trades", help="按交易对、交易日计算 trades 校验和")
    _add_range(p)
    p.set_defaults(handler=_checksum)

    p = sub.add_parser(
        "reconcile", help="每日对账：实时链路与 OKX 日归档逐笔比对，再用归档补齐（design §7.4）"
    )
    _add_range(p)
    p.add_argument("--no-fill", action="store_true", help="只比对，不用归档补齐")
    p.add_argument("--strict", action="store_true", help="对账未通过时以退出码 1 结束")
    p.set_defaults(handler=_reconcile)

    derive = sub.add_parser("derive", help="派生层").add_subparsers(dest="sub", required=True)
    p = derive.add_parser("candles", help="由逐笔成交生成 1 分钟 K 线，并核对笔数与成交量")
    _add_range(p)
    p.set_defaults(handler=_derive_candles)

    rep = sub.add_parser("report", help="报告").add_subparsers(dest="sub", required=True)
    p = rep.add_parser("daily", help="生成某交易日的日报（reports/daily/日期.md 与 .json）")
    p.add_argument("--day", required=True, help="交易日（UTC+8），YYYY-MM-DD")
    p.add_argument("--out-dir", default="reports/daily")
    p.set_defaults(handler=_report_daily)
