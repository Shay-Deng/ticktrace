"""值班 Agent 的事件时间线（design §15.8）：睡眠、断线、延迟尖峰的合并和关联，root_event 改写时段。"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ticktrace.agent.server import Audit, build_server
from ticktrace.agent.sql_exec import SqlRunner
from ticktrace.agent.sql_guard import check_sql
from ticktrace.agent.tools import TickTraceTools
from ticktrace.oncall.facts import Finding, review_submission
from ticktrace.oncall.model import ScriptedModel, tool_call
from ticktrace.oncall.pricing import price_of
from ticktrace.oncall.prompt import Trigger
from ticktrace.oncall.report import Evidence
from ticktrace.oncall.runner import run_oncall
from ticktrace.oncall.timeline import (
    MAX_EVENTS,
    build_timeline,
    disconnect_minutes_sql,
    latency_minutes_sql,
    render,
    root_window,
)

from .test_agent_tools import FakeSqlDB, api_client, prom_ok
from .test_api import FakeDB

END = datetime(2026, 12, 11, 16, tzinfo=UTC)
LAT_SQL = latency_minutes_sql("2026-12-10 16:00:00", "2026-12-11 16:00:00")
DISC_SQL = disconnect_minutes_sql("2026-12-10 16:00:00", "2026-12-11 16:00:00")


def ev(eid: str, tool: str, payload: Any, sql: str = "") -> Evidence:
    args = {"sql": sql} if sql else {}
    return Evidence(eid, tool, args, "rule", True, "ok", json.dumps(payload, ensure_ascii=False), 1.0)


def power(*periods: tuple[str, str | None]) -> Evidence:
    rows = [{"start": s, "end": e, "sleep_reason": "Clamshell Sleep"} for s, e in periods]
    return ev("E7", "host_power_log", {"asleep_periods": rows})


def latency(*rows: tuple[str, str, int, float]) -> Evidence:
    cols = ["inst_id", "minute", "trades", "p99_ms", "trades_vs_median"]
    return ev("E9", "run_sql", {"columns": cols, "rows": [[i, m, 1, p, r] for i, m, p, r in rows]}, LAT_SQL)


def disconnects(*rows: tuple[str, int, int, list[str], str, str]) -> Evidence:
    cols = ["minute", "disconnects", "recovered", "reasons", "first_ts", "last_ts"]
    return ev("E8", "run_sql", {"columns": cols, "rows": [list(r) for r in rows]}, DISC_SQL)


# 真实的一夜：四段短睡眠（中间醒来不到 10 分钟），13 分钟后又睡了一段长的
NIGHT = power(
    ("2026-12-11T00:03:01Z", "2026-12-11T00:03:18Z"),
    ("2026-12-11T00:11:51Z", "2026-12-11T00:13:15Z"),
    ("2026-12-11T00:15:54Z", "2026-12-11T00:18:09Z"),
    ("2026-12-11T00:19:18Z", "2026-12-11T00:22:09Z"),
    ("2026-12-11T00:35:55Z", None),
)


def test_queries_pass_sql_guard() -> None:
    for sql in (LAT_SQL, DISC_SQL):
        check_sql(sql, database="ticktrace")


def test_sleeps_join_when_awake_less_than_ten_minutes() -> None:
    events = build_timeline([NIGHT], window_end=END)
    assert [(e.id, e.start.isoformat(), e.end.isoformat()) for e in events] == [
        ("S1", "2026-12-11T00:03:01+00:00", "2026-12-11T00:22:09+00:00"),
        ("S2", "2026-12-11T00:35:55+00:00", "2026-12-11T16:00:00+00:00"),
    ]
    assert "4 段睡眠，中间 3 次醒来不到 10 分钟" in events[0].detail
    assert "共 19 分钟" in events[0].detail
    # 窗口结束时还在睡：结束时间取窗口结束
    assert "窗口结束时仍在睡" in events[1].detail


def test_latency_and_disconnects_related_by_time_only() -> None:
    lat = latency(
        # 断线时的尖峰，附近没有睡眠
        ("BTC-USDT", "2026-12-10T21:00:00Z", 2500, 1.1),
        # 睡眠前 6 分钟的孤立尖峰：不能算到睡眠头上
        ("BTC-USDT", "2026-12-10T23:57:00Z", 1094, 7.0),
        ("ETH-USDT", "2026-12-10T23:57:00Z", 1090, 3.9),
        # 睡眠中和唤醒后，相隔不超过 2 分钟的并成一段
        ("ETH-USDT", "2026-12-11T00:11:00Z", 79099, 0.8),
        ("ETH-USDT", "2026-12-11T00:12:00Z", 74351, 0.5),
        ("BTC-USDT", "2026-12-11T00:13:00Z", 13774, 4.4),
    )
    disc = disconnects(
        ("2026-12-10T21:00:00Z", 1, 0, ["gaierror"], "2026-12-10T21:00:10Z", "2026-12-10T21:00:10Z"),
        # 恢复记录落在下一分钟，补进上一次断线
        ("2026-12-10T21:01:00Z", 0, 1, [], "2026-12-10T21:01:02Z", "2026-12-10T21:01:02Z"),
        ("2026-12-11T00:18:00Z", 2, 1, ["pong_timeout"], "2026-12-11T00:18:34Z", "2026-12-11T00:18:46Z"),
    )
    events = {e.id: e for e in build_timeline([NIGHT, lat, disc], window_end=END)}
    assert set(events) == {"S1", "S2", "L1", "L2", "L3", "D1", "D2"}
    assert events["L1"].relation == "与断线 D1 同时"
    assert events["D1"].relation == "附近没有睡眠"
    assert "断开 1 次，原因 gaierror，恢复 1 次" in events["D1"].detail
    assert events["L2"].relation == "附近没有睡眠和断线"
    assert "当分钟成交笔数最高是窗口内每分钟中位数的 7 倍" in events["L2"].detail
    assert events["L3"].related == ["S1"]
    assert "3 个分钟，最高 79,099 ms" in events["L3"].detail
    assert events["D2"].related == ["S1"]
    assert "断开 2 次，原因 pong_timeout，恢复 1 次" in events["D2"].detail
    line = events["L3"].line()
    assert line.startswith("L3 采集延迟 P99 超过 1,000 ms 2026-12-11T00:11:00Z → 2026-12-11T00:14:00Z")
    assert line.endswith("〔E9〕：落在 S1 期间或唤醒后 10 分钟内开始")


def test_render_caps_isolated_spikes() -> None:
    # 每隔 10 分钟一个孤立尖峰，都在睡眠之前
    rows = [
        ("BTC-USDT", f"2026-12-10T{17 + k // 6:02d}:{(k % 6) * 10:02d}:00Z", 1500, 2.0)
        for k in range(MAX_EVENTS + 5)
    ]
    lines = render(build_timeline([NIGHT, latency(*rows)], window_end=END))
    assert len(lines) == MAX_EVENTS + 1
    # 睡眠事件一定保留
    assert any(x.startswith("S1 ") for x in lines)
    assert lines[-1].startswith("另有 7 个延迟尖峰附近没有睡眠和断线")
    assert render(build_timeline([NIGHT], window_end=END))[0].startswith("S1 主机睡眠")


def test_root_window_and_review() -> None:
    events = build_timeline([NIGHT], window_end=END)
    report = {"status": "incident", "category": "host_sleep", "root_event": "S1"}
    out, bad = root_window(report, events)
    assert bad is None
    assert out["window"] == {"start": "2026-12-11T00:03:01Z", "end": "2026-12-11T00:22:09Z"}
    assert "window" not in report
    assert root_window({"status": "incident"}, events) == ({"status": "incident"}, None)
    _, bad = root_window({"root_event": "S9"}, events)
    assert bad is not None
    assert "S9 不在事件时间线里（现有 S1、S2）" in bad

    findings: list[Finding] = []
    # 填了 root_event 就不再要求手写 window
    assert review_submission(report, findings, events=events) == []
    # 编号不存在是硬性意见，每次复核都提
    for n in (0, 1):
        msgs = review_submission({**report, "root_event": "S9"}, findings, round_=n, events=events)
        assert len(msgs) == 2
        assert "S9" in msgs[0]
        assert "必须填 window" in msgs[1]
    # 根因是时间线类、却没填 root_event：只在第一次提醒
    plain = {"status": "incident", "category": "network_disconnect", "window": {"start": "a", "end": "b"}}
    msg = review_submission(plain, findings, events=events)
    assert len(msg) == 1
    assert "S1、S2" in msg[0]
    assert "root_event" in msg[0]
    assert review_submission(plain, findings, round_=1, events=events) == []
    assert review_submission({**plain, "category": "missing_day"}, findings, events=events) == []
    assert review_submission(plain, findings, events=[]) == []


SLEEP = "Sleep               \tEntering Sleep state due to 'Clamshell Sleep': Using Batt (Charge:90%)"
WAKE = "Wake                \tWake from Deep Idle [CDNVA] : due to lid UserActivity Assertion Using Batt"
PMSET = (
    f"2026-12-10 19:03:01 -0500 {SLEEP} 17 secs\n"
    f"2026-12-10 19:03:18 -0500 {WAKE}\n"
    f"2026-12-10 19:11:51 -0500 {SLEEP} 84 secs\n"
    f"2026-12-10 19:13:15 -0500 {WAKE}\n"
)


async def test_run_uses_timeline_and_root_event_sets_window(tmp_path: Path) -> None:
    log = tmp_path / "pmset.log"
    log.write_text(PMSET, encoding="utf-8")
    tools = TickTraceTools(
        api_client(FakeDB()),
        prom=prom_ok(),
        reports_dir=tmp_path / "reports",
        sql=SqlRunner(FakeSqlDB((["n"], [])), database="ticktrace", timeout=10),
        power_log=log,
    )
    server = build_server(tools, Audit(tmp_path / "audit.jsonl"))
    report = {
        "status": "incident",
        "category": "host_sleep",
        "severity": "warning",
        "summary": "睡眠唤醒后积压。",
        "window": {"start": "2026-12-10T23:00:00Z", "end": "2026-12-11T00:30:00Z"},
        "findings": [{"statement": "见 E7", "evidence": ["E7"]}],
    }
    script = [
        {"tool_calls": [tool_call("submit_report", {**report, "root_event": "S7"}, "a")]},
        {"tool_calls": [tool_call("submit_report", {**report, "root_event": "S1"}, "b")]},
    ]
    model = ScriptedModel(script)
    trigger = Trigger(day=None, alert=True, now=END)
    doc, trace = await run_oncall(server, model, trigger, price=price_of("qwen3.7-flash"))
    task = model.calls[0]["messages"][1]["content"]
    assert "## 事件时间线" in task
    assert "S1 主机睡眠 2026-12-11T00:03:01Z → 2026-12-11T00:13:15Z（2 段睡眠" in task
    # 编号不存在先被打回，第二次按 S1 的起止改写时段，模型手写的时段不用
    assert "S7 不在事件时间线里" in model.calls[1]["messages"][-1]["content"]
    r = doc["report"]
    assert r["root_event"] == "S1"
    assert r["window"] == {"start": "2026-12-11T00:03:01Z", "end": "2026-12-11T00:13:15Z"}
    assert trace[1]["type"] == "timeline"
    assert trace[1]["events"][0]["id"] == "S1"
