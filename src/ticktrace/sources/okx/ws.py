"""OKX WebSocket 连接：订阅、保活、断线重连（design §2.1、§6.1）。

只负责连接生命周期和把原始文本连同接收时间交给回调，不做解析，保证原始层先写（G4）。
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import websockets
from websockets.asyncio.client import ClientConnection

from ticktrace import metrics

log = logging.getLogger(__name__)

PUBLIC_URL = "wss://ws.okx.com/ws/v5/public"
BUSINESS_URL = "wss://ws.okx.com/ws/v5/business"


@dataclass
class WsStats:
    connects: int = 0
    disconnects: int = 0
    last_disconnect_ns: int = 0
    recovery_seconds: list[float] = field(default_factory=list)


class WsSession:
    """一条带自动重连的 WebSocket 会话。

    on_text(conn_id, recv_ns, text) 在事件循环中同步调用，必须很快返回（只写原始层和入队）。
    on_event(kind, conn_id, detail, duration_ms) 记录连接事件（连接、断开、恢复）。
    """

    def __init__(
        self,
        name: str,
        url: str,
        subscriptions: list[dict[str, str]],
        on_text: Callable[[str, int, str], None],
        on_event: Callable[[str, str, str, float], None],
        *,
        idle_ping_seconds: float = 20.0,
        pong_timeout_seconds: float = 10.0,
        backoff_initial: float = 0.5,
        backoff_max: float = 30.0,
    ) -> None:
        self.name = name
        self.url = url
        self.subscriptions = subscriptions
        self.on_text = on_text
        self.on_event = on_event
        self.idle_ping = idle_ping_seconds
        self.pong_timeout = pong_timeout_seconds
        self.backoff_initial = backoff_initial
        self.backoff_max = backoff_max
        self.stats = WsStats()
        self.conn_id = ""
        self._ws: ClientConnection | None = None
        self._boot = time.strftime("%Y%m%dT%H%M%S")
        # 故障注入：置位后主动断开当前连接（design §11）
        self.kill_requested = asyncio.Event()

    async def send_json(self, obj: dict[str, Any]) -> None:
        if self._ws is None:
            raise ConnectionError("连接未建立")
        await self._ws.send(json.dumps(obj))

    async def resubscribe(self, args: list[dict[str, str]]) -> None:
        """退订再订阅（订单簿重同步用：服务端会重新推送全量快照）。"""
        await self.send_json({"op": "unsubscribe", "args": args})
        await self.send_json({"op": "subscribe", "args": args})

    async def run(self, stop: asyncio.Event) -> None:
        delay = self.backoff_initial
        while not stop.is_set():
            reason = "closed"
            try:
                async with websockets.connect(
                    self.url, ping_interval=None, max_size=2**24, open_timeout=15, close_timeout=5
                ) as ws:
                    self._ws = ws
                    self.stats.connects += 1
                    self.conn_id = f"{self.name}-{self._boot}-{self.stats.connects}"
                    metrics.WS_CONNECTED.labels(self.name).set(1)
                    self.on_event("connect", self.conn_id, self.url, 0.0)
                    await ws.send(json.dumps({"op": "subscribe", "args": self.subscriptions}))
                    delay = self.backoff_initial
                    reason = await self._recv_loop(ws, stop)
            except (OSError, websockets.exceptions.WebSocketException, TimeoutError) as exc:
                reason = type(exc).__name__
                log.warning("连接 %s 异常: %r", self.name, exc)
            finally:
                self._ws = None
                metrics.WS_CONNECTED.labels(self.name).set(0)
            if stop.is_set():
                break
            self.stats.disconnects += 1
            self.stats.last_disconnect_ns = time.time_ns()
            metrics.WS_DISCONNECTS.labels(self.name, reason).inc()
            self.on_event("disconnect", self.conn_id, reason, 0.0)
            # 指数退避加抖动，避免和其他客户端同步重连
            sleep = delay * (0.5 + random.random())
            delay = min(delay * 2, self.backoff_max)
            try:
                await asyncio.wait_for(stop.wait(), timeout=sleep)
            except TimeoutError:
                pass

    async def _recv_loop(self, ws: ClientConnection, stop: asyncio.Event) -> str:
        awaiting_pong_since: float | None = None
        first_data = self.stats.last_disconnect_ns != 0
        while not stop.is_set():
            if self.kill_requested.is_set():
                self.kill_requested.clear()
                await ws.close()
                return "fault_injected"
            try:
                frame = await asyncio.wait_for(ws.recv(), timeout=1.0)
            except TimeoutError:
                idle = time.monotonic() - getattr(self, "_last_rx", time.monotonic())
                if awaiting_pong_since is not None:
                    if time.monotonic() - awaiting_pong_since > self.pong_timeout:
                        return "pong_timeout"
                elif idle >= self.idle_ping:
                    await ws.send("ping")
                    awaiting_pong_since = time.monotonic()
                continue
            recv_ns = time.time_ns()
            self._last_rx = time.monotonic()
            awaiting_pong_since = None
            text = frame if isinstance(frame, str) else frame.decode("utf-8")
            if first_data and text != "pong" and '"data"' in text:
                # 恢复时间：断开时刻到重连后第一条业务推送
                secs = (recv_ns - self.stats.last_disconnect_ns) / 1e9
                self.stats.recovery_seconds.append(secs)
                metrics.WS_RECOVERY.observe(secs)
                self.on_event("recovered", self.conn_id, "first data after reconnect", secs * 1000)
                first_data = False
            self.on_text(self.conn_id, recv_ns, text)
        await ws.close()
        return "stopped"
