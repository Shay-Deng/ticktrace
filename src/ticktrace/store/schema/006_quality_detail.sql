-- M3 质量线（design §7.1、§7.3）：只加列，不改已有列。
-- dq_results.detail：规则的附加指标（JSON），如断档缺失的编号数、复权最大相对误差。
-- latency_daily：减去时钟偏差后的分位数；没有可用的时钟偏差样本时为 NULL。

ALTER TABLE dq_results ADD COLUMN IF NOT EXISTS detail String DEFAULT '' AFTER duration_ms;

ALTER TABLE latency_daily ADD COLUMN IF NOT EXISTS offset_samples UInt64 DEFAULT 0 AFTER offset_ms;
ALTER TABLE latency_daily ADD COLUMN IF NOT EXISTS p50_corr_ms Nullable(Float64) AFTER offset_samples;
ALTER TABLE latency_daily ADD COLUMN IF NOT EXISTS p90_corr_ms Nullable(Float64) AFTER p50_corr_ms;
ALTER TABLE latency_daily ADD COLUMN IF NOT EXISTS p99_corr_ms Nullable(Float64) AFTER p90_corr_ms;
ALTER TABLE latency_daily ADD COLUMN IF NOT EXISTS p999_corr_ms Nullable(Float64) AFTER p99_corr_ms;
ALTER TABLE latency_daily ADD COLUMN IF NOT EXISTS max_corr_ms Nullable(Float64) AFTER p999_corr_ms;
