import time

import baostock as bs

t = time.time()
lg = bs.login()
print("login", lg.error_code, lg.error_msg, round(time.time() - t, 2))
for code in ["sh.600000", "sz.000001"]:
    for flag in ["3", "2", "1"]:
        rs = bs.query_history_k_data_plus(
            code,
            "date,code,open,high,low,close,preclose,volume,amount,adjustflag,turn,tradestatus,pctChg,isST",
            start_date="2024-06-01",
            end_date="2024-07-15",
            frequency="d",
            adjustflag=flag,
        )
        rows = []
        while rs.error_code == "0" and rs.next():
            rows.append(rs.get_row_data())
        print(code, "flag", flag, rs.error_code, len(rows), rows[:1], rows[-1:] if rows else None)
    rs = bs.query_adjust_factor(code=code, start_date="2015-01-01", end_date="2024-12-31")
    rows = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())
    print("adjust", code, rs.error_code, rs.fields, len(rows), rows[-3:])
rs = bs.query_trade_dates(start_date="2024-06-01", end_date="2024-06-10")
r = []
while rs.next():
    r.append(rs.get_row_data())
print("dates", r[:3])
bs.logout()
