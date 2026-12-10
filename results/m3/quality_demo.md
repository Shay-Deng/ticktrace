# M3 质量演示实测结果

由 `scripts/run_quality_demo.py` 生成，2026-12-10T20:25:14.413113+00:00，代码版本 `8c0ab0e`。
完整数据见同目录 `quality_demo.json`。

| 规则 | 表 | 级别 | 范围 | 检查行数 | 不合格 | 耗时 ms |
|---|---|---|---|---:|---:|---:|
| ashare_daily_missing_column | ashare_daily | error | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 18 | 0 | 1.8 |
| ashare_daily_null_value | ashare_daily | error | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 16820 | 0 | 16.4 |
| ashare_daily_duplicate_key | ashare_daily | warn | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 16820 | 0 | 13.7 |
| ashare_daily_price_jump | ashare_daily | error | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 16820 | 0 | 17.6 |
| ashare_daily_volume_jump | ashare_daily | warn | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 16820 | 5 | 24.1 |
| ashare_daily_adj_factor_missing | ashare_daily | error | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 16820 | 0 | 59.5 |
| ashare_adj_factor_duplicate_key | ashare_adj_factor | warn | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 93 | 0 | 7.7 |
| ashare_daily_adj_missing_column | ashare_daily_adj | error | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 12 | 0 | 1.9 |
| ashare_daily_adj_mismatch | ashare_daily_adj | error | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 16820 | 0 | 43.9 |
| ashare_daily_adj_precision_loss | ashare_daily_adj | error | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 16820 | 0 | 21.2 |
| ashare_daily_adj_price_jump | ashare_daily_adj | error | 2020-01-01..2026-12-10 [sh.600519,sh.601318,sh.600036,sh.600900,sh.601012,sh.600276,sh.603259,sh.600030,sh.600887,sh.601888] | 16820 | 0 | 14.7 |
| trades_missing_column | trades | error | 2026-12-08 [ATOM-USDT] | 14 | 0 | 2.0 |
| trades_null_value | trades | error | 2026-12-08 [ATOM-USDT] | 6645 | 0 | 16.1 |
| trades_ts_disorder | trades | warn | 2026-12-08 [ATOM-USDT] | 6645 | 0 | 7.6 |
| trades_seq_gap | trades | error | 2026-12-08 [ATOM-USDT] | 6645 | 0 | 5.6 |
| trades_duplicate_key | trades | warn | 2026-12-08 [ATOM-USDT] | 6645 | 0 | 11.6 |
| trades_price_jump | trades | warn | 2026-12-08 [ATOM-USDT] | 6645 | 0 | 7.7 |
| trades_volume_jump | trades | warn | 2026-12-08 [ATOM-USDT] | 6645 | 0 | 10.5 |
| book_l1_missing_column | book_l1 | error | 2026-12-08 [ATOM-USDT] | 9 | 0 | 2.3 |
| book_l1_null_value | book_l1 | warn | 2026-12-08 [ATOM-USDT] | 0 | 0 | 12.3 |
| book_l1_crossed | book_l1 | error | 2026-12-08 [ATOM-USDT] | 0 | 0 | 11.0 |
| book_l1_ts_disorder | book_l1 | warn | 2026-12-08 [ATOM-USDT] | 0 | 0 | 2.2 |
| book_l1_duplicate_key | book_l1 | warn | 2026-12-08 [ATOM-USDT] | 0 | 0 | 10.5 |

复权交叉验证：16820 行；前复权比较 16820 行、不一致 0 行、最大相对误差 0；后复权比较 16820 行、不一致 0 行、最大相对误差 0；乘积舍入 0 次；无可用因子 0 行。
