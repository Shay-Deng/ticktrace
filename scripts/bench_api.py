"""查询服务压测（design §13.6）：固定并发、固定查询集合，测 QPS 和延迟分位数。

每种模式（关闭缓存、开启缓存）各启动一个 `ticktrace api serve` 子进程，预热后压测固定时长，
最后用 Python 客户端翻页取回某交易对一整天的成交，与 `trades FINAL` 逐个 trade_id 比对。
ClickHouse 只读访问（服务端每个查询带 readonly=2）；结果写 results/m7/bench_api.json。

用法（默认压正在采集的 ClickHouse 127.0.0.1:8123 的 ticktrace 库，只读）：
    uv run python scripts/bench_api.py
    uv run python scripts/bench_api.py --duration 10 --concurrency 8 --modes nocache
"""

from __future__ import annotations

import argparse
import asyncio
import math
import os
import resource
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
import yaml

from ticktrace.client import TickTraceClient
from ticktrace.results import write_result
from ticktrace.store.clickhouse import connect

OUT = Path("results/m7/bench_api.json")
# design §13.6 的目标值
TARGETS: dict[str, dict[str, float]] = {
    "nocache": {"qps_min": 100.0, "p50_ms_max": 50.0, "p99_ms_max": 300.0, "error_rate_max": 0.0},
    "cache": {"p99_ms_max": 50.0, "error_rate_max": 0.0},
}
MODES = {"nocache": 0.0, "cache": 5.0}


def query_set(day: date, inst: str, codes: list[str], base: str) -> list[tuple[str, str]]:
    """固定的 (端点名, URL) 列表。翻页游标在压测前按顺序取一次，两种模式用同一份列表。"""
    d0 = day.isoformat()
    d1 = (day + timedelta(days=1)).isoformat()
    urls: list[tuple[str, str]] = [
        ("catalog", "/v1/catalog"),
        ("candles", f"/v1/candles?inst_id={inst}&start={d0}T00:00:00Z&end={d1}T00:00:00Z&limit=1440"),
    ]
    # 成交：一天中每 2 小时一个 1 小时窗口的第一页，各 1,000 行
    for h in range(0, 24, 2):
        q = f"inst_id={inst}&start={d0}T{h:02d}:00:00Z&end={d0}T{h + 1:02d}:00:00Z&limit=1000"
        urls.append(("trades", f"/v1/trades?{q}"))
    # 成交深翻页：同一窗口连续 5 页，检查第 N 页的代价与第 1 页相同
    q = f"inst_id={inst}&start={d0}T00:00:00Z&end={d1}T00:00:00Z&limit=1000"
    with httpx.Client(base_url=base, timeout=30) as c:
        cursor = None
        for _ in range(5):
            r = c.get(f"/v1/trades?{q}" + (f"&cursor={cursor}" if cursor else "")).json()
            cursor = r["next_cursor"]
            urls.append(("trades_deep_page", f"/v1/trades?{q}&cursor={cursor}"))
    for code in codes:
        for adj in ("none", "qfq", "hfq"):
            urls.append(
                ("ashare_daily", f"/v1/ashare/daily?code={code}&start=2025-01-01&end=2025-12-31&adjust={adj}")
            )
    lo = (day - timedelta(days=7)).isoformat()
    hi = (day + timedelta(days=3)).isoformat()
    urls.append(("quality_results", f"/v1/quality/results?start={lo}T00:00:00Z&end={hi}T00:00:00Z&limit=200"))
    urls.append(("reconcile_daily", f"/v1/reconcile/daily?start={lo}&end={hi}"))
    return urls


def pct(sorted_ms: list[float], q: float) -> float:
    """最近秩分位数：排序后第 ⌈q·n⌉ 个样本。"""
    if not sorted_ms:
        return float("nan")
    return round(sorted_ms[max(0, math.ceil(q * len(sorted_ms)) - 1)], 2)


def summary(lat: list[float]) -> dict[str, Any]:
    s = sorted(lat)
    return {
        "n": len(s),
        "p50_ms": pct(s, 0.50),
        "p90_ms": pct(s, 0.90),
        "p99_ms": pct(s, 0.99),
        "max_ms": round(s[-1], 2) if s else None,
        "mean_ms": round(sum(s) / len(s), 2) if s else None,
    }


Sample = tuple[str, int, float, int, str, float]


async def load(
    base: str, urls: list[tuple[str, str]], workers: range, total: int, start_at: float, seconds: float
) -> tuple[list[Sample], float]:
    """本进程负责编号在 workers 里的协程，每个按固定顺序循环请求（起点按编号错开），
    所有进程在墙钟 start_at 同时开始、持续 seconds 秒。"""
    out: list[Sample] = []
    n = len(workers)
    limits = httpx.Limits(max_connections=n, max_keepalive_connections=n)
    async with httpx.AsyncClient(base_url=base, timeout=30, limits=limits) as client:
        await asyncio.sleep(max(0.0, start_at - time.time()))
        deadline = time.perf_counter() + seconds

        async def worker(k: int) -> None:
            i = k * len(urls) // total
            while time.perf_counter() < deadline:
                name, url = urls[i % len(urls)]
                i += 1
                t0 = time.perf_counter()
                r = await client.get(url)
                body = await r.aread()
                ms = (time.perf_counter() - t0) * 1000
                # Server-Timing 是服务端从收到请求到开始发响应的耗时
                server_ms = float(r.headers.get("server-timing", "app;dur=nan").split("=")[1])
                out.append((name, r.status_code, ms, len(body), r.headers.get("x-cache", ""), server_ms))

        t0 = time.perf_counter()
        await asyncio.gather(*(worker(k) for k in workers))
        elapsed = time.perf_counter() - t0
    return out, elapsed


def load_proc(
    base: str, urls: list[tuple[str, str]], workers: range, total: int, start_at: float, seconds: float
) -> tuple[list[Sample], float, float]:
    """子进程入口：返回样本、实际时长和本进程用掉的 CPU 秒。"""
    cpu0 = time.process_time()
    samples, elapsed = asyncio.run(load(base, urls, workers, total, start_at, seconds))
    return samples, elapsed, time.process_time() - cpu0


def drive(args: argparse.Namespace, base: str, urls: list[tuple[str, str]], seconds: float) -> Any:
    """把 concurrency 个协程平均分到 client_procs 个进程里，避免单个 Python 进程成为压测瓶颈。"""
    total, procs = args.concurrency, args.client_procs
    parts = [range(p * total // procs, (p + 1) * total // procs) for p in range(procs)]
    start_at = time.time() + 1.0
    with ProcessPoolExecutor(max_workers=procs) as pool:
        futs = [pool.submit(load_proc, base, urls, part, total, start_at, seconds) for part in parts]
        results = [f.result() for f in futs]
    samples = [s for r in results for s in r[0]]
    return samples, max(r[1] for r in results), sum(r[2] for r in results)


def start_server(args: argparse.Namespace, ttl: float, log: Path) -> subprocess.Popen[bytes]:
    env = {
        **os.environ,
        "TICKTRACE_CH_HOST": args.ch_host,
        "TICKTRACE_CH_PORT": str(args.ch_port),
        "TICKTRACE_CH_DB": args.ch_db,
        "TICKTRACE_API_CACHE_TTL": str(ttl),
    }
    cmd = [sys.executable, "-m", "ticktrace.cli", "api", "serve", "--port", str(args.port)]
    cmd += ["--workers", str(args.workers), "--no-access-log"]
    with log.open("wb") as f:
        proc = subprocess.Popen(cmd, env=env, stdout=f, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{args.port}"
    for _ in range(100):
        try:
            if httpx.get(f"{base}/health", timeout=1).status_code == 200:
                return proc
        except httpx.TransportError:
            pass
        if proc.poll() is not None:
            break
        time.sleep(0.2)
    proc.terminate()
    raise SystemExit(f"服务没有启动，日志见 {log}:\n{log.read_text()[-2000:]}")


def run_mode(args: argparse.Namespace, mode: str, urls_holder: list[Any]) -> dict[str, Any]:
    ttl = MODES[mode]
    base = f"http://127.0.0.1:{args.port}"
    log = Path(tempfile.gettempdir()) / f"ticktrace-bench-api-{mode}.log"
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    proc = start_server(args, ttl, log)
    try:
        if not urls_holder:
            urls_holder.extend(query_set(args.day, args.inst, args.codes, base))
        urls = urls_holder
        drive(args, base, urls, args.warmup)
        samples, elapsed, client_cpu = drive(args, base, urls, args.duration)
    finally:
        proc.terminate()
        proc.wait(timeout=30)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    server_cpu = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)

    errors = [s for s in samples if s[1] != 200]
    by_ep: dict[str, list[float]] = defaultdict(list)
    bytes_by_ep: dict[str, int] = defaultdict(int)
    for name, status, ms, size, _, _ in samples:
        if status == 200:
            by_ep[name].append(ms)
            bytes_by_ep[name] += size
    hits = sum(1 for s in samples if s[4] in ("HIT", "COALESCED"))
    cache_status = {k: sum(1 for s in samples if s[4] == k) for k in ("HIT", "COALESCED", "MISS")}
    ok = sorted(s[2] for s in samples if s[1] == 200)
    total = summary(ok)
    res = {
        "cache_ttl_s": ttl,
        "requests": len(samples),
        "errors": len(errors),
        "error_status": sorted({s[1] for s in errors}),
        "error_rate": round(len(errors) / len(samples), 6) if samples else None,
        "elapsed_s": round(elapsed, 3),
        "qps": round(len(samples) / elapsed, 1),
        "latency": total,
        "server_latency": summary(sorted(s[5] for s in samples if s[1] == 200)),
        "cache_status": cache_status,
        "cache_hit_ratio": round(hits / len(samples), 4) if samples else None,
        "mb_per_s": round(sum(s[3] for s in samples) / elapsed / 1e6, 2),
        # 压测客户端与服务进程各自用了多少 CPU 秒（服务进程含启动和预热）
        "client_cpu_s": round(client_cpu, 2),
        "server_cpu_s_incl_warmup": round(server_cpu, 2),
        "by_endpoint": {
            k: {**summary(v), "avg_kb": round(bytes_by_ep[k] / len(v) / 1024, 1)}
            for k, v in sorted(by_ep.items())
        },
    }
    t = TARGETS[mode]
    qps = len(samples) / elapsed
    err_rate = len(errors) / len(samples) if samples else 1.0
    checks: dict[str, bool] = {}
    if "qps_min" in t:
        checks["qps"] = qps >= t["qps_min"]
    if "p50_ms_max" in t:
        checks["p50"] = pct(ok, 0.50) <= t["p50_ms_max"]
    checks["p99"] = pct(ok, 0.99) <= t["p99_ms_max"]
    checks["error_rate"] = err_rate <= t["error_rate_max"]
    res["targets"] = t
    res["targets_met"] = checks
    return res


def consistency(args: argparse.Namespace) -> dict[str, Any]:
    """客户端翻页取回一整天的成交，与 trades FINAL 逐个 trade_id 比对（design §13.6）。"""
    log = Path(tempfile.gettempdir()) / "ticktrace-bench-api-consistency.log"
    proc = start_server(args, 0.0, log)
    try:
        d0 = args.day.isoformat()
        d1 = (args.day + timedelta(days=1)).isoformat()
        t0 = time.perf_counter()
        with TickTraceClient(f"http://127.0.0.1:{args.port}", timeout=60) as tt:
            ids = [
                t["trade_id"]
                for t in tt.trades(args.inst, f"{d0}T00:00:00Z", f"{d1}T00:00:00Z", page_size=5000)
            ]
            api_s = time.perf_counter() - t0
            requests = tt.requests
    finally:
        proc.terminate()
        proc.wait(timeout=30)
    os.environ.update({"TICKTRACE_CH_HOST": args.ch_host, "TICKTRACE_CH_PORT": str(args.ch_port)})
    os.environ["TICKTRACE_CH_DB"] = args.ch_db
    ch = connect()
    expect = [
        r[0]
        for r in ch.query(
            "SELECT trade_id FROM trades FINAL WHERE exchange = 'okx' AND inst_id = {i:String} "
            "AND exch_ts >= {a:DateTime64(3, 'UTC')} AND exch_ts < {b:DateTime64(3, 'UTC')} "
            "ORDER BY trade_id",
            parameters={"i": args.inst, "a": f"{d0} 00:00:00", "b": f"{d1} 00:00:00"},
            settings={"readonly": 2},
        ).result_rows
    ]
    return {
        "inst_id": args.inst,
        "utc_day": d0,
        "page_size": 5000,
        "requests": requests,
        "api_rows": len(ids),
        "final_rows": len(expect),
        "api_unique": len(set(ids)),
        "identical": ids == expect,
        "seconds": round(api_s, 2),
        "rows_per_s": round(len(ids) / api_s) if api_s else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ch-host", default="127.0.0.1")
    ap.add_argument("--ch-port", type=int, default=8123)
    ap.add_argument("--ch-db", default="ticktrace")
    ap.add_argument("--port", type=int, default=18000)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--client-procs", type=int, default=4, help="压测客户端进程数，并发协程平均分配")
    ap.add_argument("--duration", type=float, default=30.0)
    ap.add_argument("--warmup", type=float, default=3.0)
    ap.add_argument("--day", type=date.fromisoformat, default=date(2026, 12, 8))
    ap.add_argument("--inst", default="BTC-USDT")
    ap.add_argument("--modes", default="nocache,cache")
    ap.add_argument("--skip-consistency", action="store_true")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    args.codes = list(yaml.safe_load(Path("config/ashare.yaml").read_text())["codes"])

    urls: list[tuple[str, str]] = []
    runs = {mode: run_mode(args, mode, urls) for mode in args.modes.split(",")}
    payload: dict[str, Any] = {
        "setup": {
            "clickhouse": f"{args.ch_host}:{args.ch_port}/{args.ch_db}（只读）",
            "server": f"uvicorn，{args.workers} 个工作进程，单机回环",
            "concurrency": args.concurrency,
            "client_procs": args.client_procs,
            "duration_s": args.duration,
            "warmup_s": args.warmup,
            "day": args.day.isoformat(),
            "inst_id": args.inst,
            "query_set_size": len(urls),
            "query_set": [u for _, u in urls],
            "cpu_count": os.cpu_count(),
        },
        "runs": runs,
    }
    if not args.skip_consistency:
        payload["consistency"] = consistency(args)
    write_result(args.out, __file__, payload)
    for mode, r in runs.items():
        lat = r["latency"]
        print(
            f"{mode:8} qps={r['qps']:>8} p50={lat['p50_ms']}ms p90={lat['p90_ms']}ms p99={lat['p99_ms']}ms "
            f"errors={r['errors']} hit={r['cache_hit_ratio']} met={r['targets_met']}"
        )
    if "consistency" in payload:
        print("consistency:", payload["consistency"])
    print(f"写入 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
