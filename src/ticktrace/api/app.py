"""FastAPI 应用（design §13）。`create_app()` 无参数时按环境变量连接 ClickHouse。"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ticktrace.api import errors, models, queries
from ticktrace.api.cache import TTLCache
from ticktrace.api.db import ClickHouseDB, Database
from ticktrace.api.errors import ApiError
from ticktrace.api.settings import ApiConfig

INST_RE = r"^[A-Z0-9]{2,15}-[A-Z0-9]{2,15}(-SWAP)?$"
EXCHANGE_RE = r"^[a-z]{2,16}$"
CODE_RE = r"^(sh|sz|bj)\.\d{6}$"
TARGET_RE = r"^[a-z][a-z0-9_]{0,63}$"
RULE_RE = r"^[A-Za-z0-9_.\-]{1,128}$"
CURSOR_RE = r"^[A-Za-z0-9_\-]{1,512}$"

# 单次请求的区间上限（design §13.1）
MAX_CANDLE_RANGE = timedelta(days=31)
MAX_TRADE_RANGE = timedelta(days=7)
MAX_ASHARE_RANGE = timedelta(days=366 * 20)
MAX_QUALITY_RANGE = timedelta(days=31)
MAX_RECONCILE_RANGE = timedelta(days=366)

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": models.ErrorResponse, "description": "参数不合法、区间过大或游标无效"},
    503: {"model": models.ErrorResponse, "description": "查询并发已满或 ClickHouse 不可用"},
    504: {"model": models.ErrorResponse, "description": "查询超时"},
}

Inst = Annotated[str, Query(pattern=INST_RE, description="交易对，如 BTC-USDT", examples=["BTC-USDT"])]
Exchange = Annotated[str, Query(pattern=EXCHANGE_RE, description="交易所")]
Cursor = Annotated[str | None, Query(pattern=CURSOR_RE, description="上一页返回的 next_cursor")]
Start = Annotated[datetime, Query(description="开始时间（含），ISO 8601；不带时区按 UTC")]
End = Annotated[datetime, Query(description="结束时间（不含），ISO 8601；不带时区按 UTC")]


def utc(v: datetime) -> datetime:
    return v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)


def ch_time(v: datetime) -> str:
    """UTC 时间写成 ClickHouse 参数文本。"""
    return utc(v).strftime("%Y-%m-%d %H:%M:%S.%f")


def check_range(start: Any, end: Any, limit: timedelta, *, inclusive: bool = False) -> None:
    if start > end or (start == end and not inclusive):
        raise ApiError(
            400, "invalid_param", "start 必须早于 end", [{"loc": "query.start", "msg": "start ≥ end"}]
        )
    if end - start > limit:
        raise ApiError(400, "range_too_large", f"区间超过上限 {limit.days} 天，请分段查询")


def dumps(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()


class ServerTiming:
    """ASGI 中间件：响应头 `Server-Timing: app;dur=毫秒`，区分服务端耗时与网络、排队耗时。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        t0 = time.perf_counter()

        async def timed_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                ms = (time.perf_counter() - t0) * 1000
                timing = (b"server-timing", f"app;dur={ms:.2f}".encode())
                message["headers"] = [*message.get("headers", []), timing]
            await send(message)

        await self.app(scope, receive, timed_send)


def create_app(db: Database | None = None, cfg: ApiConfig | None = None) -> FastAPI:
    cfg = cfg or ApiConfig()
    database: Database = db if db is not None else ClickHouseDB(cfg)
    cache = TTLCache(cfg.cache_ttl, cfg.cache_entries, cfg.cache_max_bytes)
    app = FastAPI(
        title="TickTrace 数据查询服务",
        version="1.0.0",
        description=(
            "只读查询 TickTrace 的标准层与衍生层（design §13）。价格、数量是字符串（Decimal 精度），"
            "时间是 UTC ISO 字符串；列表端点用 next_cursor 翻页。"
        ),
    )
    errors.install(app)
    app.add_middleware(ServerTiming)
    app.state.cache = cache
    app.state.db = database

    def cached(request: Request, compute: Callable[[], Any]) -> Response:
        """按路径和排序后的参数缓存序列化好的响应体，只缓存成功的响应。"""
        key = request.url.path + "?" + urlencode(sorted(request.query_params.multi_items()))
        body, status = cache.get_or_compute(key, lambda: dumps(compute()))
        return Response(body, media_type="application/json", headers={"X-Cache": status})

    @app.get("/health", response_model=models.Health, tags=["运维"], summary="健康检查")
    def health() -> JSONResponse:
        t0 = time.perf_counter()
        try:
            version = database.query("SELECT version()", {})[0][0]
        except ApiError as exc:
            body = {"status": "degraded", "clickhouse": {"ok": False, "error": exc.code}}
            return JSONResponse(body, status_code=503)
        ms = round((time.perf_counter() - t0) * 1000, 2)
        stats = cache.stats
        return JSONResponse(
            {
                "status": "ok",
                "clickhouse": {"ok": True, "version": str(version), "latency_ms": ms},
                "cache": {
                    "enabled": cache.enabled,
                    "ttl_s": cache.ttl,
                    "entries": len(cache),
                    "hits": stats.hits,
                    "misses": stats.misses,
                    "coalesced": stats.coalesced,
                },
            }
        )

    @app.get("/v1/catalog", response_model=models.Catalog, responses=ERROR_RESPONSES, tags=["目录"])
    def catalog(request: Request) -> Response:
        """有哪些交易对和 A 股代码，各自的起止时间。"""
        return cached(request, lambda: queries.catalog(database))

    @app.get(
        "/v1/candles", response_model=models.Page[models.Candle], responses=ERROR_RESPONSES, tags=["加密货币"]
    )
    def candles(
        request: Request,
        inst_id: Inst,
        start: Start,
        end: End,
        exchange: Exchange = "okx",
        limit: Annotated[int, Query(ge=1, le=10_000)] = 1440,
        cursor: Cursor = None,
    ) -> Response:
        """1 分钟 K 线（candles_1m FINAL），按 ts 升序；区间不超过 31 天。"""
        check_range(utc(start), utc(end), MAX_CANDLE_RANGE)
        conds = [
            "exchange = {exchange:String}",
            "inst_id = {inst:String}",
            "ts >= {start:DateTime64(6, 'UTC')}",
            "ts < {end:DateTime64(6, 'UTC')}",
        ]
        params = {"exchange": exchange, "inst": inst_id, "start": ch_time(start), "end": ch_time(end)}
        return cached(
            request, lambda: queries.run_list(database, queries.CANDLES, conds, params, limit, cursor)
        )

    @app.get(
        "/v1/trades",
        response_model=models.Page[models.TradeRow],
        responses=ERROR_RESPONSES,
        tags=["加密货币"],
    )
    def trades(
        request: Request,
        inst_id: Inst,
        start: Start,
        end: End,
        exchange: Exchange = "okx",
        limit: Annotated[int, Query(ge=1, le=5_000)] = 1000,
        cursor: Cursor = None,
        lineage: Annotated[bool, Query(description="附带 batch_id、raw_file、raw_offset、ver")] = False,
    ) -> Response:
        """逐笔成交（trades FINAL），按 trade_id 升序翻页；按 exch_ts 过滤，区间不超过 7 天。"""
        check_range(utc(start), utc(end), MAX_TRADE_RANGE)
        conds = [
            "exchange = {exchange:String}",
            "inst_id = {inst:String}",
            "exch_ts >= {start:DateTime64(6, 'UTC')}",
            "exch_ts < {end:DateTime64(6, 'UTC')}",
        ]
        params = {"exchange": exchange, "inst": inst_id, "start": ch_time(start), "end": ch_time(end)}
        spec = queries.trades_spec(lineage)
        return cached(request, lambda: queries.run_list(database, spec, conds, params, limit, cursor))

    @app.get(
        "/v1/ashare/daily",
        response_model=models.Page[models.AshareBar],
        responses=ERROR_RESPONSES,
        tags=["A 股"],
    )
    def ashare_daily(
        request: Request,
        code: Annotated[str, Query(pattern=CODE_RE, description="如 sh.600519", examples=["sh.600519"])],
        start: Annotated[date, Query(description="开始日期（含）")],
        end: Annotated[date, Query(description="结束日期（含）")],
        adjust: Annotated[Literal["none", "qfq", "hfq"], Query(description="复权方式")] = "none",
        limit: Annotated[int, Query(ge=1, le=5_000)] = 1000,
        cursor: Cursor = None,
    ) -> Response:
        """A 股日线。adjust=qfq/hfq 时开高低收为复权价，另给 factor 和不复权收盘价 raw_close。"""
        check_range(start, end, MAX_ASHARE_RANGE, inclusive=True)
        conds = ["code = {code:String}", "trade_date BETWEEN {start:Date} AND {end:Date}"]
        params = {"code": code, "start": start.isoformat(), "end": end.isoformat()}
        spec = queries.ASHARE_RAW if adjust == "none" else queries.ashare_adj_spec(adjust)
        return cached(request, lambda: queries.run_list(database, spec, conds, params, limit, cursor))

    @app.get(
        "/v1/quality/results",
        response_model=models.Page[models.QualityResult],
        responses=ERROR_RESPONSES,
        tags=["数据质量"],
    )
    def quality_results(
        request: Request,
        target: Annotated[str | None, Query(pattern=TARGET_RE, description="被检查的表")] = None,
        rule: Annotated[str | None, Query(pattern=RULE_RE, description="规则名")] = None,
        passed: Annotated[bool | None, Query(description="只看通过或只看未通过")] = None,
        start: Annotated[datetime | None, Query(description="运行时间下界（含），默认 end 前 7 天")] = None,
        end: Annotated[datetime | None, Query(description="运行时间上界（不含），默认现在")] = None,
        limit: Annotated[int, Query(ge=1, le=1_000)] = 200,
        cursor: Cursor = None,
    ) -> Response:
        """质量规则运行结果（dq_results），最新的在前；区间不超过 31 天。"""
        hi = utc(end) if end is not None else datetime.now(UTC)
        lo = utc(start) if start is not None else hi - timedelta(days=7)
        check_range(lo, hi, MAX_QUALITY_RANGE)
        conds = ["started_at >= {start:DateTime64(6, 'UTC')}", "started_at < {end:DateTime64(6, 'UTC')}"]
        params: dict[str, Any] = {"start": ch_time(lo), "end": ch_time(hi)}
        if target is not None:
            conds.append("target = {target:String}")
            params["target"] = target
        if rule is not None:
            conds.append("rule = {rule:String}")
            params["rule"] = rule
        if passed is not None:
            conds.append("passed = {passed:UInt8}")
            params["passed"] = int(passed)
        spec = queries.QUALITY_RESULTS
        return cached(request, lambda: queries.run_list(database, spec, conds, params, limit, cursor))

    @app.get(
        "/v1/reconcile/daily",
        response_model=models.Page[models.ReconcileRow],
        responses=ERROR_RESPONSES,
        tags=["数据质量"],
    )
    def reconcile_daily(
        request: Request,
        start: Annotated[date, Query(description="开始交易日（含，UTC+8）")],
        end: Annotated[date, Query(description="结束交易日（含）")],
        exchange: Exchange = "okx",
        inst_id: Annotated[str | None, Query(pattern=INST_RE)] = None,
        passed: Annotated[bool | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=1_000)] = 200,
        cursor: Cursor = None,
    ) -> Response:
        """每日对账结果（reconcile_daily FINAL），按交易日、交易对升序；区间不超过 366 天。"""
        check_range(start, end, MAX_RECONCILE_RANGE, inclusive=True)
        conds = ["exchange = {exchange:String}", "trade_date BETWEEN {start:Date} AND {end:Date}"]
        params: dict[str, Any] = {"exchange": exchange, "start": start.isoformat(), "end": end.isoformat()}
        if inst_id is not None:
            conds.append("inst_id = {inst:String}")
            params["inst"] = inst_id
        if passed is not None:
            conds.append("passed = {passed:UInt8}")
            params["passed"] = int(passed)
        spec = queries.RECONCILE
        return cached(request, lambda: queries.run_list(database, spec, conds, params, limit, cursor))

    @app.get("/v1/universe", response_model=models.Universe, responses=ERROR_RESPONSES, tags=["A 股"])
    def universe(
        request: Request,
        date: Annotated[date, Query(description="交易日 D：上市日 ≤ D 且未在 D 当天或之前退市")],
        known_at: Annotated[
            datetime | None, Query(description="只用这个时刻之前已经知道的主表信息（双时态），默认现在")
        ] = None,
    ) -> Response:
        """时点正确的在市股票（design §6.7、§14.1），代码升序，不分页。"""
        at = None if known_at is None else utc(known_at)
        return cached(request, lambda: queries.universe(database, date, at))

    @app.get(
        "/v1/index-members", response_model=models.IndexMembers, responses=ERROR_RESPONSES, tags=["A 股"]
    )
    def index_members(
        request: Request,
        index: Annotated[Literal["hs300", "zz500", "sz50"], Query(description="指数")],
        date: Annotated[date, Query(description="取名单日期 ≤ 该日的最新一版")],
    ) -> Response:
        """时点正确的指数成分（design §6.7、§14.1），代码升序，不分页。"""
        return cached(request, lambda: queries.index_members(database, index, date))

    return app
