"""`run_sql` 的执行：解析拦截、强制 LIMIT、只读连接上的资源限制、错误清洗（design §14.2）。"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Protocol

from ticktrace.agent.errors import (
    INTERNAL,
    RESOURCE_LIMIT,
    SERVICE_UNAVAILABLE,
    SQL_ERROR,
    SQL_REJECTED,
    TIMEOUT,
    AgentToolError,
)
from ticktrace.agent.jsonsafe import jsonable
from ticktrace.agent.sql_guard import ALLOWED_TABLES, SqlRejectedError, check_sql, wrap_limit
from ticktrace.api.errors import ApiError

log = logging.getLogger(__name__)

Rows = list[Sequence[Any]]

# ClickHouse 错误码：调用方改 SQL 就能解决的，返回清洗过的原文
USER_FIXABLE = {
    6: "CANNOT_PARSE_TEXT",
    10: "NOT_FOUND_COLUMN_IN_BLOCK",
    16: "NO_SUCH_COLUMN_IN_TABLE",
    27: "CANNOT_PARSE_INPUT_ASSERTION_FAILED",
    36: "BAD_ARGUMENTS",
    38: "CANNOT_PARSE_DATE",
    41: "CANNOT_PARSE_DATETIME",
    42: "NUMBER_OF_ARGUMENTS_DOESNT_MATCH",
    43: "ILLEGAL_TYPE_OF_ARGUMENT",
    46: "UNKNOWN_FUNCTION",
    47: "UNKNOWN_IDENTIFIER",
    53: "TYPE_MISMATCH",
    60: "UNKNOWN_TABLE",
    62: "SYNTAX_ERROR",
    69: "ARGUMENT_OUT_OF_BOUND",
    70: "CANNOT_CONVERT_TYPE",
    179: "MULTIPLE_EXPRESSIONS_FOR_ALIAS",
    181: "ILLEGAL_FINAL",
    184: "ILLEGAL_AGGREGATION",
    215: "NOT_AN_AGGREGATE",
    352: "AMBIGUOUS_COLUMN_NAME",
    386: "NO_COMMON_TYPE",
}
CH_TIMEOUT = frozenset({159, 160})
CH_MEMORY = 241
CH_READONLY = 164
MAX_MESSAGE = 300
# 常见错误附一句改法，省得调用方反复试错（值班 Agent 的轨迹里这几类占了大部分失败调用）
ISO_LITERAL = re.compile(r"'\d{4}-\d{2}-\d{2}T[\d:.]+Z?'")
HINTS = {
    181: "只有 sql_schema 里 final 为 true 的表（ReplacingMergeTree）能加 FINAL，这张表去掉 FINAL。",
    47: "列名或函数名不对，用 sql_schema 查列名。",
    16: "列名不对，用 sql_schema 查列名。",
}
TIME_HINT = "时间字面量写成 '2026-12-11 00:00:00'（UTC，空格分隔，不带 T 和 Z）。"


def hint_for(code: int, message: str) -> str:
    hints = [HINTS[code]] if code in HINTS else []
    if ISO_LITERAL.search(message):
        hints.append(TIME_HINT)
    return ("改法：" + " ".join(hints)) if hints else ""


class SqlDatabase(Protocol):
    def query_columns(
        self, sql: str, params: Mapping[str, Any], settings: Mapping[str, Any] | None = None
    ) -> tuple[list[str], Rows]: ...


def clean_message(text: str) -> str:
    """ClickHouse 错误原文去掉版本号、URL、服务器路径、账号前缀和堆栈，截断到 300 字。"""
    m = re.search(r"DB::(?:Errno)?Exception: (.*)", text, re.S)
    msg = m.group(1) if m else text
    msg = msg.split("Stack trace", 1)[0]
    msg = re.sub(r"\s*\(version [^)]*\)", "", msg)
    msg = re.sub(r"\s*\(for url [^)]*\)", "", msg)
    msg = re.sub(r"https?://\S+", "<url>", msg)
    msg = re.sub(r"(?:/[\w.\-]+){2,}/?", "<路径>", msg)
    msg = re.sub(r"\s+", " ", msg).strip()
    return msg[:MAX_MESSAGE]


def from_db_error(exc: ApiError, timeout: int, max_memory: int) -> AgentToolError:
    cause = exc.__cause__
    code = getattr(cause, "code", None)
    if exc.code == "overloaded":
        return AgentToolError(SERVICE_UNAVAILABLE, "同时执行的查询已达上限，请稍后重试")
    if code is None:
        return AgentToolError(SERVICE_UNAVAILABLE, "ClickHouse 不可用")
    if code in CH_TIMEOUT:
        return AgentToolError(TIMEOUT, f"查询超过 {timeout} 秒被终止，请缩小时间范围、加过滤条件或先聚合")
    if code == CH_MEMORY:
        return AgentToolError(RESOURCE_LIMIT, f"查询超过内存上限 {max_memory >> 20} MiB，请先聚合或缩小范围")
    if code == CH_READONLY:
        # 解析层放过了写操作，由只读连接兜住：记警告，提示规则需要补
        log.warning("只读连接拦下了解析层放过的写操作：%s", cause)
        return AgentToolError(SQL_REJECTED, "数据库拒绝了写操作：只能执行只读查询")
    if code in USER_FIXABLE:
        msg = clean_message(str(cause))
        hint = hint_for(code, msg)
        return AgentToolError(SQL_ERROR, f"{USER_FIXABLE[code]}：{msg}" + (f"。{hint}" if hint else ""))
    log.error("run_sql 遇到 ClickHouse 错误 %s：%s", code, cause)
    return AgentToolError(SQL_ERROR, f"查询失败（ClickHouse 错误码 {code}）")


class SqlRunner:
    def __init__(
        self,
        db: SqlDatabase,
        *,
        database: str,
        timeout: int = 10,
        max_memory: int = 1 << 30,
        allowed: Iterable[str] = ALLOWED_TABLES,
    ) -> None:
        self.db = db
        self.database = database
        self.timeout = timeout
        self.max_memory = max_memory
        self.allowed = frozenset(allowed)

    def settings(self, max_rows: int) -> dict[str, Any]:
        # readonly=2 由连接统一带上（ClickHouseDB.base_settings），这里补每个查询的结果上限
        return {
            "max_execution_time": self.timeout,
            "max_memory_usage": self.max_memory,
            "max_result_rows": max_rows + 1,
            "result_overflow_mode": "break",
        }

    def run(self, sql: str, max_rows: int) -> dict[str, Any]:
        try:
            checked = check_sql(sql, database=self.database, allowed=self.allowed)
        except SqlRejectedError as exc:
            raise AgentToolError(SQL_REJECTED, str(exc)) from exc
        t0 = time.perf_counter()
        try:
            cols, rows = self.db.query_columns(
                wrap_limit(checked.sql, max_rows + 1), {}, self.settings(max_rows)
            )
        except ApiError as exc:
            raise from_db_error(exc, self.timeout, self.max_memory) from exc
        ms = round((time.perf_counter() - t0) * 1000, 1)
        truncated = len(rows) > max_rows
        rows = rows[:max_rows]
        return {
            "columns": cols,
            "rows": [jsonable(list(r)) for r in rows],
            "row_count": len(rows),
            "truncated": truncated,
            "max_rows": max_rows,
            "tables": list(checked.tables),
            "elapsed_ms": ms,
        }

    def schema(self) -> dict[str, Any]:
        """白名单表的列名、类型和表引擎（直接查 system.columns、system.tables，不经过解析层）。"""
        try:
            _, rows = self.db.query_columns(
                "SELECT c.table, c.name, c.type, t.engine FROM system.columns AS c "
                "LEFT JOIN system.tables AS t ON t.database = c.database AND t.name = c.table "
                "WHERE c.database = {db:String} AND has({tables:Array(String)}, c.table) "
                "ORDER BY c.table, c.position",
                {"db": self.database, "tables": sorted(self.allowed)},
                {"max_execution_time": self.timeout},
            )
        except ApiError as exc:
            raise from_db_error(exc, self.timeout, self.max_memory) from exc
        tables: dict[str, list[list[str]]] = {}
        final: set[str] = set()
        for table, name, typ, engine in rows:
            tables.setdefault(str(table), []).append([str(name), str(typ)])
            if "ReplacingMergeTree" in str(engine):
                final.add(str(table))
        if not tables:
            raise AgentToolError(INTERNAL, "没有读到任何表结构")
        return {
            "database": self.database,
            "tables": tables,
            "final": sorted(final),
            "note": "final 里的表是 ReplacingMergeTree，按唯一键去重要加 FINAL；其他表不能加 FINAL。"
            "时间列是 UTC，字面量写成 '2026-12-11 00:00:00'。",
        }
