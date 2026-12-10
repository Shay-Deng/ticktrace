-- A 股日线与复权（design §2.3、§6.5、§7.2）

CREATE TABLE IF NOT EXISTS ashare_daily
(
    code         LowCardinality(String),
    trade_date   Date,
    open         Decimal(18, 8),
    high         Decimal(18, 8),
    low          Decimal(18, 8),
    close        Decimal(18, 8),
    preclose     Decimal(18, 8),
    volume       UInt64,
    amount       Decimal(24, 8),
    trade_status UInt8,
    is_st        UInt8,
    vendor_qfq_close Nullable(Decimal(24, 10)),
    vendor_hfq_close Nullable(Decimal(24, 10)),
    source       Enum8('ws' = 1, 'rest' = 2, 'archive' = 3, 'baostock' = 4),
    batch_id     String,
    raw_file     String,
    raw_offset   UInt64,
    ver          UInt64,
    ingested_at  DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree(ver)
PARTITION BY toYear(trade_date)
ORDER BY (code, trade_date);

CREATE TABLE IF NOT EXISTS ashare_adj_factor
(
    code          LowCardinality(String),
    ex_date       Date,
    fore_factor   Decimal(18, 8),
    back_factor   Decimal(18, 8),
    adjust_factor Decimal(18, 8),
    batch_id      String,
    raw_file      String,
    raw_offset    UInt64,
    ver           UInt64,
    ingested_at   DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree(ver)
ORDER BY (code, ex_date);

CREATE TABLE IF NOT EXISTS ashare_daily_adj
(
    code        LowCardinality(String),
    trade_date  Date,
    fore_factor Decimal(18, 8),
    back_factor Decimal(18, 8),
    qfq_open    Decimal(24, 10),
    qfq_high    Decimal(24, 10),
    qfq_low     Decimal(24, 10),
    qfq_close   Decimal(24, 10),
    hfq_open    Decimal(24, 10),
    hfq_high    Decimal(24, 10),
    hfq_low     Decimal(24, 10),
    hfq_close   Decimal(24, 10),
    built_at    DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree(built_at)
PARTITION BY toYear(trade_date)
ORDER BY (code, trade_date);
