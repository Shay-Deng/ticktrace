"""实时模拟盘与回放（design §8.7，保证 G6）。

数据流：WS 接收 → 写本次运行自己的原始层 → 线程安全队列 → 引擎线程。
引擎线程里跑的是回测用的同一个 ``Engine``、``Matcher``、``Account`` 和策略，
Feed 换成 ``LiveFeed``：它从队列取原始层的行，用与 ``RawFeed`` 共用的 ``RawDecoder`` 解析。

回放：``replay`` 用 ``RawFeed`` 读同一份原始层，按 ``(recv_ns, conn, 文件序号, 偏移)`` 排序后重放。
为了让回放顺序与实时处理顺序一致，写原始层时把接收时间在两条连接之间调整成严格递增
（相同或倒退时取上一条加 1 纳秒），这样排序键的第一项就唯一确定了实时处理顺序。

引擎只用事件时间：订单延迟、定时器都在收到下一条行情时按事件时间推进，与回测同一语义。
因为 Feed 是逐个拉取（引擎处理一条行情前先取下一条），实时引擎比收到报文晚一条行情。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import queue
import signal
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ticktrace.backtest.archive import EventLog
from ticktrace.backtest.consistency import compare_runs
from ticktrace.backtest.engine import Engine
from ticktrace.backtest.feeds import DEFAULT_CHANNELS, FeedStats, RawDecoder, RawFeed, RawLine
from ticktrace.backtest.matcher import Matcher
from ticktrace.backtest.runner import Assembled, assemble, write_archive
from ticktrace.raw.store import RawRecord, RawWriter, recover_parts, seal_part
from ticktrace.sources.okx.ws import BUSINESS_URL, PUBLIC_URL, WsSession

log = logging.getLogger(__name__)

PUBLIC_GROUP = "okx/ws/public"
BUSINESS_GROUP = "okx/ws/business"


class LiveFeed:
    """实时 Feed：从队列取原始层的行并解析；取到 None 表示结束。"""

    def __init__(
        self,
        q: queue.SimpleQueue[RawLine | None],
        insts: Iterable[str] | None,
        channels: Iterable[str] = DEFAULT_CHANNELS,
    ) -> None:
        self.q = q
        self.decoder = RawDecoder(insts, channels)

    @property
    def stats(self) -> FeedStats:
        return self.decoder.stats

    def __iter__(self) -> Iterator[Any]:
        while True:
            line = self.q.get()
            if line is None:
                return
            yield from self.decoder.events(line)

    def describe(self) -> dict[str, Any]:
        s = self.stats
        return {
            "kind": "live",
            "insts": sorted(self.decoder.insts) if self.decoder.insts is not None else None,
            "channels": sorted(self.decoder.channels),
            "lines": s.lines,
            "trades": s.trades,
            "books": s.books,
            "skipped": dict(sorted(s.skipped.items())),
            "first_ts_ns": s.first_ts,
            "last_ts_ns": s.last_ts,
        }


@dataclass
class PaperConfig:
    raw_rotate_seconds: float = 900.0
    resync_min_interval: float = 3.0
    # 故障注入（只用于测试 G6 的检出能力）：每 N 条报文有一条只写原始层、不送进实时引擎
    drop_every: int = 0


@dataclass
class PaperStats:
    lines: int = 0
    dropped_injected: int = 0
    backlog_max: int = 0
    resync_requests: int = 0
    recv_ns_adjusted: int = 0
    first_recv_ns: int | None = None
    last_recv_ns: int | None = None
    ws: dict[str, Any] = field(default_factory=dict)


def _insts(cfg: dict[str, Any]) -> list[str]:
    data = cfg.get("data") or {}
    insts = [str(i) for i in data.get("insts", [])]
    if cfg.get("kind") != "crypto" or not insts:
        raise ValueError("实时模拟盘只支持 kind: crypto，且需要 data.insts")
    return insts


class PaperSession:
    """一次实时模拟盘运行。``run_dir`` 下写 ``raw/``（本次原始层）和 ``live/``（留档）。"""

    def __init__(
        self,
        cfg: dict[str, Any],
        base_dir: Path,
        run_dir: Path,
        paper_cfg: PaperConfig | None = None,
        *,
        public_url: str = PUBLIC_URL,
        business_url: str = BUSINESS_URL,
    ) -> None:
        self.cfg = cfg
        self.pcfg = paper_cfg or PaperConfig()
        self.insts = _insts(cfg)
        self.run_dir = run_dir
        self.raw_root = run_dir / "raw"
        self.out = run_dir / "live"
        self.public_url = public_url
        self.business_url = business_url
        self.queue: queue.SimpleQueue[RawLine | None] = queue.SimpleQueue()
        self.feed = LiveFeed(self.queue, self.insts)
        self.parts: Assembled
        self.parts, strategy = assemble(cfg, base_dir, feed=self.feed)
        self.out.mkdir(parents=True, exist_ok=True)
        self.log = EventLog(self.out / "events.jsonl.gz")
        p = self.parts
        self.engine = Engine(p.feed, p.venue, p.account, strategy, p.engine_cfg, sink=self.log)
        self.stats = PaperStats()
        self.stop = asyncio.Event()
        self.writers: dict[str, RawWriter] = {}
        self.sessions: dict[str, WsSession] = {}
        self.engine_error: BaseException | None = None
        self._last_ns = 0
        self._last_resync: dict[str, float] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    # ---------- 接收：先写原始层，再入队 ----------

    def on_text(self, conn_id: str, recv_ns: int, text: str) -> None:
        # 接收时间在两条连接之间严格递增，回放排序与实时处理顺序一致
        ns = recv_ns if recv_ns > self._last_ns else self._last_ns + 1
        if ns != recv_ns:
            self.stats.recv_ns_adjusted += 1
        self._last_ns = ns
        group = BUSINESS_GROUP if conn_id.startswith("business") else PUBLIC_GROUP
        pos = self.writers[group].append(RawRecord(ns, conn_id, text))
        st = self.stats
        st.lines += 1
        if st.first_recv_ns is None:
            st.first_recv_ns = ns
        st.last_recv_ns = ns
        if self.pcfg.drop_every and st.lines % self.pcfg.drop_every == 0:
            st.dropped_injected += 1
            return
        self.queue.put(RawLine(ns, conn_id, 0, pos.offset, text, pos.raw_file))
        st.backlog_max = max(st.backlog_max, self.queue.qsize())

    def on_event(self, kind: str, conn_id: str, detail: str, duration_ms: float) -> None:
        log.info("连接事件 %s %s %s %.0fms", kind, conn_id, detail, duration_ms)

    # ---------- 订单簿失去同步：重新订阅取新快照 ----------

    def _on_unsynced(self, inst: str, status: str) -> None:
        """在引擎线程中被撮合器调用，转到事件循环里执行。"""
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._request_resync, inst, status)

    def _request_resync(self, inst: str, status: str) -> None:
        now = time.monotonic()
        if now - self._last_resync.get(inst, -1e9) < self.pcfg.resync_min_interval:
            return
        self._last_resync[inst] = now
        self.stats.resync_requests += 1
        log.warning("订单簿 %s 失去同步（%s），重新订阅", inst, status)
        asyncio.get_running_loop().create_task(self._resubscribe(inst))

    async def _resubscribe(self, inst: str) -> None:
        # 连接断开时重连会自动重新订阅并推送快照，这里忽略连接错误
        with contextlib.suppress(ConnectionError):
            await self.sessions["public"].resubscribe([{"channel": "books", "instId": inst}])

    # ---------- 后台任务 ----------

    async def _flush_loop(self) -> None:
        while not self.stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.stop.wait(), timeout=0.1)
            for w in self.writers.values():
                if w.maybe_flush():
                    part = w.rotate()
                    if part is not None:
                        await asyncio.to_thread(seal_part, self.raw_root, part)

    def _engine_main(self) -> None:
        try:
            self.engine.run()
        except BaseException as exc:
            self.engine_error = exc
            log.exception("实时引擎异常退出")
            if self._loop is not None and not self._loop.is_closed():
                self._loop.call_soon_threadsafe(self.stop.set)

    # ---------- 运行 ----------

    async def run(self, duration: float | None = None, handle_signals: bool = False) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        self._loop = loop
        recover_parts(self.raw_root)
        for group, prefix in ((PUBLIC_GROUP, "public"), (BUSINESS_GROUP, "business")):
            self.writers[group] = RawWriter(
                self.raw_root, group, prefix, rotate_seconds=self.pcfg.raw_rotate_seconds
            )
        matcher = self.parts.venue
        if isinstance(matcher, Matcher):
            matcher.on_unsynced = self._on_unsynced
        self.sessions["public"] = WsSession(
            "public",
            self.public_url,
            [{"channel": "books", "instId": i} for i in self.insts],
            self.on_text,
            self.on_event,
        )
        self.sessions["business"] = WsSession(
            "business",
            self.business_url,
            [{"channel": "trades-all", "instId": i} for i in self.insts],
            self.on_text,
            self.on_event,
        )
        if handle_signals:
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, self.stop.set)
        started = time.monotonic()
        engine_task = asyncio.create_task(asyncio.to_thread(self._engine_main))
        ws_tasks = [asyncio.create_task(s.run(self.stop)) for s in self.sessions.values()]
        flush_task = asyncio.create_task(self._flush_loop())
        if duration is not None:
            loop.call_later(duration, self.stop.set)
        await self.stop.wait()
        # 先停接收，再告诉引擎行情结束，最后封存原始层
        await asyncio.gather(*ws_tasks, return_exceptions=True)
        await flush_task
        self.queue.put(None)
        await engine_task
        wall = time.monotonic() - started
        for w in self.writers.values():
            await asyncio.to_thread(w.close)
        self.stats.ws = {
            n: {"connects": s.stats.connects, "disconnects": s.stats.disconnects}
            for n, s in self.sessions.items()
        }
        if isinstance(matcher, Matcher):
            matcher.on_unsynced = None
        manifest = write_archive(
            self.out,
            f"{self.run_dir.name}-live",
            self.cfg,
            self.parts,
            self.engine,
            self.log,
            wall,
            extra={"mode": "live", "paper": self.summary(wall)},
        )
        if self.engine_error is not None:
            raise RuntimeError("实时引擎异常退出") from self.engine_error
        return manifest

    def summary(self, wall_seconds: float) -> dict[str, Any]:
        st = self.stats
        matcher = self.parts.venue
        return {
            "wall_seconds": round(wall_seconds, 3),
            "raw_lines": st.lines,
            "dropped_injected": st.dropped_injected,
            "queue_backlog_max": st.backlog_max,
            "resync_requests": st.resync_requests,
            "recv_ns_adjusted": st.recv_ns_adjusted,
            "first_recv_ns": st.first_recv_ns,
            "last_recv_ns": st.last_recv_ns,
            "book_status": dict(sorted(matcher.book_status.items())) if isinstance(matcher, Matcher) else {},
            "ws": st.ws,
        }


def raw_files(raw_root: Path) -> list[Path]:
    """一次模拟盘运行写出的全部封存段（按路径排序；回放结果与文件顺序无关）。"""
    return sorted(raw_root.rglob("*.jsonl.gz"))


def replay(cfg: dict[str, Any], base_dir: Path, run_dir: Path, out_name: str = "replay") -> dict[str, Any]:
    """用模拟盘自己的原始层离线重放一次，写到 ``run_dir/out_name``，返回 manifest。"""
    raw_root = run_dir / "raw"
    files = raw_files(raw_root)
    if not files:
        raise FileNotFoundError(f"没有原始层文件: {raw_root}")
    feed = RawFeed(files, insts=_insts(cfg), root=raw_root)
    parts, strategy = assemble(cfg, base_dir, feed=feed)
    out = run_dir / out_name
    out.mkdir(parents=True, exist_ok=True)
    elog = EventLog(out / "events.jsonl.gz")
    engine = Engine(parts.feed, parts.venue, parts.account, strategy, parts.engine_cfg, sink=elog)
    t0 = time.perf_counter()
    engine.run()
    elapsed = time.perf_counter() - t0
    rid = f"{run_dir.name}-{out_name}"
    return write_archive(out, rid, cfg, parts, engine, elog, elapsed, {"mode": "replay"})


def run_paper(
    cfg: dict[str, Any],
    base_dir: Path,
    run_dir: Path,
    seconds: float | None,
    paper_cfg: PaperConfig | None = None,
    *,
    public_url: str = PUBLIC_URL,
    business_url: str = BUSINESS_URL,
    handle_signals: bool = False,
) -> dict[str, Any]:
    """实时模拟盘运行 ``seconds`` 秒，然后用它自己的原始层回放并逐笔比较（G6）。"""
    session = PaperSession(
        cfg, base_dir, run_dir, paper_cfg, public_url=public_url, business_url=business_url
    )
    live = asyncio.run(session.run(seconds, handle_signals=handle_signals))
    rep = replay(cfg, base_dir, run_dir)
    diff = compare_runs(run_dir / "live", run_dir / "replay")
    return {"live": live, "replay": rep, "diff": diff.to_dict()}
