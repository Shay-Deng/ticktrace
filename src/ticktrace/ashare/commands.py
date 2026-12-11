"""命令行：`ticktrace ashare ingest|adjust|reload|master|index|universe`（design §6.5、§6.7、§7.2）。"""

# 子命令按需延迟导入，避免每次启动命令行都加载 ClickHouse 客户端等依赖

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

DEFAULT_POOL = Path("config/ashare.yaml")


def _ingest(args: argparse.Namespace) -> int:
    from ticktrace.ashare.fetch import BaostockFetcher
    from ticktrace.ashare.ingest import ingest, load_pool
    from ticktrace.config import Paths
    from ticktrace.store.clickhouse import connect

    pool = load_pool(args.config)
    today = _today(args)
    client = connect()
    codes = args.codes
    if args.from_index:
        from ticktrace.ashare.pit import index_codes_since

        # 股票池起始日当天有效的名单及之后各版名单中出现过的全部代码（含后来调出、退市的），design §6.7
        codes = sorted({c for i in args.from_index for c in index_codes_since(client, i, pool.start_date)})
        if not codes:
            raise SystemExit(f"index_members 中没有 {args.from_index} 的名单，先运行 ticktrace ashare index")
    with BaostockFetcher() as fetcher:
        report = ingest(client, fetcher, pool, Paths().raw, today, codes)
    print(json.dumps(asdict(report), ensure_ascii=False, default=str, indent=1))
    return 1 if report.failed else 0


def _today(args: argparse.Namespace) -> date:
    if args.today:
        return date.fromisoformat(args.today)
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def _master(args: argparse.Namespace) -> int:
    from ticktrace.ashare.fetch import BaostockFetcher
    from ticktrace.ashare.master import refresh_master
    from ticktrace.config import Paths
    from ticktrace.store.clickhouse import connect

    with BaostockFetcher() as fetcher:
        report = refresh_master(connect(), fetcher, Paths().raw, _today(args))
    print(json.dumps(asdict(report), ensure_ascii=False, default=str, indent=1))
    return 1 if any(c.failed for c in report.checks) and args.strict else 0


def _index(args: argparse.Namespace) -> int:
    from ticktrace.ashare.fetch import BaostockFetcher
    from ticktrace.ashare.master import sample_days, snapshot_indexes
    from ticktrace.config import Paths
    from ticktrace.store.clickhouse import connect

    end = _today(args)
    start = date.fromisoformat(args.start) if args.start else end
    days = sample_days(start, end, args.every_days)
    with BaostockFetcher() as fetcher:
        report = snapshot_indexes(connect(), fetcher, Paths().raw, args.index, days)
    print(json.dumps(asdict(report), ensure_ascii=False, default=str, indent=1))
    return 1 if report.failed else 0


def _universe(args: argparse.Namespace) -> int:
    from ticktrace.ashare.pit import index_members_asof, listed_universe
    from ticktrace.store.clickhouse import connect

    client = connect()
    as_of = date.fromisoformat(args.as_of)
    out: dict[str, Any] = {"as_of": as_of.isoformat()}
    if args.index:
        version, codes = index_members_asof(client, args.index, as_of)
        out.update(index=args.index, version=version.isoformat() if version else None)
    else:
        known_at = datetime.fromisoformat(args.known_at) if args.known_at else None
        codes = listed_universe(client, as_of, known_at)
        out["known_at"] = args.known_at
    out.update(count=len(codes), codes=codes if args.full else codes[:20])
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def _adjust(args: argparse.Namespace) -> int:
    from ticktrace.ashare.adjust import run_adjust
    from ticktrace.store.clickhouse import connect

    stats = run_adjust(connect(), args.codes)
    print(json.dumps(asdict(stats), ensure_ascii=False, default=str, indent=1))
    return 0


def _reload(args: argparse.Namespace) -> int:
    from ticktrace.ashare.ingest import GROUP_FACTOR, GROUP_K, clear_standard_layer, reload_segments
    from ticktrace.ashare.master import LOADERS, load_any
    from ticktrace.ashare.rawlog import read_manifest
    from ticktrace.config import Paths
    from ticktrace.store.clickhouse import connect

    root = Paths().raw
    master_groups = tuple(g + "/" for g in LOADERS)
    files: list[str] = args.raw_files or [
        str(e["path"])
        for e in read_manifest(root)
        if str(e["path"]).startswith((GROUP_FACTOR + "/", GROUP_K + "/", *master_groups))
    ]
    # 按段的时间顺序导入，因子段在同一时刻的日线段之前；主表版本依赖导入顺序，所以必须按时间
    files.sort(key=lambda p: (p.rsplit("/", 1)[-1], not p.startswith(GROUP_FACTOR)))
    client = connect()
    if args.rebuild:
        clear_standard_layer(client)
    daily = [f for f in files if not f.startswith(master_groups)]
    out: dict[str, Any] = {k: asdict(v) for k, v in reload_segments(client, root, daily).items()}
    now = datetime.now(ZoneInfo("UTC"))
    for f in files:
        if f.startswith(master_groups):
            out[f] = asdict(load_any(client, root, f, now))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def register(sub: Any) -> None:
    p = sub.add_parser("ashare", help="A 股日线、复权因子与复权计算").add_subparsers(
        dest="sub", required=True
    )
    ing = p.add_parser("ingest", help="baostock 增量拉取 → 原始层 → ashare_daily / ashare_adj_factor")
    ing.add_argument("--config", type=Path, default=DEFAULT_POOL, help="股票池配置文件")
    ing.add_argument("--codes", nargs="*", help="只处理这些代码（默认整个股票池）")
    ing.add_argument("--today", help="拉取截止日期 YYYY-MM-DD（默认今天）")
    ing.add_argument(
        "--from-index",
        nargs="+",
        choices=["hs300", "zz500", "sz50"],
        help="代码取自这些指数自股票池起始日以来的全部名单（含调出、退市的），代替 --codes",
    )
    ing.set_defaults(handler=_ingest)
    adj = p.add_parser("adjust", help="重算 ashare_daily_adj 并与厂商复权价交叉验证")
    adj.add_argument("--codes", nargs="*", help="只处理这些代码（默认全部）")
    adj.set_defaults(handler=_adjust)
    rel = p.add_parser("reload", help="从原始层重新导入（已提交的批次跳过）")
    rel.add_argument("raw_files", nargs="*", help="原始段相对路径（默认清单中全部 baostock 段）")
    rel.add_argument(
        "--rebuild",
        action="store_true",
        help="先清空 ashare_daily、ashare_adj_factor 和 baostock 批次记录再导入",
    )
    rel.set_defaults(handler=_reload)
    ms = p.add_parser(
        "master", help="拉取证券主表（含已退市）和交易日历 → 原始层 → 入库 → 检查（design §6.7）"
    )
    ms.add_argument("--today", help="日历拉到这一年年底（默认今天所在年）")
    ms.add_argument("--strict", action="store_true", help="检查有不合格时退出码为 1")
    ms.set_defaults(handler=_master)
    ix = p.add_parser("index", help="按采样日查询指数成分 → 原始层 → 入库 → 检查（design §6.7）")
    ix.add_argument(
        "--index", nargs="+", default=["hs300", "zz500", "sz50"], choices=["hs300", "zz500", "sz50"]
    )
    ix.add_argument("--start", help="第一个采样日 YYYY-MM-DD（默认只查 --today 当天）")
    ix.add_argument("--today", help="最后一个采样日（默认今天）")
    ix.add_argument("--every-days", type=int, default=7, help="采样间隔天数")
    ix.set_defaults(handler=_index)
    un = p.add_parser("universe", help="时点正确的股票池：某天在市的股票，或某天有效的指数名单")
    un.add_argument("--as-of", required=True, help="日期 YYYY-MM-DD")
    un.add_argument(
        "--index", choices=["hs300", "zz500", "sz50"], help="给出时查指数名单，否则查全部在市股票"
    )
    un.add_argument("--known-at", help="只用这个时刻之前已知的主表版本（ISO 时间，带时区）")
    un.add_argument("--full", action="store_true", help="输出全部代码（默认只输出前 20 个）")
    un.set_defaults(handler=_universe)
