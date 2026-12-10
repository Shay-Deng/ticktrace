-- 数据质量（design §7.1）

CREATE TABLE IF NOT EXISTS dq_results
(
    run_id        String,
    rule          LowCardinality(String),
    kind          LowCardinality(String),
    severity      LowCardinality(String),
    target        LowCardinality(String),
    scope         String,
    checked_rows  UInt64,
    failed_rows   UInt64,
    passed        UInt8,
    duration_ms   Float64,
    started_at    DateTime64(3, 'UTC')
)
ENGINE = MergeTree
ORDER BY (target, rule, started_at);

CREATE TABLE IF NOT EXISTS dq_quarantine
(
    run_id      String,
    rule        LowCardinality(String),
    severity    LowCardinality(String),
    target      LowCardinality(String),
    batch_id    String,
    row_key     String,
    row_json    String,
    reason      String,
    checked_at  DateTime64(3, 'UTC')
)
ENGINE = MergeTree
ORDER BY (target, rule, checked_at);
