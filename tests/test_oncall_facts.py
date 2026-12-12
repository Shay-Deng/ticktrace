"""规则先判的结构化事实（design §15.2）：健康检查查询、规则发现、精简表结构。不联网、不连数据库。"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from ticktrace.agent.sql_guard import check_sql
from ticktrace.oncall.facts import (
    Finding,
    _silent_ranges,
    health_calls,
    review_submission,
    rule_findings,
    schema_brief,
)
from ticktrace.oncall.report import Evidence

T = datetime(2026, 12, 11, 16, tzinfo=UTC)


def ev(tool: str, payload: Any, *, args: dict[str, Any] | None = None, eid: str = "E1") -> Evidence:
    return Evidence(eid, tool, args or {}, "rule", True, "ok", json.dumps(payload, ensure_ascii=False), 1.0)


def sql_ev(sql: str, columns: list[str], rows: list[list[Any]]) -> Evidence:
    return ev("run_sql", {"columns": columns, "rows": rows}, args={"sql": sql})


def test_health_calls_pass_sql_guard() -> None:
    for alert in (True, False):
        calls = health_calls(datetime(2026, 12, 10, 16, tzinfo=UTC), T, alert=alert)
        names = ["run_sql", "run_sql", "run_sql", "host_power_log", "run_sql", "run_sql"]
        assert [n for n, _ in calls] == names
        # 短睡眠也要取：几分钟的睡眠就能让唤醒后的延迟升到几十秒
        assert dict(calls)["host_power_log"]["min_minutes"] == 0
        for name, args in calls:
            if name == "run_sql":
                check_sql(args["sql"], database="ticktrace")
                assert "T" not in args["sql"].split("'")[1]


def test_findings_gaps_alerts_power_and_missing_day() -> None:
    evidence = [
        Evidence("E1", "daily_report", {}, "rule", False, "tool_error", "[not_found] 没有日报", 1.0),
        ev("reconcile_status", {"rows": [{"trade_date": "2026-12-08", "inst_id": "X", "passed": True}]}),
        ev(
            "active_alerts",
            {"alerts": [{"alert": "A", "state": "firing", "severity": "warning", "value": 3}]},
        ),
        ev("active_alerts", {"alerts": [{"alert": "B", "state": "pending", "severity": "critical"}]}),
        sql_ev(
            "SELECT inst_id, status FROM gaps FINAL",
            ["inst_id", "status", "fill_method", "gaps", "missing_ids", "filled_rows"],
            [["X", "partial", "rest", 1, 300, 200]],
        ),
        sql_ev("SELECT count() FROM trades WHERE 1", ["inst_id", "source", "trades"], []),
        ev(
            "host_power_log",
            {
                "asleep_periods": [
                    {"start": "s", "end": None, "hours": None, "sleep_reason": "Clamshell Sleep"}
                ]
            },
        ),
    ]
    out = rule_findings(evidence, day="2026-12-09", window_end=T, alert=False)
    text = "\n".join(f.text for f in out)
    # 睡眠交给事件时间线整理，不在规则发现里重复
    assert [f.material for f in out] == [True, True, True, True, True]
    assert "没有交易日 2026-12-09 的日报" in text
    assert "交易日 2026-12-09 没有对账记录" in text
    assert "告警 A 正在触发" in text
    assert "告警 B" not in text
    assert "status=partial，fill_method=rest，缺 300 个编号，已补 200 笔" in text
    assert "交易日 2026-12-09 在 trades 里没有任何成交" in text
    assert "睡" not in text


def test_findings_quality_rate_is_per_run_and_scoped() -> None:
    rows = [
        {
            "rule": "r",
            "severity": "warn",
            "scope": "2026-12-08",
            "checked_rows": 1000,
            "failed_rows": 30,
            "passed": False,
            "started_at": "a",
        },
        {
            "rule": "r",
            "severity": "warn",
            "scope": "2026-12-08",
            "checked_rows": 1000,
            "failed_rows": 2,
            "passed": False,
            "started_at": "b",
        },
        {
            "rule": "r",
            "severity": "warn",
            "scope": "2026-12-07",
            "checked_rows": 10,
            "failed_rows": 9,
            "passed": False,
            "started_at": "c",
        },
        {
            "rule": "e",
            "severity": "error",
            "scope": "2026-12-07",
            "checked_rows": 10,
            "failed_rows": 1,
            "passed": False,
            "started_at": "d",
        },
    ]
    q = ev("quality_results", {"rows": rows})
    day = [f.text for f in rule_findings([q], day="2026-12-08", window_end=T, alert=False)]
    # 失败率最高的一次不是最近一次时两次都列出：同一范围失败率差别很大，通常是规则或阈值改过
    assert day == [
        "质量规则 r（warn 级，范围 2026-12-08）未通过 2 次；失败率最高的一次 30/1000 = 3.0000%（a）"
        "；最近一次 2/1000 = 0.2000%（b）（E1）。"
    ]
    alert = rule_findings([q], day=None, window_end=T, alert=True)
    assert len(alert) == 1
    assert alert[0].text.startswith("质量规则 e（error 级")
    assert alert[0].material
    # warn 级、失败率低于千分之一：列出来，但不算需要复核的异常
    low = dict(rows[1], failed_rows=1, checked_rows=10_000)
    [f] = rule_findings([ev("quality_results", {"rows": [low]})], day="2026-12-08", window_end=T, alert=False)
    assert not f.material


def test_silent_ranges_after_first_ws_hour() -> None:
    h = [datetime(2026, 12, 11, x, tzinfo=UTC) for x in (5, 6, 9, 10)]
    assert _silent_ranges(h, datetime(2026, 12, 11, 12, 30, tzinfo=UTC)) == [
        (datetime(2026, 12, 11, 7, tzinfo=UTC), datetime(2026, 12, 11, 9, tzinfo=UTC)),
        (datetime(2026, 12, 11, 11, tzinfo=UTC), datetime(2026, 12, 11, 12, tzinfo=UTC)),
    ]
    assert _silent_ranges([], T) == []
    sql = "SELECT inst_id, toStartOfHour(exch_ts) AS hour, count() AS ws_trades FROM trades"
    e = sql_ev(
        sql,
        ["inst_id", "hour", "ws_trades"],
        [["X", "2026-12-11T05:00:00Z", 3], ["X", "2026-12-11T08:00:00Z", 1]],
    )
    out = rule_findings([e], day=None, window_end=datetime(2026, 12, 11, 9, 10, tzinfo=UTC), alert=True)
    assert [f.text for f in out] == [
        "X 在 2026-12-11T06:00:00Z 到 2026-12-11T08:00:00Z 之间没有实时（ws）成交（2 小时）（E1）。"
    ]


def test_schema_brief() -> None:
    payload = {
        "tables": {
            "gaps": [["inst_id", "LowCardinality(String)"], ["detected_at", "DateTime64(3, 'UTC')"]],
            "collector_events": [["ts", "DateTime64(6, 'UTC')"]],
            "ashare_daily": [["code", "String"]],
        },
        "final": ["gaps"],
    }
    brief = schema_brief(ev("sql_schema", payload))
    assert brief.splitlines() == [
        "- gaps（可加 FINAL）：inst_id LowCardinality, detected_at DateTime64",
        "- collector_events（不能加 FINAL）：ts DateTime64",
    ]
    assert schema_brief(None) == ""


def test_review_submission() -> None:
    gap = Finding("X 有 1 个未补齐的断档（E5）。")
    sleep = Finding("主机睡眠 …（E7）。", material=False)
    window = {"start": "2026-12-11T00:00:00Z", "end": "2026-12-11T01:00:00Z"}
    ok = {"status": "incident", "category": "gap_fill_incomplete", "window": window}
    assert review_submission(ok, [gap, sleep]) == []
    [msg] = review_submission({"status": "no_incident", "category": "none"}, [gap, sleep])
    assert "X 有 1 个未补齐的断档（E5）。" in msg
    assert "主机睡眠" not in msg
    assert review_submission({"status": "no_incident", "category": "none"}, [sleep]) == []
    mixed = review_submission({"status": "no_incident", "category": "host_sleep"}, [])
    assert mixed == ["status 为 no_incident 时 category 应为 none，现在是 host_sleep。"]
    assert review_submission({"status": "incident", "category": "none", "window": window}, []) == [
        "status 为 incident 时 category 不能是 none。"
    ]


def test_review_hard_checks_repeat_until_complete() -> None:
    # incident 没有时段、或说不出类别：每次提交都提；第二次起不再给提醒类意见
    gap = Finding("X 有 1 个未补齐的断档（E5）。")
    bare = {"status": "incident", "category": "unknown"}
    first = review_submission(bare, [gap], round_=0, question="为什么没补齐？")
    assert any("insufficient_evidence" in m for m in first)
    assert any("必须填 window" in m for m in first)
    assert any("核对类别" in m and "为什么没补齐？" in m for m in first)
    again = review_submission(bare, [gap], round_=1, question="为什么没补齐？")
    assert len(again) == 2
    assert not any("核对类别" in m for m in again)
    quiet = {"status": "no_incident", "category": "none"}
    assert review_submission(quiet, [gap], round_=1) == []


def test_review_category_reminder_only_for_questions() -> None:
    window = {"start": "2026-12-11T00:00:00Z", "end": "2026-12-11T01:00:00Z"}
    rep = {"status": "incident", "category": "host_sleep", "window": window}
    assert review_submission(rep, []) == []
    [msg] = review_submission(rep, [], question="断档为什么没补齐？")
    assert "host_sleep（主机睡眠（采集进程被挂起））" in msg
    assert review_submission({"status": "no_incident", "category": "none"}, [], question="q") == []
