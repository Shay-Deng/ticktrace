"""值班 Agent 的循环（design §15.2、§15.3）：调模型 → 执行工具 → 回填 → 再调模型，直到提交结论或到达上限。

工具经进程内 MCP 连接调用 §14 的服务，参数校验、错误码、输出上限、审计都沿用那边的实现。
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from mcp import Client
from mcp_types import TextContent

from ticktrace.oncall.model import ChatModel, ModelError
from ticktrace.oncall.pricing import Price
from ticktrace.oncall.privacy import scrub
from ticktrace.oncall.report import SUBMIT_TOOL, Evidence, parse_submit

SDK_PREFIX = re.compile(r"^Error executing tool \w+: ")
PYDANTIC_URL = re.compile(r"\n\s*For further information visit \S+")
# 这几类算"非法调用"，连续出现到上限就强制收尾
INVALID = frozenset({"bad_json", "unknown_tool", "invalid_args", "no_tool_call", "invalid_report"})


@dataclass(frozen=True, slots=True)
class Limits:
    max_steps: int = 20
    max_tokens: int = 200_000
    max_cost: float = 0.20
    max_seconds: float = 300.0
    max_consecutive_errors: int = 3
    # 单次工具结果进模型上下文的字符上限：让多数请求的输入停在 32K token 以内的最低价档
    max_tool_chars: int = 12_000


@dataclass(slots=True)
class Usage:
    model_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_yuan: float = 0.0
    seconds: float = 0.0
    tool_calls: int = 0
    invalid_calls: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_calls": self.model_calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.prompt_tokens + self.completion_tokens,
            "cost_yuan": round(self.cost_yuan, 6),
            "seconds": round(self.seconds, 2),
            "tool_calls": self.tool_calls,
            "invalid_calls": self.invalid_calls,
        }


class ToolSession:
    """对一个已连接的 MCP 客户端的包装：列工具（转成 OpenAI 函数格式）、调用并编号证据。"""

    def __init__(self, client: Client, *, max_chars: int = 12_000) -> None:
        self.client = client
        self.max_chars = max_chars
        self.evidence: list[Evidence] = []
        self.names: list[str] = []
        self._seen: dict[str, str] = {}

    async def openai_tools(self) -> list[dict[str, Any]]:
        listed = (await self.client.list_tools()).tools
        self.names = [t.name for t in listed]
        out = []
        for t in listed:
            params = {k: v for k, v in t.input_schema.items() if k != "title"}
            props = params.get("properties", {})
            params["properties"] = {
                k: {kk: vv for kk, vv in v.items() if kk != "title"} for k, v in props.items()
            }
            out.append(
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description or "", "parameters": params},
                }
            )
        return out

    @staticmethod
    def key(name: str, args: dict[str, Any]) -> str:
        return name + json.dumps(args, sort_keys=True, ensure_ascii=False)

    def duplicate_of(self, name: str, args: dict[str, Any]) -> str | None:
        return self._seen.get(self.key(name, args))

    def clip(self, text: str) -> str:
        if len(text) <= self.max_chars:
            return text
        return text[: self.max_chars] + f"\n…（输出超过 {self.max_chars} 字符已截断，请缩小时间范围或行数）"

    async def call(self, name: str, args: dict[str, Any], *, by: str) -> Evidence:
        t0 = time.perf_counter()
        r = await self.client.call_tool(name, args)
        ms = (time.perf_counter() - t0) * 1000
        if r.is_error:
            block = r.content[0] if r.content else None
            raw = block.text if isinstance(block, TextContent) else "工具调用失败"
            text = PYDANTIC_URL.sub("", SDK_PREFIX.sub("", raw))
            outcome = "tool_error" if text.startswith("[") else "invalid_args"
            if outcome == "invalid_args":
                text = "[invalid_args] 参数不符合工具的要求：" + text
            ok = False
        else:
            payload = r.structured_content if r.structured_content is not None else {}
            text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
            outcome, ok = "ok", True
        ev = Evidence(
            id=f"E{len(self.evidence) + 1}",
            tool=name,
            args=args,
            by=by,
            ok=ok,
            outcome=outcome,
            text=scrub(self.clip(text)),
            ms=round(ms, 1),
        )
        self.evidence.append(ev)
        if ok or outcome == "tool_error":
            self._seen[self.key(name, args)] = ev.id
        return ev


@dataclass(slots=True)
class Outcome:
    submitted: dict[str, Any] | None
    stop_reason: str
    usage: Usage
    trajectory: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


def _tool_msg(call_id: str, content: str) -> dict[str, Any]:
    return {"role": "tool", "tool_call_id": call_id, "content": content}


async def run_agent(
    model: ChatModel,
    session: ToolSession,
    tools: list[dict[str, Any]],
    *,
    system: str,
    task: str,
    price: Price,
    limits: Limits,
    clock: Callable[[], float] = time.monotonic,
) -> Outcome:
    usage = Usage()
    trajectory: list[dict[str, Any]] = []
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system},
        {"role": "user", "content": scrub(task)},
    ]
    all_tools = [*tools, SUBMIT_TOOL]
    t0 = clock()
    consecutive = 0
    stop: str | None = None

    async def ask(tool_list: list[dict[str, Any]], choice: Any, phase: str) -> dict[str, Any]:
        res = await model.complete(messages, tool_list, choice)
        cost = price.cost(res.prompt_tokens, res.completion_tokens)
        usage.model_calls += 1
        usage.prompt_tokens += res.prompt_tokens
        usage.completion_tokens += res.completion_tokens
        usage.cost_yuan += cost
        trajectory.append(
            {
                "type": "model",
                "phase": phase,
                "call": usage.model_calls,
                "prompt_tokens": res.prompt_tokens,
                "completion_tokens": res.completion_tokens,
                "cost_yuan": round(cost, 6),
                "latency_ms": round(res.latency_ms, 1),
                "attempts": res.attempts,
                "finish_reason": res.finish_reason,
                "message": res.message,
            }
        )
        messages.append(res.message)
        return res.message

    def limit_reached() -> str | None:
        if usage.model_calls >= limits.max_steps:
            return "max_steps"
        if usage.prompt_tokens + usage.completion_tokens >= limits.max_tokens:
            return "max_tokens"
        if usage.cost_yuan >= limits.max_cost:
            return "max_cost"
        if clock() - t0 >= limits.max_seconds:
            return "max_seconds"
        if consecutive >= limits.max_consecutive_errors:
            return "invalid_calls"
        return None

    def note(call: dict[str, Any], outcome: str, extra: dict[str, Any] | None = None) -> None:
        trajectory.append(
            {"type": "tool", "name": call["function"]["name"], "outcome": outcome, **(extra or {})}
        )
        if outcome in INVALID:
            usage.invalid_calls += 1

    submitted: dict[str, Any] | None = None
    try:
        while submitted is None:
            stop = limit_reached()
            if stop:
                break
            msg = await ask(all_tools, None, "investigate")
            calls = msg.get("tool_calls") or []
            if not calls:
                consecutive += 1
                usage.invalid_calls += 1
                trajectory.append({"type": "note", "outcome": "no_tool_call"})
                messages.append(
                    {
                        "role": "user",
                        "content": "请继续用工具排查，或者调用 submit_report 提交结论；不要只回复文字。",
                    }
                )
                continue
            progressed = False
            for call in calls:
                name = call["function"]["name"]
                raw = call["function"].get("arguments") or ""
                if name == "submit_report":
                    v = parse_submit(raw)
                    if v.report:
                        submitted = v.report
                        progressed = True
                        messages.append(_tool_msg(call["id"], "已收到结论。"))
                        note(call, "submitted")
                    else:
                        text = (
                            "[invalid_report] " + "；".join(v.problems) + "。请修正后重新调用 submit_report。"
                        )
                        messages.append(_tool_msg(call["id"], text))
                        note(call, "invalid_report", {"problems": v.problems})
                    continue
                if name not in session.names:
                    valid = ", ".join([*session.names, "submit_report"])
                    text = f"[unknown_tool] 没有工具 {name!r}。可用的工具：{valid}"
                    messages.append(_tool_msg(call["id"], text))
                    note(call, "unknown_tool")
                    continue
                try:
                    args = json.loads(raw) if raw.strip() else {}
                    if not isinstance(args, dict):
                        raise ValueError
                except ValueError:
                    messages.append(
                        _tool_msg(call["id"], "[bad_json] 参数必须是一个 JSON 对象，请重新调用。")
                    )
                    note(call, "bad_json", {"arguments": raw[:500]})
                    continue
                dup = session.duplicate_of(name, args)
                if dup:
                    messages.append(
                        _tool_msg(call["id"], f"[duplicate] 与 {dup} 的调用完全相同，结果见 {dup}。")
                    )
                    note(call, "duplicate", {"args": args, "same_as": dup})
                    progressed = True
                    continue
                ev = await session.call(name, args, by="model")
                usage.tool_calls += 1
                messages.append(_tool_msg(call["id"], f"[{ev.id}] {ev.text}"))
                note(
                    call,
                    ev.outcome,
                    {"evidence": ev.id, "args": args, "ms": ev.ms, "output_chars": len(ev.text)},
                )
                if ev.outcome != "invalid_args":
                    progressed = True
            consecutive = 0 if progressed else consecutive + 1
        if submitted is not None:
            stop = "submitted"
        else:
            # 强制收尾：只给 submit_report，并指定必须调用
            messages.append(
                {
                    "role": "user",
                    "content": f"已到达上限（{stop}）。不要再调用其他工具，"
                    "现在根据已有证据调用 submit_report 提交结论；证据不足就填 insufficient_evidence。",
                }
            )
            choice = {"type": "function", "function": {"name": "submit_report"}}
            msg = await ask([SUBMIT_TOOL], choice, "forced_final")
            for call in msg.get("tool_calls") or []:
                if call["function"]["name"] == "submit_report":
                    v = parse_submit(call["function"].get("arguments") or "")
                    note(call, "submitted" if v.report else "invalid_report")
                    if v.report:
                        submitted = v.report
                        break
            stop = f"forced:{stop}" if submitted else f"failed:{stop}"
    except ModelError as exc:
        usage.seconds = clock() - t0
        return Outcome(submitted, "model_error", usage, trajectory, str(exc))
    usage.seconds = clock() - t0
    return Outcome(submitted, stop or "unknown", usage, trajectory)
