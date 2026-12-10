"""Prometheus 指标（design §9）。名字在设计文档中固定，看板与告警规则按名字引用。"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

WS_MESSAGES = Counter("ticktrace_ws_messages_total", "收到的 WebSocket 报文数", ["conn", "channel"])
WS_DISCONNECTS = Counter("ticktrace_ws_disconnects_total", "WebSocket 断线次数", ["conn", "reason"])
WS_RECOVERY = Histogram(
    "ticktrace_ws_recovery_seconds",
    "断线到重连后第一条业务推送的耗时",
    buckets=(0.5, 1, 2, 3, 5, 10, 20, 30, 60, 120, 300),
)
WS_CONNECTED = Gauge("ticktrace_ws_connected", "连接是否在线", ["conn"])

QUEUE_DEPTH = Gauge("ticktrace_queue_depth", "队列深度", ["queue"])
QUEUE_DROPPED = Counter(
    "ticktrace_queue_dropped_total", "因队列满而从内存丢弃的条数（已在原始层）", ["queue"]
)

LATENCY_MS = Histogram(
    "ticktrace_latency_ms",
    "本机接收时间减交易所时间（毫秒，未校正时钟偏差）",
    ["inst", "channel"],
    buckets=(10, 25, 50, 75, 100, 150, 200, 300, 500, 750, 1000, 2000, 5000),
)
CLOCK_OFFSET_MS = Gauge("ticktrace_clock_offset_ms", "交易所时钟减本机时钟（毫秒）")

GAPS = Counter("ticktrace_gaps_total", "检测到的 tradeId 断档次数", ["inst"])
GAP_MISSING = Counter("ticktrace_gap_missing_trades_total", "断档缺失的成交笔数", ["inst"])
GAP_FILLED = Counter("ticktrace_gap_filled_trades_total", "回补的成交笔数", ["inst", "method"])
TRADE_DUP_OR_DISORDER = Counter(
    "ticktrace_trade_dup_or_disorder_total", "tradeId 不大于上一笔（重复或乱序）的条数", ["inst"]
)

BOOK_CHECKS = Counter("ticktrace_book_checks_total", "订单簿校验次数", ["inst", "type", "result"])
BOOK_RESYNC = Counter("ticktrace_book_resync_total", "订单簿重同步次数", ["inst", "reason"])

CH_ROWS = Counter("ticktrace_ch_insert_rows_total", "写入 ClickHouse 的行数", ["table"])
CH_ERRORS = Counter("ticktrace_ch_insert_errors_total", "写入 ClickHouse 失败次数", ["table"])
CH_SECONDS = Histogram(
    "ticktrace_ch_insert_seconds",
    "单批写入耗时",
    ["table"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10),
)
CH_PENDING_BATCHES = Gauge("ticktrace_ch_pending_batches", "等待写入的批次数", ["table"])

RAW_BYTES = Counter("ticktrace_raw_bytes_total", "写入原始层的字节数（未压缩）", ["group"])
RAW_SEALED = Counter("ticktrace_raw_segments_sealed_total", "封存的原始段数", ["group"])
REPLAYED = Counter("ticktrace_replayed_records_total", "从原始层重放的记录数", ["reason"])
