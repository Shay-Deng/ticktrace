"""用 baostock 匿名登录拉取 A 股不复权日线，存成回测固定数据集（design §2.3、§8.3）。

字段原样保存 baostock 返回的字符串，不做任何换算，由回测侧的 Feed 用 ``to_scaled`` 精确解析。

股票池覆盖 §8.3 的几类涨跌停比例和异常日：主板 10%（sh.600000）、创业板 20%（sz.300750）、
科创板 20%（sh.688981）、ST 5%（sh.600220、sh.600239：样本区间内都有 ST 状态变化和停牌日，
sh.600220 在区间内退市，行数较少）。区间跨过 2023-08-28 印花税调整。

用法::

    uv run python scripts/record_ashare_sample.py --out tests/fixtures/ashare_daily_sample.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import baostock as bs

FIELDS = "date,code,open,high,low,close,preclose,volume,amount,tradestatus,isST"
CODES = ("sh.600000", "sz.300750", "sh.688981", "sh.600220", "sh.600239")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--start", default="2023-01-01")
    ap.add_argument("--end", default="2024-12-31")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)

    lg = bs.login()
    if lg.error_code != "0":
        print("登录失败", lg.error_code, lg.error_msg, file=sys.stderr)
        return 1
    rows: list[list[str]] = []
    try:
        for code in CODES:
            # adjustflag="3"：不复权
            rs = bs.query_history_k_data_plus(
                code, FIELDS, start_date=a.start, end_date=a.end, frequency="d", adjustflag="3"
            )
            if rs.error_code != "0":
                print("查询失败", code, rs.error_code, rs.error_msg, file=sys.stderr)
                return 1
            n = 0
            while rs.next():
                rows.append(rs.get_row_data())
                n += 1
            print(code, n, "行", file=sys.stderr)
    finally:
        bs.logout()
    # 按 (日期, 代码) 排序，回测按交易日推进
    rows.sort(key=lambda r: (r[0], r[1]))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(FIELDS.split(","))
        w.writerows(rows)
    print(f"写入 {a.out}：{len(rows)} 行", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
