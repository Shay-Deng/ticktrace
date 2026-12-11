"""各工具的实现（design §14.1）：参数已由 MCP 层按类型和范围校验，这里只做取数和整理。

行情、对账、质量、股票池走查询服务（TickTraceClient），日报读仓库文件，告警读 Prometheus，
run_sql 走只读连接，host_power_log 读事先导出的电源日志文件。失败一律抛 AgentToolError。
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from itertools import islice
from pathlib import Path
from typing import Any, TypeVar

from ticktrace.agent.errors import NOT_FOUND, SERVICE_UNAVAILABLE, AgentToolError, from_client
from ticktrace.agent.jsonsafe import fit, jsonable
from ticktrace.agent.power import host_power_log
from ticktrace.agent.prom import Prometheus, summarize
from ticktrace.agent.sql_exec import SqlRunner
from ticktrace.client import ApiError as ClientError
from ticktrace.client import TickTraceClient

T = TypeVar("T")
Row = dict[str, Any]


def _take[T](it: Iterator[T], n: int) -> tuple[list[T], bool]:
    """取前 n 个，并判断后面是否还有（多取一个）。"""
    items = list(islice(it, n + 1))
    return items[:n], len(items) > n


class TickTraceTools:
    def __init__(
        self,
        api: TickTraceClient,
        *,
        prom: Prometheus,
        reports_dir: Path,
        sql: SqlRunner | None = None,
        power_log: Path | None = None,
        max_output_bytes: int = 64 * 1024,
    ) -> None:
        self.api = api
        self.power_log = power_log
        self.prom = prom
        self.reports_dir = reports_dir
        self.sql = sql
        self.max_output_bytes = max_output_bytes

    def _api(self, fn: Any, *args: Any, **kwargs: Any) -> Any:
        """调用查询服务；迭代器在这里取完，错误统一换成工具错误。"""
        try:
            return fn(*args, **kwargs)
        except ClientError as exc:
            raise from_client(exc) from exc

    def _fit(self, payload: dict[str, Any], key: str) -> dict[str, Any]:
        return fit(payload, key, self.max_output_bytes)

    def catalog(self) -> dict[str, Any]:
        return dict(self._api(self.api.catalog))

    def get_candles(
        self, inst_id: str, start: datetime, end: datetime, exchange: str, max_rows: int
    ) -> dict[str, Any]:
        rows: list[Row] = self._api(lambda: list(self.api.candles(inst_id, start, end, exchange=exchange)))
        summary: dict[str, Any] = {"bars": len(rows)}
        if rows:
            summary.update(
                {
                    "first_ts": rows[0]["ts"],
                    "last_ts": rows[-1]["ts"],
                    "open": rows[0]["open"],
                    "close": rows[-1]["close"],
                    "high": format(max(Decimal(r["high"]) for r in rows), "f"),
                    "low": format(min(Decimal(r["low"]) for r in rows), "f"),
                    "volume": format(sum((Decimal(r["volume"]) for r in rows), Decimal(0)), "f"),
                    "trades": sum(int(r["trades"]) for r in rows),
                }
            )
        payload = {
            "query": {
                "inst_id": inst_id,
                "exchange": exchange,
                "start": jsonable(start),
                "end": jsonable(end),
            },
            "summary": summary,
            "rows": rows[:max_rows],
            "row_count": min(len(rows), max_rows),
            "truncated": len(rows) > max_rows,
        }
        return self._fit(payload, "rows")

    def get_trades(
        self, inst_id: str, start: datetime, end: datetime, exchange: str, max_rows: int
    ) -> dict[str, Any]:
        it = self.api.trades(inst_id, start, end, exchange=exchange, page_size=min(max_rows + 1, 5000))
        rows, more = self._api(_take, it, max_rows)
        payload = {
            "query": {
                "inst_id": inst_id,
                "exchange": exchange,
                "start": jsonable(start),
                "end": jsonable(end),
            },
            "rows": rows,
            "row_count": len(rows),
            "truncated": more,
        }
        if more:
            payload["note"] = "只返回按 trade_id 升序的前 max_rows 笔；做汇总请用 run_sql"
        return self._fit(payload, "rows")

    def get_ashare_daily(
        self, code: str, start: date, end: date, adjust: str, max_rows: int
    ) -> dict[str, Any]:
        it = self.api.ashare_daily(code, start, end, adjust=adjust, page_size=min(max_rows + 1, 5000))  # type: ignore[arg-type]
        rows, more = self._api(_take, it, max_rows)
        payload = {
            "query": {"code": code, "start": start.isoformat(), "end": end.isoformat(), "adjust": adjust},
            "rows": rows,
            "row_count": len(rows),
            "truncated": more,
        }
        return self._fit(payload, "rows")

    def universe_asof(
        self, as_of: date, known_at: datetime | None, codes: list[str], max_codes: int
    ) -> dict[str, Any]:
        body = self._api(self.api.universe, as_of, known_at=known_at)
        listed = set(body["codes"])
        payload: dict[str, Any] = {
            "date": body["date"],
            "known_at": body["known_at"],
            "count": body["count"],
            "codes": body["codes"][:max_codes],
            "truncated": body["count"] > max_codes,
        }
        if codes:
            payload["checked"] = {c: c in listed for c in codes}
        return self._fit(payload, "codes")

    def index_members_asof(self, index: str, as_of: date, max_codes: int) -> dict[str, Any]:
        body = self._api(self.api.index_members, index, as_of)
        payload = {**body, "codes": body["codes"][:max_codes], "truncated": body["count"] > max_codes}
        if body["version"] is None:
            payload["note"] = f"{as_of.isoformat()} 之前没有 {index} 的任何一版名单"
        return self._fit(payload, "codes")

    def daily_report(self, day: date) -> dict[str, Any]:
        path = self.reports_dir / f"{day.isoformat()}.json"
        if not path.is_file():
            have = sorted(p.stem for p in self.reports_dir.glob("*.json"))[-10:]
            listed = "、".join(have) if have else "无"
            raise AgentToolError(
                NOT_FOUND, f"没有 {day.isoformat()} 的日报。已有日报（最近 10 个）：{listed}"
            )
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise AgentToolError(SERVICE_UNAVAILABLE, f"{day.isoformat()} 的日报文件读不出来") from exc
        quality = doc.get("quality", [])
        summary = {
            "day": doc.get("day"),
            "generated_at": doc.get("generated_at"),
            "commit": str(doc.get("commit", ""))[:10],
            "reconcile": [
                {
                    "inst_id": r.get("inst_id"),
                    "passed": bool(r.get("passed")),
                    "completeness": r.get("completeness"),
                    "ws_completeness": r.get("ws_completeness"),
                    "missing": r.get("missing"),
                }
                for r in doc.get("reconcile", [])
            ],
            "quality_rules": len(quality),
            "quality_failed": [
                {k: q.get(k) for k in ("target", "rule", "severity", "failed")}
                for q in quality
                if not q.get("passed")
            ],
        }
        return {"summary": summary, "report": doc}

    def quality_results(
        self,
        target: str | None,
        rule: str | None,
        passed: bool | None,
        start: datetime | None,
        end: datetime | None,
        max_rows: int,
    ) -> dict[str, Any]:
        it = self.api.quality_results(
            target=target, rule=rule, passed=passed, start=start, end=end, page_size=min(max_rows + 1, 1000)
        )
        rows, more = self._api(_take, it, max_rows)
        failed = sorted({f"{r['target']}.{r['rule']}" for r in rows if not r["passed"]})
        payload = {
            "query": {
                "target": target,
                "rule": rule,
                "passed": passed,
                "start": jsonable(start),
                "end": jsonable(end),
            },
            "row_count": len(rows),
            "failed_rows": sum(1 for r in rows if not r["passed"]),
            "failed_rules": failed,
            "rows": rows,
            "truncated": more,
        }
        return self._fit(payload, "rows")

    def reconcile_status(
        self, start: date, end: date, inst_id: str | None, passed: bool | None, max_rows: int
    ) -> dict[str, Any]:
        it = self.api.reconcile_daily(
            start, end, inst_id=inst_id, passed=passed, page_size=min(max_rows + 1, 1000)
        )
        rows, more = self._api(_take, it, max_rows)
        for r in rows:
            # missing_ranges 是 JSON 文本，展开成对象便于阅读
            if isinstance(r.get("missing_ranges"), str):
                with contextlib.suppress(ValueError):
                    r["missing_ranges"] = json.loads(r["missing_ranges"] or "{}")
        payload = {
            "query": {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "inst_id": inst_id,
                "passed": passed,
            },
            "row_count": len(rows),
            "passed": sum(1 for r in rows if r["passed"]),
            "failed": sum(1 for r in rows if not r["passed"]),
            "rows": rows,
            "truncated": more,
        }
        return self._fit(payload, "rows")

    def active_alerts(self, include_rules: bool) -> dict[str, Any]:
        return self._fit(summarize(self.prom.alert_rules(), include_rules), "alerts")

    def _sql(self) -> SqlRunner:
        if self.sql is None:
            raise AgentToolError(SERVICE_UNAVAILABLE, "本服务启动时关闭了 run_sql")
        return self.sql

    def sql_schema(self) -> dict[str, Any]:
        return self._sql().schema()

    def run_sql(self, sql: str, max_rows: int) -> dict[str, Any]:
        return self._fit(self._sql().run(sql, max_rows), "rows")

    def host_power_log(
        self, start: datetime, end: datetime, include_darkwake: bool, min_minutes: int, max_events: int
    ) -> dict[str, Any]:
        out = host_power_log(
            self.power_log,
            start,
            end,
            include_darkwake=include_darkwake,
            min_minutes=min_minutes,
            max_events=max_events,
        )
        return self._fit(out, "events")
