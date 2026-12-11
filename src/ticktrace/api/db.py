"""只读访问 ClickHouse（design §13.4）。

每个请求带 readonly=2（拒绝写入和 DDL）、执行时间和内存上限；用信号量限制同时执行的查询数，
排不上队的请求直接返回 503，不把压力传给正在采集的 ClickHouse。
"""

from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

import clickhouse_connect
from clickhouse_connect.driver.exceptions import ClickHouseError
from clickhouse_connect.driver.httputil import get_pool_manager

from ticktrace.api.errors import ApiError, from_clickhouse
from ticktrace.api.settings import ApiConfig
from ticktrace.config import ClickHouseConfig

Rows = list[Sequence[Any]]


class Database(Protocol):
    def query(
        self, sql: str, params: Mapping[str, Any], settings: Mapping[str, Any] | None = None
    ) -> Rows: ...


class ClickHouseDB:
    def __init__(self, api: ApiConfig, ch: ClickHouseConfig | None = None) -> None:
        self.api = api
        self.ch = ch or ClickHouseConfig()
        self._client: Any = None
        self._client_lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(api.max_inflight)

    @property
    def base_settings(self) -> dict[str, Any]:
        return {
            "readonly": 2,
            "max_execution_time": self.api.query_timeout,
            "max_memory_usage": self.api.max_memory,
        }

    def _get_client(self) -> Any:
        # 启动时 ClickHouse 可能还没就绪，第一次查询时再建连接；建不起来按 503 返回
        with self._client_lock:
            if self._client is None:
                self._client = clickhouse_connect.get_client(
                    host=self.ch.host,
                    port=self.ch.port,
                    username=self.ch.user,
                    password=self.ch.password,
                    database=self.ch.database,
                    settings=self.base_settings,
                    # 多线程共用一个客户端，不能用 HTTP 会话（同一会话不允许并发查询）
                    autogenerate_session_id=False,
                    pool_mgr=get_pool_manager(maxsize=self.api.max_inflight),
                    connect_timeout=3,
                    send_receive_timeout=self.api.query_timeout + 5,
                    query_retries=0,
                )
            return self._client

    def query(self, sql: str, params: Mapping[str, Any], settings: Mapping[str, Any] | None = None) -> Rows:
        return self.query_columns(sql, params, settings)[1]

    def query_columns(
        self, sql: str, params: Mapping[str, Any], settings: Mapping[str, Any] | None = None
    ) -> tuple[list[str], Rows]:
        """同 query，另返回列名（智能体的 run_sql 用，design §14.2）。

        ClickHouse 的原始异常保存在 ApiError 的 __cause__ 中，调用方可以取错误码和原文。
        """
        if not self._slots.acquire(timeout=self.api.queue_timeout):
            raise ApiError(503, "overloaded", "查询并发已满，请稍后重试")
        try:
            client = self._get_client()
            res = client.query(sql, parameters=dict(params), settings=dict(settings or {}))
            return list(res.column_names), list(res.result_rows)
        except ClickHouseError as exc:
            raise from_clickhouse(exc) from exc
        finally:
            self._slots.release()
