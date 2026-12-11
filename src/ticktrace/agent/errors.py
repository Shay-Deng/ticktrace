"""工具返回给智能体的错误（design §14.2）。

一律写成 `[错误码] 说明`：只说调用方能改正的内容，不带主机、端口、账号、服务器路径和堆栈。
"""

from __future__ import annotations

from ticktrace.client import ApiError as ClientError

# 错误码
INVALID_ARGUMENT = "invalid_argument"
SQL_REJECTED = "sql_rejected"
RANGE_TOO_LARGE = "range_too_large"
NOT_FOUND = "not_found"
SERVICE_UNAVAILABLE = "service_unavailable"
TIMEOUT = "timeout"
RESOURCE_LIMIT = "resource_limit"
SQL_ERROR = "sql_error"
INTERNAL = "internal"


class AgentToolError(Exception):
    """预料之中的工具失败，消息原样给智能体看。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


def from_client(exc: ClientError) -> AgentToolError:
    """查询服务（design §13.3）的错误码换成工具错误码。"""
    if exc.code == "connection_error":
        return AgentToolError(SERVICE_UNAVAILABLE, "查询服务不可用，请确认 `ticktrace api serve` 已启动")
    if exc.code == "invalid_param":
        parts = [f"{d.get('loc', '')}: {d.get('msg', '')}" for d in exc.details if isinstance(d, dict)]
        return AgentToolError(INVALID_ARGUMENT, "；".join([exc.message, *parts]))
    if exc.code == "range_too_large":
        return AgentToolError(RANGE_TOO_LARGE, exc.message)
    if exc.code in ("overloaded", "db_unavailable"):
        return AgentToolError(SERVICE_UNAVAILABLE, "查询服务暂时不可用（并发已满或数据库不可用），请稍后重试")
    if exc.code == "db_timeout":
        return AgentToolError(TIMEOUT, "查询超时，请缩小时间范围或减少行数")
    return AgentToolError(INTERNAL, "查询服务内部错误")
