-- 运行与血缘相关的表（design §5.2）

CREATE TABLE IF NOT EXISTS ingest_batches
(
    batch_id    String,
    source      LowCardinality(String),
    target      LowCardinality(String),
    raw_file    String,
    offset_from UInt64,
    offset_to   UInt64,
    rows        UInt64,
    status      LowCardinality(String),
    committed_at DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = MergeTree
ORDER BY (source, batch_id);

CREATE TABLE IF NOT EXISTS gaps
(
    exchange     LowCardinality(String),
    inst_id      LowCardinality(String),
    from_id      UInt64,
    to_id        UInt64,
    detected_by  LowCardinality(String),
    detected_at  DateTime64(3, 'UTC'),
    status       Enum8('open' = 1, 'filled' = 2, 'partial' = 3, 'unfillable' = 4),
    filled_rows  UInt64,
    fill_method  LowCardinality(String),
    fill_seconds Float64,
    updated_at   DateTime64(3, 'UTC')
)
ENGINE = ReplacingMergeTree(updated_at)
ORDER BY (exchange, inst_id, from_id);

CREATE TABLE IF NOT EXISTS book_checks
(
    ts          DateTime64(3, 'UTC'),
    inst_id     LowCardinality(String),
    check_type  LowCardinality(String),
    seq_id      Int64,
    checks      UInt64,
    passed      UInt64,
    unmatched   UInt64,
    detail      String,
    conn_id     String
)
ENGINE = MergeTree
ORDER BY (inst_id, ts);

CREATE TABLE IF NOT EXISTS book_resyncs
(
    ts          DateTime64(3, 'UTC'),
    inst_id     LowCardinality(String),
    reason      LowCardinality(String),
    last_seq    Int64,
    detail      String,
    conn_id     String
)
ENGINE = MergeTree
ORDER BY (inst_id, ts);

CREATE TABLE IF NOT EXISTS clock_offsets
(
    ts          DateTime64(3, 'UTC'),
    offset_ms   Float64,
    rtt_ms      Float64
)
ENGINE = MergeTree
ORDER BY ts;

CREATE TABLE IF NOT EXISTS collector_events
(
    ts          DateTime64(3, 'UTC'),
    kind        LowCardinality(String),
    conn_id     String,
    detail      String,
    duration_ms Float64
)
ENGINE = MergeTree
ORDER BY ts;
