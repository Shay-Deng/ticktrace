"""一次值班运行（design §15.2、§15.4）：规则先判 → 模型排查 → 合成报告 → 写文件。

命令行和测评脚本都用 run_oncall；测评传入固定的"当前时间"和替身数据源。
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.server.mcpserver import MCPServer

from ticktrace.oncall.agent import Limits, Outcome, ToolSession, Usage, run_agent
from ticktrace.oncall.facts import (
    health_calls,
    injection_findings,
    review_submission,
    rule_findings,
    schema_brief,
)
from ticktrace.oncall.model import ChatModel
from ticktrace.oncall.pricing import Price
from ticktrace.oncall.prompt import Trigger, day_window, system_prompt, task_text
from ticktrace.oncall.report import (
    Evidence,
    failed_report,
    finalize,
    render_markdown,
    rule_severity,
    scope_report,
)
from ticktrace.oncall.scope import firing_alerts, out_of_scope_reason

CN_OFFSET = timedelta(hours=8)


def _iso(ts: datetime) -> str:
    return ts.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def pregather_calls(trigger: Trigger) -> list[tuple[str, dict[str, Any]]]:
    """规则先判要取的证据：日报、对账、未通过的质量规则、告警，再加通用健康检查（facts.health_calls）。"""
    calls: list[tuple[str, dict[str, Any]]] = []
    if trigger.day is not None:
        start, end = day_window(trigger.day)
        calls += [
            ("daily_report", {"day": trigger.day.isoformat()}),
            (
                "reconcile_status",
                {"start": (trigger.day - timedelta(days=1)).isoformat(), "end": trigger.day.isoformat()},
            ),
            (
                "quality_results",
                {"passed": False, "start": _iso(start), "end": _iso(trigger.now), "max_rows": 30},
            ),
        ]
    else:
        today = (trigger.now + CN_OFFSET).date()
        calls += [
            (
                "reconcile_status",
                {"start": (today - timedelta(days=2)).isoformat(), "end": today.isoformat()},
            ),
            (
                "quality_results",
                {
                    "passed": False,
                    "start": _iso(trigger.now - timedelta(days=1)),
                    "end": _iso(trigger.now),
                    "max_rows": 30,
                },
            ),
        ]
    calls.append(("active_alerts", {}))
    if trigger.day is not None:
        calls += health_calls(start, min(end, trigger.now), alert=False)
    else:
        calls += health_calls(trigger.now - timedelta(days=1), trigger.now, alert=True)
    return calls


# 规则先判的每条证据在第一条消息里最多放这么多字符：这条消息每一轮都会重发，要点已由"规则发现"列出；
# 完整输出仍在报告的证据表里
PRE_EVIDENCE_CHARS = 2_000


def evidence_block(evidence: list[Evidence], max_chars: int = PRE_EVIDENCE_CHARS) -> str:
    def body(e: Evidence) -> str:
        if len(e.text) <= max_chars:
            return e.text
        return e.text[:max_chars] + f"…（截断，共 {len(e.text)} 字符；需要细节请用更窄的条件查询）"

    return "\n\n".join(
        f"[{e.id}] {e.tool} {json.dumps(e.args, ensure_ascii=False)}\n{body(e)}" for e in evidence
    )


def run_name(trigger: Trigger) -> str:
    if trigger.day is not None and not trigger.alert:
        return trigger.day.isoformat()
    local = trigger.now + CN_OFFSET
    return f"{local:%Y-%m-%d}-alert-{local:%H%M%S}"


async def run_oncall(
    server: MCPServer,
    model: ChatModel,
    trigger: Trigger,
    *,
    price: Price,
    limits: Limits | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """返回 (报告文档, 轨迹)。不写文件。"""
    limits = limits or Limits()
    started = datetime.now(UTC)
    async with Client(server) as client:
        session = ToolSession(client, max_chars=limits.max_tool_chars)
        tools = await session.openai_tools()
        for name, args in pregather_calls(trigger):
            await session.call(name, args, by="rule")
        pre = list(session.evidence)
        level, reasons = rule_severity(pre)
        # 延迟告警、延迟问题不在范围内（design §15.9）：不调用模型，直接出范围外的报告
        scope = out_of_scope_reason(question=trigger.question, alert=trigger.alert, alerts=firing_alerts(pre))
        window_end = min(day_window(trigger.day)[1], trigger.now) if trigger.day else trigger.now
        findings = rule_findings(
            pre,
            day=trigger.day.isoformat() if trigger.day else None,
            window_end=window_end,
            alert=trigger.day is None,
        ) + injection_findings(pre)
        system = system_prompt()
        if scope is not None:
            task = ""
            outcome: Outcome = Outcome(None, "out_of_scope", Usage())
        else:
            schema = schema_brief(await session.peek("sql_schema", {}))
            task = task_text(trigger, evidence_block(pre), findings=[f.text for f in findings], schema=schema)
            outcome = await run_agent(
                model,
                session,
                tools,
                system=system,
                task=task,
                price=price,
                limits=limits,
                review=lambda report, n: review_submission(
                    report, findings, round_=n, question=trigger.question
                ),
            )
    evidence = session.evidence
    if scope is not None:
        report = scope_report(scope, evidence, rule_level=level, rule_reasons=reasons)
    elif outcome.submitted is not None:
        report = finalize(outcome.submitted, evidence, rule_level=level, rule_reasons=reasons)
    else:
        reason = outcome.error or outcome.stop_reason
        report = failed_report(reason, evidence, rule_level=level, rule_reasons=reasons)
    doc = {
        "run": {
            "name": run_name(trigger),
            "trigger": trigger.kind,
            "day": trigger.day.isoformat() if trigger.day else None,
            "question": trigger.question,
            "now": _iso(trigger.now),
            "started_at": _iso(started),
            "model": model.name,
            "price": {
                "source": price.source,
                "tiers_yuan_per_million": [
                    {"max_input": t.max_input, "input": t.input_per_m, "output": t.output_per_m}
                    for t in price.tiers
                ],
            },
            "limits": {
                "max_steps": limits.max_steps,
                "max_tokens": limits.max_tokens,
                "max_cost_yuan": limits.max_cost,
                "max_seconds": limits.max_seconds,
                "max_consecutive_errors": limits.max_consecutive_errors,
                "max_tool_chars": limits.max_tool_chars,
                "max_reviews": limits.max_reviews,
            },
            "stop_reason": outcome.stop_reason,
            "error": outcome.error,
            "usage": outcome.usage.as_dict(),
        },
        "report": report,
    }
    trace = [
        {"type": "prompt", "system": system, "task": task, "tools": [t["function"]["name"] for t in tools]},
        *[{"type": "evidence", **e.row(max_chars=100_000)} for e in evidence],
        *outcome.trajectory,
    ]
    return doc, trace


def write_outputs(doc: dict[str, Any], trace: list[dict[str, Any]], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    name = doc["run"]["name"]
    (out_dir / f"{name}.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / f"{name}.md").write_text(render_markdown(doc), encoding="utf-8")
    with (out_dir / f"{name}.trace.jsonl").open("w", encoding="utf-8") as f:
        for line in trace:
            f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
    return out_dir / f"{name}.md"
