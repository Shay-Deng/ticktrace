"""MCP 服务：注册只读工具、参数约束、错误处理与审计（design §14）。

参数约束写在类型标注里（pattern、ge/le、Literal），SDK 据此生成 JSON Schema 并在调用前校验。
工具里抛 AgentToolError 的，消息原样给智能体；其他异常只返回"工具内部错误"，堆栈写 stderr 日志。
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field

from ticktrace.agent.errors import INTERNAL, AgentToolError
from ticktrace.agent.jsonsafe import jsonable
from ticktrace.agent.sql_guard import MAX_SQL_CHARS
from ticktrace.agent.tools import TickTraceTools
from ticktrace.api.app import CODE_RE, EXCHANGE_RE, INST_RE, RULE_RE, TARGET_RE

log = logging.getLogger(__name__)

T = TypeVar("T")

INSTRUCTIONS = """\
TickTrace 行情数据平台的只读工具：OKX 现货逐笔成交与 1 分钟 K 线、A 股日线与复权、时点正确的股票池和\
指数名单、数据质量、每日对账、运行告警、主机睡眠记录。所有工具都只读。
约定：时间参数是 ISO 8601，不带时区按 UTC；加密货币的"交易日"、日报和对账按 UTC+8 自然日；价格、数量是字符串\
（Decimal 精度）。先用专门的工具（对账、质量、日报、告警、行情），专门工具答不了再用 run_sql，\
用前先看 sql_schema。
"""

READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)

Inst = Annotated[str, Field(pattern=INST_RE, description="交易对，如 BTC-USDT")]
Exchange = Annotated[str, Field(pattern=EXCHANGE_RE, description="交易所，目前只有 okx")]
Code = Annotated[str, Field(pattern=CODE_RE, description="A 股代码，如 sh.600519、sz.000001")]
Start = Annotated[datetime, Field(description="开始时间（含），ISO 8601，不带时区按 UTC")]
End = Annotated[datetime, Field(description="结束时间（不含），ISO 8601，不带时区按 UTC")]


class Audit:
    """每次调用写一行：工具名、参数、耗时、结果码。stderr 日志之外可另写 JSONL 文件。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.Lock()

    def record(self, tool: str, args: dict[str, Any], ms: float, outcome: str) -> None:
        shown = {k: (v[:200] if isinstance(v, str) else v) for k, v in jsonable(args).items()}
        log.info(
            "tool=%s outcome=%s ms=%.1f args=%s", tool, outcome, ms, json.dumps(shown, ensure_ascii=False)
        )
        if self.path is None:
            return
        line = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "tool": tool,
            "args": jsonable(args),
            "ms": round(ms, 1),
            "outcome": outcome,
        }
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")


def build_server(tools: TickTraceTools, audit: Audit | None = None) -> MCPServer:
    audit = audit or Audit()
    server = MCPServer("ticktrace", instructions=INSTRUCTIONS, version="1.0.0")

    def call(name: str, args: dict[str, Any], fn: Callable[[], T]) -> T:
        t0 = time.perf_counter()
        outcome = "ok"
        try:
            return fn()
        except AgentToolError as exc:
            outcome = exc.code
            raise ToolError(str(exc)) from exc
        except Exception as exc:
            outcome = INTERNAL
            log.exception("工具 %s 出错", name)
            raise ToolError(f"[{INTERNAL}] 工具内部错误，详情只写服务日志") from exc
        finally:
            audit.record(name, args, (time.perf_counter() - t0) * 1000, outcome)

    @server.tool(annotations=READ_ONLY)
    def catalog() -> dict[str, Any]:
        """列出有数据的交易对（成交、K 线的起止时间）和 A 股代码（日线起止日期、行数）。

        不知道有什么数据时先调这个。
        """
        return call("catalog", {}, tools.catalog)

    @server.tool(annotations=READ_ONLY)
    def get_candles(
        inst_id: Inst,
        start: Start,
        end: End,
        exchange: Exchange = "okx",
        max_rows: Annotated[int, Field(ge=1, le=1440, description="最多返回多少根 K 线")] = 60,
    ) -> dict[str, Any]:
        """1 分钟 K 线（candles_1m）。区间不超过 31 天。summary 是整个区间的汇总（首开、末收、最高、最低、\
成交量、笔数），不受 max_rows 影响；rows 只给前 max_rows 根。"""
        args = {"inst_id": inst_id, "start": start, "end": end, "exchange": exchange, "max_rows": max_rows}
        return call("get_candles", args, lambda: tools.get_candles(inst_id, start, end, exchange, max_rows))

    @server.tool(annotations=READ_ONLY)
    def get_trades(
        inst_id: Inst,
        start: Start,
        end: End,
        exchange: Exchange = "okx",
        max_rows: Annotated[int, Field(ge=1, le=1000, description="最多返回多少笔")] = 100,
    ) -> dict[str, Any]:
        """逐笔成交（trades 去重后），按 exch_ts 过滤、trade_id 升序，区间不超过 7 天。只返回前 max_rows 笔，\
truncated 表示后面还有；要做全量统计请用 run_sql。"""
        args = {"inst_id": inst_id, "start": start, "end": end, "exchange": exchange, "max_rows": max_rows}
        return call("get_trades", args, lambda: tools.get_trades(inst_id, start, end, exchange, max_rows))

    @server.tool(annotations=READ_ONLY)
    def get_ashare_daily(
        code: Code,
        start: Annotated[date, Field(description="开始日期（含）")],
        end: Annotated[date, Field(description="结束日期（含）")],
        adjust: Annotated[
            Literal["none", "qfq", "hfq"], Field(description="none 不复权，qfq 前复权，hfq 后复权")
        ] = "none",
        max_rows: Annotated[int, Field(ge=1, le=1000, description="最多返回多少行")] = 250,
    ) -> dict[str, Any]:
        """A 股日线。

        复权时开高低收为复权价，另给因子 factor 和不复权收盘价 raw_close；还没算出复权价的日期为 null。
        """
        args = {"code": code, "start": start, "end": end, "adjust": adjust, "max_rows": max_rows}
        return call(
            "get_ashare_daily", args, lambda: tools.get_ashare_daily(code, start, end, adjust, max_rows)
        )

    @server.tool(annotations=READ_ONLY)
    def universe_asof(
        date: Annotated[date, Field(description="交易日 D")],
        known_at: Annotated[
            datetime | None, Field(description="只用这个时刻之前已经知道的主表信息（双时态）；默认用全部信息")
        ] = None,
        codes: Annotated[
            list[Annotated[str, Field(pattern=CODE_RE)]],
            Field(max_length=50, description="要逐个判断是否在市的代码，最多 50 个"),
        ] = [],  # noqa: B006
        max_codes: Annotated[int, Field(ge=0, le=6000, description="最多列出多少个代码")] = 100,
    ) -> dict[str, Any]:
        """时点正确的股票池：D 当天在市的全部 A 股，含后来退市的股票。

        在市指上市日 ≤ D，且没有在 D 当天或之前退市。count 是总数；checked 给出 codes 中每个代码是否在市。
        """
        args = {"date": date, "known_at": known_at, "codes": codes, "max_codes": max_codes}
        return call("universe_asof", args, lambda: tools.universe_asof(date, known_at, codes, max_codes))

    @server.tool(annotations=READ_ONLY)
    def index_members_asof(
        index: Annotated[Literal["hs300", "zz500", "sz50"], Field(description="沪深 300、中证 500、上证 50")],
        date: Annotated[date, Field(description="取名单日期 ≤ D 的最新一版")],
        max_codes: Annotated[int, Field(ge=0, le=500, description="最多列出多少个代码")] = 500,
    ) -> dict[str, Any]:
        """时点正确的指数成分：D 当天有效的那一版名单（version 是名单日期），不会用到 D 之后才公布的调整。"""
        args = {"index": index, "date": date, "max_codes": max_codes}
        return call("index_members_asof", args, lambda: tools.index_members_asof(index, date, max_codes))

    @server.tool(annotations=READ_ONLY)
    def daily_report(
        day: Annotated[date, Field(description="交易日（UTC+8），如 2025-01-01")],
    ) -> dict[str, Any]:
        """读某个交易日的日报（reports/daily/{日期}.json）：对账、当日成交按来源、断档、订单簿校验、延迟、\
连接、数据质量。summary 是对账结论和未通过的质量规则。"""
        return call("daily_report", {"day": day}, lambda: tools.daily_report(day))

    @server.tool(annotations=READ_ONLY)
    def quality_results(
        target: Annotated[str | None, Field(pattern=TARGET_RE, description="被检查的表，如 trades")] = None,
        rule: Annotated[str | None, Field(pattern=RULE_RE, description="规则名")] = None,
        passed: Annotated[bool | None, Field(description="true 只看通过的，false 只看未通过的")] = None,
        start: Annotated[datetime | None, Field(description="运行时间下界，默认 end 前 7 天")] = None,
        end: Annotated[datetime | None, Field(description="运行时间上界，默认现在")] = None,
        max_rows: Annotated[int, Field(ge=1, le=1000, description="最多返回多少行")] = 50,
    ) -> dict[str, Any]:
        """数据质量规则的运行结果（dq_results），最新的在前，区间不超过 31 天。

        failed_rules 汇总返回行中未通过的规则。
        """
        args = {
            "target": target,
            "rule": rule,
            "passed": passed,
            "start": start,
            "end": end,
            "max_rows": max_rows,
        }
        return call(
            "quality_results", args, lambda: tools.quality_results(target, rule, passed, start, end, max_rows)
        )

    @server.tool(annotations=READ_ONLY)
    def reconcile_status(
        start: Annotated[date, Field(description="开始交易日（含，UTC+8）")],
        end: Annotated[date, Field(description="结束交易日（含）")],
        inst_id: Annotated[str | None, Field(pattern=INST_RE, description="交易对，不填为全部")] = None,
        passed: Annotated[bool | None, Field(description="true 只看通过的，false 只看未通过的")] = None,
        max_rows: Annotated[int, Field(ge=1, le=1000, description="最多返回多少行")] = 100,
    ) -> dict[str, Any]:
        """每日对账结果（库内成交与 OKX 官方归档逐笔比对），区间不超过 366 天。completeness 是最终完整率，\
ws_completeness 是仅实时链路的完整率，live_completeness 含自动补档。"""
        args = {"start": start, "end": end, "inst_id": inst_id, "passed": passed, "max_rows": max_rows}
        return call(
            "reconcile_status", args, lambda: tools.reconcile_status(start, end, inst_id, passed, max_rows)
        )

    @server.tool(annotations=READ_ONLY)
    def active_alerts(
        include_rules: Annotated[
            bool, Field(description="同时列出全部告警规则及其阈值（含未触发的）")
        ] = False,
    ) -> dict[str, Any]:
        """Prometheus 当前正在触发（firing）和等待中（pending）的告警：当前值、阈值（从规则表达式解析）、\
需要持续的秒数 for_s、说明。"""
        return call(
            "active_alerts", {"include_rules": include_rules}, lambda: tools.active_alerts(include_rules)
        )

    @server.tool(annotations=READ_ONLY)
    def sql_schema() -> dict[str, Any]:
        """run_sql 可以查询的表及其列名、类型。"""
        return call("sql_schema", {}, tools.sql_schema)

    @server.tool(annotations=READ_ONLY)
    def run_sql(
        sql: Annotated[
            str, Field(min_length=1, max_length=MAX_SQL_CHARS, description="一条 ClickHouse SELECT 查询")
        ],
        max_rows: Annotated[int, Field(ge=1, le=1000, description="最多返回多少行")] = 100,
    ) -> dict[str, Any]:
        """只读 SQL（ClickHouse 方言）。只允许一条 SELECT/WITH 语句，只能查 sql_schema 列出的表，不能带注释、\
SETTINGS、FORMAT；外层强制 LIMIT max_rows，超时 10 秒。去重后的数据请加 FINAL（如 trades FINAL）。"""
        return call("run_sql", {"sql": sql, "max_rows": max_rows}, lambda: tools.run_sql(sql, max_rows))

    @server.tool(annotations=READ_ONLY)
    def host_power_log(
        start: Start,
        end: End,
        include_darkwake: Annotated[
            bool, Field(description="同时列出维护唤醒（DarkWake）事件；默认只给计数")
        ] = False,
        min_minutes: Annotated[
            int, Field(ge=0, le=1440, description="只汇总不短于这么多分钟的睡眠时段")
        ] = 10,
        max_events: Annotated[int, Field(ge=1, le=500, description="最多列出多少条事件")] = 100,
    ) -> dict[str, Any]:
        """主机睡眠与唤醒记录（事先导出的 macOS 电源日志），窗口不超过 7 天。

        asleep_periods 汇总每段睡眠的起止、时长、入睡原因（如 Clamshell Sleep 为合盖）
        和唤醒原因（lid 为开盖）。主机睡眠时采集进程暂停，排查采集中断时用。
        """
        args = {
            "start": start,
            "end": end,
            "include_darkwake": include_darkwake,
            "min_minutes": min_minutes,
            "max_events": max_events,
        }
        return call(
            "host_power_log",
            args,
            lambda: tools.host_power_log(start, end, include_darkwake, min_minutes, max_events),
        )

    return server
