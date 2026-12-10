-- 衍生层（design §5.3）

CREATE TABLE IF NOT EXISTS candles_1m
(
    exchange    LowCardinality(String),
    inst_id     LowCardinality(String),
    ts          DateTime('UTC'),
    open        Decimal(18, 8),
    high        Decimal(18, 8),
    low         Decimal(18, 8),
    close       Decimal(18, 8),
    volume      Decimal(38, 8),
    trades      UInt64,
    first_id    UInt64,
    last_id     UInt64,
    built_at    DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree(built_at)
PARTITION BY toYYYYMM(ts)
ORDER BY (exchange, inst_id, ts);

CREATE TABLE IF NOT EXISTS book_l1
(
    exchange    LowCardinality(String),
    inst_id     LowCardinality(String),
    seq_id      Int64,
    exch_ts     DateTime64(3, 'UTC'),
    recv_ts     DateTime64(6, 'UTC'),
    bid_px      Decimal(18, 8),
    bid_sz      Decimal(18, 8),
    ask_px      Decimal(18, 8),
    ask_sz      Decimal(18, 8)
)
ENGINE = ReplacingMergeTree
PARTITION BY toYYYYMMDD(exch_ts, 'Asia/Shanghai')
ORDER BY (exchange, inst_id, seq_id);

CREATE TABLE IF NOT EXISTS reconcile_daily
(
    trade_date      Date,
    exchange        LowCardinality(String),
    inst_id         LowCardinality(String),
    archive_count   UInt64,
    db_count        UInt64,
    ws_count        UInt64,
    archive_volume  Decimal(38, 8),
    db_volume       Decimal(38, 8),
    archive_first   UInt64,
    archive_last    UInt64,
    db_first        UInt64,
    db_last         UInt64,
    missing         UInt64,
    extra           UInt64,
    mismatched      UInt64,
    missing_ranges  String,
    ws_completeness Float64,
    completeness    Float64,
    passed          UInt8,
    checked_at      DateTime64(3, 'UTC')
)
ENGINE = ReplacingMergeTree(checked_at)
ORDER BY (exchange, inst_id, trade_date);

CREATE TABLE IF NOT EXISTS latency_daily
(
    trade_date  Date,
    inst_id     LowCardinality(String),
    hour        Int8,
    samples     UInt64,
    p50_ms      Float64,
    p90_ms      Float64,
    p99_ms      Float64,
    p999_ms     Float64,
    max_ms      Float64,
    offset_ms   Float64,
    computed_at DateTime64(3, 'UTC')
)
ENGINE = ReplacingMergeTree(computed_at)
ORDER BY (inst_id, trade_date, hour);
