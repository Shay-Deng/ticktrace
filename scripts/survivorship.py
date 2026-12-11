"""幸存者偏差与前视偏差实测（design §6.7）。结果写入 results/m7/survivorship.json。

同一个组合：等权、每月第一个交易日调仓、用后复权收盘价计算收益（含分红送转）。股票池两种：
- 前视：用"结束日当天有效的指数名单"回看整个区间（今天的成分股，常见的错误做法）；
- 时点正确：每个调仓日用"当天有效的名单"（design §6.7 的 index_members_asof）。
两者收益之差就是名单带来的偏差。规则：
- 调仓日当天停牌（trade_status=0）或没有日线的股票不买入，等权分给其余股票；
- 期末价格取期末日（含）之前最近一个收盘价：停牌股沿用停牌前价格，退市股按最后一个收盘价结算。
另外从证券主表统计全市场：区间起点在市的股票中，到结束日已退市的有多少。

用法（只读 ClickHouse，可在宿主机执行）：
    uv run python scripts/survivorship.py --index hs300 --start 2020-01-01
"""

from __future__ import annotations

import argparse
import bisect
import itertools
import math
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from ticktrace.ashare.pit import index_codes_since, index_members_asof, listed_universe, trading_days
from ticktrace.results import write_result
from ticktrace.store.clickhouse import connect

OUT = Path("results/m7/survivorship.json")


class Prices:
    """每个代码按日期排好序的 (日期, 后复权收盘价, 是否交易)。"""

    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        by_code: dict[str, list[tuple[date, float, bool]]] = defaultdict(list)
        for code, day, close, status in rows:
            by_code[str(code)].append((day, float(close), int(status) == 1))
        self.data = {c: sorted(v) for c, v in by_code.items()}
        self.days = {c: [r[0] for r in v] for c, v in self.data.items()}

    def tradable(self, code: str, day: date) -> bool:
        days = self.days.get(code)
        if not days:
            return False
        i = bisect.bisect_left(days, day)
        return i < len(days) and days[i] == day and self.data[code][i][2]

    def close_on(self, code: str, day: date) -> float:
        return self.data[code][self.days[code].index(day)][1]

    def last_close(self, code: str, day: date) -> float | None:
        days = self.days.get(code)
        if not days:
            return None
        i = bisect.bisect_right(days, day)
        return self.data[code][i - 1][1] if i else None


def load_prices(client: Any, codes: list[str], start: date, end: date) -> Prices:
    rows = client.query(
        "SELECT a.code, a.trade_date, a.hfq_close, d.trade_status "
        "FROM (SELECT code, trade_date, hfq_close FROM ashare_daily_adj FINAL "
        "      WHERE code IN {codes:Array(String)} AND trade_date BETWEEN {s:Date} AND {e:Date}) AS a "
        "INNER JOIN (SELECT code, trade_date, trade_status FROM ashare_daily FINAL "
        "      WHERE code IN {codes:Array(String)} AND trade_date BETWEEN {s:Date} AND {e:Date}) AS d "
        "ON a.code = d.code AND a.trade_date = d.trade_date",
        parameters={"codes": codes, "s": start, "e": end},
    ).result_rows
    return Prices(rows)


def month_starts(days: list[date]) -> list[date]:
    out: list[date] = []
    for d in days:
        if not out or (d.year, d.month) != (out[-1].year, out[-1].month):
            out.append(d)
    return out


def run_portfolio(
    prices: Prices, rebalances: list[date], end: date, universe_at: Any
) -> tuple[list[float], list[int], int]:
    """返回每期收益、每期持仓数、因调仓日停牌或无数据而跳过的次数。"""
    returns: list[float] = []
    sizes: list[int] = []
    skipped = 0
    marks = [*rebalances, end]
    for d0, d1 in itertools.pairwise(marks):
        held = []
        for code in universe_at(d0):
            if prices.tradable(code, d0):
                held.append(code)
            else:
                skipped += 1
        rets = []
        for code in held:
            p0 = prices.close_on(code, d0)
            p1 = prices.last_close(code, d1)
            assert p1 is not None
            rets.append(p1 / p0 - 1.0)
        returns.append(sum(rets) / len(rets) if rets else 0.0)
        sizes.append(len(held))
    return returns, sizes, skipped


def summarize(returns: list[float], start: date, end: date) -> dict[str, float]:
    nav = 1.0
    peak = 1.0
    mdd = 0.0
    for r in returns:
        nav *= 1.0 + r
        peak = max(peak, nav)
        mdd = min(mdd, nav / peak - 1.0)
    years = (end - start).days / 365.25
    return {
        "total_return": nav - 1.0,
        "annualized_return": nav ** (1.0 / years) - 1.0 if years > 0 else math.nan,
        "max_drawdown_monthly": mdd,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--index", default="hs300", choices=["hs300", "zz500", "sz50"])
    ap.add_argument("--start", default="2020-01-01")
    ap.add_argument("--end", help="结束日（默认：日线中最后一个交易日）")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    t0 = time.perf_counter()
    client = connect()
    start = date.fromisoformat(args.start)
    if args.end:
        end = date.fromisoformat(args.end)
    else:
        (end,) = client.query("SELECT max(trade_date) FROM ashare_daily_adj FINAL").result_rows[0]
    days = trading_days(client, start, end)
    rebalances = month_starts(days)
    end = days[-1]

    all_codes = index_codes_since(client, args.index, start)
    end_version, end_members = index_members_asof(client, args.index, end)
    prices = load_prices(client, sorted(set(all_codes) | set(end_members)), start, end)
    # 名单里出现过、但没有任何日线的代码：说明日线没拉全，实验结果不可信
    missing = sorted(c for c in set(all_codes) | set(end_members) if c not in prices.data)

    versions: dict[date, list[str]] = {}

    def pit_universe(d: date) -> list[str]:
        if d not in versions:
            versions[d] = index_members_asof(client, args.index, d)[1]
        return versions[d]

    def lookahead_universe(d: date) -> list[str]:
        return end_members

    pit_r, pit_n, pit_skip = run_portfolio(prices, rebalances, end, pit_universe)
    la_r, la_n, la_skip = run_portfolio(prices, rebalances, end, lookahead_universe)
    pit = summarize(pit_r, rebalances[0], end)
    la = summarize(la_r, rebalances[0], end)

    first_members = set(pit_universe(rebalances[0]))
    future_only = sorted(set(end_members) - first_members)
    dropped = sorted(first_members - set(end_members))

    # 全市场：起点在市的股票中，到结束日已退市的
    listed_start = set(listed_universe(client, rebalances[0]))
    listed_end = set(listed_universe(client, end))
    delisted = sorted(listed_start - listed_end)

    payload = {
        "index": args.index,
        "period": {"start": rebalances[0].isoformat(), "end": end.isoformat()},
        "rebalances": len(rebalances),
        "trading_days": len(days),
        "index_versions_used": len({tuple(v) for v in versions.values()}),
        "end_version": end_version.isoformat() if end_version else None,
        "codes_ever_in_index": len(all_codes),
        "codes_without_prices": missing,
        "point_in_time": {**pit, "avg_holdings": sum(pit_n) / len(pit_n), "skipped_not_tradable": pit_skip},
        "lookahead_today_members": {
            **la,
            "avg_holdings": sum(la_n) / len(la_n),
            "skipped_not_tradable": la_skip,
        },
        "bias": {
            "annualized_return_pp": (la["annualized_return"] - pit["annualized_return"]) * 100,
            "total_return_pp": (la["total_return"] - pit["total_return"]) * 100,
        },
        "membership_change": {
            "today_members_not_in_index_at_start": len(future_only),
            "start_members_dropped_by_end": len(dropped),
        },
        "full_market": {
            "stocks_listed_at_start": len(listed_start),
            "of_which_delisted_by_end": len(delisted),
            "delisted_ratio": len(delisted) / len(listed_start) if listed_start else math.nan,
            "stocks_listed_at_end": len(listed_end),
        },
        "monthly_returns": {
            "point_in_time": [round(r, 8) for r in pit_r],
            "lookahead_today_members": [round(r, 8) for r in la_r],
        },
        "seconds": round(time.perf_counter() - t0, 2),
    }
    path = write_result(args.out, __file__, payload)
    keys = (
        "period",
        "codes_ever_in_index",
        "codes_without_prices",
        "bias",
        "membership_change",
        "full_market",
    )
    for k in keys:
        print(k, payload[k])
    print("point_in_time", payload["point_in_time"])
    print("lookahead", payload["lookahead_today_members"])
    print("written", path)
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
