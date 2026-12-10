-- 每日对账（design §7.4）：归档暂存表；对账结果同一行里同时记录实时链路口径与最终口径
-- 编号从 010 开始，给并行分支的 006～009 留出位置

CREATE TABLE IF NOT EXISTS archive_stage
(
    inst_id     LowCardinality(String),
    trade_date  Date,
    trade_id    UInt64,
    price       Decimal(18, 8),
    size        Decimal(18, 8),
    side        Enum8('buy' = 1, 'sell' = -1),
    exch_ts     DateTime64(3, 'UTC')
)
ENGINE = MergeTree
PARTITION BY trade_date
ORDER BY (inst_id, trade_id);

ALTER TABLE reconcile_daily ADD COLUMN IF NOT EXISTS live_count UInt64 AFTER ws_count;

ALTER TABLE reconcile_daily ADD COLUMN IF NOT EXISTS live_completeness Float64 AFTER ws_completeness;
