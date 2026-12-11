-- ETH、BTC 实时成交延迟超过 1 秒的来源（design §10、§15.6）。由 scripts/latency_spikes.py 只读执行（readonly=2）。
-- 区间：实时采集上线（2026-12-10 17:50Z）到事故 4 的快照时间（2026-12-11 00:30Z）。
-- 主机睡眠：电源日志里第一次合盖睡眠 00:03:01Z，最后一次唤醒 00:22:09Z；唤醒后积压在之后一分钟内消化完，所以睡眠段按 [00:03:00, 00:24:00) 算。
-- 每条查询前一行写 "-- name: 名字"。

-- name: over_1s_by_cause
-- 延迟超过 1 秒的成交笔数：睡眠段内与睡眠段外
SELECT
    inst_id,
    countIf(lat > 1000 AND exch_ts >= '2026-12-11 00:03:00' AND exch_ts < '2026-12-11 00:24:00') AS over_1s_in_sleep,
    countIf(lat > 1000 AND NOT (exch_ts >= '2026-12-11 00:03:00' AND exch_ts < '2026-12-11 00:24:00')) AS over_1s_outside_sleep,
    count() AS trades
FROM (
    SELECT inst_id, exch_ts, toInt64(dateDiff('millisecond', exch_ts, recv_ts)) AS lat
    FROM trades
    WHERE source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:30:00'
)
GROUP BY inst_id
ORDER BY inst_id;

-- name: minute_volume_quantiles
-- 每分钟成交笔数的中位数和 99 分位（睡眠之前）
SELECT inst_id, quantile(0.5)(n) AS median_per_minute, quantile(0.99)(n) AS p99_per_minute
FROM (
    SELECT inst_id, toStartOfMinute(exch_ts) AS m, count() AS n
    FROM trades
    WHERE source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:03:00'
    GROUP BY inst_id, m
)
GROUP BY inst_id
ORDER BY inst_id;

-- name: spike_minutes_before_sleep
-- 睡眠之前最大延迟超过 1 秒的分钟：成交笔数、延迟中位数、最大延迟
SELECT
    inst_id,
    toStartOfMinute(exch_ts) AS minute,
    count() AS trades,
    quantileExact(0.5)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p50_ms,
    max(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS max_ms
FROM trades
WHERE source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:03:00'
GROUP BY inst_id, minute
HAVING max_ms > 1000
ORDER BY inst_id, minute;

-- name: ten_minute_p99_over_1s
-- 10 分钟窗口 P99 超过 1 秒的窗口（告警规则按 10 分钟窗口算，且要持续 15 分钟才触发）
SELECT
    inst_id,
    toStartOfInterval(exch_ts, INTERVAL 10 MINUTE) AS window_start,
    count() AS trades,
    quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99_ms
FROM trades
WHERE source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:30:00'
GROUP BY inst_id, window_start
HAVING p99_ms > 1000
ORDER BY inst_id, window_start;

-- name: baseline
-- 睡眠之前的延迟基线
SELECT
    inst_id,
    quantileExact(0.5)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p50_ms,
    quantileExact(0.99)(toInt64(dateDiff('millisecond', exch_ts, recv_ts))) AS p99_ms
FROM trades
WHERE source = 'ws' AND exch_ts >= '2026-12-10 17:50:00' AND exch_ts < '2026-12-11 00:03:00'
GROUP BY inst_id
ORDER BY inst_id;

-- name: clock_offsets
-- 同一区间的时钟偏差和往返时间
SELECT count() AS samples, max(abs(offset_ms)) AS max_abs_offset_ms, avg(rtt_ms) AS avg_rtt_ms, max(rtt_ms) AS max_rtt_ms
FROM clock_offsets
WHERE ts >= '2026-12-10 17:50:00' AND ts < '2026-12-11 00:30:00';

-- name: collector_events
-- 同一区间的连接事件（上线时的故障注入在 17:55 到 17:58）
SELECT kind, detail, count() AS n, min(ts) AS first, max(ts) AS last
FROM collector_events
WHERE ts >= '2026-12-10 17:50:00' AND ts < '2026-12-11 00:30:00'
GROUP BY kind, detail
ORDER BY first;
