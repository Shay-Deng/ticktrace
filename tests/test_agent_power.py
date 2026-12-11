"""host_power_log 工具（design §15.2）：解析、清洗、睡眠时段汇总、参数和错误、经 MCP 调用。"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer

from ticktrace.agent.errors import AgentToolError
from ticktrace.agent.power import asleep_periods, host_power_log, parse_line, sanitize
from ticktrace.agent.server import Audit, build_server
from ticktrace.agent.sql_exec import SqlRunner
from ticktrace.agent.tools import TickTraceTools

from .test_agent_tools import FakeSqlDB, api_client, err, ok, prom_ok
from .test_api import FakeDB

# 原始日志的样子（进程名、编号是虚构的，用来确认不会被带出去）
RAW = (Path(__file__).parent / "fixtures" / "pmset_raw_sample.log").read_text(encoding="utf-8")

T0 = datetime(2026, 12, 10, 12, tzinfo=UTC)
T1 = datetime(2026, 12, 11, 18, tzinfo=UTC)


@pytest.fixture
def log(tmp_path: Path) -> Path:
    p = tmp_path / "pmset.log"
    p.write_text(RAW, encoding="utf-8")
    return p


def run(path: Path | None, **kw: Any) -> dict[str, Any]:
    start, end = kw.pop("start", T0), kw.pop("end", T1)
    opts: dict[str, Any] = {"include_darkwake": False, "min_minutes": 10, "max_events": 100, **kw}
    return host_power_log(path, start, end, **opts)


def test_parse_line_keeps_only_sleep_wake() -> None:
    lines = RAW.splitlines()
    events = [parse_line(x) for x in lines]
    kinds = [e.kind if e else None for e in events]
    assert kinds == [
        None,
        "sleep",
        None,
        "darkwake",
        "sleep",
        "wake",
        "sleep",
        "sleep",
        "darkwake",
        "sleep",
        "wake",
        None,
    ]
    first = events[1]
    assert first is not None
    assert first.ts == datetime(2026, 12, 11, 0, 38, 4, tzinfo=UTC)
    assert (first.reason, first.power) == ("Clamshell Sleep", "battery")
    assert events[3] is not None
    assert events[3].reason == "network"
    assert events[5] is not None
    assert events[5].reason == "from_darkwake,notification"
    assert events[8] is not None
    assert events[8].reason == "maintenance"
    # 白名单之外的入睡原因一律记 other，不把原文带出去
    assert events[9] is not None
    assert events[9].reason == "other"
    assert events[10] is not None
    assert events[10].reason == "lid,user_activity"


def test_sanitize_round_trip_and_strips_details() -> None:
    out = list(sanitize(RAW.splitlines()))
    assert len(out) == 9
    text = "\n".join(out)
    for leaked in ("PID", "SomeApp", "mDNSResponder", "centauri", "smc.", "host-42", "Charge", "com.example"):
        assert leaked not in text
    # 清洗后的文本能被同一个解析器读回，结果相同
    again = [parse_line(x) for x in out]
    orig = [e for e in (parse_line(x) for x in RAW.splitlines()) if e is not None]
    assert again == orig
    since = list(sanitize(RAW.splitlines(), since=datetime(2026, 12, 11, 8, tzinfo=UTC)))
    assert len(since) == 3


def test_asleep_period_merges_brief_full_wake(log: Path) -> None:
    out = run(log)
    periods = out["asleep_periods"]
    assert periods == [
        {
            "start": "2026-12-11T00:38:04Z",
            "end": "2026-12-11T15:21:56Z",
            "hours": 14.73,
            "sleep_reason": "Clamshell Sleep",
            "wake_reason": "lid,user_activity",
            "maintenance_darkwakes": 2,
            "brief_full_wakes_merged": 1,
        }
    ]
    assert out["counts"] == {"sleep": 5, "wake": 2, "darkwake": 2}
    # 默认不列维护唤醒和维护性入睡
    kinds = [(e["kind"], e["reason"]) for e in out["events"]]
    assert ("darkwake", "network") not in kinds
    assert ("sleep", "Maintenance Sleep") not in kinds
    full = run(log, include_darkwake=True)
    assert len(full["events"]) == 9


def test_long_wake_splits_periods_and_open_period() -> None:
    lines = [
        "2026-12-10 10:00:00 +0000 Sleep               \tEntering Sleep state due to 'Idle Sleep' Using AC",
        "2026-12-10 11:00:00 +0000 Wake                \tWake from Deep Idle due to lid Using AC",
        "2026-12-10 11:30:00 +0000 Sleep               \tEntering Sleep state due to 'Clamshell Sleep'",
    ]
    events = [e for e in map(parse_line, lines) if e is not None]
    periods = asleep_periods(events)
    assert [(p.as_dict()["hours"], p.as_dict()["end"]) for p in periods] == [
        (1.0, "2026-12-10T11:00:00Z"),
        (None, None),
    ]


def test_window_filter_min_minutes_and_caps(log: Path) -> None:
    # 窗口从睡眠中间开始：事件只算窗口内的，睡眠时段仍按真实起点给出（不会被窗口截成维护性入睡）
    out = run(log, start=datetime(2026, 12, 11, 12, tzinfo=UTC))
    assert out["counts"] == {"sleep": 0, "wake": 1, "darkwake": 0}
    [p] = out["asleep_periods"]
    assert (p["start"], p["end"], p["sleep_reason"]) == (
        "2026-12-11T00:38:04Z",
        "2026-12-11T15:21:56Z",
        "Clamshell Sleep",
    )
    # 窗口在开盖之后：没有重叠的睡眠时段
    after = datetime(2026, 12, 11, 15, 30, tzinfo=UTC)
    out = run(log, start=after, end=after + timedelta(minutes=30))
    assert out["asleep_periods"] == []
    # 窗口在睡眠中途结束：end 为 null
    out = run(log, end=datetime(2026, 12, 11, 3, tzinfo=UTC))
    assert out["asleep_periods"][-1]["end"] is None
    out = run(log, min_minutes=1000)
    assert out["asleep_periods"] == []
    assert out["short_periods_omitted"] == 1
    out = run(log, max_events=2)
    assert len(out["events"]) == 2
    assert out["events_truncated"] is True
    empty = run(log, start=datetime(2026, 12, 1, tzinfo=UTC), end=datetime(2026, 12, 2, tzinfo=UTC))
    assert "没有任何睡眠、唤醒记录" in str(empty["note"])


def test_reads_only_tail_of_large_file(log: Path) -> None:
    out = run(log, max_bytes=400)
    assert "只读了末尾部分" in str(out["file_truncated"])
    # 只剩最后几行：开盖唤醒还在，开头的合盖入睡已读不到
    assert out["counts"]["sleep"] < 5


@pytest.mark.parametrize(
    ("path", "kw", "code"),
    [
        (None, {}, "service_unavailable"),
        (Path("/nonexistent/pmset.log"), {}, "not_found"),
        ("log", {"end": T0}, "invalid_argument"),
        ("log", {"start": datetime(2026, 12, 1, tzinfo=UTC)}, "invalid_argument"),
    ],
)
def test_errors(log: Path, path: object, kw: dict[str, object], code: str) -> None:
    with pytest.raises(AgentToolError) as ei:
        run(log if path == "log" else path, **kw)  # type: ignore[arg-type]
    assert ei.value.code == code
    # 错误信息不带服务器路径
    assert "/nonexistent" not in str(ei.value)


def server(tmp_path: Path, power: Path | None) -> MCPServer:
    tools = TickTraceTools(
        api_client(FakeDB()),
        prom=prom_ok(),
        reports_dir=tmp_path,
        sql=SqlRunner(FakeSqlDB(), database="ticktrace", timeout=10),
        power_log=power,
    )
    return build_server(tools, Audit(tmp_path / "audit.jsonl"))


async def test_host_power_log_via_mcp(tmp_path: Path, log: Path) -> None:
    async with Client(server(tmp_path, log)) as c:
        listed = {t.name: t for t in (await c.list_tools()).tools}
        tool = listed["host_power_log"]
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        props = tool.input_schema["properties"]
        assert props["max_events"]["maximum"] == 500
        assert props["min_minutes"]["maximum"] == 1440
        out = ok(
            await c.call_tool(
                "host_power_log", {"start": "2026-12-10T12:00:00Z", "end": "2026-12-11T18:00:00Z"}
            )
        )
        assert out["asleep_periods"][0]["hours"] == 14.73
        bad = await c.call_tool(
            "host_power_log",
            {"start": "2026-12-10T12:00:00Z", "end": "2026-12-11T18:00:00Z", "max_events": 0},
        )
        assert bad.is_error
        too_long = await c.call_tool(
            "host_power_log", {"start": "2026-12-01T00:00:00Z", "end": "2026-12-11T00:00:00Z"}
        )
        assert err(too_long).startswith("[invalid_argument]")
    # 输出里只有白名单字段
    text = repr(out)
    assert not re.search(r"PID|SomeApp|mDNSResponder|/Users/|tmp", text)


async def test_host_power_log_not_configured(tmp_path: Path) -> None:
    async with Client(server(tmp_path, None)) as c:
        args = {"start": "2026-12-10T12:00:00Z", "end": "2026-12-11T00:00:00Z"}
        r = await c.call_tool("host_power_log", args)
    assert err(r).startswith("[service_unavailable]")
