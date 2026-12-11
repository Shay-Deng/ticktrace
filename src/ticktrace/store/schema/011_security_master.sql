-- A 股证券主表、指数成分、交易日历（design §6.7）

-- 双时态：ipo_date / out_date 是有效时间，known_from 是本系统收到这一版属性的时间（原始层 recv）。
-- 只为属性有变化的代码追加新版本；同一原始段重复导入得到相同的 (code, known_from)，合并后只留一行。
CREATE TABLE IF NOT EXISTS security_master_hist
(
    code        LowCardinality(String),
    code_name   String,
    sec_type    UInt8,
    ipo_date    Nullable(Date),
    out_date    Nullable(Date),
    status      UInt8,
    known_from  DateTime64(3, 'UTC'),
    batch_id    String,
    raw_file    String,
    raw_offset  UInt64,
    ingested_at DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree
ORDER BY (code, known_from);

-- 一版指数名单中的一个成分。observed_on 是第一次查到这一版的查询日期。
CREATE TABLE IF NOT EXISTS index_members
(
    index_code  LowCardinality(String),
    update_date Date,
    code        LowCardinality(String),
    code_name   String,
    observed_on Date,
    batch_id    String,
    raw_file    String,
    raw_offset  UInt64,
    ingested_at DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree
ORDER BY (index_code, update_date, code);

CREATE TABLE IF NOT EXISTS trade_calendar
(
    calendar_date  Date,
    is_trading_day UInt8,
    batch_id       String,
    raw_file       String,
    raw_offset     UInt64,
    ingested_at    DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree(ingested_at)
ORDER BY calendar_date;
