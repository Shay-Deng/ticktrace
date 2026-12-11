"""大模型接口（design §15.1、§15.3）：OpenAI 兼容的 chat/completions，用 httpx 直接调用。

循环只依赖 ChatModel 协议；单元测试注入按脚本回放的假模型，不联网。
密钥只从环境变量 DASHSCOPE_API_KEY 读取，不进日志、异常信息和结果文件。
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class ChatResult:
    # 模型返回的 assistant 消息（role、content、tool_calls），原样追加进对话
    message: dict[str, Any]
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    attempts: int
    finish_reason: str | None = None


class ModelError(Exception):
    """模型调用失败。retryable 只用于说明；重试已在 DashScopeModel 内部做完。"""

    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.status = status
        self.retryable = retryable


class ChatModel(Protocol):
    name: str

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tool_choice: str | dict[str, Any] | None = None,
    ) -> ChatResult: ...


def _error_text(resp: httpx.Response) -> str:
    """只取服务端错误的 code 和 message，不回显请求内容。"""
    try:
        body = resp.json()
    except ValueError:
        return f"HTTP {resp.status_code}"
    err = body.get("error", body) if isinstance(body, dict) else {}
    if not isinstance(err, dict):
        return f"HTTP {resp.status_code}"
    code = str(err.get("code") or err.get("type") or "")
    msg = str(err.get("message") or "")[:200]
    return f"HTTP {resp.status_code} {code} {msg}".strip()


class DashScopeModel:
    """百炼 OpenAI 兼容接口，温度 0。

    thinking=False（默认）时关闭思考；True 时开启思考，思考 token 按输出价计费，上限 thinking_budget。
    指定了 tool_choice 的请求（强制提交）一律关闭思考：开启思考时接口不支持指定工具。
    """

    def __init__(
        self,
        model: str,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 60.0,
        max_retries: int = 3,
        max_completion_tokens: int = 2000,
        thinking: bool = False,
        thinking_budget: int = 2000,
        http: httpx.AsyncClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get("DASHSCOPE_API_KEY", "")
        if not key:
            raise ModelError("没有设置环境变量 DASHSCOPE_API_KEY，无法调用大模型")
        self.name = model
        self._key = key
        self.base_url = (base_url or os.environ.get("DASHSCOPE_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.max_completion_tokens = max_completion_tokens
        self.thinking = thinking
        self.thinking_budget = thinking_budget
        self._http = http
        self._sleep = sleep

    def __repr__(self) -> str:
        # 不在任何输出里带出密钥
        return f"DashScopeModel(model={self.name!r}, base_url={self.base_url!r}, thinking={self.thinking})"

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tool_choice: str | dict[str, Any] | None = None,
    ) -> ChatResult:
        think = self.thinking and tool_choice is None
        body: dict[str, Any] = {
            "model": self.name,
            "messages": messages,
            "temperature": 0,
            "max_tokens": self.max_completion_tokens + (self.thinking_budget if think else 0),
            "enable_thinking": think,
        }
        if think:
            body["thinking_budget"] = self.thinking_budget
        if tools:
            body["tools"] = tools
            body["parallel_tool_calls"] = True
            if tool_choice is not None:
                body["tool_choice"] = tool_choice
        headers = {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}
        url = f"{self.base_url}/chat/completions"
        http = self._http or httpx.AsyncClient(timeout=self.timeout)
        t0 = time.perf_counter()
        attempt = 0
        try:
            while True:
                attempt += 1
                delay: float | None = None
                try:
                    resp = await http.post(url, json=body, headers=headers, timeout=self.timeout)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    if attempt > self.max_retries:
                        raise ModelError(
                            f"模型接口连接失败或超时（{type(exc).__name__}）", retryable=True
                        ) from None
                    delay = 2.0 ** (attempt - 1)
                else:
                    if resp.status_code == 200:
                        return self._parse(resp, attempt, (time.perf_counter() - t0) * 1000)
                    if resp.status_code not in RETRY_STATUS or attempt > self.max_retries:
                        raise ModelError(
                            f"模型接口返回错误：{_error_text(resp)}",
                            status=resp.status_code,
                            retryable=resp.status_code in RETRY_STATUS,
                        )
                    delay = 2.0 ** (attempt - 1)
                    retry_after = resp.headers.get("Retry-After", "")
                    if retry_after.isdigit():
                        delay = min(float(retry_after), 30.0)
                await self._sleep(delay)
        finally:
            if self._http is None:
                await http.aclose()

    @staticmethod
    def _parse(resp: httpx.Response, attempts: int, ms: float) -> ChatResult:
        try:
            body = resp.json()
            choice = body["choices"][0]
            msg = choice["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelError("模型接口返回的内容无法解析") from exc
        usage = body.get("usage") or {}
        out: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            out["tool_calls"] = [
                {
                    "id": tc.get("id") or f"call_{i}",
                    "type": "function",
                    "function": {
                        "name": (tc.get("function") or {}).get("name", ""),
                        "arguments": (tc.get("function") or {}).get("arguments") or "",
                    },
                }
                for i, tc in enumerate(msg["tool_calls"])
            ]
        return ChatResult(
            message=out,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            latency_ms=ms,
            attempts=attempts,
            finish_reason=choice.get("finish_reason"),
        )


class ScriptedModel:
    """按脚本回放的假模型：单元测试和"参考轨迹"测评用，不联网。

    script 里每一项是一个函数，收到当前消息列表和本次可用的工具，返回 assistant 消息；
    也可以直接给 assistant 消息字典。token 数按字符粗估（约 2 个字符 1 个 token），只用于测试上限逻辑。
    """

    def __init__(self, script: list[Any], name: str = "scripted") -> None:
        self.name = name
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tool_choice: str | dict[str, Any] | None = None,
    ) -> ChatResult:
        self.calls.append({"messages": list(messages), "tools": tools, "tool_choice": tool_choice})
        if not self.script:
            raise ModelError("脚本已用完")
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        msg = step(messages, tools, tool_choice) if callable(step) else step
        msg = {"role": "assistant", "content": "", **msg}
        prompt = sum(len(str(m.get("content") or "")) for m in messages) // 2
        completion = len(str(msg)) // 2
        return ChatResult(msg, prompt, completion, 1.0, 1, "tool_calls" if msg.get("tool_calls") else "stop")


def tool_call(name: str, args: dict[str, Any] | str, call_id: str | None = None) -> dict[str, Any]:
    """构造一个工具调用（测试和参考轨迹用）。"""
    raw = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
    return {"id": call_id or f"call_{name}", "type": "function", "function": {"name": name, "arguments": raw}}
