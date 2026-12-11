"""响应结构，只用于 OpenAPI 文档（design §13.1）。

端点直接返回序列化好的 JSON（便于缓存和保持 Decimal 字符串），这里的模型描述其结构。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str = Field(
        description="invalid_param、range_too_large、invalid_cursor、not_found、overloaded、"
        "db_unavailable、db_timeout、internal"
    )
    message: str
    details: list[Any]


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Health(BaseModel):
    status: str
    clickhouse: dict[str, Any]
    cache: dict[str, Any] | None = None


class Page[T](BaseModel):
    data: list[T]
    count: int
    next_cursor: str | None = Field(description="为 null 表示没有下一页")


class Candle(BaseModel):
    ts: str
    open: str
    high: str
    low: str
    close: str
    volume: str
    trades: int
    first_id: int
    last_id: int


class TradeRow(BaseModel):
    trade_id: int
    exch_ts: str
    price: str
    size: str
    side: str
    recv_ts: str
    source: str
    batch_id: str | None = None
    raw_file: str | None = None
    raw_offset: int | None = None
    ver: int | None = None


class AshareBar(BaseModel):
    trade_date: str
    open: str | None
    high: str | None
    low: str | None
    close: str | None
    preclose: str | None = Field(None, description="仅 adjust=none")
    factor: str | None = Field(None, description="仅 qfq/hfq：所用复权因子")
    raw_close: str | None = Field(None, description="仅 qfq/hfq：不复权收盘价")
    volume: int
    amount: str
    trade_status: int
    is_st: int


class QualityResult(BaseModel):
    started_at: str
    run_id: str
    rule: str
    kind: str
    severity: str
    target: str
    scope: str
    checked_rows: int
    failed_rows: int
    passed: bool
    duration_ms: float
    detail: str


class ReconcileRow(BaseModel):
    trade_date: str
    exchange: str
    inst_id: str
    archive_count: int
    db_count: int
    ws_count: int
    live_count: int
    archive_volume: str
    db_volume: str
    archive_first: int
    archive_last: int
    db_first: int
    db_last: int
    missing: int
    extra: int
    mismatched: int
    missing_ranges: str
    ws_completeness: float
    live_completeness: float
    completeness: float
    passed: bool
    checked_at: str


class CryptoInst(BaseModel):
    exchange: str
    inst_id: str
    trades_first: str | None = None
    trades_last: str | None = None
    candles_first: str | None = None
    candles_last: str | None = None
    candles: int | None = None


class AshareCode(BaseModel):
    code: str
    first: str
    last: str
    rows: int


class Catalog(BaseModel):
    crypto: list[CryptoInst]
    ashare: list[AshareCode]


class Universe(BaseModel):
    date: str
    known_at: str | None = Field(description="记录时间上限（UTC）；null 表示用目前知道的全部信息")
    count: int
    codes: list[str]


class IndexMembers(BaseModel):
    index: str
    date: str
    version: str | None = Field(description="生效的那一版名单的日期；该日之前没有任何一版时为 null")
    count: int
    codes: list[str]
