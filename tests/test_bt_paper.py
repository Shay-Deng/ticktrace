"""实时模拟盘与回放一致性（design §8.7，G6）。

本地仿交易所把固定数据集里的真实 OKX 报文按原样推送给 ``PaperSession``：
实时成交必须与用它自己的原始层离线回放的成交逐笔一致；故意让实时引擎漏掉报文时必须被检出。
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import queue
import shutil
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.server import ServerConnection, serve

from ticktrace.backtest import cli as bt_cli
from ticktrace.backtest.consistency import (
    compare_fills,
    compare_market,
    compare_runs,
    market_keys,
    raw_lines,
    read_csv,
    segments_between,
)
from ticktrace.backtest.events import BookEvent, TradeEvent
from ticktrace.backtest.feeds import RawLine
from ticktrace.backtest.paper import LiveFeed, PaperConfig, PaperSession, raw_files, replay
from ticktrace.backtest.runner import assemble, load_config
from ticktrace.raw.store import iter_records, verify

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = FIXTURES / "okx_btcusdt_sample.jsonl.gz"
CONFIG = Path(__file__).resolve().parents[1] / "config" / "paper_okx_mm.yaml"
# 公共连接推送的 books 报文条数（约 2.5 分钟行情），成交取同一时间段
PUBLIC_LINES = 1500


def _sample() -> tuple[list[str], list[str]]:
    public: list[tuple[int, str]] = []
    business: list[tuple[int, str]] = []
    with gzip.open(SAMPLE, "rt", encoding="utf-8") as fh:
        for line in fh:
            obj = json.loads(line)
            msg = str(obj["m"])
            if '"channel":"books5"' in msg or '"event"' in msg:
                continue
            target = business if str(obj["c"]).startswith("business") else public
            target.append((int(obj["r"]), msg))
    public = public[:PUBLIC_LINES]
    last = public[-1][0]
    return [m for _, m in public], [m for r, m in business if r <= last]


PUBLIC_MSGS, BUSINESS_MSGS = _sample()


def _cfg() -> dict[str, Any]:
    """仿交易所不保留原始节奏，2.5 分钟行情在约 1 秒内推完；把重报价间隔和订单延迟缩短，
    让策略在测试里也有足够多的报单和成交。"""
    cfg = load_config(CONFIG)
    cfg["strategy"]["params"]["requote_ns"] = 2_000_000
    cfg["engine"]["order_latency_ns"] = 200_000
    return cfg


class FakeOkx:
    """收到订阅后按原样推送固定数据集里的报文，每 20 条让出一次事件循环，使两条连接交错。"""

    def __init__(self) -> None:
        self.done = {"public": asyncio.Event(), "business": asyncio.Event()}
        self.received: list[str] = []

    async def _serve(self, name: str, msgs: list[str], ws: ServerConnection) -> None:
        sub = json.loads(await ws.recv())
        self.received.append(f"{name}:{sub['op']}")
        await ws.send(json.dumps({"event": "subscribe", "arg": sub["args"][0], "connId": name}))
        for i, m in enumerate(msgs):
            await ws.send(m)
            if i % 20 == 0:
                await asyncio.sleep(0)
        self.done[name].set()
        # 之后只读不写：重订阅请求（退订、订阅）在这里被吞掉
        async for raw in ws:
            self.received.append(f"{name}:{json.loads(raw)['op']}")

    async def public(self, ws: ServerConnection) -> None:
        await self._serve("public", PUBLIC_MSGS, ws)

    async def business(self, ws: ServerConnection) -> None:
        await self._serve("business", BUSINESS_MSGS, ws)


async def _run_session(tmp_path: Path, pcfg: PaperConfig) -> tuple[PaperSession, dict[str, Any], FakeOkx]:
    fake = FakeOkx()
    cfg = _cfg()
    async with serve(fake.public, "127.0.0.1", 0) as psrv, serve(fake.business, "127.0.0.1", 0) as bsrv:
        pport = next(iter(psrv.sockets)).getsockname()[1]
        bport = next(iter(bsrv.sockets)).getsockname()[1]
        session = PaperSession(
            cfg,
            CONFIG.parent,
            tmp_path / "run1",
            pcfg,
            public_url=f"ws://127.0.0.1:{pport}",
            business_url=f"ws://127.0.0.1:{bport}",
        )
        task = asyncio.create_task(session.run(duration=60))
        await asyncio.wait_for(
            asyncio.gather(fake.done["public"].wait(), fake.done["business"].wait()), timeout=30
        )
        # 等客户端把已发出的报文收完
        expected = len(PUBLIC_MSGS) + len(BUSINESS_MSGS) + 2
        for _ in range(200):
            if session.stats.lines >= expected:
                break
            await asyncio.sleep(0.02)
        session.stop.set()
        manifest = await asyncio.wait_for(task, timeout=60)
    return session, manifest, fake


async def test_live_equals_replay(tmp_path: Path) -> None:
    session, live, _ = await _run_session(tmp_path, PaperConfig())
    run_dir = tmp_path / "run1"
    # 所有报文都进了原始层（含两条订阅确认），原始层校验通过
    assert session.stats.lines == len(PUBLIC_MSGS) + len(BUSINESS_MSGS) + 2
    assert verify(run_dir / "raw").ok
    # 原始层接收时间跨两条连接严格递增
    recv = sorted(
        rec.recv_ns
        for f in raw_files(run_dir / "raw")
        for _, rec in iter_records(run_dir / "raw", f.relative_to(run_dir / "raw").as_posix())
    )
    assert len(set(recv)) == len(recv)
    assert live["mode"] == "live"
    assert live["conserved"]
    assert live["fills"] > 20
    assert live["paper"]["book_status"].get("seq_gap", 0) == 0

    rep = replay(_cfg(), CONFIG.parent, run_dir)
    assert rep["mode"] == "replay"
    diff = compare_runs(run_dir / "live", run_dir / "replay")
    assert diff.ok, diff.to_dict()
    assert diff.fills.rate == 1.0
    assert diff.fills.matched == live["fills"] == rep["fills"]
    assert live["result_sha256"] == rep["result_sha256"]
    assert live["events_sha256"] == rep["events_sha256"]


async def test_dropped_messages_are_detected(tmp_path: Path) -> None:
    # 每 97 条报文有一条只写原始层、不进实时引擎：实时订单簿会断档，回放不会
    session, live, fake = await _run_session(tmp_path, PaperConfig(drop_every=97, resync_min_interval=0.0))
    run_dir = tmp_path / "run1"
    assert session.stats.dropped_injected > 0
    # 断档触发重新订阅
    assert live["paper"]["book_status"].get("seq_gap", 0) > 0
    assert session.stats.resync_requests > 0
    await asyncio.sleep(0.1)
    assert "public:unsubscribe" in fake.received

    replay(_cfg(), CONFIG.parent, run_dir)
    diff = compare_runs(run_dir / "live", run_dir / "replay")
    assert not diff.ok
    assert not diff.events_sha_equal
    assert not diff.result_sha_equal
    assert diff.fills.rate < 1.0
    assert diff.fills.first_divergence is not None


def _fills(n: int) -> list[dict[str, str]]:
    return [
        {
            "fill_id": str(i),
            "ts_ns": str(1000 + i),
            "order_id": str(10 + i),
            "inst": "BTC-USDT",
            "side": "buy",
            "px": "100.1",
            "sz": "0.001",
            "notional": "0.1001",
            "fee": "0.00008",
            "liquidity": "maker",
            "reason": "QUEUE",
        }
        for i in range(n)
    ]


def test_compare_fills_counts_each_kind_of_difference() -> None:
    base = _fills(10)
    same = compare_fills(base, [dict(r) for r in base])
    assert same.ok
    assert same.rate == 1.0
    assert same.first_divergence is None

    # 价格不同：键不同，两边各少一笔
    px = [dict(r) for r in base]
    px[3]["px"] = "100.2"
    d = compare_fills(base, px)
    assert not d.ok
    assert d.matched == 9
    assert d.rate == 0.9
    assert d.first_divergence == 3
    assert d.missing_in_replay[0]["fill_id"] == "3"
    assert d.extra_in_replay[0]["px"] == "100.2"

    # 键相同但时间不同：一致率算 1，但整行不同，仍判为不一致
    ts = [dict(r) for r in base]
    ts[5]["ts_ns"] = "1"
    d = compare_fills(base, ts)
    assert d.rate == 1.0
    assert d.rows_identical == 9
    assert not d.ok
    assert d.first_divergence == 5

    # 回放少一笔、多一笔
    d = compare_fills(base, base[:-1])
    assert d.matched == 9
    assert d.rate == 0.9
    assert d.first_divergence == 9
    d = compare_fills(base[:-1], base)
    assert d.extra_in_replay == [base[-1]]

    empty = compare_fills([], [])
    assert empty.ok
    assert empty.rate == 1.0


def _fake_run(d: Path, fills: list[dict[str, str]], events_sha: str | None) -> None:
    d.mkdir(parents=True)
    header = list(fills[0].keys())
    lines = [",".join(header)] + [",".join(r[h] for h in header) for r in fills]
    (d / "fills.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (d / "orders.csv").write_text("order_id\n1\n", encoding="utf-8")
    manifest = {"result_sha256": str(len(fills)), "events_sha256": events_sha}
    (d / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_compare_runs_reads_archives(tmp_path: Path) -> None:
    _fake_run(tmp_path / "a", _fills(4), "x")
    _fake_run(tmp_path / "b", _fills(4), "x")
    _fake_run(tmp_path / "c", _fills(3), None)
    ok = compare_runs(tmp_path / "a", tmp_path / "b")
    assert ok.ok
    assert ok.to_dict()["fill_consistency"]["rate"] == 1.0
    assert len(read_csv(tmp_path / "a" / "fills.csv")) == 4
    bad = compare_runs(tmp_path / "a", tmp_path / "c")
    out = bad.to_dict()
    assert not out["ok"]
    assert out["fill_consistency"]["rate"] == 0.75
    assert not out["result_sha256_equal"]
    assert not out["events_sha256_equal"]


def test_live_feed_uses_same_decoder() -> None:
    q: queue.SimpleQueue[RawLine | None] = queue.SimpleQueue()
    feed = LiveFeed(q, ["BTC-USDT"])
    q.put(RawLine(1, "public-x-1", 0, 0, PUBLIC_MSGS[0], "a.jsonl.gz"))
    q.put(RawLine(2, "public-x-1", 0, 10, "pong", "a.jsonl.gz"))
    q.put(RawLine(3, "business-x-1", 0, 0, BUSINESS_MSGS[0], "b.jsonl.gz"))
    q.put(None)
    events = list(feed)
    assert isinstance(events[0], BookEvent)
    assert isinstance(events[1], TradeEvent)
    assert events[0].msg.lineage.raw_file == "a.jsonl.gz"
    d = feed.describe()
    assert d["kind"] == "live"
    assert d["lines"] == 3
    assert d["skipped"] == {"control:pong": 1}


def test_assemble_rejects_live_feed_for_ashare() -> None:
    cfg = load_config(FIXTURES / "bt_ashare_ma.yaml")
    q: queue.SimpleQueue[RawLine | None] = queue.SimpleQueue()
    with pytest.raises(ValueError, match="实时"):
        assemble(cfg, FIXTURES, feed=LiveFeed(q, None))
    with pytest.raises(ValueError, match="crypto"):
        PaperSession(cfg, FIXTURES, Path("unused"))


def test_replay_requires_raw_files(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        replay(load_config(CONFIG), CONFIG.parent, tmp_path)


def test_segments_between_picks_overlapping_segments(tmp_path: Path) -> None:
    day = tmp_path / "okx/ws/public/2026-12-11"
    day.mkdir(parents=True)
    for ns in (100, 200, 300):
        (day / f"public-{ns}.jsonl.gz").write_bytes(b"")
    (day / "public-400.jsonl.gz.part").write_bytes(b"")
    (day / "MANIFEST.jsonl").write_bytes(b"")
    rel = "okx/ws/public/2026-12-11/public-{}.jsonl.gz"
    assert segments_between(tmp_path, "okx/ws/public", 250, 320) == [rel.format(200), rel.format(300)]
    assert segments_between(tmp_path, "okx/ws/public", 450, 500) == [rel.format(400)]
    assert segments_between(tmp_path, "okx/ws/public", 0, 50) == []
    assert segments_between(tmp_path, "okx/ws/missing", 0, 500) == []


def test_market_keys_coverage(tmp_path: Path) -> None:
    root = tmp_path / "raw"
    (root / "s").mkdir(parents=True)
    shutil.copyfile(SAMPLE, root / "s" / "a.jsonl.gz")
    lines = list(raw_lines(root, ["s/a.jsonl.gz"]))
    full = market_keys(lines, ["BTC-USDT"], 0, 2**62)
    assert len(full.trades) > 1000
    assert len(full.books) > 1000
    # 去掉一半成交报文模拟另一路漏收
    half = [ln for i, ln in enumerate(lines) if '"trades-all"' not in ln.msg or i % 2 == 0]
    part = market_keys(half, ["BTC-USDT"], 0, 2**62)
    cov = compare_market(part, full)
    assert cov["books"]["paper_covers_collector"] == 1.0
    assert 0.3 < cov["trades"]["paper_covers_collector"] < 0.7
    assert cov["trades"]["collector_covers_paper"] == 1.0
    assert cov["trades"]["only_paper"] == 0
    # 时间窗之外的报文不计
    assert market_keys(lines, ["BTC-USDT"], 0, 1).trades == set()


def test_cli_paper_prints_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    seen: dict[str, Any] = {}

    def fake_run_paper(
        cfg: dict[str, Any], base: Path, run_dir: Path, seconds: float | None, *a: Any, **k: Any
    ) -> Any:
        seen.update(run_dir=run_dir, seconds=seconds)
        fc = {"replay_fills": 3, "matched": 3, "rate": 1.0}
        diff = {"ok": True, "fill_consistency": fc, "result_sha256_equal": True, "events_sha256_equal": True}
        live = {
            "paper": {"wall_seconds": 1.0, "raw_lines": 9},
            "fills": 3,
            "fills_by_reason": {},
            "events_total": 9,
        }
        return {"live": live, "replay": {}, "diff": diff}

    monkeypatch.setattr(bt_cli, "run_paper", fake_run_paper)
    args = argparse.Namespace(
        config=str(CONFIG), seconds=5.0, data_dir=str(tmp_path), run_id="r1", rotate_seconds=900.0
    )
    assert bt_cli._paper(args) == 0
    assert seen == {"run_dir": tmp_path / "r1", "seconds": 5.0}
    assert "PASS" in capsys.readouterr().out
