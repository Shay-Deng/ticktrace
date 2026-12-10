-- 标准层：逐笔成交与订单簿（design §5.2、§5.4）

CREATE TABLE IF NOT EXISTS trades
(
    exchange    LowCardinality(String),
    inst_id     LowCardinality(String),
    trade_id    UInt64,
    price       Decimal(18, 8),
    size        Decimal(18, 8),
    side        Enum8('buy' = 1, 'sell' = -1),
    exch_ts     DateTime64(3, 'UTC'),
    recv_ts     DateTime64(6, 'UTC'),
    source      Enum8('ws' = 1, 'rest' = 2, 'archive' = 3, 'baostock' = 4),
    batch_id    String,
    conn_id     String,
    raw_file    String,
    raw_offset  UInt64,
    ver         UInt64,
    ingested_at DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree(ver)
PARTITION BY toYYYYMMDD(exch_ts, 'Asia/Shanghai')
ORDER BY (exchange, inst_id, trade_id);

CREATE TABLE IF NOT EXISTS book_deltas
(
    exchange    LowCardinality(String),
    inst_id     LowCardinality(String),
    channel     LowCardinality(String),
    action      Enum8('snapshot' = 1, 'update' = 2),
    seq_id      Int64,
    prev_seq_id Int64,
    side        Enum8('bid' = 1, 'ask' = 2),
    price       Decimal(18, 8),
    size        Decimal(18, 8),
    orders      UInt32,
    exch_ts     DateTime64(3, 'UTC'),
    recv_ts     DateTime64(6, 'UTC'),
    source      Enum8('ws' = 1, 'rest' = 2, 'archive' = 3, 'baostock' = 4),
    batch_id    String,
    conn_id     String,
    raw_file    String,
    raw_offset  UInt64,
    ver         UInt64,
    ingested_at DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree(ver)
PARTITION BY toYYYYMMDD(exch_ts, 'Asia/Shanghai')
ORDER BY (exchange, inst_id, seq_id, action, side, price);
